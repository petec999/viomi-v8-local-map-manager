#!/usr/bin/env python3
"""Capture and qualify a native floor from an existing owner HA installation.

Uses trusted installed connection configuration and fresh HA reports.
No device writes, movement, service changes, firmware changes, or map restore.
Writes only a separate private qualification catalog and reports on HA.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import sys
import subprocess
import tempfile
import time
import urllib.request
import zipfile

PIN="e29da12cf47411c15f87f8ff6d04da45a12004aa"
REPO="petec999/viomi-v8-local-map-manager"
MAX_DOWNLOAD=16*1024*1024

def require(ok,msg):
    if not ok: raise ValueError(msg)

def load_release(directory):
    url="https://codeload.github.com/"+REPO+"/zip/"+PIN
    with urllib.request.urlopen(url,timeout=45) as response:
        raw=response.read(MAX_DOWNLOAD+1)
    require(0<len(raw)<=MAX_DOWNLOAD,"Unexpected candidate archive size")
    prefix="viomi-v8-local-map-manager-"+PIN+"/"
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        manifest=json.loads(z.read(prefix+"candidate-manifest.json"))
        require(manifest["version"]=="0.1.0-rc.22","Wrong release")
        files=manifest["files"]
        require(isinstance(files,dict) and len(files)==81,"Wrong manifest")
        for name,expected in files.items():
            path=Path(name)
            require(not path.is_absolute() and ".." not in path.parts,
                    "Unexpected release path")
            member=z.getinfo(prefix+name)
            require(0<member.file_size<=1024*1024,"Unexpected release file size")
            data=z.read(member)
            digest=hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()
            require(digest==expected,"Candidate source hash mismatch")
            dest=directory/path
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(data)
    sys.path.insert(0,str(directory))
    from tools import native_ssh_transport as transport
    return transport

def make_ha_check(config,transport,off_dock=False):
    entity=config["ENTITY"]
    require(transport.capture.ENTITY.fullmatch(entity),"Invalid configured vacuum entity")
    token=os.environ.get("SUPERVISOR_TOKEN") or os.environ.get("HA_TOKEN")
    require(bool(token),"Missing authorized HA API token")
    base="http://supervisor/core/api" if os.environ.get("SUPERVISOR_TOKEN") else "http://homeassistant:8123/api"
    opener=urllib.request.build_opener(config["NoRedirect"]())
    headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"}
    template="{% set e = states."+entity+" %}\n"+"""
{{ dict(now=as_timestamp(now()), reported=as_timestamp(e.last_reported,0),
state=e.state, firmware=e.attributes.get('firmware'),
has_map=e.attributes.get('has_map'), charging=e.attributes.get('charging'),
error_code=e.attributes.get('error_code'), changed=e.last_changed.isoformat(),
map_conflict=e.attributes.get('map_conflict')) | to_json }}
"""
    def post(path,value,timeout=15):
        req=urllib.request.Request(base+path,data=json.dumps(value).encode(),headers=headers,method="POST")
        with opener.open(req,timeout=timeout) as response:
            raw=response.read(256*1024+1)
        require(len(raw)<=256*1024,"Unexpected HA API response size")
        return json.loads(raw)
    def state():
        return post("/template",{"template":template})
    run=None
    def check():
        nonlocal run
        before=state()
        require(abs(before["now"]-time.time())<10,"HA/terminal clocks disagree")
        post("/services/homeassistant/update_entity",{"entity_id":entity},45)
        for _ in range(12):
            data=state()
            require(data["firmware"]=="3.5.3_0017" and data["has_map"] in ("on",True,1)
                    and data["map_conflict"] is not True,"Firmware/map state not confirmed")
            if off_dock:
                require(data["state"]=="idle" and data["charging"]=="off"
                        and type(data["error_code"]) in (int,float) and data["error_code"]==0,
                        "Robot must remain stationary and idle, not charging")
            else:
                require(data["state"]=="docked" and data["charging"]=="on"
                        and data["error_code"] in (0,2103,2104,2105,2110),
                        "Robot must remain normally docked and charging")
            require(isinstance(data["changed"],str) and
                    (run is None or run==data["changed"]),"HA activity changed during observation")
            age=data["now"]-data["reported"]
            require(abs(data["now"]-time.time())<10,"HA/terminal clocks disagree")
            if (data["reported"]>before["reported"] and
                data["reported"]>=before["now"]-1 and -2<=age<=45):
                run=data["changed"]
                print("PASS: new %s HA report; age %.1f s"%(data["state"],age),flush=True)
                return
            time.sleep(2)
        raise ValueError("No fresh eligible HA report")
    return check


def qualify(config,transport,work,output,label,off_dock=False):
    from tools import native_capture as capture
    from tools import native_transfer_plan as transfer
    from tools import native_floor_library as library
    from tools import native_service_preflight as service
    from tools import native_inspect as inspect

    preview=transport.preview
    preview.private_directory(output,create=True)
    label=library.floors.slot_name(label)
    old=work/"existing";old.mkdir()
    review=config["load_modules"](old)
    ssh=config["ssh_transport"](review).command
    mac=preview.normalize_mac(config["MAC"])
    check=make_ha_check(config,transport,off_dock=off_dock)
    check()
    first=capture.read_ssh(ssh,mac)
    check()
    second=capture.read_ssh(ssh,mac)
    check()
    capture.confirm_same(first,second)
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    archive=output/(label+"-"+stamp+".zip")
    capture.save_archive(archive,first,second,label,device_mac=mac,
                capture_mode="stationary_off_dock" if off_dock else None)
    print("PASS: private native archive saved:",archive,flush=True)
    # Existing HA entity does not expose a MAC. The trusted installed
    # capture configuration binds the chosen entity and SSH endpoint;
    # the established SSH identity check independently verifies the robot.
    manifest,files=inspect.read_snapshot(archive)
    report,_=inspect.inspect_files(files)
    require(report["consistent_map_set"],"Native structural consistency refused; archive retained")
    candidate=transfer.exact_candidate(manifest,files,mac)
    slots=library.floors.list_slots(output,mac)
    if label in slots:
        saved=library.verify(output,mac,label)
        require(saved["map_id"]==candidate["map_id"] and
                all(saved[k]==candidate[k] for k in ("width","height","grid_sha256")),
                "Saved floor identity differs; archive retained; no overwrite")
        print("PASS: existing named slot matches map ID and grid; fresh capture retained separately.",flush=True)
    else:
        library.save(output,mac,label,archive)
        print("PASS: private named slot saved.",flush=True)
    slots=library.floors.list_slots(output,mac)
    print(json.dumps({"map_id":candidate["map_id"],"rooms":candidate["room_count"],
                      "grid_width":candidate["width"],"grid_height":candidate["height"],
                      "native_files":len(files),"saved_floor_labels":slots,
                      "distinct_map_catalog":len(slots)>=2},indent=2),flush=True)
    if not off_dock:
        ref=service.reference(archive,mac)
        try:
            observation=service.observe(ssh,ref,"normal",check_ha=check)
            dest=output/(label+"-"+stamp+"-service-normal.json")
            transfer.write_report(dest,observation)
            print("PASS: two normal service observations; reference bytes agree.",flush=True)
            print("Private normal service report:",dest,flush=True)
        except (ValueError,OSError,RuntimeError,subprocess.SubprocessError) as err:
            print("NORMAL PREFLIGHT REFUSED:",str(err) if isinstance(err,ValueError)
                  else "read or transport failure",flush=True)
            print("Archive and floor slot retained. No service changes made.",flush=True)
            return 2
    print("PASS: capture and catalog verification. No robot map or service writes.",flush=True)
    return 0

def inspect_normal(config,transport,work,archive):
    from collections import Counter
    from tools import native_service_preflight as service
    from tools import native_transfer_plan as transfer

    preview=transport.preview
    preview.private_directory(archive.parent)
    require(archive.is_file() and not archive.is_symlink(),
            "Use the existing private native archive")
    old=work/"existing";old.mkdir()
    review=config["load_modules"](old)
    ssh=config["ssh_transport"](review).command
    mac=preview.normalize_mac(config["MAC"])
    ref=service.reference(archive,mac)
    check=make_ha_check(config,transport)
    check()
    first=service.read_probe(ssh,ref)
    start=time.monotonic()
    time.sleep(service.SAMPLE_GAP)
    second=service.read_probe(ssh,ref)
    gap=time.monotonic()-start
    check()
    def summary(probe):
        counts=Counter(p["name"] for p in probe["processes"])
        return {
            "autostart_enabled":probe["autostart_enabled"],
            "process_counts":{name:counts[name] for name in service.WATCHED},
            "expected_exactly_one":list(service.NORMAL_REQUIRED),
            "missing_required":[n for n in service.NORMAL_REQUIRED if counts[n]==0],
            "duplicate_required":[n for n in service.NORMAL_REQUIRED if counts[n]>1],
            "upgrade_daemon_present":counts["upgrade"]>0,
            "sampled_states":{p["name"]:p["state"] for p in probe["processes"]},
            "monitor_is_init_child":any(p["name"]=="Monitor" and p["ppid"]==1 for p in probe["processes"]),
            "all_helpers_are_monitor_children":counts["Monitor"]==1 and all(p["ppid"]==next(m["pid"] for m in probe["processes"] if m["name"]=="Monitor") for p in probe["processes"] if p["name"]!="Monitor"),
            "map_bytes_match":all(probe["files"][k]==v for k,v in ref["map_files"].items()),
            "manager_fingerprint_matches":probe["files"][service.MANAGER]==service.MANAGER_REFERENCE,
        }
    print(json.dumps({
        "first":summary(first),"second":summary(second),
        "same_boot":first["boot_id"]==second["boot_id"],
        "same_process_identities":[{k:v for k,v in p.items() if k!="state"} for p in first["processes"]]==[{k:v for k,v in p.items() if k!="state"} for p in second["processes"]],
        "same_file_fingerprints":first["files"]==second["files"],
        "sample_gap_seconds":round(gap,2)
    },indent=2),flush=True)
    try:
        service.verify_probe(first,ref,"normal")
        service.verify_probe(second,ref,"normal")
        require(service.same_observation(first,second) and service.SAMPLE_GAP<=gap<=120,
                "Service observations changed or interval invalid")
        report={"format":service.FORMAT,"device_mac":mac,
                "archive_sha256":ref["archive_sha256"],"map_id":ref["map_id"],
                "mode":"normal","observed_at":datetime.now(timezone.utc).isoformat(),
                "transition":"initial_normal","sample_gap_seconds":round(gap,6),
                "probe":first,"known_processes_absent":False,**service.FLAGS}
        service.verify_report(report,ref)
    except ValueError as err:
        print("NORMAL PREFLIGHT REFUSED:",str(err),flush=True)
        print("Existing archive unchanged. No map or service writes.",flush=True)
        return 2
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    dest=archive.parent/(archive.stem+"-service-normal-"+stamp+".json")
    transfer.write_report(dest,report)
    print("PASS: verified normal service observation:",dest,flush=True)
    return 0

def inspect_legacy(config,transport,work,archive,ground):
    """Inspect an old local archive without any device access or conversion."""
    from tools import native_floor_library as library
    from tools import native_transfer_plan as transfer
    from tools import native_inspect as inspect
    from tools import native_capture as capture
    # The legacy format is deliberately not relabeled as a new two-pass
    # capture: it has no recorded MAC or boot identity.
    old=work/"existing";old.mkdir()
    review=config["load_modules"](old)
    mac=transport.preview.normalize_mac(config["MAC"])
    # Both original ZIPs are immutable inputs to this inspection.
    copy=work/"legacy.zip"
    library.copy_private(archive,copy)
    manifest,raw=review.c.read_bundle(copy)
    gm,gfiles,gd,gh=transfer.read_private_snapshot(ground,mac)
    legacy=manifest["analysis"]
    old_validation=legacy.get("candidate_validation") or {}
    root="mnt/UDISK/"
    files={k[len(root):]:v for k,v in raw.items() if k.startswith(root)}
    expected={transfer.CATALOG,transfer.GRID,transfer.RESUME,transfer.MARKER}
    inventory=manifest["inventory"]
    report={
        "format":manifest["format"],
        "declared_floor":manifest["floor_label_user_supplied"],
        "captured_at":manifest["collected_utc"],
        "transport":manifest["transport"],
        "recorded_matching_read_passes":manifest["matching_read_passes"],
        "legacy_manifest_and_file_checksums_match":True,
        "device_mac_recorded":False,
        "boot_identity_recorded":False,
        "legacy_structure_status":legacy["structure_status"],
        "legacy_selected_candidate_root":legacy["selected_candidate_root"],
        "legacy_decoder_map_id":old_validation.get("map_id"),
        "legacy_decoder_rooms":old_validation.get("room_count"),
        "legacy_review_flags":old_validation.get("simulation_review_flags",[]),
        "legacy_scheme_matches_finished_grid":old_validation.get("scheme_matches_finished_grid"),
        "native_files_bytes":{name:len(data) for name,data in sorted(raw.items())},
        "missing_fixed_files":sorted(expected-set(files)),
        "additional_storage_root_files":sorted(k for k in raw if not k.startswith(root)),
        "uncaptured_map_like_names":legacy.get("uncaptured_map_like_names",[]),
        "nonregular_candidate_paths":legacy.get("nonregular_candidate_paths",[]),
        "alias_conflicts":legacy.get("alias_conflicts",[]),
        "unrepresentable_candidate_counts":inventory.get("unrepresentable_candidate_counts",{}),
        "ground_reference":{"map_id":gd["map_id"],"rooms":gd["room_count"],
                            "width":gd["width"],"height":gd["height"]},
        "portable_import_ready":False,
        "device_restore_verified":False,
        "device_accessed":False
    }
    # Even a refused full-map inspection may have a useful map list or
    # finished grid. Parse each within its own native storage root, never
    # splice in a missing file from the ground-floor archive.
    try:
        if transfer.CATALOG in files:
            listing=inspect.mrpt.map_list(files[transfer.CATALOG])
            report["catalog_current_id"]=listing["current"]["map_id"]
            report["catalog_ids"]=listing["map_ids"]
            report["catalog_room_count"]=len(listing["current"]["rooms"])
        if transfer.GRID in files:
            grid,cells=inspect.mrpt.grid_cells(files[transfer.GRID])
            report["finished_grid"]={"width":grid["width"],"height":grid["height"],
                  "bounds_and_resolution":grid["bounds_and_resolution_raw"],
                  "nonzero_cells":sum(c!=0 for c in cells)}
            report["distinct_grid_from_ground"]=(grid["width"],grid["height"],grid["cells_sha256"])!=(
                gd["width"],gd["height"],gd["grid_sha256"])
    except (ValueError,TypeError,KeyError,OverflowError,UnicodeError) as err:
        report["partial_decoder_error"]=str(err) if isinstance(err,ValueError) else type(err).__name__
    report["legacy_five_file_candidate"]=False
    try:
        candidate,cells=inspect.inspect_files(files)
        mid=candidate["map_id"]
        report.update(portable_decoder_consistent=candidate["consistent_map_set"],
                      portable_decoder_map_id=mid,portable_decoder_rooms=candidate["room_count"],
                      portable_decoder_review_flags=candidate["review_flags"],
                      distinct_id_from_ground=mid!=gd["map_id"])
        exact=expected|{"log/scheme_data.info"+str(mid)}
        known_inventory={root+n for n in exact}|{root+"config/"+n for n in (
            "followWall-icp-params.ini","map_builder.lua","sparse_pose_graph.lua")}
        report["legacy_five_file_candidate"]=bool(
            candidate["consistent_map_set"] and set(files)==exact and
            len(files)==len(raw) and files[transfer.MARKER]==b"" and
            all(0<len(v)<=capture.MAX_FILE for k,v in files.items() if k!=transfer.MARKER) and
            inventory["directories"]=={"mnt/UDISK/log":"present","mnt/UDISK/config":"present",
                                       "data/log":"missing","data/config":"missing"} and
            set(inventory["candidates"])==known_inventory and
            all(v=="regular" for v in inventory["candidates"].values()) and
            not inventory.get("unrepresentable_candidate_counts") and
            manifest["transport"]=="authorized-ssh" and
            manifest["floor_label_user_supplied"]=="pietro" and
            report["distinct_id_from_ground"] and report.get("distinct_grid_from_ground") is True
        )
    except (ValueError,TypeError,KeyError,OverflowError,UnicodeError) as err:
        report["portable_decoder_consistent"]=False
        report["portable_decoder_error"]=str(err) if isinstance(err,ValueError) else type(err).__name__
    print(json.dumps(report,indent=2,ensure_ascii=False),flush=True)
    print("READ-ONLY: legacy and ground archives unchanged; no SSH or HA API accessed.",flush=True)
    if report["legacy_five_file_candidate"]:
        print("PASS: distinct legacy five-file candidate. Historical device binding still unverified.",flush=True)
    else:
        print("REVIEW REQUIRED: candidate not yet eligible for a floor transfer.",flush=True)
    return 0

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture-config",required=True,type=Path)
    parser.add_argument("--label")
    parser.add_argument("--confirm-floor")
    parser.add_argument("--inspect-normal",type=Path,
                        help="Read-only diagnostics against an existing capture")
    parser.add_argument("--inspect-legacy",type=Path,
                        help="Offline check of original native evidence ZIP")
    parser.add_argument("--compare-ground",type=Path,
                        help="Existing portable ground-floor capture for comparison")
    parser.add_argument("--stationary-off-dock",action="store_true")
    parser.add_argument("--output-dir",type=Path,default=Path("/config/viomi-public-qualification"))
    args=parser.parse_args()
    require(not (args.inspect_normal and args.inspect_legacy),"Choose only one inspection")
    if args.inspect_legacy:
        require(args.compare_ground is not None,"Legacy inspection requires the saved ground capture")
    else:
        require(args.compare_ground is None,"Ground comparison requires legacy inspection")
    if args.inspect_normal or args.inspect_legacy:
        require(args.label is None and args.confirm_floor is None and not args.stationary_off_dock,
                "Do not combine normal diagnostics with floor capture flags")
    else:
        require(args.label is not None and args.label==args.confirm_floor,"Confirm the actual physical floor label")
    require(args.capture_config.is_file() and not args.capture_config.is_symlink(),
            "Existing trusted capture configuration not found")
    if not args.inspect_normal and not args.inspect_legacy:
        args.output_dir=args.output_dir.absolute()
        require(args.output_dir.parent.is_dir(),"Expected private qualification output parent")
        require(not args.output_dir.is_symlink(),"Qualification directory must not be a symlink")
        args.output_dir=args.output_dir.parent.resolve(strict=True)/args.output_dir.name
    with tempfile.TemporaryDirectory(prefix="viomi-rc21-maps-") as directory:
        root=Path(directory)
        release=root/"release";release.mkdir()
        transport=load_release(release)
        config=runpy.run_path(str(args.capture_config),run_name="viomi_existing_config")
        if args.inspect_legacy:
            return inspect_legacy(config,transport,root,args.inspect_legacy,args.compare_ground)
        if args.inspect_normal:
            return inspect_normal(config,transport,root,args.inspect_normal)
        return qualify(config,transport,root,args.output_dir,args.label,args.stationary_off_dock)

if __name__=="__main__":
    try:raise SystemExit(main())
    except ValueError as err:
        raise SystemExit("ERROR: "+str(err)+"; any saved private archive retained. No native map write requested.") from None
    except (OSError,KeyError,TypeError,RuntimeError,zipfile.BadZipFile,subprocess.SubprocessError):
        raise SystemExit("ERROR: capture or local operation incomplete; any saved private archive retained. No native map write requested.") from None
