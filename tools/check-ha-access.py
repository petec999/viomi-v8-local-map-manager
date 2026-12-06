#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Read-only check of the owner's Viomi V8 SSH access from HA/Linux.

No robot or HA changes. A private MiIO token is read/displayed only on explicit
request in an interactive terminal after verifying the host key and device MAC.
"""
import argparse
import ipaddress
from pathlib import Path
import re
import stat
import subprocess
import sys

MAC_RE = re.compile(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", re.I)
HOST_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?")
TOKEN_RE = re.compile(rb"[0-9a-fA-F]{32}")

def require(ok, message):
    if not ok:
        raise ValueError(message)

def token_hex(raw):
    """Match the stock 0017 token encodings; preserve significant bytes."""
    if TOKEN_RE.fullmatch(raw.strip()):
        value = raw.strip().decode("ascii").lower()
    elif len(raw) == 16:
        value = raw.hex()
    elif raw.endswith((b"\r\n", b"\n", b"\r")):
        line = raw[:-2] if raw.endswith(b"\r\n") else raw[:-1]
        require(len(line) == 16 and all(32 <= x <= 126 for x in line),
                "Unknown device.token format")
        value = line.hex()
    else:
        raise ValueError("Unknown device.token format")
    require(value not in ("0" * 32, "f" * 32), "Empty/default token refused")
    return value

def valid_host(host):
    try:
        # The reference installation uses IPv4; do not accept zone IDs or options.
        return ipaddress.ip_address(host).version == 4
    except ValueError:
        return bool(HOST_RE.fullmatch(host)) and ".." not in host

def private_file(path):
    path = path.expanduser().absolute()
    require(path.is_file() and not path.is_symlink(),
            "Expected an existing regular private file")
    require(stat.S_IMODE(path.stat().st_mode) & 0o077 == 0,
            "Private key must not be readable by group/others")
    return path

def host_file(path):
    path = path.expanduser().absolute()
    require(path.is_file() and not path.is_symlink(),
            "Expected an existing trusted known_hosts file")
    return path

def command(host, port, key, known, legacy, read_token):
    require(valid_host(host), "Use an IPv4 address or a DNS hostname")
    require(1 <= port <= 65535, "Invalid SSH port")
    args = ["ssh", "-F", "/dev/null", "-T", "-p", str(port),
            "-i", str(key), "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
            "-o", "PasswordAuthentication=no", "-o", "KbdInteractiveAuthentication=no",
            "-o", "StrictHostKeyChecking=yes",
            "-o", "UserKnownHostsFile=" + str(known),
            "-o", "GlobalKnownHostsFile=/dev/null", "-o", "ConnectTimeout=8"]
    if legacy:
        args += ["-o", "HostKeyAlgorithms=+ssh-rsa",
                 "-o", "PubkeyAcceptedAlgorithms=+ssh-rsa", "-o", "MACs=+hmac-sha1"]
    remote = "id -u && cat /sys/class/net/wlan0/address"
    if read_token:
        remote += " && cat /etc/miio/device.token"
    return args + ["root@" + host, remote]

def verify_reply(data, expected_mac, read_token):
    require(len(data) <= 1024, "Unexpected SSH response size")
    uid, sep, rest = data.partition(b"\n")
    require(sep and uid == b"0", "Root UID not verified")
    mac, sep, raw = rest.partition(b"\n")
    require(sep and MAC_RE.fullmatch(mac.decode("ascii", "replace")) and
            mac.decode("ascii").lower() == expected_mac.lower(), "Robot MAC mismatch")
    if read_token:
        return token_hex(raw)
    require(not raw, "Unexpected extra SSH response")
    return None

def selftest():
    fixture = b"abcdefghijklmnop"
    expected = fixture.hex()
    assert token_hex(fixture) == expected
    assert token_hex(fixture + b"\n") == expected
    assert token_hex(fixture + b"\r\n") == expected
    assert token_hex(expected.upper().encode() + b"\n") == expected
    assert token_hex(bytes(range(16))) == bytes(range(16)).hex()
    for raw in (b"", b"bad", b"0123456789abcdefg\n", b"\0"*16, b"f"*32):
        try:
            token_hex(raw)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid token accepted")
    mac = "02:00:00:00:00:01"
    reply = b"0\n" + mac.encode() + b"\n"
    assert verify_reply(reply, mac, False) is None
    assert verify_reply(reply + fixture + b"\n", mac, True) == expected
    for bad in (b"1\n" + reply[2:], reply + b"extra", b"0\n02:00:00:00:00:02\n"):
        try:
            verify_reply(bad, mac, False)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid identity accepted")
    args = command("192.0.2.10", 22, "/tmp/key", "/tmp/known", False, False)
    assert "StrictHostKeyChecking=yes" in args
    assert "/etc/miio/device.token" not in args[-1]
    assert "HostKeyAlgorithms=+ssh-rsa" not in args
    args = command("192.0.2.10", 22, "/tmp/key", "/tmp/known", True, True)
    assert "HostKeyAlgorithms=+ssh-rsa" in args and "/etc/miio/device.token" in args[-1]
    for bad in ("-oProxyCommand=bad", "x@y", "host;echo", "a..b"):
        assert not valid_host(bad)
    print("PASS: SSH identity, token encoding, explicit legacy options and read-only default")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--host")
    p.add_argument("--port", type=int, default=22)
    p.add_argument("--mac", help="Expected Wi-Fi MAC, verified locally by owner")
    p.add_argument("--key", type=Path)
    p.add_argument("--known-hosts", type=Path)
    p.add_argument("--legacy-v8", action="store_true", help="Explicit per-device legacy algorithms")
    p.add_argument("--show-miio-token", action="store_true", help="Print private token only to interactive terminal")
    a = p.parse_args()
    if a.self_test:
        selftest()
        return
    require(all((a.host, a.mac, a.key, a.known_hosts)), "Host, MAC, private key and known_hosts required")
    require(bool(MAC_RE.fullmatch(a.mac)), "Invalid expected Wi-Fi MAC")
    if a.show_miio_token:
        require(sys.stdout.isatty() and sys.stdin.isatty(),
                "Token output requires an interactive private terminal")
        print("Private token will be shown on screen. Do not copy to logs or share it.", file=sys.stderr)
        require(input("Type SHOW to proceed: ") == "SHOW", "Cancelled")
    key = private_file(a.key)
    known = host_file(a.known_hosts)
    args = command(a.host, a.port, key, known, a.legacy_v8, a.show_miio_token)
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            stdin=subprocess.DEVNULL, timeout=25, check=False)
    require(result.returncode == 0, "SSH failed; verify current address, known host key and dedicated key")
    value = verify_reply(result.stdout, a.mac, a.show_miio_token)
    print("PASS: trusted SSH host key, authorized root, matching Wi-Fi MAC; no device/HA changes")
    if value is not None:
        print("MiIO token (private): " + value)

if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as err:
        # Avoid dumping subprocess command output or credentials.
        raise SystemExit("ERROR: " + (str(err) if isinstance(err, ValueError) else "Local or SSH operation failed")) from None
