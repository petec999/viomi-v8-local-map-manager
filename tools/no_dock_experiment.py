#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Owner-operated off-dock acquisition experiment for an existing V8 HA setup.

Prepare only a small, lease-controlled telemetry/guard patch in the existing
integration. Watch reads native candidate bytes and existing HA telemetry.
Optional pause/accept actions require explicit flags and fresh evidence.
Never reset a map, synthesize dock state, restore files or start the vacuum.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import runpy
import secrets
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import zipfile

PIN="e29da12cf47411c15f87f8ff6d04da45a12004aa"
REPO="petec999/viomi-v8-local-map-manager"
VERSION="viomi-no-dock-experiment-v1"
MARKER="VIOMI_NO_DOCK_EXPERIMENT_V1"
LEASE_NAME="no-dock-watch.lease"
LEASE_TTL=180
NORMAL_ERRORS=(0,2103,2104,2105,2110)
# 2102 denotes returning, not idle save eligibility.
RETURNING_STATUS=2102
MIN_SAVE_BATTERY=30
MAX_FILE=8*1024*1024
MAX_TOTAL=48*1024*1024
MAX_STREAM=MAX_TOTAL+128*1024
MAX_FILES=14
MAX_SNAPSHOTS=512
MAX_DISK=512*1024*1024
MIN_DISK_FREE=1024*1024*1024
BOOT=re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\Z")
MAC=re.compile(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}\Z")
NONCE=re.compile(r"[0-9a-f]{24}\Z")
LABEL=re.compile(r"[a-z0-9_-]{1,40}\Z")
SCHEME=re.compile(r"log/scheme_data\.info[0-9]{1,10}\Z")
KNOWN=frozenset(("log/carto_slam.data","log/resume_data.info",
                 "log/customer_map_list_path.plan","log/unfinished_carto_slam.data",
                 "log/unfinshied_carto_slam.info","log/unfinished_carto_slam.info",
                 "config/memory_map_specail.ini"))
COORD_ANCHOR="        # VIOMI_DIRECT_POSITION_15S_V1: one source, actual query receipt time.\n        data.update(self.slow)\n"
METHOD_ANCHOR="    async def _async_update_data(self):\n"
VACUUM_ANCHOR="    async def async_send_command(self,command,params=None,**kwargs):\n"

# Installed as a small isolated patch; no additional MiIO client and no
# credential extraction. Active only while an owner-run monitor renews a lease.
COORD_METHODS=r'''
    def _no_dock_experiment_lease(self):
        import json
        import stat
        from pathlib import Path
        try:
            p=Path(self.hass.config.path("viomi-map-manager","no-dock-watch.lease"))
            if p.is_symlink() or not p.is_file():
                return None
            st=p.stat()
            age=time.time()-st.st_mtime
            if not 0<=age<=180 or st.st_size>1024 or stat.S_IMODE(st.st_mode)&0o077:
                return None
            obj=json.loads(p.read_bytes())
            if (not isinstance(obj,dict) or set(obj)!={"nonce","floor","accept"} or
                not isinstance(obj["nonce"],str) or len(obj["nonce"])!=24 or
                any(c not in "0123456789abcdef" for c in obj["nonce"]) or
                not isinstance(obj["floor"],str) or not 1<=len(obj["floor"])<=40 or
                any(c not in "abcdefghijklmnopqrstuvwxyz0123456789_-" for c in obj["floor"]) or
                type(obj["accept"]) is not bool):
                return None
            return obj
        except (OSError,ValueError,TypeError):
            return None

    def _no_dock_experiment_poll(self,raw,data):
        data.update(no_dock_probe_active=False,has_newmap=None,
                    no_dock_waiting_sampled_at=None,no_dock_is_charge=None,
                    no_dock_charge_sampled_at=None,no_dock_run_state=None,
                    no_dock_core_sampled_at=None)
        if self._no_dock_experiment_lease() is None or data.get("firmware")!="3.5.3_0017":
            return
        data["no_dock_probe_active"]=True
        data["no_dock_run_state"]=raw.get("run_state")
        data["no_dock_core_sampled_at"]=time.time()
        for prop,key,stamp,allowed in (
            ("has_newmap","has_newmap","no_dock_waiting_sampled_at",(0,1,2)),
            ("is_charge","no_dock_is_charge","no_dock_charge_sampled_at",(0,1)),
        ):
            try:
                value=self.device.send("get_prop",[prop],retry_count=0)
                if (isinstance(value,(tuple,list)) and len(value)==1 and
                    type(value[0]) is int and value[0] in allowed):
                    data[key]=value[0]
                    data[stamp]=time.time()
            except READ_ERRORS:
                pass

    def _no_dock_accept_waiting_map(self,nonce,expected):
        import os
        from pathlib import Path
        lease=self._no_dock_experiment_lease()
        if (lease is None or lease["accept"] is not True or lease["nonce"]!=nonce or
            type(expected) is not int or expected not in (1,2)):
            raise ValueError("No explicitly armed waiting-map experiment")
        keys=("sw_info","run_state","err_state","battary_life","remember_map","is_charge","has_newmap")
        values={}
        for key in keys:
            v=self.device.send("get_prop",[key],retry_count=0)
            if not isinstance(v,(list,tuple)) or len(v)!=1:
                raise ValueError("Waiting-map guard: incomplete local property")
            values[key]=v[0]
        if (values["sw_info"]!="3.5.3_0017" or type(values["run_state"]) is not int or
            values["run_state"] not in (0,1,2) or values["err_state"] not in (0,2103,2104,2105,2110) or
            type(values["battary_life"]) not in (int,float) or not 30<=values["battary_life"]<=100 or
            values["remember_map"]!=1 or values["is_charge"]!=1 or
            type(values["has_newmap"]) is not int or values["has_newmap"]!=expected):
            raise ValueError("Waiting-map guard: stationary off-dock state, charge, battery, error or pending flag changed")
        # Last direct state/flag check immediately before the single request.
        for key in ("run_state","is_charge","has_newmap"):
            if self.device.send("get_prop",[key],retry_count=0)!=[values[key]]:
                raise ValueError("Waiting-map guard changed immediately before save")
        if self._no_dock_experiment_lease()!=lease:
            raise ValueError("Waiting-map experiment lease changed")
        # A durable, exclusive intent prevents repeating an uncertain write,
        # even if the HA integration or caller restarts.
        p=Path(self.hass.config.path("viomi-map-manager","no-dock-save-"+nonce+".intent"))
        fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"wb") as stream:
            stream.write(b"set_newmap [1] requested once\n")
            stream.flush()
            os.fsync(stream.fileno())
        dfd=os.open(p.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
        reply=self.device.send("set_newmap",[1],retry_count=0)
        if reply not in (["ok"],"ok"):
            raise ValueError("Waiting-map save outcome uncertain; inspect files, do not repeat")
        # An acknowledgement is NOT evidence of a complete persisted native map.
'''
VACUUM_METHOD=r'''        if command=="viomi_no_dock_accept_waiting_map":
            if not isinstance(params,list) or len(params)!=2:
                raise HomeAssistantError("Waiting-map experiment nonce and observed flag required")
            await self.coordinator.command(self.coordinator._no_dock_accept_waiting_map,*params)
            return
'''

def require(ok,msg):
    if not ok:
        raise ValueError(msg)

def stamp():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")

def sha(data):
    return hashlib.sha256(data).hexdigest()

def private_dir(path,create=False):
    if create:
        path.mkdir(mode=0o700,parents=False,exist_ok=True)
    require(path.is_dir() and not path.is_symlink() and
            not stat.S_IMODE(path.stat().st_mode)&0o077,"Expected private directory")

def sync_dir(path):
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)

def new_file(path,data):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as f:
        f.write(data);f.flush();os.fsync(f.fileno())
    sync_dir(path.parent)

def patched_sources(coord,vacuum):
    already=(MARKER in coord,MARKER in vacuum)
    require(already[0]==already[1],"Incomplete previous no-dock patch; inspect backup")
    if all(already):
        require(coord.count(MARKER)==1 and vacuum.count(MARKER)==1 and
                "self._no_dock_experiment_poll(raw,data)" in coord and
                COORD_METHODS.strip() in coord and VACUUM_METHOD.strip() in vacuum,
                "Unexpected installed no-dock patch")
        return coord,vacuum,False
    require(coord.count(COORD_ANCHOR)==1 and coord.count(METHOD_ANCHOR)==1 and
            vacuum.count(VACUUM_ANCHOR)==1,"Installed integration differs; no files changed")
    coord=coord.replace(COORD_ANCHOR,COORD_ANCHOR+
                "        # "+MARKER+"\n        self._no_dock_experiment_poll(raw,data)\n")
    coord=coord.replace(METHOD_ANCHOR,COORD_METHODS+"\n"+METHOD_ANCHOR)
    vacuum=vacuum.replace(VACUUM_ANCHOR,VACUUM_ANCHOR+"        # "+MARKER+"\n"+VACUUM_METHOD)
    compile(coord,"coordinator.py","exec")
    compile(vacuum,"vacuum.py","exec")
    return coord,vacuum,True

def replace_source(path,data,original):
    require(not path.is_symlink() and path.read_bytes()==original,
            "Integration source changed during preparation")
    st=path.stat()
    fd,tmp=tempfile.mkstemp(prefix=".no-dock-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            os.fchmod(f.fileno(),stat.S_IMODE(st.st_mode))
            if os.geteuid()==0:os.fchown(f.fileno(),st.st_uid,st.st_gid)
            f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path);sync_dir(path.parent)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def prepare(config_root):
    root=config_root.resolve(strict=True)
    integration=root/"custom_components"/"xiaomi_viomi"
    work=root/"viomi-map-manager"
    private_dir(work)
    paths=[integration/"coordinator.py",integration/"vacuum.py"]
    require(integration.is_dir() and not integration.is_symlink() and
            all(p.is_file() and not p.is_symlink() and p.stat().st_size<=1024*1024 for p in paths),
            "Expected installed existing local integration files")
    originals=[p.read_bytes() for p in paths]
    a,b,changed=patched_sources(*(d.decode("utf-8") for d in originals))
    if not changed:
        print("PASS: no-dock patch already prepared; restart Core if not loaded.",flush=True)
        return
    backup=work/("no-dock-backup-"+stamp())
    backup.mkdir(mode=0o700)
    for p,d in zip(paths,originals):new_file(backup/p.name,d)
    print("Private rollback copies:",backup,flush=True)
    written=[]
    try:
        for p,old,new in zip(paths,originals,(a.encode(),b.encode())):
            replace_source(p,new,old);written.append((p,old,new))
    except Exception:
        for p,old,new in reversed(written):replace_source(p,old,new)
        raise
    print("PASS: existing HA integration prepared. Restart HA Core before probe/watch.",flush=True)
    print("Extra property queries run only during a live experiment lease. No robot command sent.",flush=True)

def load_release(directory):
    url="https://codeload.github.com/"+REPO+"/zip/"+PIN
    with urllib.request.urlopen(url,timeout=45) as response:
        raw=response.read(16*1024*1024+1)
    require(0<len(raw)<=16*1024*1024,"Unexpected release archive size")
    prefix="viomi-v8-local-map-manager-"+PIN+"/"
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        manifest=json.loads(z.read(prefix+"candidate-manifest.json"))
        require(manifest["version"]=="0.1.0-rc.22" and len(manifest["files"])==81,
                "Wrong pinned release manifest")
        for name,expected in manifest["files"].items():
            path=Path(name)
            require(not path.is_absolute() and ".." not in path.parts,"Unexpected release path")
            member=z.getinfo(prefix+name)
            require(0<member.file_size<=1024*1024,"Unexpected source size")
            data=z.read(member)
            require(hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()==expected,
                    "Pinned release source hash mismatch")
            dest=directory/path;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
    sys.path.insert(0,str(directory))
    from tools import native_capture, native_transfer_plan, native_service_preflight
    return native_capture,native_transfer_plan,native_service_preflight

def allowed(name):
    return name in KNOWN or SCHEME.fullmatch(name) is not None

def observation_script(mac,*,fixture_root=None):
    require(isinstance(mac,str) and MAC.fullmatch(mac),"Invalid configured Wi-Fi MAC")
    import shlex
    root="/" if fixture_root is None else str(Path(fixture_root).absolute())
    guard='[ "$(id -u)" = 0 ]' if fixture_root is None else ":"
    body=r"""set -eu
LC_ALL=C; export LC_ALL
cd @ROOT@
@GUARD@
[ "$(cat sys/class/net/wlan0/address)" = '@MAC@' ]
boot=$(cat proc/sys/kernel/random/boot_id)
printf 'VIOMI-ACQ-1\nB\t%s\n' "$boot"
[ -d mnt/UDISK ] && [ ! -L mnt/UDISK ]
cd mnt/UDISK
[ -d log ] && [ ! -L log ] && [ -d config ] && [ ! -L config ]
set --
for p in @KNOWN@ log/scheme_data.info*; do
    [ -e "$p" ] || [ -L "$p" ] || continue
    case "$p" in
      log/scheme_data.info*)
        suffix=@SUFFIX@
        case "$suffix" in ''|*[!0-9]*) exit 31;; esac
        [ "@LEN@" -le 10 ];;
    esac
    [ -f "$p" ] && [ ! -L "$p" ]
    set -- "$@" "$p"
done
[ "$#" -le 14 ]
total=0
for p in "$@"; do
    n=$(wc -c < "$p")
    [ "$n" -le 8388608 ]
    total=$((total+n))
    [ "$total" -le 50331648 ]
    printf 'F\t%s\t%s\n' "$p" "$n"
done
printf 'END\n'
if [ "$#" -gt 0 ]; then tar -cf - "$@"; fi
cd @ROOT@
[ "$(cat proc/sys/kernel/random/boot_id)" = "$boot" ]
printf '\nVIOMI-ACQ-END\t%s\n' "$boot"
"""
    return (body.replace("@ROOT@",shlex.quote(root)).replace("@GUARD@",guard)
            .replace("@MAC@",mac).replace("@KNOWN@"," ".join(sorted(KNOWN)))
            .replace("@SUFFIX@","$"+"{p#log/scheme_data.info}")
            .replace("@LEN@","$"+"{#suffix}")).encode("ascii")

def parse_observation(raw):
    require(type(raw) is bytes and 0<len(raw)<=MAX_STREAM,"Unexpected acquisition stream")
    header,sep,payload=raw.partition(b"END\n")
    require(sep and len(header)<=4096,"Missing acquisition header")
    lines=header.decode("ascii").splitlines()
    require(len(lines)>=2 and lines[0]=="VIOMI-ACQ-1" and lines[1].startswith("B\t")
            and BOOT.fullmatch(lines[1][2:]),"Invalid acquisition boot identity")
    boot=lines[1][2:]
    trailer=("\nVIOMI-ACQ-END\t"+boot+"\n").encode()
    require(payload.endswith(trailer),"Incomplete acquisition stream or boot changed")
    payload=payload[:-len(trailer)]
    sizes={}
    for line in lines[2:]:
        f=line.split("\t")
        require(len(f)==3 and f[0]=="F" and allowed(f[1]) and f[1] not in sizes and
                re.fullmatch(r"(?:0|[1-9][0-9]{0,7})",f[2]) and
                int(f[2])<=MAX_FILE,"Unexpected acquisition file record")
        sizes[f[1]]=int(f[2])
    require(len(sizes)<=MAX_FILES and sum(sizes.values())<=MAX_TOTAL,"Acquisition inventory too large")
    if not sizes:
        require(payload==b"","Unexpected data in empty acquisition")
        return boot,{}
    require(len(payload)>=1024 and len(payload)%512==0 and payload.endswith(bytes(1024)),
            "Incomplete acquisition tar")
    files={}
    with tarfile.open(fileobj=io.BytesIO(payload),mode="r:") as z:
        for m in z:
            require(m.name in sizes and m.name not in files and m.isfile() and
                    not m.issparse() and m.size==sizes[m.name],"Unexpected acquisition tar member")
            f=z.extractfile(m);require(f is not None,"Missing acquisition bytes")
            data=f.read(m.size+1)
            require(len(data)==m.size,"Truncated acquisition file")
            files[m.name]=data
        require(not any(payload[z.offset:]),"Unexpected bytes after acquisition tar")
    require(set(files)==set(sizes),"Acquisition inventory changed")
    return boot,files

def read_native(capture,ssh,mac):
    return parse_observation(capture.run_ssh_readonly(ssh,observation_script(mac),
                                     max_stream=MAX_STREAM,timeout=20))

class HA:
    def __init__(self,config,capture):
        self.entity=config["ENTITY"]
        require(capture.ENTITY.fullmatch(self.entity),"Invalid configured HA entity")
        token=os.environ.get("SUPERVISOR_TOKEN") or os.environ.get("HA_TOKEN")
        require(token,"Missing authorized HA API")
        self.base="http://supervisor/core/api" if os.environ.get("SUPERVISOR_TOKEN") else "http://homeassistant:8123/api"
        self.headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"}
        self.opener=urllib.request.build_opener(config["NoRedirect"]())
    def request(self,path,body=None,timeout=20):
        request=urllib.request.Request(self.base+path,headers=self.headers,
                     data=None if body is None else json.dumps(body).encode())
        with self.opener.open(request,timeout=timeout) as response:
            raw=response.read(256*1024+1)
        require(len(raw)<=256*1024,"HA response too large")
        return json.loads(raw)
    def state(self):
        return self.request("/states/"+self.entity)
    def refresh(self):
        self.request("/services/homeassistant/update_entity",{"entity_id":self.entity},timeout=45)
    def action(self,method,extra=None):
        require(method in ("pause","send_command"),"Unsupported experiment action")
        self.request("/services/vacuum/"+method,{"entity_id":self.entity,**(extra or {})},timeout=45)

def extract_status(state,now=None):
    now=time.time() if now is None else now
    a=state["attributes"]
    def fresh(key):
        v=a.get(key)
        return type(v) in (int,float) and -2<=now-v<=45
    def raw(key,stamp,allowed):
        v=a.get(key)
        return v if fresh(stamp) and type(v) is int and v in allowed else None
    return {"state":state["state"],"last_changed":state.get("last_changed"),"battery":a.get("battery_level") if fresh("no_dock_core_sampled_at") else None,
            "firmware":a.get("firmware"),"remember_map":a.get("remember_map"),
            "error_code":a.get("error_code") if fresh("no_dock_core_sampled_at") else None,
            "run_state":raw("no_dock_run_state","no_dock_core_sampled_at",(0,1,2,3,4,5,6)),
            "has_newmap":raw("has_newmap","no_dock_waiting_sampled_at",(0,1,2)),
            "is_charge":raw("no_dock_is_charge","no_dock_charge_sampled_at",(0,1)),
            "waiting_sampled_at":a.get("no_dock_waiting_sampled_at") if fresh("no_dock_waiting_sampled_at") else None,
            "core_sampled_at":a.get("no_dock_core_sampled_at") if fresh("no_dock_core_sampled_at") else None,
            "probe_active":a.get("no_dock_probe_active") is True,
            "area":a.get("cleaned_area"),"cleaning_time":a.get("cleaning_time")}

class Lease:
    def __init__(self,work,label,accept):
        import fcntl
        self.fcntl=fcntl
        self.work=work
        self.path=work/LEASE_NAME
        self.data={"nonce":secrets.token_hex(12),"floor":label,"accept":accept}
        self.lock=None
    def __enter__(self):
        private_dir(self.work)
        fd=os.open(self.work/".no-dock-watch.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
        self.lock=os.fdopen(fd,"a+b")
        try:
            self.fcntl.flock(self.lock,self.fcntl.LOCK_EX|self.fcntl.LOCK_NB)
            require(not self.path.is_symlink(),"Unexpected lease symlink")
            if self.path.exists():
                require(self.path.is_file() and time.time()-self.path.stat().st_mtime>LEASE_TTL,
                        "Another experiment or recent lease exists")
                self.path.unlink()
            new_file(self.path,json.dumps(self.data).encode())
            self.started=time.time()
        except Exception:
            self.lock.close()
            raise
        return self
    def renew(self):
        require(not self.path.is_symlink() and self.path.is_file() and
                json.loads(self.path.read_bytes())==self.data,"Experiment lease changed")
        os.utime(self.path,None,follow_symlinks=False)
    def __exit__(self,*args):
        try:
            if not self.path.is_symlink() and self.path.is_file() and json.loads(self.path.read_bytes())==self.data:
                self.path.unlink()
        finally:
            self.lock.close()

def initial_status(ha,lease):
    ha.refresh()
    deadline=time.monotonic()+65
    while time.monotonic()<deadline:
        lease.renew()
        s=extract_status(ha.state())
        if (s["probe_active"] and s["has_newmap"] is not None and s["is_charge"] is not None and
            s["run_state"] is not None and s["core_sampled_at"]>=lease.started-1 and
            s["waiting_sampled_at"]>=lease.started-1):
            return s
        time.sleep(3)
    raise ValueError("No fresh waiting-map/charge telemetry; confirm HA Core restarted")

def fingerprint(files):
    return {n:{"bytes":len(v),"sha256":sha(v)} for n,v in sorted(files.items())}

def inspect_native(transfer,files,ground):
    # Report partial evidence even if the full native map parser refuses.
    report={"native_files":{n:len(v) for n,v in sorted(files.items())},
            "catalog_id":None,"finished_grid_changed":None,"unfinished_grid_present":False,
            "distinct_complete_candidate":False}
    try:
        if transfer.CATALOG in files:
            cat=transfer.inspect.mrpt.map_list(files[transfer.CATALOG])
            report["catalog_id"]=cat["current"]["map_id"]
        for name,key in ((transfer.GRID,"finished_grid"),("log/unfinished_carto_slam.data","unfinished_grid")):
            if name in files and files[name]:
                report[key+"_present"]=True
                g,_=transfer.inspect.mrpt.grid_cells(files[name])
                report[key+"_changed"]=(g["width"],g["height"],g["cells_sha256"])!=(
                    ground["width"],ground["height"],ground["grid_sha256"])
    except (ValueError,KeyError,TypeError,OverflowError,UnicodeError,struct.error):
        report["partial_parse_refused"]=True
    try:
        r,_=transfer.inspect.inspect_files(files)
        report["rooms"]=r["room_count"]
        expected={transfer.CATALOG,transfer.GRID,transfer.RESUME,transfer.MARKER,
                  "log/scheme_data.info"+str(r["map_id"])}
        report["distinct_complete_candidate"]=bool(r["consistent_map_set"] and
            set(files)==expected and files[transfer.MARKER]==b"" and
            all(v for k,v in files.items() if k!=transfer.MARKER) and
            r["map_id"]!=ground["map_id"] and report["finished_grid_changed"] is True)
    except (ValueError,KeyError,TypeError,OverflowError,UnicodeError,struct.error):
        report["complete_parse_refused"]=True
    return report

def save_diagnostic(path,boot,files,status,analysis,mac,label):
    manifest={"format":"viomi-off-dock-single-read-v1","observed_at":datetime.now(timezone.utc).isoformat(),
              "session_floor_label":label,"device_mac":mac,"boot_id":boot,"status":status,
              "analysis":analysis,"files":fingerprint(files),"matching_read_passes":1,
              "restore_verified":False,"physical_floor_verified":False}
    fd,tmp=tempfile.mkstemp(prefix=".acquisition-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as stream:
            with zipfile.ZipFile(stream,"w",compression=zipfile.ZIP_DEFLATED) as z:
                z.writestr("manifest.json",json.dumps(manifest,indent=2))
                for name,data in sorted(files.items()):z.writestr("files/"+name,data)
            stream.flush();os.fsync(stream.fileno())
        os.link(tmp,path);sync_dir(path.parent)
        return path.stat().st_size
    finally:
        os.unlink(tmp)

def eligible_idle(s):
    return (s["probe_active"] and s["firmware"]=="3.5.3_0017" and
            s["state"] in ("idle","paused") and s["run_state"] in (0,1,2) and
            s["is_charge"]==1 and s["remember_map"]=="on" and
            s["error_code"] in NORMAL_ERRORS and type(s["battery"]) in (int,float) and
            MIN_SAVE_BATTERY<=s["battery"]<=100)

class Pending:
    def __init__(self):
        self.seen_clean=False;self.last_sample=None;self.count=0;self.flag=None;self.run=None
    def update(self,s):
        if s["run_state"] in (3,6) and s["state"]=="cleaning" and s["is_charge"]==1:
            self.seen_clean=True
        value=s["has_newmap"];sample=s["waiting_sampled_at"]
        if not (self.seen_clean and eligible_idle(s) and value in (1,2) and sample is not None):
            self.count=0;self.flag=None;self.last_sample=None;self.run=None
            return False
        if not isinstance(s["last_changed"],str):
            self.count=0;self.flag=None;self.last_sample=None;self.run=None
            return False
        if value!=self.flag or self.run!=s["last_changed"]:
            self.flag=value;self.count=1;self.last_sample=sample;self.run=s["last_changed"]
        elif sample>self.last_sample:
            self.count+=1;self.last_sample=sample
        return self.count>=2

def request_pause_once(ha,root,s,reason):
    new_file(root/"pause-requested.json",json.dumps({"at":stamp(),"battery":s["battery"],
                                                     "reason":reason}).encode())
    print("PAUSE GUARD:",reason,"— check robot physically.",flush=True)
    try:ha.action("pause")
    except (OSError,ValueError,RuntimeError):
        print("PAUSE NOT CONFIRMED. Stop robot manually; no retry.",flush=True)

def pause_status_allowed(s):
    """Treat 2102 as normal only with a fresh returning activity."""
    return s["error_code"] in NORMAL_ERRORS or (
        s["error_code"]==RETURNING_STATUS and s["state"]=="returning" and s["run_state"]==4)

def battery_pause_due(s,threshold):
    return (threshold is not None and s["is_charge"]==1 and
            s["state"] in ("cleaning","returning") and s["run_state"] in (3,4,6) and
            pause_status_allowed(s) and type(s["battery"]) in (int,float) and
            0<=s["battery"]<=threshold)

def waiting_pause_due(s,seen_clean):
    return (seen_clean and s["has_newmap"] in (1,2) and s["state"]=="returning" and
            s["run_state"]==4 and s["is_charge"]==1 and pause_status_allowed(s))

def watch(args,capture,transfer,service,ha,ssh,mac,lease,work):
    require(args.ground and args.normal_report,"Watch requires validated ground backup and normal report")
    gm,gfiles,gd,gh=transfer.read_private_snapshot(args.ground,mac)
    normal=service.read_report(args.normal_report,service.reference(args.ground,mac))
    require(normal["mode"]=="normal","Ground reference requires normal-mode report")
    s=initial_status(ha,lease)
    require(eligible_idle(s) and s["battery"]>=80 and s["has_newmap"]==0,
            "Start watch upstairs while stationary, off-dock, charged >=80%, pending flag zero")
    boot,files=read_native(capture,ssh,mac)
    a=inspect_native(transfer,files,gd)
    require(a["catalog_id"]==gd["map_id"] and a["finished_grid_changed"] is False and
            set(files)==set(gfiles) and transfer.inspect.inspect_files(files)[0]["consistent_map_set"],
            "Live baseline is not the saved complete ground-map shape")
    parent=args.output_dir.resolve(strict=True)
    private_dir(parent)
    root=parent/("acquire-"+args.label+"-"+stamp());root.mkdir(mode=0o700)
    require(transfer.library.copy_private(args.ground,root/"ground-reference.zip")==gh,
            "Ground backup changed before acquisition")
    transfer.write_report(root/"ground-normal.json",normal)
    first_name="baseline-"+stamp()+".zip"
    total=save_diagnostic(root/first_name,boot,files,s,a,mac,args.label)
    last_digest=sha(json.dumps(fingerprint(files),sort_keys=True).encode())
    print("Private observation directory:",root,flush=True)
    print("PASS: verified reference and fresh baseline preserved before cleaning.",flush=True)
    print("READY: start ordinary full cleaning manually. Keep the dock downstairs.",flush=True)
    print("No reset. Never move the robot while mapping. Protect stairs physically.",flush=True)
    print("Optional save armed:",args.accept_when_idle,"Battery pause threshold:",args.pause_at,
          "Pause on waiting while returning:",args.pause_on_waiting,flush=True)
    pending=Pending();attempted=False;paused=False
    previous=None;count=1;candidate_saved=False
    deadline=time.monotonic()+args.minutes*60
    initial_boot=boot
    log=root/"observations.jsonl"
    fd=os.open(log,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w",buffering=1) as journal:
        journal.write(json.dumps({"at":stamp(),"status":s,"analysis":a,"file_set_sha256":last_digest,"baseline":first_name})+"\n")
        while time.monotonic()<deadline:
            began=time.monotonic()
            lease.renew()
            try:
                s=extract_status(ha.state())
                # The battery guard must not depend on a successful map read.
                if not paused and battery_pause_due(s,args.pause_at):
                    paused=True
                    request_pause_once(ha,root,s,"battery reserve reached")
                b,files=read_native(capture,ssh,mac)
                require(b==initial_boot,"Robot rebooted during acquisition")
                a=inspect_native(transfer,files,gd)
                dig=sha(json.dumps(fingerprint(files),sort_keys=True).encode())
                if dig!=last_digest:
                    require(count<MAX_SNAPSHOTS and total<MAX_DISK-MAX_TOTAL and
                            shutil.disk_usage(root).free>=MIN_DISK_FREE,
                            "Acquisition archive limit reached; stop and inspect")
                    name="read-"+stamp()+".zip"
                    total+=save_diagnostic(root/name,b,files,s,a,mac,args.label)
                    count+=1;last_digest=dig
                    print("SNAPSHOT:",name,flush=True)
                entry={"at":datetime.now(timezone.utc).isoformat(),"status":s,"analysis":a,"file_set_sha256":dig}
                journal.write(json.dumps(entry)+"\n")
                print("state=%s battery=%s pending=%s id=%s finished_changed=%s unfinished=%s distinct=%s" %
                      (s["state"],s["battery"],s["has_newmap"],a["catalog_id"],
                       a["finished_grid_changed"],a["unfinished_grid_present"],a["distinct_complete_candidate"]),flush=True)
                if s["has_newmap"] in (1,2):
                    print("WAITING MAP: preserve this run; do not reset or lift.",flush=True)
                # Revalidate a stable complete candidate on separate fresh
                # idle HA samples and matching native bytes; never auto-import.
                if (not candidate_saved and a["distinct_complete_candidate"] and
                        eligible_idle(s) and s["error_code"]==0 and previous is not None and
                        previous[0]==b and previous[1]==files and eligible_idle(previous[2]) and
                        previous[2]["error_code"]==0 and s["core_sampled_at"]>previous[2]["core_sampled_at"] and
                        isinstance(s["last_changed"],str) and s["last_changed"]==previous[2]["last_changed"]):
                    # Confirm a fresh idle HA sample after the second native read.
                    after_read=time.time()
                    ha.refresh()
                    after=extract_status(ha.state())
                    if (eligible_idle(after) and after["error_code"]==0 and
                        after["last_changed"]==s["last_changed"] and
                        after["core_sampled_at"]>s["core_sampled_at"] and
                        after["core_sampled_at"]>=after_read-1):
                        dest=root/(args.label+"-candidate-"+stamp()+".zip")
                        capture.save_archive(dest,(b,files),(previous[0],previous[1]),args.label,
                                             device_mac=mac,capture_mode="stationary_off_dock")
                        candidate_saved=True
                        print("CANDIDATE: distinct, consistent, two-read native archive:",dest,flush=True)
                        print("Keep robot stationary; candidate must be reviewed before floor switching.",flush=True)
                        break
                previous=(b,files,s)
                # Do not let a successful slow read turn a stale HA sample into an action.
                decision=extract_status(ha.state())
                ready=pending.update(decision)
                s=decision
                if ready and args.accept_when_idle and not attempted and not candidate_saved:
                    # No retry if acknowledgement/transport is uncertain.
                    attempted=True
                    intent=root/"accept-requested.json"
                    new_file(intent,json.dumps({"flag":pending.flag,"at":stamp(),"device_write":"set_newmap [1]"}).encode())
                    print("REQUEST: guarded waiting-map save once; native readback still required.",flush=True)
                    try:
                        ha.action("send_command",{"command":"viomi_no_dock_accept_waiting_map",
                                                  "params":[lease.data["nonce"],pending.flag]})
                        print("HA acknowledged request; checking native files, not claiming restore.",flush=True)
                    except (OSError,ValueError,RuntimeError) as err:
                        print("SAVE OUTCOME UNCERTAIN OR REFUSED. No retry; preserve evidence.",flush=True)
                if args.pause_on_waiting and not paused and waiting_pause_due(s,pending.seen_clean):
                    paused=True
                    request_pause_once(ha,root,s,"pending map during unsuccessful dock search")
                elif type(s["battery"]) in (int,float) and s["battery"]<=35:
                    print("BATTERY LOW FOR OFF-DOCK EXPERIMENT: supervise and pause before depletion.",flush=True)
            except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError,tarfile.TarError) as err:
                previous=None;pending.count=0;pending.flag=None;pending.last_sample=None;pending.run=None
                # A changed boot or exhausted storage invalidates the run.
                message=str(err) if isinstance(err,ValueError) else type(err).__name__
                journal.write(json.dumps({"at":stamp(),"error":message})+"\n")
                print("READ REFUSED:",message,flush=True)
                if "rebooted" in message or "archive limit" in message:break
            delay=max(1,args.interval-(time.monotonic()-began))
            time.sleep(delay)
    print("Observation ended. Candidate archive created:",candidate_saved,
          "| save requested:",attempted,"| diagnostics:",root,flush=True)
    return 0

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config-dir",type=Path,default=Path("/config"))
    sub=parser.add_subparsers(dest="action",required=True)
    sub.add_parser("prepare")
    p=sub.add_parser("probe")
    p.add_argument("--capture-config",type=Path)
    p=sub.add_parser("watch")
    p.add_argument("--capture-config",type=Path)
    p.add_argument("--ground",required=True,type=Path)
    p.add_argument("--normal-report",required=True,type=Path)
    p.add_argument("--label",required=True)
    p.add_argument("--confirm-floor",required=True)
    p.add_argument("--minutes",type=int,default=180)
    p.add_argument("--interval",type=int,default=20)
    p.add_argument("--pause-at",type=int)
    p.add_argument("--pause-on-waiting",action="store_true",
                   help="Explicitly allow one pause during return-to-dock with pending map")
    p.add_argument("--accept-when-idle",action="store_true",
                   help="Explicitly allow a single guarded set_newmap [1] after two fresh pending idle samples")
    p.add_argument("--output-dir",type=Path,default=Path("/config/viomi-public-qualification"))
    args=parser.parse_args()
    root=args.config_dir.resolve(strict=True)
    if args.action=="prepare":
        prepare(root);return 0
    work=root/"viomi-map-manager";private_dir(work)
    config_path=args.capture_config or work/"viomi-native-ssh-capture.py"
    require(config_path.is_file() and not config_path.is_symlink(),"Missing existing trusted capture configuration")
    if args.action=="watch":
        require(LABEL.fullmatch(args.label) and args.label==args.confirm_floor and
                args.label!="parter","Confirm the physical non-ground floor")
        require(not args.pause_on_waiting or args.accept_when_idle,
                "Pending-map pause requires explicitly armed idle acceptance")
        require(5<=args.minutes<=240 and 15<=args.interval<=60 and
                (args.pause_at is None or 30<=args.pause_at<=50),"Invalid acquisition limits")
    with tempfile.TemporaryDirectory(prefix="viomi-no-dock-") as directory:
        tmp=Path(directory);release=tmp/"release";release.mkdir()
        capture,transfer,service=load_release(release)
        config=runpy.run_path(str(config_path),run_name="viomi_existing_config")
        old=tmp/"existing";old.mkdir()
        review=config["load_modules"](old)
        ssh=config["ssh_transport"](review).command
        mac=transfer.preview.normalize_mac(config["MAC"])
        ha=HA(config,capture)
        label=args.label if args.action=="watch" else "probe"
        accept=args.accept_when_idle if args.action=="watch" else False
        with Lease(work,label,accept) as lease:
            if args.action=="probe":
                status=initial_status(ha,lease)
                boot,files=read_native(capture,ssh,mac)
                print(json.dumps({"status":status,"native_files":{n:len(v) for n,v in sorted(files.items())},
                                  "native_map_write_requested":False},indent=2),flush=True)
                print("PASS: active waiting-map telemetry and partial native reader.",flush=True)
                return 0
            return watch(args,capture,transfer,service,ha,ssh,mac,lease,work)

if __name__=="__main__":
    try:raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit("Stopped by owner. Evidence retained. No automatic return to dock.")
    except (OSError,ValueError,KeyError,TypeError,RuntimeError,zipfile.BadZipFile,subprocess.SubprocessError,tarfile.TarError) as err:
        raise SystemExit("ERROR: "+(str(err) if isinstance(err,ValueError) else type(err).__name__)+
                         ". Inspect private evidence; no automatic retry.") from None
