#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Read-only stock V8 service-state and same-map boot qualification aid.

No enable/disable, reboot, kill, map write, or live navigation authorization.
Checks only the observed reference process names and native candidate inventory.
"""
import argparse
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import tarfile
import time

if __package__:
    from . import native_transfer_plan as transfer
else:
    import native_transfer_plan as transfer

capture=transfer.capture
preview=transfer.preview
floors=transfer.floors
MANAGER="etc/init.d/robotManager"
MANAGER_REFERENCE={"bytes":294,"sha256":"cca3694e4814dcd0ca532ce68633f4d582c13778679673c7f01c7daefa9880aa"}
HINTS=("mnt/UDISK/config/followWall-icp-params.ini",
       "mnt/UDISK/config/map_builder.lua","mnt/UDISK/config/sparse_pose_graph.lua")
WATCHED=("Monitor","RobotApp","AuxCtrl","everest-server","upgrade","log-server")
NORMAL_REQUIRED=WATCHED
MODES=("normal","maintenance")
FORMAT="viomi-service-observation-v2"
MAX_HEADER=8192
MAX_OUTPUT=capture.MAX_STREAM
TRAILER_PREFIX=b"\nVIOMI-SERVICE-END\t"
MAX_REPORT=32768
SAMPLE_GAP=8

def require(ok,message):
    if not ok:
        raise ValueError(message)

def reference(archive,mac):
    manifest,files,descriptor,digest=transfer.read_private_snapshot(archive,mac)
    return {"mac":preview.normalize_mac(mac),"archive_sha256":digest,
            "map_id":descriptor["map_id"],"map_files":{
                "mnt/UDISK/"+name:value for name,value in transfer.fingerprint(files).items()}}

def script(ref,*,_fixture_root="/"):
    """Fixed inventory; root override only for local tests, never a CLI argument."""
    mac=preview.normalize_mac(ref["mac"])
    mid=ref["map_id"]
    require(type(mid) is int and 0<mid<=0xffffffff,"Invalid map ID")
    names=tuple("mnt/UDISK/"+n for n in (
        transfer.CATALOG,transfer.GRID,transfer.RESUME,transfer.MARKER,
        "log/scheme_data.info"+str(mid)))
    require(set(names)==ref["map_files"].keys(),"Unexpected reference file inventory")
    fixed=names+HINTS+(MANAGER,)
    body=r"""set -eu
LC_ALL=C; export LC_ALL
cd @ROOT@
fail() { printf 'X\t%s\n' "$1"; exit 0; }
@ROOT_GUARD@
[ "$(cat sys/class/net/wlan0/address)" = '@MAC@' ] || fail device_mismatch
boot=$(cat proc/sys/kernel/random/boot_id)
printf 'VIOMI-SERVICE-3\nB\t%s\n' "$boot"
for d in mnt/UDISK mnt/UDISK/log mnt/UDISK/config etc/init.d etc/rc.d proc; do
    [ -d "$d" ] && [ ! -L "$d" ] || fail directory_layout
done
for d in data/log data/config; do
    [ ! -e "$d" ] && [ ! -L "$d" ] || fail alternate_map_root
done
[ -f @MANAGER@ ] && [ ! -L @MANAGER@ ] || fail service_script
[ -r proc/1/comm ] || fail process_changed
links=0
for p in etc/rc.d/S*robotManager; do
    [ -e "$p" ] || [ -L "$p" ] || continue
    [ "$p" = etc/rc.d/S90robotManager ] && [ -L "$p" ] || fail autostart_layout
    actual=$(readlink -f "$p") || fail autostart_target
    expected=$(readlink -f @MANAGER@) || fail autostart_target
    [ -n "$expected" ] && [ "$actual" = "$expected" ] || fail autostart_target
    links=$((links+1))
done
[ "$links" -le 1 ] || fail autostart_layout
printf 'A\t%s\n' "$links"
for d in mnt/UDISK/log mnt/UDISK/config; do
    for p in "$d"/* "$d"/.[!.]* "$d"/..?*; do
        [ -e "$p" ] || [ -L "$p" ] || continue
        case "$p" in @ALLOW@) continue;; esac
        n=${p##*/}
        if printf '%s\n' "$n" | grep -Eiq 'map|slam|scheme|reloca|grid|pose|plan|room|wall|resume|unfinished'; then
            fail unknown_map_candidate
        fi
    done
done
total=0
for p in @FILES@; do
    [ -f "$p" ] && [ ! -L "$p" ] || fail missing_or_nonregular_file
    set -- $(wc -c < "$p")
    [ "$#" -eq 1 ] || fail file_changed
    size=$1
    [ "$size" -le 8388608 ] || fail oversized_file
    total=$((total + size))
    [ "$total" -le 50331648 ] || fail oversized_file
    printf 'F\t%s\t%s\n' "$p" "$size"
done
for p in proc/[0-9]*/comm; do
    [ -r "$p" ] || fail process_changed
    n=$(cat "$p" 2>/dev/null) || fail process_changed
    case "$n" in @WATCHED@)
        dir=${p%/comm}; pid=${dir##*/}
        st=$(cat "$dir/stat" 2>/dev/null) || fail process_changed
        rest=${st##*) }
        [ "$rest" != "$st" ] || fail process_changed
        set -- $rest
        [ "$#" -ge 20 ] || fail process_changed
        state=$1; parent=$2
        shift 19
        [ "$(cat "$p" 2>/dev/null)" = "$n" ] || fail process_changed
        printf 'P\t%s\t%s\t%s\t%s\t%s\n' "$n" "$pid" "$1" "$parent" "$state"
    ;; esac
done
[ "$(cat proc/sys/kernel/random/boot_id)" = "$boot" ] || fail boot_changed
printf 'END\n'
tar -cf - @FILES@
[ "$(cat proc/sys/kernel/random/boot_id)" = "$boot" ]
printf '\nVIOMI-SERVICE-END\t%s\n' "$boot"
"""
    result=(body.replace("@ROOT@",shlex.quote(str(_fixture_root)))
            .replace("@ROOT_GUARD@",'[ "$(id -u)" = 0 ] || fail not_root' if str(_fixture_root)=="/" else ":")
            .replace("@MAC@",mac).replace("@MANAGER@",MANAGER)
            .replace("@ALLOW@","|".join(fixed)).replace("@FILES@"," ".join(fixed))
            .replace("@WATCHED@","|".join(WATCHED))).encode("ascii")
    require(len(result)<=4096,"Probe script exceeds transport limit")
    return result

FAILURES={"not_root","device_mismatch","directory_layout","alternate_map_root","service_script",
          "autostart_layout","autostart_target","unknown_map_candidate","hash_unavailable",
          "missing_or_nonregular_file","oversized_file","hash_failed","file_changed",
          "process_changed","boot_changed"}

def positive_decimal(value):
    return isinstance(value,str) and re.fullmatch(r"[1-9][0-9]{0,15}",value) is not None

def parse(raw,ref):
    require(type(raw) is bytes and 0<len(raw)<=MAX_OUTPUT and raw.endswith(b"\n"),
            "Invalid service probe size")
    # Text metadata is bounded independently of the binary archive.
    header,sep,payload=raw.partition(b"END\n")
    require(len(header)<=MAX_HEADER,"Oversized service header")
    lines=header.decode("ascii").splitlines()
    for line in lines:
        if line.startswith("X\t"):
            failure=line[2:]
            require(failure in FAILURES,"Unknown probe refusal")
            raise ValueError("Service probe refused: "+failure)
    require(sep and len(lines)>=4 and lines[0]=="VIOMI-SERVICE-3",
            "Incomplete service probe")
    require(lines[1].startswith("B\t") and capture.BOOT.fullmatch(lines[1][2:]),
            "Invalid probe boot identity")
    boot=lines[1][2:]
    require(lines[2] in ("A\t0","A\t1"),"Invalid autostart record")
    trailer=TRAILER_PREFIX+boot.encode("ascii")+b"\n"
    require(payload.endswith(trailer),"Missing matching final boot identity")
    payload=payload[:-len(trailer)]
    require(len(payload)>=1024 and len(payload)%512==0 and payload.endswith(bytes(1024)),
            "Incomplete service tar stream")
    sizes={};processes=[];pids=set()
    expected=set(ref["map_files"])|set(HINTS)|{MANAGER}
    total=0
    for line in lines[3:]:
        fields=line.split("\t")
        kind=fields[0]
        if kind=="F":
            require(len(fields)==3,"Unexpected service file record")
            _,name,a=fields
            require(name in expected and name not in sizes and
                    re.fullmatch(r"(?:0|[1-9][0-9]{0,7})",a) and int(a)<=capture.MAX_FILE,
                    "Invalid candidate file size")
            sizes[name]=int(a)
            total+=int(a)
            require(total<=capture.MAX_TOTAL,"Service inventory exceeds byte limit")
        elif kind=="P":
            require(len(fields)==6,"Unexpected service process record")
            _,name,a,b,parent,state=fields
            require(name in WATCHED and positive_decimal(a) and positive_decimal(b)
                    and positive_decimal(parent) and state in ("R","S","D","T","t","Z","X","x","I","W","P")
                    and a not in pids and len(processes)<32,"Invalid process identity")
            pids.add(a);processes.append({"name":name,"pid":int(a),"start_ticks":int(b),
                                        "ppid":int(parent),"state":state})
        else:
            raise ValueError("Unknown service probe record")
    require(set(sizes)==expected,"Incomplete candidate inventory")
    files={}
    with tarfile.open(fileobj=io.BytesIO(payload),mode="r:") as archive:
        for member in archive:
            require(member.name in sizes and member.name not in files and
                    member.isfile() and not member.issparse() and member.size==sizes[member.name],
                    "Unexpected service tar member")
            stream=archive.extractfile(member)
            require(stream is not None,"Missing service tar bytes")
            data=stream.read(member.size+1)
            require(len(data)==member.size,"Truncated service tar member")
            files[member.name]={"bytes":len(data),"sha256":capture.sha(data)}
        require(not any(payload[archive.offset:]),"Unexpected bytes after service tar inventory")
    require(set(files)==expected,"Incomplete service tar inventory")
    return {"boot_id":boot,"autostart_enabled":lines[2]=="A\t1",
            "files":files,"processes":sorted(processes,key=lambda p:(p["name"],p["pid"]))}

def verify_probe(probe,ref,mode):
    require(mode in MODES,"Unknown expected service mode")
    require(isinstance(probe,dict) and set(probe)=={"boot_id","autostart_enabled","files","processes"}
            and isinstance(probe["boot_id"],str) and capture.BOOT.fullmatch(probe["boot_id"])
            and type(probe["autostart_enabled"]) is bool,"Invalid service observation")
    files=probe["files"];processes=probe["processes"]
    require(isinstance(files,dict) and set(files)==set(ref["map_files"])|set(HINTS)|{MANAGER},
            "Unexpected candidate fingerprint inventory")
    for value in files.values():
        require(isinstance(value,dict) and set(value)=={"bytes","sha256"} and
                type(value["bytes"]) is int and 0<=value["bytes"]<=capture.MAX_FILE and
                isinstance(value["sha256"],str) and preview.SHA.fullmatch(value["sha256"]),
                "Invalid candidate file fingerprint")
    require(all(files[k]==v for k,v in ref["map_files"].items()),"Native files differ from reference archive")
    require(files[MANAGER]==MANAGER_REFERENCE,"Service script differs from observed reference")
    require(all(files[k]["bytes"]>0 for k in HINTS),"Unexpected empty SLAM configuration hint")
    require(isinstance(processes,list) and len(processes)<=32,"Invalid process inventory")
    pids=set();names=[]
    for p in processes:
        require(isinstance(p,dict) and set(p)=={"name","pid","start_ticks","ppid","state"} and
                p["name"] in WATCHED and all(type(p[k]) is int and 0<p[k]<10**16
                                             for k in ("pid","start_ticks","ppid")) and
                p["state"] in ("R","S","D","T","t","Z","X","x","I","W","P") and
                p["pid"] not in pids,"Invalid process identity")
        names.append(p["name"]);pids.add(p["pid"])
    if mode=="maintenance":
        require(not probe["autostart_enabled"] and not names,
                "Known service processes or autostart still present")
    else:
        require(probe["autostart_enabled"] and all(names.count(n)==1 for n in NORMAL_REQUIRED),
                "Normal service process layout not confirmed")
        by_name={p["name"]:p for p in processes}
        monitor=by_name["Monitor"]
        require(monitor["ppid"]==1 and
                all(by_name[n]["ppid"]==monitor["pid"] and
                    by_name[n]["start_ticks"]>=monitor["start_ticks"]
                    for n in NORMAL_REQUIRED if n!="Monitor"),
                "Normal Monitor parent/child topology not confirmed")
        require(all(p["state"] in ("R","S") for p in processes)
                and by_name["upgrade"]["state"]=="S",
                "Normal process state not confirmed; upgrade must be observed sleeping")
        # A sleeping supervised upgrade daemon is normal on the reference V8.
        # Samples do not prove that no firmware update is in progress.
    return probe

def same_observation(first,second):
    # R/S scheduling transitions are normal. Each sample has already passed
    # the independent state gate, including the sleeping upgrade process.
    def stable(probe):
        return {**probe,"processes":[{k:v for k,v in p.items() if k!="state"}
                                     for p in probe["processes"]]}
    return stable(first)==stable(second)

def read_probe(ssh,ref):
    raw=capture.run_ssh_readonly(ssh,script(ref),max_stream=MAX_OUTPUT,timeout=120)
    return parse(raw,ref)

FLAGS={"full_writer_isolation_verified":False,"complete_native_backup_verified":False,
       "device_execution_allowed":False,"device_restore_verified":False,
       "physical_localization_verified":False}
REPORT_KEYS={"format","device_mac","archive_sha256","map_id","mode","observed_at",
             "transition","sample_gap_seconds","probe","known_processes_absent"}|set(FLAGS)

def verify_report(report,ref):
    require(isinstance(report,dict) and set(report)==REPORT_KEYS and report["format"]==FORMAT
            and report["device_mac"]==ref["mac"] and report["archive_sha256"]==ref["archive_sha256"]
            and type(report["map_id"]) is int and report["map_id"]==ref["map_id"],
            "Previous observation belongs to another archive or device")
    require(all(report[k] is False for k in FLAGS),"Unqualified previous observation claims")
    require(type(report["sample_gap_seconds"]) in (int,float) and
            SAMPLE_GAP<=report["sample_gap_seconds"]<=120,"Invalid previous observation gap")
    stamp=preview.captured_at(report["observed_at"])
    require(report["transition"] in ("initial_normal","normal_to_maintenance","maintenance_to_normal"),
            "Invalid previous transition")
    mode=report["mode"]
    require((mode=="maintenance" and report["transition"]=="normal_to_maintenance")
            or (mode=="normal" and report["transition"] in ("initial_normal","maintenance_to_normal")),
            "Previous transition/mode mismatch")
    require(report["known_processes_absent"] is (mode=="maintenance"),
            "Invalid previous process claim")
    verify_probe(report["probe"],ref,mode)
    return stamp

def observe(ssh,ref,mode,*,previous=None,check_ha=None,sleep=time.sleep,mono=time.monotonic):
    require(mode in MODES,"Unknown expected service mode")
    if previous is None:
        require(mode=="normal","Maintenance observation requires previous normal report")
        transition="initial_normal"
    else:
        verify_report(previous,ref)
        require(previous["mode"]!=mode,"Expected an observation in the opposite service mode")
        transition=previous["mode"]+"_to_"+mode
    if mode=="normal":
        require(callable(check_ha),"Normal observation requires fresh docked HA state")
        check_ha()
    first=verify_probe(read_probe(ssh,ref),ref,mode)
    begin=mono()
    sleep(SAMPLE_GAP)
    second=verify_probe(read_probe(ssh,ref),ref,mode)
    gap=mono()-begin
    require(SAMPLE_GAP<=gap<=120 and same_observation(first,second),"Service observations changed or interval invalid")
    if mode=="normal":check_ha()
    if previous is not None:
        require(first["boot_id"]!=previous["probe"]["boot_id"],"New boot identity not observed")
        require(first["files"]==previous["probe"]["files"],"File fingerprints changed across reboot")
    result={"format":FORMAT,"device_mac":ref["mac"],"archive_sha256":ref["archive_sha256"],
            "map_id":ref["map_id"],"mode":mode,"observed_at":datetime.now(timezone.utc).isoformat(),
            "transition":transition,"sample_gap_seconds":round(gap,6),"probe":first,
            "known_processes_absent":mode=="maintenance",**FLAGS}
    stamp=verify_report(result,ref)
    if previous is not None:
        require(stamp>preview.captured_at(previous["observed_at"]),"Previous observation is not earlier")
    return result

def read_report(path,ref):
    fd,size=floors.regular_file(path,MAX_REPORT)
    with os.fdopen(fd,"rb") as stream:
        raw=stream.read(MAX_REPORT+1)
    require(len(raw)==size,"Previous observation length changed")
    result=json.loads(raw,object_pairs_hook=preview.unique_pairs,parse_constant=preview.reject_constant)
    verify_report(result,ref)
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--host",required=True)
    parser.add_argument("--mac",required=True)
    parser.add_argument("--key",required=True,type=Path)
    parser.add_argument("--known-hosts",required=True,type=Path)
    parser.add_argument("--port",type=int,default=22)
    parser.add_argument("--legacy-v8",action="store_true")
    parser.add_argument("--expect",choices=MODES,default="normal")
    parser.add_argument("--entity",help="Local vacuum entity, required in normal mode")
    parser.add_argument("--ha-url")
    parser.add_argument("--previous",type=Path,help="Previous opposite-mode same-archive report")
    parser.add_argument("--confirm-stationary",action="store_true",help="Owner confirms stationary docked robot in existing maintenance mode")
    parser.add_argument("--output",required=True,type=Path)
    a=parser.parse_args()
    try:
        require(a.output.suffix==".json" and not a.output.exists() and not a.output.is_symlink(),
                "Use a new private report path")
        preview.private_directory(a.output.parent)
        ref=reference(a.archive,a.mac)
        previous=read_report(a.previous,ref) if a.previous else None
        if a.expect=="maintenance":
            require(a.confirm_stationary and previous is not None,
                    "Maintenance requires explicit stationary confirmation and previous report")
        else:
            require(isinstance(a.entity,str) and capture.ENTITY.fullmatch(a.entity),
                    "Normal mode requires the local vacuum entity")
        ssh=capture.ssh_args(a.host,a.port,capture.key_path(a.key,True),
                             capture.key_path(a.known_hosts),a.legacy_v8)
        result=observe(ssh,ref,a.expect,previous=previous,
                       check_ha=lambda:capture.check_ha(a.entity,a.mac,a.ha_url))
        transfer.write_report(a.output,result)
    except floors.READ_ERRORS+(subprocess.SubprocessError,tarfile.TarError):
        print("Service observation refused. Check private prerequisites, inventory, mode and archive. No device writes performed.")
        return 1
    print("PASS: matching read-only service observations. Private report saved.")
    print("Full writer isolation, device restore and physical localization remain unverified.")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
