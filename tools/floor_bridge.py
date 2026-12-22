#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Single-device Linux companion. No network listener, timers or MiIO secrets."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import secrets
import socket
import time

if __package__:
    from . import floor_transfer as transfer, native_room_overlay as overlay
else:
    import floor_transfer as transfer, native_room_overlay as overlay

plan, capture, require = transfer.plan, transfer.capture, transfer.require


def rooms(files):
    report, _, _ = overlay.inspect(files)
    ids = [row["room_id"] for row in report["rooms"]]
    require(0 < len(ids) <= 64 and len(set(ids)) == len(ids)
            and all(type(n) is int and 1 <= n <= 255 for n in ids), "Unsupported room IDs")
    return ids


class Bridge:
    def __init__(self, config, tx, host, dock, allow_transfer):
        self.config, self.tx, self.host = config, tx, host
        self.dock = plan.floors.slot_name(dock)
        self.allow_transfer = allow_transfer
        self.ticket = None

    def inspect(self):
        slots = {name: plan.slot_candidate(self.config, self.tx.mac, name)
                 for name in plan.floors.list_slots(self.config, self.tx.mac)}
        require(self.dock in slots, "Missing dock archive")
        samples = self.tx.sample()
        boot, live = samples[0]
        active = [k for k, v in slots.items() if v[1] == live]
        require(len(active) == 1, "Live files must exactly match a unique saved floor")
        ids = rooms(live)
        key = active[0]
        proof = (boot, key, {n: v[3] for n, v in slots.items()})
        return samples, slots, ids, proof

    def handle(self, request, confirm):
        tx = self.tx
        require(not tx.pending.exists() and not tx.pending.is_symlink(), "Recovery required")
        require(request["host"] == self.host and request["mac"] == tx.mac, "Wrong device")
        action = request["action"]
        ticket, self.ticket = self.ticket, None
        if action != "inspect":
            require(action in ("clean", "switch") and ticket and request["confirmed"] is True
                    and ticket[0] == request["ticket"] and ticket[1] == request["user"]
                    and time.monotonic() <= ticket[2], "Invalid approval")
        samples, slots, ids, proof = self.inspect()
        boot, active, _ = proof
        if action == "inspect":
            token = secrets.token_hex(24)
            self.ticket = (token, request["user"], time.monotonic()+120, proof)
            return dict(active=active, dock=self.dock, rooms=ids, ticket=token,
                        map_id=slots[active][2]["map_id"],
                        targets=[n for n in slots if self.allow_transfer and n != active])
        require(ticket[3] == proof and request["active"] == active, "Map or boot changed")
        target = request["floor"]
        if action == "clean":
            chosen = request["rooms"]
            require(target == active and isinstance(chosen, list) and 1 <= len(chosen) <= len(ids)
                    and all(type(r) is int and r in ids for r in chosen)
                    and len(set(chosen)) == len(chosen), "Invalid room selection")
            require(time.monotonic() <= ticket[2], "Expired")
            return dict(approved=chosen, docked=active == self.dock)
        require(self.allow_transfer and target in slots and target != active and not request["rooms"],
                "Transfer disabled or invalid target")
        _, source, sd, _ = slots[active]
        manifest, dest, td, _ = slots[target]
        rooms(dest)
        steps = plan.make_plan(source, dest, sd, td)
        states = plan.states_for(source, dest, steps)
        _, payload = transfer.transaction(tx.mac, boot, states, 0, len(steps))
        tx.run(transfer.identity(tx.mac, boot) + transfer.space(len(payload)))
        hints = tx.verify(boot, source, "normal")
        require(time.monotonic() <= ticket[2], "Expired")
        confirm("before", target == self.dock)
        tx.record(samples, (manifest["boot_id"], dest), hints, active, target)
        result = tx.complete("target", initial=True)
        confirm("after", target == self.dock)
        tx.close()
        return dict(switched=result)


def respond(conn, bridge):
    conn.settimeout(20)
    with conn.makefile("rb") as stream:
        def read():
            raw = stream.readline(4097)
            require(raw.endswith(b"\n") and len(raw) <= 4096, "Invalid request")
            return json.loads(raw)
        def send(value):
            conn.sendall(json.dumps(value).encode()+b"\n")
        def confirm(phase, docked):
            challenge = secrets.token_hex(16)
            send(dict(phase=phase, docked=docked, challenge=challenge))
            require(read() == {"accept": challenge}, "Missing fresh status")
        try:
            send(bridge.handle(read(), confirm))
        except Exception as exc:
            print("Request failed:", type(exc).__name__, str(exc)[:180], flush=True)
            send({"error": "pending" if bridge.tx.pending.exists() else "refused"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config-dir", type=Path, default=Path("/config"))
    for name in ("host", "mac", "dock"):
        parser.add_argument("--"+name, required=True)
    for name in ("key", "known-hosts"):
        parser.add_argument("--"+name, type=Path, required=True)
    parser.add_argument("--port", type=int, default=22)
    parser.add_argument("--legacy", action="store_true")
    parser.add_argument("--allow-transfer", action="store_true")
    parser.add_argument("--recover", choices=("source", "target"))
    args = parser.parse_args()
    os.umask(0o077)
    mac = plan.preview.normalize_mac(args.mac)
    ssh = capture.ssh_args(args.host, args.port, capture.key_path(args.key, private=True),
                           capture.key_path(args.known_hosts), args.legacy)
    parent = args.config_dir / "viomi-ops"
    root = parent / mac.replace(":", "")
    for path in (parent, root):
        plan.preview.private_directory(path, create=True)
    tx = transfer.Transfer(root, mac, ssh)
    bridge = Bridge(args.config_dir, tx, args.host, args.dock, args.allow_transfer)
    sock = root / "bridge.sock"
    with (root/"lock").open("a") as lock, socket.socket(socket.AF_UNIX) as server:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.recover:
            require(args.allow_transfer, "Recovery requires --allow-transfer")
            data, _ = tx.journal()
            floor = data[args.recover+"_name"]
            require(input("Verify stationary robot on "+floor+", power and no update. Type "+floor+": ") == floor,
                    "Cancelled")
            tx.complete(args.recover)
            require(input("Check robot, charging state and location. Type VERIFIED: ") == "VERIFIED",
                    "Journal retained")
            tx.close()
            return
        if sock.is_socket() and not sock.is_symlink():
            sock.unlink()
        server.bind(str(sock))
        sock.chmod(0o600)
        server.listen(1)
        print("Viomi bridge ready. Transfer enabled:", args.allow_transfer, flush=True)
        while True:
            conn, _ = server.accept()
            with conn:
                try:
                    respond(conn, bridge)
                except OSError:
                    print("Client disconnected. Check pending journal.", flush=True)


if __name__ == "__main__":
    main()
