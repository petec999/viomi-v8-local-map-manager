#!/usr/bin/env python3
"""One-shot rc.21 transport qualification for an existing owner installation.

Reads the existing trusted capture configuration, uses its established SSH
key/host-key setup, refreshes the HA vacuum state, and optionally runs the
stock rc.21 synthetic /tmp scratch test. No native map writes or service changes.
"""
import argparse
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

PIN="28c9897d70e7a37a493ace2c25d39401c56530de"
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
        require(manifest["version"]=="0.1.0-rc.21","Wrong release")
        files=manifest["files"]
        require(isinstance(files,dict) and len(files)==80,"Wrong manifest")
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

def make_ha_check(config,transport):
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
error_code=e.attributes.get('error_code')) | to_json }}
"""
    def post(path,value,timeout=15):
        req=urllib.request.Request(base+path,data=json.dumps(value).encode(),headers=headers,method="POST")
        with opener.open(req,timeout=timeout) as response:
            raw=response.read(256*1024+1)
        require(len(raw)<=256*1024,"Unexpected HA API response size")
        return json.loads(raw)
    def state():
        return post("/template",{"template":template})
    def check():
        before=state()
        require(abs(before["now"]-time.time())<10,"HA/terminal clocks disagree")
        post("/services/homeassistant/update_entity",{"entity_id":entity},45)
        for _ in range(12):
            data=state()
            require(data["state"]=="docked" and data["charging"]=="on" and
                    data["firmware"]=="3.5.3_0017" and data["has_map"] in ("on",True,1) and
                    data["error_code"] in (0,2103,2104,2105,2110),
                    "Robot must remain normally docked and charging")
            age=data["now"]-data["reported"]
            require(abs(data["now"]-time.time())<10,"HA/terminal clocks disagree")
            if data["reported"]>before["reported"] and -2<=age<=45:
                print("PASS: new docked HA report; age %.1f s"%age,flush=True)
                return
            time.sleep(2)
        raise ValueError("No new docked HA report")
    return check

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture-config",required=True,type=Path,
                        help="Previously installed, trusted owner capture Python script")
    parser.add_argument("--scratch-roundtrip",action="store_true",
                        help="Explicitly allow generated synthetic bytes in robot /tmp")
    args=parser.parse_args()
    require(args.capture_config.is_file() and not args.capture_config.is_symlink(),
            "Existing capture configuration not found")
    with tempfile.TemporaryDirectory(prefix="viomi-rc21-check-") as directory:
        root=Path(directory)
        release=root/"release";release.mkdir()
        transport=load_release(release)
        config=runpy.run_path(str(args.capture_config),run_name="viomi_existing_config")
        old=root/"existing";old.mkdir()
        review=config["load_modules"](old)
        ssh=config["ssh_transport"](review).command
        mac=config["MAC"]
        check=make_ha_check(config,transport)
        check()
        probe=transport.probe(ssh,mac)
        print("Read-only capabilities:",flush=True)
        print(json.dumps({k:v for k,v in probe.items() if k!="boot_id"},indent=2),flush=True)
        scratch={"scratch_roundtrip_verified":False}
        if args.scratch_roundtrip:
            scratch=transport.scratch_roundtrip(ssh,mac,probe,check)
        # Public-safe summary; omit MAC, host, boot identity and credentials.
        result={k:v for k,v in probe.items() if k!="boot_id"}
        result.update(scratch)
        print(json.dumps(result,indent=2),flush=True)
        print("Native maps and services untouched.",flush=True)
        return 0 if result["required_commands_present"] and result["cmp_equal_and_different"] else 1

if __name__=="__main__":
    try:raise SystemExit(main())
    except (OSError,ValueError,KeyError,TypeError,RuntimeError,zipfile.BadZipFile,subprocess.SubprocessError):
        raise SystemExit("ERROR: compatibility/SSH/HA check refused or incomplete; no native map write requested.") from None
