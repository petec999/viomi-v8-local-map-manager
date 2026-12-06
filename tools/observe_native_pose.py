#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Single supervised, read-only observation of a MiIO pose and persisted map.

This is evidence collection, NOT a live-map provider. Disk identity does not
prove the SLAM process uses that map or that the reported pose is registered
to it. Never move/start the robot, write its files or publish navigation flags.
"""
import argparse
import base64
from datetime import datetime, timezone
import io
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
import time
import zipfile

if __package__:
    from . import native_capture as capture
    from . import native_inspect
    from .publish_native_preview import preview
else:
    import native_capture as capture
    import native_inspect
    from publish_native_preview import preview

CATALOG = "log/customer_map_list_path.plan"
GRID = "log/carto_slam.data"
POSE_WAIT = 25
MAX_POSE_AGE = 20
MAX_BRACKET = 60
HASH_OVERHEAD = 64 * 1024
HASH_TRAILER = b"\nVIOMI-POSE-END\t"
HASH_TIMEOUT = 12

def require(ok, message):
    if not ok:
        raise ValueError(message)

def finite(v):
    return type(v) in (int,float) and math.isfinite(v)

def load_reference(archive, mac):
    manifest, files = native_inspect.read_snapshot(archive)
    mac = preview.normalize_mac(mac)
    require(manifest.get("device_mac") == mac, "Archive belongs to another device or has no device binding")
    report, cells = native_inspect.inspect_files(files)
    require(report["consistent_map_set"], "Native reference map is inconsistent")
    mid = report["map_id"]
    grid = report["finished_grid"]
    frame = {"format":preview.REFERENCE_FORMAT,"width":grid["width"],"height":grid["height"],
             "bounds_and_resolution":grid["bounds_and_resolution_raw"]}
    preview.validate_frame(frame)
    selected = (CATALOG, GRID, "log/scheme_data.info"+str(mid))
    hashes = {name:{"bytes":len(files[name]),"sha256":capture.sha(files[name])} for name in selected}
    return {"mac":mac,"boot_id":manifest["boot_id"],"map_id":mid,
            "archive_captured_at":preview.captured_at(manifest["captured_at"]).isoformat(),
            "floor_label":manifest["floor_label_user_supplied"],
            "archive_manifest_sha256":preview.sha(preview.canonical(manifest)),
            "persisted_map_fingerprint":preview.sha(preview.canonical(hashes)),
            "hashes":hashes,"frame":frame,"cells":cells}

def hash_script(reference):
    # Fixed catalog/grid/scheme read, hashes computed locally. Some stock
    # images have no remote sha256sum applet.
    mac=preview.normalize_mac(reference["mac"])
    mid=reference["map_id"]
    require(type(mid) is int and 0<mid<=0xffffffff,"Invalid map ID")
    names=(CATALOG,GRID,"log/scheme_data.info"+str(mid))
    require(set(names)==reference["hashes"].keys(),"Unexpected hash inventory")
    lines=[
        "set -eu",
        '[ "$(id -u)" = 0 ]',
        '[ "$(cat /sys/class/net/wlan0/address)" = \''+mac+"' ]",
        'boot=$(cat /proc/sys/kernel/random/boot_id)',
        "printf '%s\\n' \"$boot\"",
        "cd /mnt/UDISK",
        "[ -d log ] && [ ! -L log ]",
        "set -- log/scheme_data.info*",
        '[ "$#" -eq 1 ] && [ "$1" = \''+names[2]+"' ]",
    ]
    guards=[]
    for name in names:
        size=reference["hashes"][name]["bytes"]
        require(type(size) is int and 0<size<=capture.MAX_FILE,"Invalid native file size")
        guards.extend([f"[ -f {name} ] && [ ! -L {name} ]",
                       f'[ "$(wc -c < {name})" -eq {size} ]'])
    lines.extend(guards)
    lines.append("tar -cf - "+" ".join(names))
    lines.extend(guards)
    lines.extend(["set -- log/scheme_data.info*",
                  '[ "$#" -eq 1 ] && [ "$1" = \''+names[2]+"' ]",
                  '[ "$(cat /proc/sys/kernel/random/boot_id)" = "$boot" ]',
                  "printf '\\nVIOMI-POSE-END\\t%s\\n' \"$boot\""])
    return ("\n".join(lines)+"\n").encode("ascii")

def hash_limit(reference):
    total=sum(v["bytes"] for v in reference["hashes"].values())
    require(0<total<=capture.MAX_TOTAL,"Invalid pose archive size")
    return min(total+HASH_OVERHEAD,capture.MAX_STREAM)

def parse_hashes(raw, reference):
    require(type(raw) is bytes and 0<len(raw)<=hash_limit(reference) and raw.endswith(b"\n"),
            "Unexpected pose archive response")
    boot,sep,payload=raw.partition(b"\n")
    require(sep and len(boot)==36 and capture.BOOT.fullmatch(boot.decode("ascii")),
            "Invalid pose archive boot identity")
    require(boot.decode("ascii")==reference["boot_id"],"Robot rebooted since reference capture")
    trailer=HASH_TRAILER+boot+b"\n"
    require(payload.endswith(trailer),"Incomplete pose archive or changed boot")
    payload=payload[:-len(trailer)]
    require(len(payload)>=1024 and len(payload)%512==0 and payload.endswith(bytes(1024)),
            "Incomplete pose tar")
    seen=set()
    with tarfile.open(fileobj=io.BytesIO(payload),mode="r:") as archive:
        for member in archive:
            require(member.name in reference["hashes"] and member.name not in seen and
                    member.isfile() and not member.issparse(),"Unexpected or duplicate pose archive member")
            expected=reference["hashes"][member.name]
            require(member.size==expected["bytes"],"Persisted native file size differs from reference")
            stream=archive.extractfile(member)
            require(stream is not None,"Missing pose archive bytes")
            data=stream.read(member.size+1)
            require(len(data)==member.size and capture.sha(data)==expected["sha256"],
                    "Persisted native file differs from reference")
            seen.add(member.name)
        require(not any(payload[archive.offset:]),"Unexpected bytes after pose archive inventory")
    require(seen==reference["hashes"].keys(),"Missing persisted native file hash")
    return reference["persisted_map_fingerprint"]

def read_hashes(ssh, reference):
    raw=capture.run_ssh_readonly(ssh,hash_script(reference),
                                 max_stream=hash_limit(reference),timeout=HASH_TIMEOUT)
    try:
        return parse_hashes(raw,reference)
    except tarfile.TarError:
        raise ValueError("Malformed pose archive") from None

def active_state(state, mac, now, previous_run=None):
    require(isinstance(state,dict) and isinstance(state.get("attributes"),dict),"Invalid HA state")
    a=state["attributes"]
    require(state.get("state") in ("cleaning","returning") and a.get("charging")=="off",
            "Observe only during an existing supervised cleaning/returning run")
    require(a.get("firmware")=="3.5.3_0017" and a.get("has_map")=="on",
            "Reference firmware or map presence not confirmed")
    require(isinstance(a.get("device_mac"),str) and a["device_mac"].lower()==mac,
            "HA entity belongs to another device")
    code=a.get("error_code")
    require(finite(code) and code in (0,2102,2104) and a.get("map_conflict") is not True,
            "Robot state or map conflict prevents observation")
    require(finite(a.get("sampled_at")) and now-30<=a["sampled_at"]<=now+1,
            "Stale HA core telemetry")
    changed=state.get("last_changed")
    require(isinstance(changed,str) and 0<len(changed)<=64,"HA run marker unavailable")
    run=(state["state"],changed)
    require(previous_run is None or run==previous_run,"Robot activity changed during observation")
    return run,a

def fresh_pose(attrs, after, now):
    if attrs.get("position_source")!="get_curpos":
        return None
    t=attrs.get("position_sampled_at")
    x,y=attrs.get("position_x"),attrs.get("position_y")
    if not all(finite(v) for v in (t,x,y)) or not (after<=t<=now and now-t<=MAX_POSE_AGE):
        return None
    if abs(x)>=100 or abs(y)>=100:
        return None
    return {"sampled_at":t,"x_m":x,"y_m":y}

def projected_candidate(reference, pose):
    frame=reference["frame"]
    xmin,_,ymin,_,res=preview.validate_frame(frame)
    x,y=pose["x_m"],pose["y_m"]
    c,r=preview.reference_pixel(frame,x,y)
    value=reference["cells"][(frame["height"]-1-r)*frame["width"]+c]
    signed=value if value<128 else value-256
    return {"column":c,"row":r,
            "image_x":(x-xmin)/res,"image_y":frame["height"]-(y-ymin)/res,
            "cell_signed_log_odds":signed,
            "cell_reference_class":"positive" if signed>0 else "negative" if signed<0 else "neutral"}

def observe(ssh, reference, get_state, *, wall=time.time, mono=time.monotonic, sleep=time.sleep):
    """Bracket an actually new HA pose with matching persisted-file hashes.

    Separate clocks serve different roles: wall time is compared with HA's
    epoch timestamp; monotonic time limits waiting. Same-host clock sync is
    required. No retries of device-side hash commands on errors.
    """
    mac=reference["mac"]
    start_wall=wall()
    start_mono=mono()
    run,_=active_state(get_state(),mac,wall())
    before=read_hashes(ssh,reference)
    before_finished=wall()
    require(before_finished>=start_wall,"Local wall clock moved backwards")
    deadline=mono()+POSE_WAIT
    sample=None
    while mono()<=deadline:
        _,attrs=active_state(get_state(),mac,wall(),run)
        now=wall()
        require(now>=before_finished,"Local wall clock moved backwards")
        sample=fresh_pose(attrs,before_finished,now)
        if sample is not None:
            reported_id=attrs.get("map_id")
            # MiIO often returns no usable ID on 0017. If it does report
            # one, reject a disagreement rather than letting it overrule disk.
            require(reported_id is None or str(reported_id)==str(reference["map_id"]),
                    "Reported MiIO map ID differs from reference")
            break
        delay=min(2,max(0,deadline-mono()))
        if delay<=0:
            break
        sleep(delay)
    require(sample is not None,"No new get_curpos sample inside the observation window")
    after=read_hashes(ssh,reference)
    after_finished=wall()
    _,end_attrs=active_state(get_state(),mac,wall(),run)
    end_wall=wall()
    end_id=end_attrs.get("map_id")
    require(end_id is None or str(end_id)==str(reference["map_id"]),
            "Reported MiIO map ID changed")
    require(before==after==reference["persisted_map_fingerprint"],
            "Persisted map identity changed")
    require(before_finished<=sample["sampled_at"]<=after_finished<=end_wall and
            0<=end_wall-start_wall<=MAX_BRACKET and mono()-start_mono<=MAX_BRACKET,
            "Observation bracket exceeded time bound or clock changed")
    result={
        "format":"viomi-native-pose-observation-v1",
        "archive_manifest_sha256":reference["archive_manifest_sha256"],
        "persisted_map_fingerprint":reference["persisted_map_fingerprint"],
        "archive_captured_at":reference["archive_captured_at"],
        "map_id":reference["map_id"],"boot_id":reference["boot_id"],
        "observation_started_at":start_wall,"first_hash_finished_at":before_finished,
        "second_hash_finished_at":after_finished,"observation_finished_at":end_wall,
        "activity":run[0],"activity_last_changed":run[1],
        "pose":sample,"reference_frame":reference["frame"],
        "reference_projection":projected_candidate(reference,sample),
        "persisted_map_matches_archive":True,
        "active_map_verified":False,"pose_frame_verified":False,
        "calibrated_navigation_image":False,"candidate_observation_only":True,
        "physical_landmark_verified":False,
    }
    return result

def render_observation_svg(reference,result):
    """Private point-in-reference projection, not a live or navigation view."""
    require(result["archive_manifest_sha256"]==reference["archive_manifest_sha256"] and
            result["persisted_map_fingerprint"]==reference["persisted_map_fingerprint"] and
            result["candidate_observation_only"] is True and result["pose_frame_verified"] is False,
            "Observation/reference mismatch")
    frame=reference["frame"]
    p=projected_candidate(reference,result["pose"])
    require(result["reference_projection"]==p,"Projection differs from original observation")
    cells=reference["cells"]
    metadata=dict(frame,device_mac=reference["mac"],captured_at=reference["archive_captured_at"],
                  map_id=reference["map_id"],floor_label=reference["floor_label"],
                  grid_sha256=preview.sha(cells),source_manifest_sha256=reference["archive_manifest_sha256"],
                  snapshot_only=True,calibrated_navigation_image=False,active_map_verified=False)
    png=base64.b64encode(preview.render_png(metadata,cells)).decode("ascii")
    w,h=frame["width"],frame["height"]
    x,y=p["image_x"],p["image_y"]
    radius=max(1.5,min(4.0,max(w,h)*0.004))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {w} {h}">'
            '<title>Recorded pose candidate on archived map - NOT LIVE or calibrated</title>'
            f'<image width="{w}" height="{h}" xlink:href="data:image/png;base64,{png}"/>'
            f'<circle cx="{x:.6f}" cy="{y:.6f}" r="{radius:.3f}" fill="#e21c29" stroke="white" stroke-width="0.8"/>'
            '</svg>\n').encode("utf-8")

def check_output(path,suffix):
    require(path.suffix.lower()==suffix and not path.exists() and not path.is_symlink(),
            "Use a new private output path")
    preview.private_directory(path.parent)

def write_private(path,data,suffix):
    check_output(path,suffix)
    fd,tmp=tempfile.mkstemp(prefix=".pose-observation-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(tmp,path)
    finally:
        os.unlink(tmp)

def write_private_report(path,result):
    write_private(path,json.dumps(result,indent=2,allow_nan=False).encode("utf-8")+b"\n",".json")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path,help="Complete device-bound docked capture from this boot")
    parser.add_argument("--host",required=True)
    parser.add_argument("--mac",required=True)
    parser.add_argument("--key",required=True,type=Path)
    parser.add_argument("--known-hosts",required=True,type=Path)
    parser.add_argument("--port",type=int,default=22)
    parser.add_argument("--entity",required=True)
    parser.add_argument("--ha-url")
    parser.add_argument("--legacy-v8",action="store_true")
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--svg",type=Path,help="Optional new private full-frame candidate projection")
    args=parser.parse_args()
    try:
        reference=load_reference(args.archive,args.mac)
        check_output(args.output,".json")
        if args.svg:
            check_output(args.svg,".svg")
        ssh=capture.ssh_args(args.host,args.port,capture.key_path(args.key,True),
                            capture.key_path(args.known_hosts),args.legacy_v8)
        result=observe(ssh,reference,lambda:capture.fetch_ha_state(args.entity,args.ha_url,timeout=5))
        write_private_report(args.output,result)
    except KeyboardInterrupt:
        print("Observation stopped; no device commands sent.")
        return 130
    except (ValueError,TypeError,KeyError,OSError,RuntimeError,zipfile.BadZipFile,
            subprocess.SubprocessError) as err:
        # Internal ValueError text can contain decoder offsets; avoid any
        # arbitrary exception details that may include private source data.
        print("Observation refused or unavailable. Check prerequisites, current HA run, same boot, file hashes and fresh pose.")
        return 1
    print("PASS: new pose bracketed by matching persisted map hashes. Private report saved.")
    print("Physical pose registration and active map identity are NOT verified.")
    if args.svg:
        try:
            write_private(args.svg,render_observation_svg(reference,result),".svg")
        except (ValueError,TypeError,KeyError,OSError):
            print("Private JSON report saved; optional diagnostic SVG could not be written.")
            return 1
    return 0

if __name__=="__main__":
    raise SystemExit(main())
