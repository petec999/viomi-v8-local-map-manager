#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Create a dedicated Viomi dashboard via HA WebSocket. Dry run unless --apply."""
import argparse
import getpass
import json
import re
import sys
import warnings
from urllib.parse import urlsplit

# Load the same view model as HA without importing the HA runtime.
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "viomi_panel_model", Path(__file__).parent / "custom_components/viomi_v8_local/panel_model.py")
_model = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_model)
DOMAIN, URL = _model.DOMAIN, _model.URL
REQUIRED, GROUPS = _model.REQUIRED, _model.GROUPS
Refused, Rejected = _model.Refused, _model.Rejected
need, discover, dashboard = _model.need, _model.discover, _model.dashboard


def provision(call, path="viomi-v8", vacuum=None, sidebar=False, apply=False):
    need(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)+", path), "Use a hyphenated dashboard path")
    ids = discover(call("config/entity_registry/list"), vacuum)
    config = dashboard(ids)
    need(call("lovelace/info").get("resource_mode") == "storage",
         "YAML resources: use the manual instructions")
    boards = call("lovelace/dashboards/list")
    existing = [b for b in boards if b.get("url_path") == path]
    if existing:
        need(len(existing) == 1 and existing[0].get("mode") == "storage"
             and existing[0].get("require_admin") is True
             and existing[0].get("show_in_sidebar") == sidebar
             and call("lovelace/config", url_path=path) == config,
             "Dashboard conflict. Keep it and choose a different --path.")
    modules = [r for r in call("lovelace/resources/list")
               if urlsplit(r["url"]).path == urlsplit(URL).path]
    need(not modules or (len(modules) == 1 and modules[0]["url"] == URL
                         and modules[0]["type"] == "module"), "Conflicting map card resource")
    plan = {"vacuum": ids["vacuum"], "open": "/" + path + "/robot",
            "create_dashboard": not existing, "register_module": not modules}
    if not apply:
        return plan
    resource = board = None
    try:
        if not modules:
            resource = call("lovelace/resources/create", res_type="module", url=URL)
        if not existing:
            board = call("lovelace/dashboards/create", url_path=path, title="Viomi V8",
                         mode="storage", icon="mdi:robot-vacuum", show_in_sidebar=sidebar,
                         require_admin=True)
            call("lovelace/config/save", url_path=path, config=config)
    except Rejected:
        # Only undo objects created here on explicit rejection. Never retry a lost response.
        if board:
            call("lovelace/dashboards/delete", dashboard_id=board["id"])
        if resource:
            call("lovelace/resources/delete", resource_id=resource["id"])
        raise
    need(call("lovelace/config", url_path=path) == config, "Dashboard readback failed")
    need(any(r["url"] == URL and r["type"] == "module"
             for r in call("lovelace/resources/list")), "Resource readback failed")
    return plan


def endpoint(base):
    u = urlsplit(base)
    need(u.hostname and not u.username and not u.password and not u.query and not u.fragment
         and u.path in ("", "/") and "@" not in u.netloc and "\\" not in base,
         "Use only the HA origin, without credentials or path")
    need(u.scheme == "https" or (u.scheme == "http" and u.hostname in
         ("127.0.0.1", "::1", "localhost")), "Use HTTPS or a loopback connection")
    return ("wss" if u.scheme == "https" else "ws") + "://" + u.netloc + "/api/websocket"


def session(ws, token):
    def receive():
        return json.loads(ws.recv(timeout=20))

    need(receive()["type"] == "auth_required", "Expected HA WebSocket")
    ws.send(json.dumps({"type": "auth", "access_token": token}))
    need(receive()["type"] == "auth_ok", "HA authentication failed")
    seq = 0

    def call(command, **params):
        nonlocal seq
        seq += 1
        ws.send(json.dumps(dict(id=seq, type=command, **params)))
        reply = receive()
        need(reply.get("id") == seq and reply["type"] == "result", "Unexpected HA response")
        if not reply["success"]:
            raise Rejected("HA rejected " + command + ": " + str(reply.get("error", {}).get("code")))
        return reply["result"]
    return call


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ha", required=True, help="HTTPS origin or http://127.0.0.1:8123")
    p.add_argument("--vacuum", help="Actual vacuum entity ID for a multi-device HA")
    p.add_argument("--path", default="viomi-v8")
    p.add_argument("--sidebar", action="store_true")
    p.add_argument("--apply", action="store_true")
    args = p.parse_args()
    try:
        from websockets.sync.client import connect
        uri = endpoint(args.ha)
        need(sys.stdin.isatty(), "Run in an interactive terminal")
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            token = getpass.getpass("Temporary HA admin access token: ").strip()
        need(token, "Empty token")
        with connect(uri, proxy=None, max_size=32 * 1024 * 1024, open_timeout=10) as ws:
            result = provision(session(ws, token), args.path, args.vacuum, args.sidebar, args.apply)
        print("Verified" if args.apply else "Plan only", json.dumps(result))
    except ImportError:
        p.error("Install websockets 16 in your local virtual environment")
    except Refused as exc:
        p.error(str(exc))
    except Exception as exc:
        p.error(f"{type(exc).__name__}. Check HA dashboards and resources before retrying.")


if __name__ == "__main__":
    main()
