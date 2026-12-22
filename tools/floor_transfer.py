# SPDX-License-Identifier: Apache-2.0
"""Explicit stock V8 transfer, separate from the offline executor."""
import io
import json
import os
import secrets
import re
import subprocess
import tarfile
import time

if __package__:
    from . import native_service_preflight as service, native_ssh_transport as transport
    from .native_transfer_executor import shell_guard
else:
    import native_service_preflight as service, native_ssh_transport as transport
    from native_transfer_executor import shell_guard

plan = service.transfer
capture = plan.capture
require = plan.require
LINK = "/etc/rc.d/S90robotManager"
MANAGER = "/" + service.MANAGER
ERRORS = (OSError, ValueError, RuntimeError, subprocess.SubprocessError)


def identity(mac, boot):
    mac = plan.preview.normalize_mac(mac)
    require(capture.BOOT.fullmatch(boot), "Bad boot ID")
    return ["set -eu", "umask 077", "cd /", "fail() { exit 31; }",
            f'[ "$(cat sys/class/net/wlan0/address)" = "{mac}" ]',
            f'[ "$(cat proc/sys/kernel/random/boot_id)" = "{boot}" ]',
            '[ -d mnt/UDISK ] && [ ! -L mnt/UDISK ]']


def space(size):
    return ["command -v cmp >/dev/null", "command -v tar >/dev/null",
            "set -- $(df -k /mnt/UDISK | tail -1)",
            f'[ "$4" -gt {size // 1024 + 4096} ]']


def transaction(mac, boot, states, start, end):
    """Only flat generated tar aliases and fixed or validated native names."""
    current, target = states[start], states[end]
    require(start != end and end in (0, len(states)-1), "Invalid endpoints")
    names = sorted(current.keys() | target.keys())
    for name in names:
        require(name in (plan.MARKER, plan.CATALOG, plan.RESUME, plan.GRID)
                or capture.SCHEME.fullmatch(name), "Unknown native file")
    stage = "mnt/UDISK/.viomi-txn-" + secrets.token_hex(12)
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for prefix, files in (("old", current), ("new", target)):
            for name, data in files.items():
                member = tarfile.TarInfo(prefix + str(names.index(name)))
                member.size, member.mode = len(data), 0o600
                tar.addfile(member, io.BytesIO(data))
    payload = out.getvalue()
    require(len(payload) <= transport.MAX_INPUT, "Oversize transfer")
    guard = shell_guard(mac, boot)
    checks = ['for d in mnt/UDISK/log mnt/UDISK/config; do',
              '  [ -d "$d" ] && [ ! -L "$d" ] || fail layout', 'done',
              'for p in mnt/UDISK/log/scheme_data.info* mnt/UDISK/log/unfinished_carto_slam.data; do',
              '  [ -e "$p" ] || [ -L "$p" ] || continue',
              '  case "$p" in ' + '|'.join('mnt/UDISK/'+n for n in current if capture.SCHEME.fullmatch(n))
              + ') ;; *) fail inventory;; esac', 'done']
    lines = identity(mac, boot) + guard + checks + space(len(payload))
    lines += [f's={stage}', 'mkdir "$s"', 'tar -xf - -C "$s"', 'sync'] + guard + checks
    for i, name in enumerate(names):
        path = "mnt/UDISK/" + name
        lines.append(f'[ ! -L {path} ]')
        if name in current:
            lines += [f'[ -f {path} ]', f'cmp -s {path} "$s/old{i}"']
        else:
            lines.append(f'[ ! -e {path} ]')
        if name in target:
            lines.append(f'[ "$(wc -c < "$s/new{i}")" -eq {len(target[name])} ]')
    direction = 1 if end > start else -1
    for i in range(start, end, direction):
        before, after = states[i], states[i+direction]
        changed = [n for n in before.keys() | after.keys() if before.get(n) != after.get(n)]
        require(len(changed) == 1 and changed[0] != plan.MARKER, "Unsafe transition")
        name = changed[0]
        path, idx = "mnt/UDISK/" + name, names.index(name)
        if name in after:
            require(after[name] == target[name], "Unexpected step")
            lines += [f'chmod 644 "$s/new{idx}"', f'mv -f "$s/new{idx}" {path}']
        else:
            require(capture.SCHEME.fullmatch(name), "Only schemes may be quarantined")
            lines.append(f'mv {path} "$s/quarantine{idx}"')
        lines.append("sync")
    lines += guard + ["echo TRANSFER_OK"]
    return ("\n".join(lines)+"\n").encode("ascii"), payload


def durable(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class Transfer:
    def __init__(self, root, mac, ssh):
        self.root, self.mac, self.ssh = root, mac, ssh
        self.pending = root / "pending.json"

    def run(self, lines):
        return transport.ssh_exchange(self.ssh, ("\n".join(lines)+"\n").encode("ascii"), b"",
                                        max_reply=16384, timeout=30).strip()

    def sample(self):
        first = capture.read_ssh(self.ssh, self.mac)
        second = capture.read_ssh(self.ssh, self.mac)
        capture.confirm_same(first, second)
        return first, second

    def verify(self, boot, files, mode, hints=None):
        desc = plan.exact_candidate({"device_mac": self.mac}, files, self.mac)
        ref = dict(mac=self.mac, map_id=desc["map_id"],
                   map_files={"mnt/UDISK/"+n: v for n, v in plan.fingerprint(files).items()})
        def observe():
            probe = service.verify_probe(service.read_probe(self.ssh, ref), ref, mode)
            require(probe["boot_id"] == boot, "Robot restarted")
            return probe
        a = observe()
        time.sleep(service.SAMPLE_GAP)
        b = observe()
        require(service.same_observation(a, b), "Service changed")
        found = {name: b["files"][name] for name in service.HINTS}
        require(hints is None or found == hints, "Configuration changed")
        return found

    def record(self, samples, dest, hints, source_name, target_name):
        # Both endpoints survive removal or replacement of a named slot.
        name = secrets.token_hex(16)
        folder = self.root / name
        folder.mkdir(mode=0o700)
        data = dict(mac=self.mac, folder=name, hints=hints, source_name=source_name,
                    target_name=target_name, boot=samples[0][0])
        for key, pair in (("source", samples), ("target", (dest, dest))):
            path = folder / (key+".zip")
            capture.save_archive(path, *pair, key, device_mac=self.mac)
            _, files, _, data[key] = plan.read_private_snapshot(path, self.mac)
            require(files == pair[0][1], "Backup mismatch")
        durable(folder)
        temp = folder / "record"
        temp.write_text(json.dumps(data))
        durable(temp)
        os.link(temp, self.pending)
        durable(self.root)

    def journal(self):
        data = json.loads(self.pending.read_bytes())
        require(data["mac"] == self.mac and re.fullmatch("[a-f0-9]{32}", data["folder"]),
                "Unexpected journal")
        folder = self.root / data["folder"]
        plan.preview.private_directory(folder)
        def load(key):
            _, files, desc, digest = plan.read_private_snapshot(folder/(key+".zip"), self.mac)
            require(digest == data[key], "Backup changed")
            return files, desc
        source, sd = load("source")
        target, td = load("target")
        return data, plan.states_for(source, target, plan.make_plan(source, target, sd, td))

    def reboot(self, old, enable):
        lines = identity(self.mac, old)
        if enable:
            lines += shell_guard(self.mac, old) + [MANAGER+" enable", f'[ -L {LINK} ]']
        else:
            lines += [MANAGER+" disable", f'[ ! -L {LINK} ] && [ ! -e {LINK} ]']
        self.run(lines + ["sync"])
        try:
            self.run(identity(self.mac, old) + ["reboot"])
        except ERRORS:
            pass  # Lost SSH is not evidence of a restart. Require a new boot below.
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            time.sleep(5)
            try:
                boot = self.run(['set -eu', f'[ "$(cat /sys/class/net/wlan0/address)" = "{self.mac}" ]',
                                 'cat /proc/sys/kernel/random/boot_id']).decode("ascii")
            except ERRORS:
                continue
            if capture.BOOT.fullmatch(boot) and boot != old:
                time.sleep(25 if enable else 5)
                return boot
        raise ValueError("No verified new boot")

    def complete(self, destination, initial=False):
        data, states = self.journal()
        require(destination in ("source", "target"), "Unknown endpoint")
        end = 0 if destination == "source" else len(states)-1
        hints = data["hints"]
        (boot, current), _ = self.sample()
        index = plan.classify_state(current, states)
        if initial:
            require(boot == data["boot"] and index == 0 and end, "Source changed")
        enabled = self.run(identity(self.mac, boot) + [f'if [ -L {LINK} ]; then echo on; else echo off; fi'])
        require(enabled in (b"on", b"off"), "Unknown autostart")
        if enabled == b"on":
            require(index in (0, len(states)-1), "Service enabled on partial image")
            if not initial:
                self.verify(boot, current, "normal", hints)
            if index != end:
                boot = self.reboot(boot, False)
        elif not initial and boot == data["boot"]:
            # Lost power/SSH between disable and the maintenance restart.
            require(index == 0, "Unexpected partial transfer")
            boot = self.reboot(boot, False)
        else:
            require(not initial, "Autostart changed")
        if enabled == b"off" or index != end:
            (observed, files), _ = self.sample()
            require(observed == boot and files == current, "Maintenance bytes changed")
            if index in (0, len(states)-1):
                self.verify(boot, files, "maintenance", hints)
            else:
                self.run(identity(self.mac, boot) + shell_guard(self.mac, boot))
                time.sleep(service.SAMPLE_GAP)
                self.run(identity(self.mac, boot) + shell_guard(self.mac, boot))
            stage = None
            if index != end:
                script, payload = transaction(self.mac, boot, states, index, end)
                stage = re.search(rb"^s=(mnt/UDISK/\.viomi-txn-[0-9a-f]{24})$", script, re.M)[1].decode()
                reply = transport.ssh_exchange(self.ssh, script, payload, max_reply=16384, timeout=120)
                require(reply.strip() == b"TRANSFER_OK", "Unknown transfer outcome")
            require(self.sample()[0] == (boot, states[end]), "Readback failed")
            self.verify(boot, states[end], "maintenance", hints)
            if stage:
                # The verified local rollback pair remains private on the controller.
                # Remove only generated aliases from this successful transfer.
                cleanup = identity(self.mac, boot) + shell_guard(self.mac, boot)
                cleanup += [f'[ -d {stage} ] && [ ! -L {stage} ]']
                for i in range(len(current.keys() | states[end].keys())):
                    cleanup.append(f'rm -f {stage}/old{i} {stage}/new{i} {stage}/quarantine{i}')
                self.run(cleanup + [f'rmdir {stage}', "sync"])
            boot = self.reboot(boot, True)
        self.verify(boot, states[end], "normal", hints)
        require(self.sample()[0] == (boot, states[end]), "Final map mismatch")
        return data[destination+"_name"]

    def close(self):
        data, _ = self.journal()
        os.rename(self.pending, self.root/data["folder"]/"verified.json")
        durable(self.root)
