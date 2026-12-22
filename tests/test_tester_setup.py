"""Fresh HA trees + simulated HA WebSocket responses. No device I/O."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import install
import panels


def entities(vacuum="vacuum.renamed", entry="a"):
    names = {k: "sensor" for keys in panels.GROUPS.values() for k in keys}
    names.update(panels.REQUIRED)
    names[""] = "vacuum"
    return [dict(entity_id=(domain + "." + entry + "_" + key if key else vacuum),
                 unique_id="unit" + entry + ("_" + key if key else ""),
                 platform=panels.DOMAIN, config_entry_id=entry, device_id=entry,
                 disabled_by=None) for key, domain in names.items()]


class MockHA:
    def __init__(self):
        self.rows = entities()
        self.modules = []
        self.boards = [{"url_path": "my-overview", "id": "untouched"}]
        self.writes = []
        self.config = None
        self.fail = None
        self.mode = "storage"

    def __call__(self, cmd, **p):
        if cmd == "config/entity_registry/list":
            return self.rows
        if cmd == "lovelace/info":
            return {"resource_mode": self.mode}
        if cmd == "lovelace/resources/list":
            return self.modules
        if cmd == "lovelace/dashboards/list":
            return self.boards
        if cmd == "lovelace/config":
            assert p["url_path"] == self.boards[-1]["url_path"]
            return self.config
        self.writes.append(cmd)
        if self.fail == cmd:
            raise panels.Rejected("rejected")
        if cmd == "lovelace/resources/create":
            self.modules.append(dict(id="new-resource", type=p["res_type"], url=p["url"]))
            return self.modules[-1]
        if cmd == "lovelace/dashboards/create":
            self.boards.append(dict(id="new-board", **p))
            return self.boards[-1]
        if cmd == "lovelace/config/save":
            assert p["url_path"] == self.boards[-1]["url_path"]
            self.config = p["config"]
            return None
        if cmd == "lovelace/dashboards/delete":
            assert p == {"dashboard_id": "new-board"}
            self.boards.pop()
            return None
        if cmd == "lovelace/resources/delete":
            assert p == {"resource_id": "new-resource"}
            self.modules.pop()
            return None
        raise AssertionError(cmd)


class Setup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "configuration.yaml").write_text("default_config:\n")
        self.ha = MockHA()

    def test_first_run_and_idempotence(self):
        plan = install.install(self.root)
        self.assertEqual(len(list(self.root.iterdir())), 1)
        self.assertIn(install.CARD, plan)
        self.assertIn(install.COMPONENT + "/manifest.json", plan)
        self.assertEqual(install.install(self.root, True), plan)
        self.assertEqual(install.install(self.root, True), [])
        self.assertEqual([x.name for x in (self.root / "www").iterdir()],
                         ["viomi-native-map-card.js"])
        self.assertEqual((self.root / "configuration.yaml").read_text(), "default_config:\n")

    def test_legacy_and_conflict(self):
        legacy = self.root / "custom_components/xiaomi_viomi"
        legacy.mkdir(parents=True)
        with self.assertRaises(ValueError):
            install.install(self.root, True)
        legacy.rmdir()
        asset = self.root / install.CARD
        asset.parent.mkdir()
        asset.write_text("custom")
        with self.assertRaises(ValueError):
            install.install(self.root, True)
        self.assertEqual(asset.read_text(), "custom")
        self.assertFalse((self.root / install.COMPONENT).exists())

    def test_link_and_rollback(self):
        (self.root / "www").symlink_to(self.root)
        with self.assertRaises(ValueError):
            install.install(self.root, True)
        (self.root / "www").unlink()
        link = install.os.link
        def fail(src, dest):
            if dest.name == "manifest.json":
                raise OSError("fixture")
            link(src, dest)
        with patch.object(install.os, "link", fail), self.assertRaises(OSError):
            install.install(self.root, True)
        self.assertEqual([p.name for p in self.root.rglob("*") if p.is_file()],
                         ["configuration.yaml"])

    def test_create_and_rerun(self):
        panels.provision(self.ha)
        self.assertFalse(self.ha.writes)
        panels.provision(self.ha, apply=True)
        board = self.ha.boards[-1]
        self.assertTrue(board["require_admin"])
        self.assertFalse(board["show_in_sidebar"])
        self.assertEqual([x["path"] for x in self.ha.config["views"]], ["robot","maps","service"])
        self.assertEqual(self.ha.config["views"][1]["cards"][0],
                         {"type":"custom:viomi-operations", "entity":"vacuum.renamed"})
        self.assertNotIn("unita", json.dumps(self.ha.config))
        for button in self.ha.config["views"][0]["cards"][1]["cards"]:
            tap = button["tap_action"]
            self.assertIn("confirmation", tap)
            self.assertEqual(tap["target"]["entity_id"], "vacuum.renamed")
        self.assertNotIn("perform-action", json.dumps(self.ha.config["views"][1:]))
        self.assertEqual(len(self.ha.writes), 3)
        self.ha.writes.clear()
        self.assertFalse(panels.provision(self.ha, apply=True)["create_dashboard"])
        self.assertFalse(self.ha.writes)
        self.ha.config["views"].append({"title":"User view"})
        with self.assertRaises(panels.Refused):
            panels.provision(self.ha, apply=True)
        self.assertFalse(self.ha.writes)

    def test_reject_foreign_or_missing(self):
        for case in ("disabled", "foreign", "yaml", "missing", "module", "wrong_device"):
            h = MockHA()
            if case == "disabled":
                h.rows[-1]["disabled_by"] = "user"
            elif case == "foreign":
                h.rows[-1]["platform"] = "xiaomi_viomi"
            elif case == "yaml":
                h.mode = "yaml"
            elif case == "missing":
                h.rows.pop(-2)
            elif case == "module":
                h.modules.append({"url": panels.URL.split("?")[0], "type":"js"})
            else:
                h.rows[-2]["device_id"] = "other"
            with self.assertRaises(panels.Refused, msg=case):
                panels.provision(h, apply=True)
            self.assertFalse(h.writes)

    def test_multiple_vacuums(self):
        self.ha.rows.extend(entities("vacuum.second", "b"))
        with self.assertRaises(panels.Refused):
            panels.provision(self.ha, apply=True)
        panels.provision(self.ha, path="viomi-second", vacuum="vacuum.second", apply=True)
        self.assertNotIn("sensor.a_", json.dumps(self.ha.config))
        self.assertIn("image.b_native_archive", json.dumps(self.ha.config))

    def test_rollback_new_only(self):
        self.ha.fail = "lovelace/config/save"
        with self.assertRaises(panels.Rejected):
            panels.provision(self.ha, apply=True)
        self.assertEqual(len(self.ha.boards), 1)
        self.assertFalse(self.ha.modules)
        self.ha.modules.append(dict(id="keep", url=panels.URL, type="module"))
        with self.assertRaises(panels.Rejected):
            panels.provision(self.ha, apply=True)
        self.assertEqual(self.ha.modules[0]["id"], "keep")

    def test_auth_and_endpoint(self):
        self.assertEqual(panels.endpoint("http://127.0.0.1:8123"),
                         "ws://127.0.0.1:8123/api/websocket")
        for value in ("http://example.org", "https://x@y", "https://ha.example/api"):
            with self.assertRaises(panels.Refused):
                panels.endpoint(value)
        class Socket:
            responses = iter([{"type":"auth_required"}, {"type":"auth_ok"},
                              {"id":1, "type":"result", "success":True, "result":[]},
                              {"id":2, "type":"result", "success":False, "error":{"code":"denied"}}])
            def recv(self, timeout):
                return json.dumps(next(self.responses))
            def send(self, raw):
                msg = json.loads(raw)
                assert ("access_token" in msg) == (msg["type"] == "auth")
        call = panels.session(Socket(), "synthetic")
        self.assertEqual(call("config/entity_registry/list"), [])
        with self.assertRaises(panels.Rejected):
            call("lovelace/resources/list")
