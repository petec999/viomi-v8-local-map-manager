#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Offline native floor transfer plan and interruption model for stock V8.

No SSH, network, HA API, process control, real filesystem map writes or
executable restore instructions. The supplied source capture is the exact
rollback input, not proof of the robot's current state.
"""
import argparse
import json
import os
from pathlib import Path
import tempfile

if __package__:
    from . import native_floor_library as library
    from . import native_inspect as inspect
    from . import native_capture as capture
else:
    import native_floor_library as library
    import native_inspect as inspect
    import native_capture as capture

floors=library.floors
preview=library.preview
CATALOG="log/customer_map_list_path.plan"
GRID="log/carto_slam.data"
RESUME="log/resume_data.info"
MARKER="config/memory_map_specail.ini"

def require(ok,message):
    if not ok:
        raise ValueError(message)

def fingerprint(files):
    return {name:{"bytes":len(data),"sha256":capture.sha(data)}
            for name,data in sorted(files.items())}

def exact_candidate(manifest,files,mac):
    """Narrow the diagnostic archive to the same five-file replay shape."""
    require(manifest.get("device_mac")==preview.normalize_mac(mac),
            "Foreign or unbound archive")
    report,_=inspect.inspect_files(files)
    require(report["consistent_map_set"],"Inconsistent native map set")
    mid=report["map_id"]
    scheme="log/scheme_data.info"+str(mid)
    require(set(files)=={CATALOG,GRID,RESUME,scheme,MARKER},
            "Unexpected native file inventory; not the reference replay shape")
    require(files[MARKER]==b"","Lifecycle marker must be present and empty")
    require(all(type(v) is bytes and 0<len(v)<=capture.MAX_FILE
                for k,v in files.items() if k!=MARKER),"Invalid native bytes")
    return {"map_id":mid,"scheme":scheme,
            "grid_sha256":report["finished_grid"]["cells_sha256"],
            "width":report["finished_grid"]["width"],"height":report["finished_grid"]["height"],
            "room_count":report["room_count"]}

def read_private_snapshot(path,mac):
    """Read an immutable private copy; never extract archive paths."""
    with tempfile.TemporaryDirectory(prefix="viomi-plan-read-") as directory:
        copy=Path(directory)/"source.zip"
        digest=library.copy_private(path,copy)
        manifest,files=inspect.read_snapshot(copy)
        descriptor=exact_candidate(manifest,files,mac)
        return manifest,files,descriptor,digest

def slot_candidate(config_dir,mac,name):
    name=floors.slot_name(name)
    m=library.verify(config_dir,mac,name)
    path=floors.slot_path(config_dir,mac,name)
    index=floors.read_index(path)
    manifest,files,descriptor,digest=read_private_snapshot(path/"archive.zip",mac)
    require(digest==index["archive_sha256"] and
            m["map_id"]==descriptor["map_id"] and
            m["grid_sha256"]==descriptor["grid_sha256"],
            "Named slot changed or differs from verified preview")
    return manifest,files,descriptor,digest

def same_grid(a,b):
    return all(a[k]==b[k] for k in ("width","height","grid_sha256"))

def make_plan(source, target, source_desc, target_desc):
    """Plan a distinct-map transfer while the hypothetical writers are isolated.

    No remote commands are generated. Each step is an abstract atomic
    replacement/removal of one logical file; the real executor is not shipped.
    """
    require(source_desc["map_id"]!=target_desc["map_id"] and
            not same_grid(source_desc,target_desc),"Not a distinct map")
    old_scheme,new_scheme=source_desc["scheme"],target_desc["scheme"]
    require(old_scheme!=new_scheme and
            set(source)=={CATALOG,GRID,RESUME,old_scheme,MARKER} and
            set(target)=={CATALOG,GRID,RESUME,new_scheme,MARKER} and
            source[MARKER]==target[MARKER]==b"","Unexpected transfer inventory")
    steps=[]
    for name in (GRID,RESUME,new_scheme):
        if source.get(name)!=target[name]:
            steps.append({"action":"replace_from_target","file":name})
    steps.append({"action":"quarantine_source_only","file":old_scheme})
    require(source[CATALOG]!=target[CATALOG],"Distinct maps require different catalogs")
    steps.append({"action":"replace_from_target","file":CATALOG})
    return steps

def states_for(source,target,steps):
    """Enumerate the exact byte states at every modeled atomic boundary."""
    current=dict(source)
    states=[dict(current)]
    for step in steps:
        name=step["file"]
        require(name!=MARKER,"Lifecycle marker cannot be modified")
        if step["action"]=="replace_from_target":
            require(name in target,"Unknown replacement")
            current[name]=target[name]
        elif step["action"]=="quarantine_source_only":
            require(name in current and name in source and name not in target
                    and capture.SCHEME.fullmatch(name),"Unknown quarantine target")
            del current[name]
        else:
            raise ValueError("Unknown abstract operation")
        states.append(dict(current))
    require(current==target,"Plan did not reproduce exact target bytes")
    return states

def classify_state(current,states):
    """Only exact reachable prefix states may enter the modeled recovery path."""
    matches=[i for i,state in enumerate(states) if current==state]
    require(len(matches)==1,"Unknown or ambiguous interrupted state; refuse recovery")
    return matches[0]

def recover_model(current,source,target,steps,direction):
    require(direction in ("rollback","finish"),"Unknown recovery direction")
    states=states_for(source,target,steps)
    i=classify_state(current,states)
    work=dict(current)
    if direction=="rollback":
        for step in reversed(steps[:i]):
            name=step["file"]
            if name in source:
                work[name]=source[name]
            else:
                work.pop(name,None)
    else:
        for step in steps[i:]:
            name=step["file"]
            if step["action"]=="replace_from_target":
                work[name]=target[name]
            else:
                del work[name]
    require(work==(source if direction=="rollback" else target),
            "Model failed to recover exact requested bytes")
    return work

def exercise(source,target,steps):
    states=states_for(source,target,steps)
    for i,state in enumerate(states):
        require(classify_state(state,states)==i,"Nonunique transaction boundary")
        require(recover_model(state,source,target,steps,"rollback")==source,
                "Rollback mismatch")
        require(recover_model(state,source,target,steps,"finish")==target,
                "Completion mismatch")
    # Any reverse recovery interrupted at another boundary remains a valid prefix.
    return {"atomic_boundaries_exercised":len(states),
            "rollback_cases_passed":len(states),"completion_cases_passed":len(states),
            "scope":"in_memory_exact_byte_model"}

def plan(config_dir,mac,source_slot,target_slot,source_capture):
    require(source_slot!=target_slot,"Choose two different named archives")
    mac=preview.normalize_mac(mac)
    _,_,saved_source,_=slot_candidate(config_dir,mac,source_slot)
    _,target,target_desc,target_hash=slot_candidate(config_dir,mac,target_slot)
    sm,source,source_desc,source_hash=read_private_snapshot(source_capture,mac)
    require(source_desc["map_id"]==saved_source["map_id"] and same_grid(source_desc,saved_source),
            "Supplied source does not match the saved source map ID and grid")
    steps=make_plan(source,target,source_desc,target_desc)
    model=exercise(source,target,steps)
    return {
        "format":"viomi-native-transfer-plan-v1","source_slot":source_slot,
        "target_slot":target_slot,"source_capture_sha256":source_hash,
        "target_archive_sha256":target_hash,"source_captured_at":sm["captured_at"],
        "source":source_desc,"target":target_desc,
        "rollback_files":fingerprint(source),"target_files":fingerprint(target),
        "preserve_unchanged":[MARKER],"abstract_steps":steps,"simulation":model,
        "source_is_currently_on_robot_verified":False,
        "complete_native_backup_verified":False,"writer_isolation_verified":False,
        "device_restore_verified":False,"physical_localization_verified":False,
        "execution_allowed":False,
        "remaining_gates":[
            "Fresh owner-authorized live inventory and exact pre-transfer rollback copy",
            "Full runtime filesystem dependency and lifecycle-marker inventory",
            "Verified service isolation and durable staging/journal on stock firmware",
            "Readback before and after a normal reboot; recovery across real interruptions",
            "Independent physical floor and localization verification away from hazards"
        ]
    }

def write_report(path,data):
    require(path.suffix.lower()==".json" and not path.exists() and not path.is_symlink(),
            "Use a new private JSON report path")
    preview.private_directory(path.parent)
    fd,tmp=tempfile.mkstemp(prefix=".transfer-plan-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(json.dumps(data,indent=2,allow_nan=False).encode("utf-8")+b"\n")
            stream.flush();os.fsync(stream.fileno())
        os.link(tmp,path)
    finally:
        os.unlink(tmp)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config-dir",type=Path,default=Path("/config"))
    parser.add_argument("--mac",required=True)
    parser.add_argument("--source-slot",required=True)
    parser.add_argument("--target-slot",required=True)
    parser.add_argument("--source-capture",required=True,type=Path,
                        help="Private captured source bytes for the rollback model")
    parser.add_argument("--output",required=True,type=Path)
    args=parser.parse_args()
    try:
        result=plan(args.config_dir,args.mac,args.source_slot,args.target_slot,args.source_capture)
        write_report(args.output,result)
    except floors.READ_ERRORS:
        print("Transfer plan refused. Inspect private archives, distinct identity and exact file inventory.")
        return 1
    print("PASS: abstract transfer and interruption recovery model.")
    print("Offline only; device execution is NOT enabled or qualified.")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
