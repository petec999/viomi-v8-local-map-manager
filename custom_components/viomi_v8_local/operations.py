# SPDX-License-Identifier: Apache-2.0
"""Local companion protocol. All blocking I/O runs under the coordinator lock."""
import json
import os
import socket
import stat


class Refused(Exception):
    pass


def check(ok, message="Unexpected bridge response"):
    if not ok:
        raise Refused(message)


def pending(root):
    # Fail closed on permissions errors as well as an interrupted transfer.
    try:
        (root/"pending.json").lstat()
    except FileNotFoundError:
        return False
    return True


def status(device, mac, docked, read_props, clean=False):
    info = device.info()
    check(info.model == "viomi.vacuum.v8" and info.mac_address.lower().replace("-", ":") == mac,
          "Robot identity mismatch")
    keys = ("sw_info", "remember_map", "has_map", "battary_life", "is_mop", "mop_type",
            "repeat_state", "err_state", "is_charge", "run_state")
    props = read_props(device, keys)
    check(props["sw_info"] == "3.5.3_0017" and all(type(props[k]) is int for k in keys[1:])
          and props["remember_map"] == props["has_map"] == 1
          and props["err_state"] in (0, 2103, 2105) and 30 <= props["battary_life"] <= 100,
          "Check firmware, saved map, battery and errors")
    check(type(docked) is bool and
          ((props["run_state"] == 5 and props["is_charge"] == 0) if docked else
           (props["run_state"] in (0, 1, 2) and props["is_charge"] == 1)),
          "Wrong dock or idle state for this floor")
    if clean:
        check(props["is_mop"] == props["mop_type"] == props["repeat_state"] == 0,
              "Select vacuum only, remove mop and disable repeat")


def operate(coord, request, read_props):
    root, device = coord.ops_root, coord.device
    check(not pending(root), "Pending transfer. Check the bridge journal")
    path = root/"bridge.sock"
    try:
        for directory in (root.parent, root):
            mode = directory.lstat().st_mode
            check(stat.S_ISDIR(mode) and mode & 0o077 == 0, "Unsafe bridge directory")
        metadata = path.lstat()
        check(stat.S_ISSOCK(metadata.st_mode) and not metadata.st_mode & 0o077
              and metadata.st_uid == os.geteuid(), "Invalid bridge socket")
    except FileNotFoundError:
        raise Refused("Start the optional local floor bridge first") from None
    action = request["action"]
    check(action in ("inspect", "switch", "clean"), "Unknown action")
    if action != "inspect":
        check(request.get("confirmed") is True and request.get("ticket"), "Confirm location first")
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(5)
        conn.connect(str(path))
        conn.settimeout(600)
        with conn.makefile("rb") as stream:
            def send(obj):
                conn.sendall(json.dumps(obj).encode()+b"\n")
            def receive():
                raw = stream.readline(4097)
                check(len(raw) <= 4096 and raw.endswith(b"\n"), "Check bridge and pending journal")
                reply = json.loads(raw)
                check("error" not in reply, "Request refused. Check bridge log and pending journal")
                return reply
            send(dict(request, mac=coord.mac, host=coord.ops_host))
            if action == "switch":
                for phase in ("before", "after"):
                    reply = receive()
                    check(reply["phase"] == phase)
                    if phase == "before":
                        docked = reply["docked"]
                    check(reply["docked"] is docked)
                    status(device, coord.mac, docked, read_props)
                    send({"accept": reply["challenge"]})
                check(receive()["switched"] == request["floor"])
                return {"switched": request["floor"]}
            reply = receive()
            if action == "inspect":
                return reply
            ids = request["rooms"]
            check(isinstance(ids, list) and 1 <= len(ids) <= 64 and
                  all(type(i) is int and 1 <= i <= 255 for i in ids) and len(ids) == len(set(ids))
                  and ids == reply["approved"] and request["active"] == request["floor"])
            status(device, coord.mac, reply["docked"], read_props, clean=True)
            check(not pending(root))
            try:
                ack = device.send("set_mode_withroom", [0, 1, len(ids), *ids], retry_count=1)
            except Exception:
                ack = None
            check(ack in (["ok"], "ok"), "Unknown start result. Check robot before any retry")
            return {"acknowledged": ids}
