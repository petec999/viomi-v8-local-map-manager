#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Experimental shell transfer primitive, exercised ONLY against local fixtures.

The fixed POSIX shell operations mirror a potential maintenance-mode executor.
There is deliberately no production SSH write adapter or device-execution CLI.
"""
import argparse
import io
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import subprocess
import tarfile
import tempfile

if __package__:
    from . import native_transfer_plan as model
    from . import native_transfer_journal as journal
    from . import native_service_preflight as service
else:
    import native_transfer_plan as model
    import native_transfer_journal as journal
    import native_service_preflight as service

capture=model.capture
preview=model.preview
MAX_TAR=capture.MAX_TOTAL+128*1024
MAX_REPLY=1024
MAX_STAGE_DIRS=32
WORKSPACE_PREFIX="viomi-shell-exec-"
WORKSPACE_FORMAT="viomi-shell-rehearsal-v1"
FIXTURE_MANAGER=b"synthetic manager fixture\n"
FIXTURE_HINT=b"synthetic configuration fixture\n"
WATCH="|".join(service.WATCHED)
STAGE=re.compile(r"\.viomi-step-[0-9a-f]{24}\Z")
FIXTURE_PREFIX="viomi-shell-fixture-"
FAULTS=(None,"after_stage","after_compare","after_rename","after_readback")

def require(ok,msg):
    if not ok:
        raise ValueError(msg)

def checked_states(source,target,sd,td):
    steps=model.make_plan(source,target,sd,td)
    states=model.states_for(source,target,steps)
    require(all(sum(len(data) for data in state.values())<=capture.MAX_TOTAL
                for state in states),"Candidate state exceeds size limit")
    return steps,states

def native_name(name):
    require(name in capture.FIXED or name==model.MARKER or capture.SCHEME.fullmatch(name),
            "Unknown native file")
    return "mnt/UDISK/"+name

def fixture_root(root):
    root=Path(root).absolute()
    require(root.name.startswith(FIXTURE_PREFIX) and
            re.fullmatch(r"viomi-shell-fixture-[A-Za-z0-9_-]+",root.name),
            "Use a dedicated generated fixture")
    preview.private_directory(root.parent)
    preview.private_directory(root)
    require(journal.private_bytes(root/".fixture",64)==b"viomi-shell-fixture-v1\n",
            "Missing generated fixture marker")
    for d in ("mnt","mnt/UDISK","mnt/UDISK/log","mnt/UDISK/config",
              "etc","etc/init.d","etc/rc.d","proc","proc/1","proc/sys",
              "proc/sys/kernel","proc/sys/kernel/random","sys","sys/class",
              "sys/class/net","sys/class/net/wlan0"):
        preview.private_directory(root/d)
    return root

def make_fixture(parent,source,mac,boot):
    """Populate only an isolated new local directory; no live map root argument."""
    parent=Path(parent).absolute()
    preview.private_directory(parent)
    mac=preview.normalize_mac(mac)
    require(capture.BOOT.fullmatch(boot),"Invalid boot identity")
    root=Path(tempfile.mkdtemp(prefix=FIXTURE_PREFIX,dir=parent))
    for name in ("mnt/UDISK/log","mnt/UDISK/config","etc/init.d","etc/rc.d",
                 "proc/1","proc/sys/kernel/random","sys/class/net/wlan0"):
        current=root
        for part in Path(name).parts:
            current=current/part
            current.mkdir(mode=0o700,exist_ok=True)
    journal.new_file(root/".fixture",b"viomi-shell-fixture-v1\n")
    journal.new_file(root/"proc/1/comm",b"init\n")
    journal.new_file(root/"proc/sys/kernel/random/boot_id",boot.encode()+b"\n")
    journal.new_file(root/"sys/class/net/wlan0/address",mac.encode()+b"\n")
    journal.new_file(root/service.MANAGER,FIXTURE_MANAGER)
    for name in service.HINTS:
        journal.new_file(root/name,FIXTURE_HINT)
    for name,data in source.items():
        journal.new_file(root/native_name(name),data)
    return root

def read_fixture(root,allowed):
    root=fixture_root(root)
    files={}
    for folder in ("log","config"):
        d=root/"mnt/UDISK"/folder
        for name in journal.bounded_entries(d,len(allowed)+len(service.HINTS)+1):
            logical=folder+"/"+name
            if native_name_for_hint(logical) in service.HINTS:
                continue
            require(logical in allowed,"Unknown fixture inventory")
            files[logical]=journal.private_bytes(d/name,capture.MAX_FILE)
    return files

def native_name_for_hint(name):
    return "mnt/UDISK/"+name

def support_files():
    return {service.MANAGER:FIXTURE_MANAGER,**{name:FIXTURE_HINT for name in service.HINTS}}

def support_alias(name):
    require(name in support_files(),"Unknown fixture support file")
    return "support-"+name.rsplit("/",1)[1]

def pack_expected(current,replacement):
    """Only our generated flat aliases, no user-controlled tar member paths."""
    items={"expect-"+journal.alias(name):data for name,data in current.items()}
    items.update({support_alias(name):data for name,data in support_files().items()})
    if replacement is not None:
        items["replacement.bin"]=replacement
    total=sum(len(v) for v in items.values())
    require(total<=capture.MAX_TOTAL+capture.MAX_FILE,"Stage data exceeds limit")
    out=io.BytesIO()
    with tarfile.open(fileobj=out,mode="w",format=tarfile.USTAR_FORMAT) as tar:
        for name,data in sorted(items.items()):
            member=tarfile.TarInfo(name)
            member.size=len(data);member.mode=0o600
            tar.addfile(member,io.BytesIO(data))
    result=out.getvalue()
    require(len(result)<=MAX_TAR+capture.MAX_FILE,"Stage tar exceeds limit")
    return result

def shell_guard(mac,boot):
    # No device-control operations. A real transport would also require a
    # fresh full service observation; this guard is only a sampled check.
    return [
        '[ "$(cat sys/class/net/wlan0/address)" = '+shlex.quote(mac)+' ] || fail device',
        '[ "$(cat proc/sys/kernel/random/boot_id)" = '+shlex.quote(boot)+' ] || fail boot',
        '[ -r proc/1/comm ] || fail process',
        'for p in data/log data/config; do',
        '  [ ! -e "$p" ] && [ ! -L "$p" ] || fail directory',
        'done',
        'for p in etc/rc.d/S*robotManager; do',
        '  [ ! -e "$p" ] && [ ! -L "$p" ] || fail autostart',
        'done',
        'for p in proc/[0-9]*/comm; do',
        '  [ -r "$p" ] || fail process',
        '  n=$(cat "$p" 2>/dev/null) || fail process',
        '  case "$n" in '+WATCH+') fail process;; esac',
        'done',
    ]

def inventory_guard(current):
    # Preserve known configuration hints. Refuse all unexpected entries in
    # the fixture's map directory; on the real device, broader runtime
    # inventory qualification would be needed.
    known=[native_name(name) for name in current]+list(service.HINTS)
    allowed="|".join(sorted(known))
    lines=[
        'for d in mnt/UDISK/log mnt/UDISK/config; do',
        '  [ -d "$d" ] && [ ! -L "$d" ] || fail directory',
        '  for p in "$d"/* "$d"/.[!.]* "$d"/..?*; do',
        '    [ -e "$p" ] || [ -L "$p" ] || continue',
        '    case "$p" in '+allowed+') ;; *) fail inventory;; esac',
        '  done',
        'done',
    ]
    for name in sorted(known):
        lines.append('[ -f '+name+' ] && [ ! -L '+name+' ] || fail filetype')
    return lines

def cmp_support(stage):
    lines=[]
    for name in sorted(support_files()):
        expected=stage+"/"+support_alias(name)
        lines.extend(["[ -f "+name+" ] && [ ! -L "+name+" ] || fail support",
                      "[ -f "+expected+" ] && [ ! -L "+expected+" ] || fail support",
                      "cmp -s "+name+" "+expected+" || fail support"])
    return lines

def cmp_lines(current,stage):
    lines=[]
    for name in sorted(current):
        path=native_name(name)
        expected=stage+"/expect-"+journal.alias(name)
        lines.append('cmp -s '+shlex.quote(path)+' '+shlex.quote(expected)+' || fail bytes')
    return lines

def build_step(root,source,target,sd,td,index,direction,mac,boot,stage,*,fault=None):
    """Return one actual shell mutation and a controlled local staging tar.

    Only generated fixture roots are accepted. Source and target bytes are
    validated by the caller's archive reader. The script checks the exact
    expected bytes and inventory immediately before changing one file.
    """
    root=fixture_root(root)
    mac=preview.normalize_mac(mac)
    require(capture.BOOT.fullmatch(boot) and STAGE.fullmatch(stage),"Invalid step identity")
    require(direction in ("finish","rollback") and fault in FAULTS,"Invalid step options")
    steps,states=checked_states(source,target,sd,td)
    require(type(index) is int and 0<=index<=len(steps),"Invalid state boundary")
    forward=direction=="finish"
    next_i=index+(1 if forward else -1)
    require(0<=next_i<=len(steps),"Endpoint already reached")
    current,expected=states[index],states[next_i]
    step=steps[min(index,next_i)]
    name=step["file"]
    require(name!=model.MARKER,"Marker cannot be modified")
    replacement=expected.get(name)
    stage_path="mnt/UDISK/"+stage
    path=native_name(name)
    guard=shell_guard(mac,boot)
    lines=["set -eu","umask 077","LC_ALL=C; export LC_ALL",
           "cd "+shlex.quote(str(root)),
           "fail() { printf 'REFUSED:%s\\n' \"$1\"; exit 31; }",
           'test -f .fixture || fail fixture',
           '[ -d mnt/UDISK ] && [ ! -L mnt/UDISK ] || fail directory',
           *guard,*inventory_guard(current),
           '[ ! -e '+stage_path+' ] && [ ! -L '+stage_path+' ] || fail stage',
           "mkdir "+stage_path,
           "tar -xf - -C "+stage_path]
    for logical,data in sorted(current.items()):
        alias=stage_path+"/expect-"+journal.alias(logical)
        lines.extend(["[ -f "+alias+" ] && [ ! -L "+alias+" ] || fail stage",
                      '[ "$(wc -c < '+alias+')" -eq '+str(len(data))+' ] || fail stage'])
    if replacement is not None:
        alias=stage_path+"/replacement.bin"
        lines.extend(["[ -f "+alias+" ] && [ ! -L "+alias+" ] || fail stage",
                      '[ "$(wc -c < '+alias+')" -eq '+str(len(replacement))+' ] || fail stage'])
    if fault=="after_stage":lines.append("exit 91")
    lines.extend([*guard,*inventory_guard(current),*cmp_support(stage_path),*cmp_lines(current,stage_path)])
    if fault=="after_compare":lines.append("exit 91")
    if replacement is None:
        require(capture.SCHEME.fullmatch(name),"Only a scheme can be removed")
        # Never delete an old scheme; move it out of the map directory.
        lines.append("mv "+path+" "+stage_path+"/quarantined.bin")
    else:
        # Keep a staged comparison copy, then use a same-filesystem rename.
        # The exact source bytes also remain in the controller's archive.
        lines.extend(["cp "+stage_path+"/replacement.bin "+stage_path+"/install.bin",
                      "sync",
                      "mv -f "+stage_path+"/install.bin "+path])
    if fault=="after_rename":lines.append("exit 91")
    lines.extend(["sync",*guard,*inventory_guard(expected),*cmp_support(stage_path)])
    for logical in sorted(expected):
        alias=stage_path+("/replacement.bin" if logical==name else "/expect-"+journal.alias(logical))
        lines.append("cmp -s "+native_name(logical)+" "+alias+" || fail readback")
    if replacement is None:
        lines.append("cmp -s "+stage_path+"/quarantined.bin "+stage_path+
                     "/expect-"+journal.alias(name)+" || fail quarantine")
    if fault=="after_readback":lines.append("exit 91")
    lines.append("printf 'STEP_OK\\n'")
    return ("\n".join(lines)+"\n").encode("ascii"),pack_expected(current,replacement),next_i

def run_step(root,source,target,sd,td,direction,mac,boot,*,fault=None,expected_index=None,stage=None):
    """Execute the actual generated shell only in the private local fixture."""
    root=fixture_root(root)
    steps,states=checked_states(source,target,sd,td)
    index=model.classify_state(read_fixture(root,set(source)|set(target)),states)
    require(expected_index is None or index==expected_index,"Fixture state changed after intent")
    goal=len(steps) if direction=="finish" else 0
    require(direction in ("finish","rollback"),"Unknown direction")
    if index==goal:
        return index
    udisk=root/"mnt/UDISK"
    names=journal.bounded_entries(udisk,MAX_STAGE_DIRS+3)
    require({"log","config"}<=names and all(STAGE.fullmatch(n) for n in names-{"log","config"}),
            "Unexpected fixture staging inventory")
    require(len(names)-2<MAX_STAGE_DIRS,"Fixture staging limit reached")
    for name in names-{"log","config"}:preview.private_directory(udisk/name)
    stage=stage or ".viomi-step-"+secrets.token_hex(12)
    script,tar,next_i=build_step(root,source,target,sd,td,index,direction,mac,boot,stage,fault=fault)
    # Script and data are separate; the archive is generated locally, not
    # passed from arbitrary external input. No remote transport is wired.
    result=subprocess.run(["sh","-c",script.decode("ascii")],input=tar,
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
    require(len(result.stdout)<=MAX_REPLY,"Unexpected fixture output")
    if result.returncode==91:
        raise InterruptedError("Injected local shell interruption")
    require(result.returncode==0 and result.stdout==b"STEP_OK\n",
            "Local shell step refused or incomplete")
    require(read_fixture(root,set(source)|set(target))==states[next_i],
            "Controller readback differs after shell operation")
    return next_i


WORKSPACE_KEYS={"source.zip","target.zip","journal.json","stage",".lock"}
STATE_KEYS={"format","device_mac","source_sha256","target_sha256","boot_id",
            "fixture","steps","phase","cursor","next_cursor"}

def load_inputs(root,mac):
    _,source,sd,sh=model.read_private_snapshot(root/"source.zip",mac)
    _,target,td,th=model.read_private_snapshot(root/"target.zip",mac)
    steps,states=checked_states(source,target,sd,td)
    return source,target,sd,td,sh,th,steps,states

def create_workspace(parent,source_archive,target_archive,mac):
    parent=Path(parent).absolute()
    preview.private_directory(parent)
    mac=preview.normalize_mac(mac)
    root=Path(tempfile.mkdtemp(prefix=WORKSPACE_PREFIX,dir=parent))
    # Preserve an incomplete private workspace on failure for inspection.
    (root/"stage").mkdir(mode=0o700)
    model.library.copy_private(source_archive,root/"source.zip")
    model.library.copy_private(target_archive,root/"target.zip")
    source,_,_,_,sh,th,steps,_=load_inputs(root,mac)
    # This is a generated synthetic boot identity, not a hardware observation.
    import uuid
    boot=str(uuid.uuid4())
    fixture=make_fixture(root,source,mac,boot)
    state={"format":WORKSPACE_FORMAT,"device_mac":mac,"source_sha256":sh,
           "target_sha256":th,"boot_id":boot,"fixture":fixture.name,
           "steps":len(steps),"phase":"stable","cursor":0,"next_cursor":None}
    journal.new_file(root/".lock",b"")
    journal.new_file(root/"journal.json",preview.canonical(state))
    # Flush the initial fixture and workspace directory hierarchy.
    for path in sorted((p for p in fixture.rglob("*") if p.is_dir()),
                       key=lambda p:len(p.parts),reverse=True):
        journal.sync_dir(path)
    journal.sync_dir(fixture);journal.sync_dir(root/"stage")
    journal.sync_dir(root);journal.sync_dir(parent)
    return root

def validate_workspace(root):
    root=Path(root).absolute()
    require(re.fullmatch(r"viomi-shell-exec-[A-Za-z0-9_-]+",root.name),
            "Use a generated shell rehearsal workspace")
    preview.private_directory(root.parent)
    entries=journal.bounded_entries(root,len(WORKSPACE_KEYS)+2)
    require(WORKSPACE_KEYS<=entries and len(entries)==len(WORKSPACE_KEYS)+1,
            "Unexpected workspace inventory")
    fixture=next(iter(entries-WORKSPACE_KEYS))
    fixture_root(root/fixture)
    preview.private_directory(root/"stage")
    journal.private_bytes(root/".lock",0)
    return root,fixture

def load_workspace(root,fixture):
    j=json.loads(journal.private_bytes(root/"journal.json",4096),
                 object_pairs_hook=preview.unique_pairs,parse_constant=preview.reject_constant)
    require(isinstance(j,dict) and set(j)==STATE_KEYS and j["format"]==WORKSPACE_FORMAT
            and j["fixture"]==fixture and isinstance(j["boot_id"],str)
            and capture.BOOT.fullmatch(j["boot_id"]),"Invalid shell rehearsal journal")
    require(j["device_mac"]==preview.normalize_mac(j["device_mac"]) and
            all(isinstance(j[k],str) and preview.SHA.fullmatch(j[k])
                for k in ("source_sha256","target_sha256")),"Invalid archive identity")
    source,target,sd,td,sh,th,steps,states=load_inputs(root,j["device_mac"])
    require((sh,th,len(steps))==(j["source_sha256"],j["target_sha256"],j["steps"]),
            "Rehearsal archive or plan changed")
    n,i,k=j["steps"],j["cursor"],j["next_cursor"]
    require(type(n) is int and type(i) is int and 0<=i<=n and
            ((j["phase"]=="stable" and k is None) or
             (j["phase"]=="intent" and type(k) is int and 0<=k<=n and abs(k-i)==1)),
            "Invalid shell rehearsal boundary")
    device=root/fixture
    index=model.classify_state(read_fixture(device,set(source)|set(target)),states)
    require(index==i or (j["phase"]=="intent" and index==k),
            "Journal and shell fixture disagree")
    # Verify that the simulated service environment has not changed even
    # when the requested endpoint has already been reached.
    require(journal.private_bytes(device/"proc/sys/kernel/random/boot_id",64)==
            j["boot_id"].encode()+b"\n" and
            journal.private_bytes(device/"sys/class/net/wlan0/address",64)==
            j["device_mac"].encode()+b"\n","Fixture boot or MAC changed")
    for name,data in support_files().items():
        require(journal.private_bytes(device/name,capture.MAX_FILE)==data,
                "Fixture configuration changed")
    for path in (device/"data/log",device/"data/config"):
        require(not path.exists() and not path.is_symlink(),"Unexpected alternate fixture map root")
    for path in (device/"etc/rc.d").glob("S*robotManager"):
        require(not path.exists() and not path.is_symlink(),"Fixture autostart present")
    require(journal.private_bytes(device/"proc/1/comm",256).strip()==b"init",
            "Missing reference fixture init process")
    for path in (device/"proc").glob("[0-9]*/comm"):
        content=journal.private_bytes(path,256).decode("ascii").strip()
        require(content not in service.WATCHED,"Known fixture process present")
    scratch=journal.bounded_entries(root/"stage",2)
    require(scratch<={"journal.next"},"Unknown local journal staging entry")
    if scratch:journal.private_bytes(root/"stage"/"journal.next",4096)
    return j,source,target,sd,td,index,bool(scratch)

def workspace_report(j,index,scratch):
    return {"format":WORKSPACE_FORMAT,"phase":j["phase"],"cursor":j["cursor"],
            "actual_boundary":index,"next_cursor":j["next_cursor"],"steps":j["steps"],
            "uncommitted_journal_scratch":scratch,
            "model_position":"source" if index==0 else "target" if index==j["steps"] else "intermediate",
            "scope":"local_POSIX_shell_fixture","device_execution_allowed":False,
            "device_restore_verified":False,"physical_localization_verified":False,
            "power_loss_durability_verified":False}

def workspace_status(root):
    root,fixture=validate_workspace(root)
    with preview.exclusive_file_lock(root/".lock"):
        j,_,_,_,_,index,scratch=load_workspace(root,fixture)
        return workspace_report(j,index,scratch)

def persist(root,j,phase,index,next_index):
    updated=dict(j,phase=phase,cursor=index,next_cursor=next_index)
    journal.atomic_write(root,root/"journal.json",preview.canonical(updated),
                         "journal",index,journal.no_fault)
    return updated

def run_workspace(root,direction,*,fault_at=None,fault=None):
    """Apply actual shell steps with durable local intent; reopen after failure."""
    require(direction in ("finish","rollback") and fault in FAULTS,
            "Unknown direction or test fault")
    root,fixture=validate_workspace(root)
    with preview.exclusive_file_lock(root/".lock"):
        j,source,target,sd,td,index,scratch=load_workspace(root,fixture)
        if scratch:
            (root/"stage"/"journal.next").unlink()
            journal.sync_dir(root/"stage")
        if j["phase"]=="intent":
            j=persist(root,j,"stable",index,None)
        goal=j["steps"] if direction=="finish" else 0
        while index!=goal:
            next_index=index+(1 if direction=="finish" else -1)
            j=persist(root,j,"intent",index,next_index)
            observed=run_step(root/fixture,source,target,sd,td,direction,
                              j["device_mac"],j["boot_id"],expected_index=index,
                              fault=fault if fault_at==index else None)
            require(observed==next_index,"Unexpected shell readback boundary")
            j=persist(root,j,"stable",next_index,None)
            index=next_index
        return workspace_report(j,index,False)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    p=sub.add_parser("prepare")
    p.add_argument("--parent",required=True,type=Path)
    p.add_argument("--source",required=True,type=Path)
    p.add_argument("--target",required=True,type=Path)
    p.add_argument("--mac",required=True)
    for action in ("status","finish","rollback"):
        sub.add_parser(action).add_argument("workspace",type=Path)
    args=parser.parse_args()
    try:
        if args.action=="prepare":
            root=create_workspace(args.parent,args.source,args.target,args.mac)
            print("Private local shell rehearsal workspace:",root)
        else:
            report=workspace_status(args.workspace) if args.action=="status" else run_workspace(args.workspace,args.action)
            print(json.dumps(report,indent=2))
    except model.floors.READ_ERRORS+(subprocess.SubprocessError,tarfile.TarError):
        print("Local shell rehearsal refused or incomplete; inspect the private workspace. No device commands sent.")
        return 1
    return 0

if __name__=="__main__":
    raise SystemExit(main())
