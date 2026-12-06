#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Durable local transfer rehearsal; NEVER a robot map executor.

Creates a fresh private simulator directory with flat synthetic file names.
No SSH, network, HA API, service management, or access to a live map directory.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile

if __package__:
    from . import native_transfer_plan as model
else:
    import native_transfer_plan as model

preview=model.preview
library=model.library
floors=model.floors
capture=model.capture
FORMAT="viomi-transfer-rehearsal-v1"
PREFIX="viomi-transfer-sim-"
MAX_JOURNAL=4096
FIELDS={"format","device_mac","source_sha256","target_sha256","steps",
        "phase","cursor","next_cursor"}
ROOT_ENTRIES={"source.zip","target.zip","state","quarantine","stage",
              "journal.json",".lock"}

def require(ok,message):
    if not ok:
        raise ValueError(message)

def sync_dir(path):
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:os.fsync(fd)
    finally:os.close(fd)

def private_bytes(path,limit):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as stream:
        info=os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode)&0o077==0
                and 0<=info.st_size<=limit,"Invalid private rehearsal file")
        data=stream.read(limit+1)
        require(len(data)==info.st_size,"Rehearsal file size changed")
        return data

def new_file(path,data):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as stream:
        stream.write(data)
        stream.flush();os.fsync(stream.fileno())

def no_fault(event,index):
    pass

def atomic_write(root,path,data,kind,index,fault):
    """Fixed staging path in our own workspace, fsync both directories."""
    scratch=root/"stage"/(kind+".next")
    new_file(scratch,data)
    fault(kind+"_staged",index)
    os.replace(scratch,path)
    fault(kind+"_renamed",index)
    sync_dir(path.parent)
    sync_dir(scratch.parent)
    fault(kind+"_durable",index)

def alias(name):
    fixed={model.GRID:"grid.bin",model.RESUME:"resume.bin",
           model.CATALOG:"catalog.bin",model.MARKER:"marker.bin"}
    if name in fixed:
        return fixed[name]
    require(capture.SCHEME.fullmatch(name),"Unknown simulated map file")
    return "scheme-"+name.removeprefix("log/scheme_data.info")+".bin"

def bounded_entries(path,limit):
    preview.private_directory(path)
    entries=[]
    with os.scandir(path) as iterator:
        for i,entry in enumerate(iterator):
            require(i<limit,"Unexpected rehearsal directory contents")
            entries.append(entry.name)
    return set(entries)

def read_area(path,allowed):
    names=bounded_entries(path,len(allowed)+1)
    reverse={alias(name):name for name in allowed}
    require(names<=reverse.keys(),"Unknown simulated map file")
    return {reverse[name]:private_bytes(path/name,capture.MAX_FILE) for name in names}

def check_stage(root,clear=False):
    stage=root/"stage"
    names=bounded_entries(stage,3)
    require(names<={"journal.next","state.next"},"Unknown staging entry")
    for name in names:
        # A partial staged file may be torn. It has not been committed.
        # Only these exact private scratch names may be discarded.
        private_bytes(stage/name,MAX_JOURNAL if name=="journal.next" else capture.MAX_FILE)
    if clear:
        for name in names:
            (stage/name).unlink()
        if names:sync_dir(stage)
    return bool(names)

def validate_root(root):
    root=Path(root)
    require(re.fullmatch(r"viomi-transfer-sim-[A-Za-z0-9_-]+",root.name) is not None,
            "Expected dedicated simulator directory")
    preview.private_directory(root.parent)
    require(bounded_entries(root,len(ROOT_ENTRIES)+1)==ROOT_ENTRIES,
            "Unknown or incomplete rehearsal workspace")
    for name in ("state","quarantine","stage"):
        preview.private_directory(root/name)
    private_bytes(root/".lock",0)
    return root

def make_journal(mac,source_hash,target_hash,steps):
    return {"format":FORMAT,"device_mac":preview.normalize_mac(mac),
            "source_sha256":source_hash,"target_sha256":target_hash,"steps":len(steps),
            "phase":"stable","cursor":0,"next_cursor":None}

def load_journal(root):
    raw=private_bytes(root/"journal.json",MAX_JOURNAL)
    journal=json.loads(raw,object_pairs_hook=preview.unique_pairs,
                       parse_constant=preview.reject_constant)
    require(isinstance(journal,dict) and set(journal)==FIELDS and journal["format"]==FORMAT,
            "Invalid rehearsal journal")
    require(journal["device_mac"]==preview.normalize_mac(journal["device_mac"]) and
            all(isinstance(journal[k],str) and preview.SHA.fullmatch(journal[k])
                for k in ("source_sha256","target_sha256")),"Invalid journal archive identity")
    n,i,j=journal["steps"],journal["cursor"],journal["next_cursor"]
    require(type(n) is int and 1<=n<=5 and type(i) is int and 0<=i<=n,
            "Invalid journal boundary")
    require((journal["phase"]=="stable" and j is None) or
            (journal["phase"]=="intent" and type(j) is int and 0<=j<=n and abs(j-i)==1),
            "Invalid journal intent")
    return journal

def journal_write(root,journal,phase,cursor,next_cursor,fault):
    updated=dict(journal,phase=phase,cursor=cursor,next_cursor=next_cursor)
    atomic_write(root,root/"journal.json",preview.canonical(updated),"journal",cursor,fault)
    return updated

def inputs(root,mac):
    _,source,sd,sh=model.read_private_snapshot(root/"source.zip",mac)
    _,target,td,th=model.read_private_snapshot(root/"target.zip",mac)
    steps=model.make_plan(source,target,sd,td)
    states=model.states_for(source,target,steps)
    return source,target,sd,td,sh,th,steps,states

def create(parent,source_archive,target_archive,mac):
    """Create new scratch state from validated archived bytes, never live files."""
    parent=Path(parent)
    preview.private_directory(parent)
    mac=preview.normalize_mac(mac)
    root=Path(tempfile.mkdtemp(prefix=PREFIX,dir=parent))
    try:
        for directory in ("state","quarantine","stage"):
            (root/directory).mkdir(mode=0o700)
        library.copy_private(source_archive,root/"source.zip")
        library.copy_private(target_archive,root/"target.zip")
        source,_,_,_,sh,th,steps,_=inputs(root,mac)
        for name,data in source.items():
            new_file(root/"state"/alias(name),data)
        new_file(root/".lock",b"")
        new_file(root/"journal.json",preview.canonical(make_journal(mac,sh,th,steps)))
        for directory in ("state","quarantine","stage"):
            sync_dir(root/directory)
        sync_dir(root);sync_dir(parent)
    except Exception:
        # This directory was created by this invocation and is not published.
        shutil.rmtree(root)
        raise
    return root

def load(root):
    journal=load_journal(root)
    source,target,sd,td,sh,th,steps,states=inputs(root,journal["device_mac"])
    require((sh,th,len(steps))==(journal["source_sha256"],journal["target_sha256"],journal["steps"]),
            "Rehearsal archive or plan changed")
    allowed=set(source)|set(target)
    current=read_area(root/"state",allowed)
    index=model.classify_state(current,states)
    i,j=journal["cursor"],journal["next_cursor"]
    require(index==i or (journal["phase"]=="intent" and index==j),
            "Journal and committed file state disagree")
    old_scheme=sd["scheme"]
    quarantine=read_area(root/"quarantine",{old_scheme})
    expected={} if old_scheme in current else {old_scheme:source[old_scheme]}
    require(quarantine==expected,"Quarantine does not match modeled state")
    scratch=check_stage(root)
    return journal,source,target,steps,states,index,scratch

def change(root,source,target,step,forward,index,fault):
    name=step["file"]
    require(name!=model.MARKER,"Lifecycle marker cannot be modified")
    path=root/"state"/alias(name)
    if step["action"]=="quarantine_source_only":
        quarantine=root/"quarantine"/alias(name)
        if forward:
            require(not quarantine.exists() and not quarantine.is_symlink(),
                    "Unexpected quarantine target")
            os.rename(path,quarantine)
        else:
            require(not path.exists() and not path.is_symlink(),"Unexpected source scheme")
            os.rename(quarantine,path)
        fault("state_renamed",index)
        sync_dir(root/"state");sync_dir(root/"quarantine")
        fault("state_durable",index)
    else:
        require(step["action"]=="replace_from_target","Unknown model action")
        if not forward and name not in source:
            # Remove only the newly added simulated scheme. Its complete
            # target bytes remain in the private target archive.
            require(capture.SCHEME.fullmatch(name),"Unexpected removal")
            path.unlink()
            fault("state_renamed",index)
            sync_dir(root/"state")
            fault("state_durable",index)
        else:
            data=(target if forward else source)[name]
            atomic_write(root,path,data,"state",index,fault)

def report(journal,index,scratch):
    return {"format":FORMAT,"phase":journal["phase"],
            "recorded_boundary":journal["cursor"],"intent_boundary":journal["next_cursor"],
            "actual_boundary":index,"total_steps":journal["steps"],
            "uncommitted_scratch":scratch,
            "model_position":"source" if index==0 else "target" if index==journal["steps"] else "intermediate",
            "device_execution_allowed":False,"device_restore_verified":False,
            "power_loss_durability_verified":False}

def status(root):
    root=validate_root(root)
    with preview.exclusive_file_lock(root/".lock"):
        j,_,_,_,_,i,scratch=load(root)
        return report(j,i,scratch)

def run(root,direction,*,fault=no_fault,expected_archives=None):
    """Reconcile a durable intent and progress one adjacent prefix at a time."""
    require(direction in ("finish","rollback"),"Unknown rehearsal direction")
    root=validate_root(root)
    with preview.exclusive_file_lock(root/".lock"):
        j,source,target,steps,states,i,_=load(root)
        if expected_archives is not None:
            require(expected_archives==(j["device_mac"],j["source_sha256"],j["target_sha256"]),
                    "Rehearsal archive identity changed after preflight")
        check_stage(root,clear=True)
        if j["phase"]=="intent":
            j=journal_write(root,j,"stable",i,None,fault)
        goal=len(steps) if direction=="finish" else 0
        while i!=goal:
            next_i=i+1 if i<goal else i-1
            j=journal_write(root,j,"intent",i,next_i,fault)
            fault("intent_durable",i)
            step=steps[min(i,next_i)]
            change(root,source,target,step,next_i>i,i,fault)
            require(read_area(root/"state",set(source)|set(target))==states[next_i],
                    "Simulated readback differs after atomic change")
            old=next(x["file"] for x in steps if x["action"]=="quarantine_source_only")
            require(read_area(root/"quarantine",{old})==
                    ({} if old in states[next_i] else {old:source[old]}),
                    "Quarantine readback differs")
            fault("readback_verified",i)
            j=journal_write(root,j,"stable",next_i,None,fault)
            i=next_i
            fault("boundary_committed",i)
        return report(j,i,False)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    p=sub.add_parser("prepare")
    p.add_argument("--parent",required=True,type=Path,help="Existing private simulator parent")
    p.add_argument("--source",required=True,type=Path)
    p.add_argument("--target",required=True,type=Path)
    p.add_argument("--mac",required=True)
    for action in ("status","finish","rollback"):
        sub.add_parser(action).add_argument("workspace",type=Path)
    args=parser.parse_args()
    try:
        if args.action=="prepare":
            root=create(args.parent,args.source,args.target,args.mac)
            print("Private local rehearsal workspace:",root)
        else:
            result=status(args.workspace) if args.action=="status" else run(args.workspace,args.action)
            print(json.dumps(result,indent=2))
    except floors.READ_ERRORS:
        print("Rehearsal refused or interrupted. Inspect private workspace; no device commands sent.")
        return 1
    return 0

if __name__=="__main__":
    raise SystemExit(main())
