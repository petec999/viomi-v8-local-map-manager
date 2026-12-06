#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Bounded SSH transport and a stock-shell scratch qualification.

Default action is read-only. The explicit scratch action sends generated
test bytes to a new private /tmp directory, not native maps or credentials.
No service control, reboot, device map write, or arbitrary-command CLI.
"""
import argparse
from datetime import datetime, timezone
import io
import os
from pathlib import Path
import re
import secrets
import selectors
import shlex
import subprocess
import tarfile
import time

if __package__:
    from . import native_capture as capture
    from . import native_transfer_plan as transfer
else:
    import native_capture as capture
    import native_transfer_plan as transfer

preview=transfer.preview
MAX_INPUT=capture.MAX_TOTAL+capture.MAX_FILE+128*1024
MAX_REPLY=capture.MAX_STREAM
MAX_SCRIPT=16384
TOOLS=("tar","cmp","cp","mv","mkdir","rm","rmdir","wc","cat","sync","readlink","grep")
OPTIONAL=("sha256sum","stat")
PAYLOAD_SIZE=16384
NONCE=re.compile(r"[0-9a-f]{24}\Z")
FLAGS={"native_map_write_tested":False,"device_restore_verified":False,
       "power_loss_durability_verified":False,"physical_localization_verified":False}

def require(ok,message):
    if not ok:
        raise ValueError(message)

def exchange(args,payload,*,max_reply,timeout):
    """Bounded full-duplex binary subprocess I/O, no shell interpolation.

    A timeout/nonzero exit means outcome unknown, not automatic retry.
    stderr is discarded to avoid exposing private remote diagnostics.
    """
    require(type(payload) is bytes and len(payload)<=MAX_INPUT and
            type(max_reply) is int and 0<max_reply<=MAX_REPLY and
            type(timeout) in (int,float) and 0<timeout<=120,"Invalid transport bounds")
    deadline=time.monotonic()+timeout
    with subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as proc:
        sent=0
        data=bytearray()
        try:
            os.set_blocking(proc.stdout.fileno(),False)
            os.set_blocking(proc.stdin.fileno(),False)
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                if payload:
                    sel.register(proc.stdin,selectors.EVENT_WRITE)
                else:
                    proc.stdin.close()
                while sel.get_map():
                    remain=deadline-time.monotonic()
                    require(remain>0,"SSH exchange timed out")
                    events=sel.select(remain)
                    require(bool(events),"SSH exchange timed out")
                    for key,_ in events:
                        if key.fileobj is proc.stdin:
                            try:
                                n=os.write(proc.stdin.fileno(),payload[sent:sent+65536])
                            except BlockingIOError:
                                continue
                            except BrokenPipeError:
                                raise ValueError("SSH input closed before complete upload") from None
                            require(n>0,"SSH upload stalled")
                            sent+=n
                            if sent==len(payload):
                                sel.unregister(proc.stdin)
                                proc.stdin.close()
                        else:
                            try:
                                part=os.read(proc.stdout.fileno(),min(65536,max_reply+1-len(data)))
                            except BlockingIOError:
                                continue
                            if not part:
                                sel.unregister(proc.stdout)
                                continue
                            data.extend(part)
                            require(len(data)<=max_reply,"SSH reply exceeds size limit")
            require(sent==len(payload),"Incomplete SSH upload")
            remain=deadline-time.monotonic()
            require(remain>0,"SSH exchange timed out")
            try:
                status=proc.wait(timeout=remain)
            except subprocess.TimeoutExpired:
                raise ValueError("SSH exchange timed out") from None
            require(status==0,"SSH exchange failed; outcome uncertain")
            return bytes(data)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()

def ssh_exchange(ssh,script,payload,*,max_reply,timeout):
    """Separate fixed shell code in the command argument from binary stdin."""
    require(isinstance(ssh,list) and ssh[-1:]==["sh -s"],
            "Expected pinned SSH transport")
    require(type(script) is bytes and 0<len(script)<=MAX_SCRIPT and b"\0" not in script,
            "Unexpected fixed script")
    command="sh -c "+shlex.quote(script.decode("ascii"))
    return exchange(ssh[:-1]+[command],payload,max_reply=max_reply,timeout=timeout)

def probe_script(mac):
    mac=preview.normalize_mac(mac)
    return ("""set -eu
LC_ALL=C; export LC_ALL
[ "$(id -u)" = 0 ]
[ "$(cat /sys/class/net/wlan0/address)" = '"""+mac+"""' ]
boot=$(cat /proc/sys/kernel/random/boot_id)
printf 'VIOMI-TOOLS-1\\nB\\t%s\\n' "$boot"
for app in """+" ".join(TOOLS+OPTIONAL)+"""; do
    if command -v "$app" >/dev/null 2>&1; then
        printf 'T\\t%s\\t1\\n' "$app"
    else
        printf 'T\\t%s\\t0\\n' "$app"
    fi
done
ok=0
if command -v cmp >/dev/null 2>&1 && cmp -s /dev/null /dev/null; then
    rc=0
    cmp -s /dev/null /proc/sys/kernel/random/boot_id || rc=$?
    [ "$rc" -ne 1 ] || ok=1
fi
printf 'C\\t%s\\n' "$ok"
[ "$(cat /proc/sys/kernel/random/boot_id)" = "$boot" ]
printf 'END\\n'
""").encode("ascii")

def parse_probe(raw):
    require(type(raw) is bytes and 0<len(raw)<=4096 and raw.endswith(b"\n"),
            "Unexpected tool probe response")
    lines=raw.decode("ascii").splitlines()
    require(len(lines)==len(TOOLS+OPTIONAL)+4 and lines[0]=="VIOMI-TOOLS-1"
            and lines[-1]=="END" and lines[1].startswith("B\t")
            and capture.BOOT.fullmatch(lines[1][2:]),"Malformed tool probe")
    tools={}
    for line in lines[2:-2]:
        fields=line.split("\t")
        require(len(fields)==3 and fields[0]=="T" and fields[1] in TOOLS+OPTIONAL
                and fields[1] not in tools and fields[2] in ("0","1"),"Unknown tool record")
        tools[fields[1]]=fields[2]=="1"
    require(set(tools)==set(TOOLS+OPTIONAL) and lines[-2] in ("C\t0","C\t1"),
            "Incomplete tool probe")
    cmp_ok=lines[-2]=="C\t1"
    require(not cmp_ok or tools["cmp"],"Inconsistent comparison capability")
    return {"boot_id":lines[1][2:],"tools":tools,"cmp_equal_and_different":cmp_ok,
            "required_commands_present":all(tools[k] for k in TOOLS),
            **FLAGS}

def probe(ssh,mac):
    return parse_probe(capture.run_ssh_readonly(ssh,probe_script(mac),
                                                 max_stream=4096,timeout=20))

def scratch_payload():
    data=secrets.token_bytes(PAYLOAD_SIZE)
    other=bytes([data[0]^1])+data[1:]
    out=io.BytesIO()
    with tarfile.open(fileobj=out,mode="w",format=tarfile.USTAR_FORMAT) as tar:
        for name,value in (("payload.bin",data),("different.bin",other)):
            info=tarfile.TarInfo(name);info.size=len(value);info.mode=0o600
            tar.addfile(info,io.BytesIO(value))
    return out.getvalue(),data

def scratch_script(mac,boot,nonce,*,_fixture_root=None):
    """Fixed scratch destination; the alternate root is for local tests only."""
    mac=preview.normalize_mac(mac)
    require(capture.BOOT.fullmatch(boot) and NONCE.fullmatch(nonce),
            "Invalid scratch identity")
    if _fixture_root is None:
        root="/"
        guard='[ "$(id -u)" = 0 ]'
    else:
        root=str(Path(_fixture_root).absolute())
        guard=":"
    body=r"""set -eu
umask 077
LC_ALL=C; export LC_ALL
cd @ROOT@
@GUARD@
[ "$(cat sys/class/net/wlan0/address)" = '@MAC@' ]
[ "$(cat proc/sys/kernel/random/boot_id)" = '@BOOT@' ]
[ -d tmp ] && [ ! -L tmp ]
cd tmp
for p in .viomi-ssh-test-*; do
    [ ! -e "$p" ] && [ ! -L "$p" ] || exit 32
done
s=.viomi-ssh-test-@NONCE@
mkdir "$s"
cleanup() {
    rm -f "$s/payload.bin" "$s/different.bin" "$s/copied.bin" "$s/moved.bin"
    rmdir "$s"
}
trap 'cleanup >/dev/null 2>&1 || :' 0
trap 'exit 33' 1 2 15
tar -xf - -C "$s"
for p in payload.bin different.bin; do
    [ -f "$s/$p" ] && [ ! -L "$s/$p" ]
    [ "$(wc -c < "$s/$p")" -eq @SIZE@ ]
done
cp "$s/payload.bin" "$s/copied.bin"
cmp -s "$s/payload.bin" "$s/copied.bin"
rc=0
cmp -s "$s/payload.bin" "$s/different.bin" || rc=$?
[ "$rc" -eq 1 ]
mv -f "$s/copied.bin" "$s/moved.bin"
[ ! -e "$s/copied.bin" ] && [ ! -L "$s/copied.bin" ]
cmp -s "$s/payload.bin" "$s/moved.bin"
printf 'VIOMI-SCRATCH-1\t@BOOT@\t@NONCE@\n'
cat "$s/moved.bin"
cleanup
trap - 0
cd @ROOT@
[ "$(cat proc/sys/kernel/random/boot_id)" = '@BOOT@' ]
printf '\nVIOMI-SCRATCH-END\t@NONCE@\n'
"""
    result=(body.replace("@ROOT@",shlex.quote(root)).replace("@GUARD@",guard)
            .replace("@MAC@",mac).replace("@BOOT@",boot).replace("@NONCE@",nonce)
            .replace("@SIZE@",str(PAYLOAD_SIZE))).encode("ascii")
    require(len(result)<=MAX_SCRIPT,"Scratch script too large")
    return result

def verify_scratch(raw,boot,nonce,data):
    prefix=("VIOMI-SCRATCH-1\t"+boot+"\t"+nonce+"\n").encode()
    suffix=("\nVIOMI-SCRATCH-END\t"+nonce+"\n").encode()
    require(type(raw) is bytes and raw==prefix+data+suffix,
            "Scratch readback mismatch or incomplete cleanup acknowledgement")

def scratch_roundtrip(ssh,mac,first,check_ha):
    require(first["required_commands_present"] and first["cmp_equal_and_different"],
            "Required stock-shell capabilities are missing")
    check_ha()
    nonce=secrets.token_hex(12)
    payload,data=scratch_payload()
    try:
        raw=ssh_exchange(ssh,scratch_script(mac,first["boot_id"],nonce),payload,
                         max_reply=PAYLOAD_SIZE+512,timeout=30)
        verify_scratch(raw,first["boot_id"],nonce,data)
    except (OSError,ValueError,subprocess.SubprocessError):
        # No retry or automatic cleanup of an unknown existing path.
        print("Scratch result uncertain. Inspect only /tmp/.viomi-ssh-test-"+nonce+
              " if it remains; no native map file was targeted.",flush=True)
        raise
    check_ha()
    second=probe(ssh,mac)
    require(second==first,"Device or tool observations changed")
    return {"scratch_roundtrip_verified":True,"scratch_scope":"/tmp generated synthetic data",
            "bytes_roundtrip":PAYLOAD_SIZE,"scratch_cleanup_acknowledged":True}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host",required=True)
    parser.add_argument("--mac",required=True)
    parser.add_argument("--key",required=True,type=Path)
    parser.add_argument("--known-hosts",required=True,type=Path)
    parser.add_argument("--port",type=int,default=22)
    parser.add_argument("--legacy-v8",action="store_true")
    parser.add_argument("--scratch-roundtrip",action="store_true",
                        help="Explicitly allow generated temporary test bytes in /tmp")
    parser.add_argument("--entity",help="Required for scratch test: local vacuum HA entity")
    parser.add_argument("--ha-url")
    parser.add_argument("--output",required=True,type=Path)
    args=parser.parse_args()
    try:
        require(args.output.suffix==".json" and not args.output.exists() and
                not args.output.is_symlink(),"Use a new private JSON report path")
        preview.private_directory(args.output.parent)
        mac=preview.normalize_mac(args.mac)
        if args.scratch_roundtrip:
            require(isinstance(args.entity,str) and capture.ENTITY.fullmatch(args.entity),
                    "Scratch mode requires a local vacuum entity")
            capture.check_ha(args.entity,mac,args.ha_url)
        ssh=capture.ssh_args(args.host,args.port,capture.key_path(args.key,True),
                             capture.key_path(args.known_hosts),args.legacy_v8)
        observed=probe(ssh,mac)
        scratch={"scratch_roundtrip_verified":False}
        if args.scratch_roundtrip:
            scratch=scratch_roundtrip(ssh,mac,observed,
                       lambda:capture.check_ha(args.entity,mac,args.ha_url))
        result={"format":"viomi-ssh-tools-observation-v1",
                "observed_at":datetime.now(timezone.utc).isoformat(),
                "device_mac":mac,**observed,**scratch}
        transfer.write_report(args.output,result)
    except transfer.floors.READ_ERRORS+(subprocess.SubprocessError,):
        print("Transport observation refused or incomplete; no native map write was requested.")
        return 1
    print("Private transport capability report saved. Native map writes remain disabled.")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
