#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Capture diagnostic native-map files from the owner's stationary stock V8.

No device writes, reboots, restore commands, or token extraction. The snapshot
is NOT a validated restoration archive. Only run on your authorized device.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import ipaddress
import json
import os
from pathlib import Path
import re
import selectors
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile

FIXED = frozenset("log/" + n for n in
                  ("carto_slam.data", "resume_data.info", "customer_map_list_path.plan"))
OPTIONAL = frozenset(("log/unfinished_carto_slam.data", "config/memory_map_specail.ini"))
SCHEME = re.compile(r"log/scheme_data\.info[0-9]{1,10}\Z")
MAC = re.compile(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}\Z", re.I)
BOOT = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\Z")
ENTITY = re.compile(r"vacuum\.[a-z0-9_]+\Z")
MAX_FILE = 8 * 1024 * 1024
MAX_FILES = 12
MAX_TOTAL = 48 * 1024 * 1024
MAX_STREAM = MAX_TOTAL + 128 * 1024
REMOTE = r"""set -eu
[ "$(id -u)" = 0 ]
[ "$(cat /sys/class/net/wlan0/address)" = '@MAC@' ]
boot=$(cat /proc/sys/kernel/random/boot_id)
printf '%s\n' "$boot"
cd /mnt/UDISK
[ -d log ] && [ ! -L log ]
[ -d config ] && [ ! -L config ]
set -- log/carto_slam.data log/resume_data.info log/customer_map_list_path.plan
for p in log/unfinished_carto_slam.data config/memory_map_specail.ini; do
    if [ -e "$p" ] || [ -L "$p" ]; then set -- "$@" "$p"; fi
done
schemes=0
for p in log/scheme_data.info*; do
    if [ ! -e "$p" ] && [ ! -L "$p" ]; then continue; fi
    suffix=$(basename "$p")
    suffix=${suffix#scheme_data.info}
    case "$suffix" in ''|*[!0-9]*) exit 31;; esac
    [ "${#suffix}" -le 10 ]
    schemes=$((schemes + 1))
    set -- "$@" "$p"
done
[ "$schemes" -ge 1 ] && [ "$#" -le 12 ]
total=0
for p in "$@"; do
    [ -f "$p" ] && [ ! -L "$p" ]
    n=$(wc -c < "$p")
    [ "$n" -le 8388608 ]
    if [ "$p" != config/memory_map_specail.ini ]; then [ "$n" -gt 0 ]; fi
    total=$((total + n))
    [ "$total" -le 50331648 ]
done
tar -cf - "$@"
[ "$(cat /proc/sys/kernel/random/boot_id)" = "$boot" ]
"""

def require(ok, message):
    if not ok:
        raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def allowed(name):
    return name in FIXED or name in OPTIONAL or SCHEME.fullmatch(name) is not None

def parse_capture(raw):
    require(len(raw) <= MAX_STREAM, "SSH output exceeds limit")
    first, sep, payload = raw.partition(b"\n")
    boot = first.decode("ascii", "replace")
    require(sep and BOOT.fullmatch(boot), "Missing valid boot identity")
    require(len(payload) >= 1024 and len(payload) % 512 == 0 and payload.endswith(bytes(1024)),
            "Incomplete tar stream")
    files = {}
    total = 0
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:") as archive:
        for member in archive:
            require(len(files) < MAX_FILES and member.name not in files,
                    "Duplicate or excessive archive entries")
            require(member.isfile() and not member.issparse() and allowed(member.name),
                    "Unexpected file name or type")
            require(0 <= member.size <= MAX_FILE, "File size exceeds limit")
            require(member.size > 0 or member.name == "config/memory_map_specail.ini",
                    "Unexpected empty map file")
            total += member.size
            require(total <= MAX_TOTAL, "Total file size exceeds limit")
            f = archive.extractfile(member)
            require(f is not None, "Missing tar data")
            data = f.read(member.size + 1)
            require(len(data) == member.size, "Truncated file")
            files[member.name] = data
    require(FIXED <= files.keys() and any(SCHEME.fullmatch(n) for n in files),
            "Required native map files missing")
    return boot, files

def confirm_same(a, b):
    require(a[0] == b[0] and a[1] == b[1],
            "Boot identity, map inventory or bytes changed between reads")

# One authenticated, read-only snapshot. Keep the registry lookup separate
# from entity attributes and never embed the robot address in a template.
# ENTITY is validated before interpolation. No user-provided template code.
STATE_TEMPLATE = """{% set eid = '@ENTITY@' %}
{% set e = states[eid] %}
{% set domain = config_entry_attr(config_entry_id(eid), 'domain') %}
{% set ids = (device_attr(eid, 'identifiers') or [])
    | selectattr('0', 'eq', 'viomi_v8_local') | map(attribute='1') | list %}
{{ {'entity_id': e.entity_id, 'state': e.state, 'last_changed': e.last_changed.isoformat(),
    'attributes': dict(e.attributes), 'domain': domain, 'registry_ids': ids} | to_json }}"""


def verify_binding(state, mac):
    """Require one matching registry identifier. State attributes cannot authorize a read."""
    ids = state.get("registry_ids")
    require(state.get("domain") == "viomi_v8_local"
            and isinstance(ids, list) and len(ids) == 1
            and isinstance(ids[0], str) and MAC.fullmatch(ids[0])
            and isinstance(mac, str) and MAC.fullmatch(mac)
            and ids[0].lower() == mac.lower(), "HA registry device mismatch")


def validate_ha_state(state, mac, now):
    require(isinstance(state, dict), "Invalid HA response")
    attrs = state.get("attributes") or {}
    require(isinstance(attrs, dict), "Invalid HA attributes")
    require(state.get("state") == "docked" and attrs.get("charging") == "on",
            "Vacuum must be docked and charging")
    require(attrs.get("firmware") == "3.5.3_0017", "Stock firmware 0017 not verified")
    verify_binding(state, mac)
    require(attrs.get("has_map") == "on", "HA has not confirmed a map")
    require(attrs.get("error_code") in (0, 2103, 2104, 2105, 2110),
            "Vacuum has an error or unknown status")
    stamp = attrs.get("sampled_at")
    require(type(stamp) in (int, float) and now-90 <= stamp <= now+5,
            "HA telemetry not fresh; refresh the entity and try again")

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def fetch_ha_state(entity, url, *, timeout=15):
    require(ENTITY.fullmatch(entity), "Invalid vacuum entity ID")
    supervisor = os.environ.get("SUPERVISOR_TOKEN")
    token = supervisor if url is None else os.environ.get("HA_TOKEN")
    base = "http://supervisor/core/api" if url is None else url.rstrip("/")
    require(bool(token), "Set SUPERVISOR_TOKEN or HA_TOKEN for an authorized HA API")
    u = urllib.parse.urlsplit(base)
    require(u.scheme in ("http", "https") and bool(u.hostname) and
            u.username is None and u.password is None and not u.query and not u.fragment,
            "Invalid HA API URL")
    require(url is None or u.scheme == "https" or u.hostname in ("localhost", "127.0.0.1"),
            "Use HTTPS for an explicitly supplied HA URL (loopback excepted)")
    payload = json.dumps({"template": STATE_TEMPLATE.replace("@ENTITY@", entity)}).encode()
    req = urllib.request.Request(base + "/template", data=payload,
                                 headers={"Authorization": "Bearer " + token,
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=timeout) as f:
            raw = f.read(256 * 1024 + 1)
        require(len(raw) <= 256 * 1024, "HA state exceeds limit")
        state = json.loads(raw)
    except (OSError, ValueError):
        raise ValueError("HA state request failed") from None
    require(isinstance(state, dict) and state.get("entity_id") == entity,
            "Unexpected HA template response")
    return state

def check_ha(entity, mac, url):
    validate_ha_state(fetch_ha_state(entity, url), mac, time.time())

def validate_off_dock_state(state, mac, now, expected_run=None):
    """Conservative sampled eligibility, not a physical motion interlock."""
    require(isinstance(state, dict) and isinstance(state.get("attributes"), dict),
            "Invalid HA response")
    a = state["attributes"]
    require(state.get("state") == "idle" and a.get("charging") == "off",
            "Off-dock capture requires idle robot, not charging")
    require(a.get("firmware") == "3.5.3_0017" and a.get("has_map") == "on",
            "Reference firmware or map presence not confirmed")
    verify_binding(state, mac)
    require(type(a.get("error_code")) in (int,float) and a["error_code"] == 0 and
            a.get("map_conflict") is not True, "Robot error or map conflict")
    changed = state.get("last_changed")
    require(isinstance(changed,str) and 0 < len(changed) <= 64,
            "Missing HA activity transition marker")
    require(expected_run is None or changed == expected_run,
            "Robot activity changed during off-dock capture")
    sampled = a.get("sampled_at")
    require(type(sampled) in (int,float) and now-45 <= sampled <= now+2,
            "HA telemetry not fresh")
    return changed, sampled

def wait_off_dock_report(get_state, mac, run, after, *, wall=time.time,
                         mono=time.monotonic, sleep=time.sleep):
    """Require a new HA sample after each read; no forced device RPC."""
    deadline=mono()+45
    while mono() <= deadline:
        _, sampled=validate_off_dock_state(get_state(),mac,wall(),run)
        if sampled > after and mono() <= deadline:
            return sampled
        delay=min(3,max(0,deadline-mono()))
        if delay<=0:
            break
        sleep(delay)
    raise ValueError("No new idle HA report after native read")

def read_off_dock_pair(args, mac, get_state, *, wall=time.time,
                       mono=time.monotonic, sleep=time.sleep):
    """Two consistent native reads, with fresh idle samples bracketing each."""
    run,_=validate_off_dock_state(get_state(),mac,wall())
    first=read_ssh(args,mac)
    after_first=wall()
    wait_off_dock_report(get_state,mac,run,after_first,wall=wall,mono=mono,sleep=sleep)
    second=read_ssh(args,mac)
    after_second=wall()
    require(after_second>=after_first,"Local clock moved backwards")
    wait_off_dock_report(get_state,mac,run,after_second,wall=wall,mono=mono,sleep=sleep)
    confirm_same(first,second)
    return first,second

def key_path(path, private=False):
    p = path.expanduser().absolute()
    require(p.is_file() and not p.is_symlink(), "Missing or unexpected SSH file")
    if private:
        require(stat.S_IMODE(p.stat().st_mode) & 0o077 == 0, "Private key permissions must be restricted")
    return p

def ssh_args(host, port, key, known, legacy):
    try:
        require(ipaddress.ip_address(host).version == 4, "Use IPv4 on the trusted LAN")
    except ValueError:
        raise ValueError("Use an explicit IPv4 address on the trusted LAN") from None
    require(1 <= port <= 65535, "Invalid SSH port")
    args = ["ssh", "-F", "/dev/null", "-T", "-p", str(port),
            "-i", str(key), "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
            "-o", "PasswordAuthentication=no", "-o", "KbdInteractiveAuthentication=no",
            "-o", "StrictHostKeyChecking=yes", "-o", "UserKnownHostsFile=" + str(known),
            "-o", "GlobalKnownHostsFile=/dev/null", "-o", "ConnectTimeout=8"]
    if legacy:
        args += ["-o", "HostKeyAlgorithms=+ssh-rsa",
                 "-o", "PubkeyAcceptedAlgorithms=+ssh-rsa", "-o", "MACs=+hmac-sha1"]
    return args + ["root@" + host, "sh -s"]

def run_ssh_readonly(args, script, *, max_stream, timeout):
    """Bounded transport for fixed, locally generated read-only shell scripts."""
    require(type(script) is bytes and 0 < len(script) <= 4096,
            "Unexpected SSH script size")
    require(type(max_stream) is int and 0 < max_stream <= MAX_STREAM and 0 < timeout <= 120,
            "Unexpected SSH transport limits")
    deadline = time.monotonic() + timeout
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as proc:
        try:
            proc.stdin.write(script)
            proc.stdin.close()
            data = bytearray()
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                while True:
                    remain = deadline - time.monotonic()
                    require(remain > 0 and selector.select(remain), "SSH capture timed out")
                    chunk = os.read(proc.stdout.fileno(), min(65536, max_stream + 1 - len(data)))
                    if not chunk:
                        break
                    data.extend(chunk)
                    require(len(data) <= max_stream, "SSH capture exceeds size limit")
            require(proc.wait(timeout=max(0.1, deadline-time.monotonic())) == 0,
                    "Read-only SSH capture failed")
            return bytes(data)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()

def read_ssh(args, mac):
    require(MAC.fullmatch(mac), "Invalid expected Wi-Fi MAC")
    script = REMOTE.replace("@MAC@", mac.lower()).encode("ascii")
    return parse_capture(run_ssh_readonly(args, script, max_stream=MAX_STREAM, timeout=120))


def save_archive(output, first, second, label, device_mac=None, *, capture_mode=None):
    confirm_same(first, second)
    require(re.fullmatch(r"[A-Za-z0-9_-]{1,40}", label), "Use a simple floor label")
    require(output.suffix == ".zip", "Output must be a new .zip file")
    parent = output.parent
    require(parent.is_dir() and not parent.is_symlink() and
            stat.S_IMODE(parent.stat().st_mode) & 0o077 == 0,
            "Use an existing private output directory (chmod 700)")
    require(not output.exists() and not output.is_symlink(), "Output already exists")
    manifest = {
        "format": "viomi-native-diagnostic-v1", "firmware": "3.5.3_0017",
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "floor_label_user_supplied": label, "matching_read_passes": 2,
        "boot_id": first[0], "restore_verified": False, "structure_verified": False,
        "files": {name: {"bytes": len(data), "sha256": sha(data)}
                  for name, data in sorted(first[1].items())},
    }
    if device_mac is not None:
        require(isinstance(device_mac, str) and MAC.fullmatch(device_mac), "Invalid capture MAC")
        manifest["device_mac"] = device_mac.lower()
    if capture_mode is not None:
        require(capture_mode == "stationary_off_dock", "Unknown capture mode")
        manifest["capture_mode"] = capture_mode
    # Publish a complete private file atomically and refuse overwrite.
    fd, tmp = tempfile.mkstemp(prefix=".viomi-native-", dir=parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as z:
                z.writestr("manifest.json", json.dumps(manifest, indent=2) + "\n")
                for name, data in sorted(first[1].items()):
                    z.writestr("files/" + name, data)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(tmp, output)
    finally:
        os.unlink(tmp)
    return manifest

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--host", required=True, help="Robot IPv4 address")
    p.add_argument("--mac", required=True, help="Expected Wi-Fi MAC verified by the owner")
    p.add_argument("--port", type=int, default=22)
    p.add_argument("--key", required=True, type=Path)
    p.add_argument("--known-hosts", required=True, type=Path)
    p.add_argument("--entity", required=True, help="Vacuum entity from the new local HA component")
    p.add_argument("--ha-url", help="Explicit HA API base, e.g. https://ha.example/api; defaults to Supervisor API")
    p.add_argument("--legacy-v8", action="store_true", help="Explicit legacy SSH options for this device only")
    p.add_argument("--label", required=True, help="User-assigned floor label")
    p.add_argument("--stationary-off-dock", action="store_true",
                   help="Explicit supervised read-only capture after ordinary cleaning has finished")
    p.add_argument("--confirm-floor", help="Confirm the physical floor label and stationary safe placement")
    p.add_argument("--output", required=True, type=Path, help="New ZIP path in a private local directory")
    a = p.parse_args()
    require(MAC.fullmatch(a.mac), "Invalid expected Wi-Fi MAC")
    require(re.fullmatch(r"[A-Za-z0-9_-]{1,40}", a.label), "Invalid floor label")
    require(a.output.parent.is_dir() and not a.output.exists() and not a.output.is_symlink(),
            "Use an existing directory and a new archive path")
    require(stat.S_IMODE(a.output.parent.stat().st_mode) & 0o077 == 0 and
            not a.output.parent.is_symlink(), "Use a private output directory (0700)")
    require((a.stationary_off_dock and a.confirm_floor == a.label) or
            (not a.stationary_off_dock and a.confirm_floor is None),
            "Off-dock capture requires --confirm-floor matching --label")
    args = ssh_args(a.host, a.port, key_path(a.key, True), key_path(a.known_hosts), a.legacy_v8)
    if a.stationary_off_dock:
        first,second=read_off_dock_pair(args,a.mac,
            lambda:fetch_ha_state(a.entity,a.ha_url,timeout=5))
    else:
        check_ha(a.entity, a.mac, a.ha_url)
        first = read_ssh(args, a.mac)
        check_ha(a.entity, a.mac, a.ha_url)
        second = read_ssh(args, a.mac)
        check_ha(a.entity, a.mac, a.ha_url)
    m = save_archive(a.output, first, second, a.label, device_mac=a.mac,
                     capture_mode="stationary_off_dock" if a.stationary_off_dock else None)
    print("PASS: two matching reads; %d native files saved privately" % len(m["files"]))
    print("Diagnostic archive only; native structure and restore NOT validated.")

if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError, tarfile.TarError) as err:
        # Never output remote payloads, secrets, or full HA states.
        print("ERROR: " + (str(err) if isinstance(err, ValueError) else "Local or capture operation failed"), file=sys.stderr)
        sys.exit(1)
