"""Public beta bundle and panel contract, without a Home Assistant dependency."""
import json
from pathlib import Path
import struct
import unittest

import build_candidate
import panels
from test_tester_setup import entities

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT/"custom_components"/panels.DOMAIN


class MarketplaceTests(unittest.TestCase):
    def test_self_contained_bundle(self):
        hacs = json.loads((ROOT/"hacs.json").read_bytes())
        manifest = json.loads((APP/"manifest.json").read_bytes())
        self.assertEqual(hacs["homeassistant"], "2026.12.0")
        self.assertEqual(hacs["name"], manifest["name"])
        self.assertEqual(manifest["version"], build_candidate.VERSION)
        self.assertEqual(manifest["domain"], panels.DOMAIN)
        self.assertEqual([p.name for p in APP.parent.glob("*/manifest.json")], ["manifest.json"])
        self.assertTrue({"frontend","lovelace","http","websocket_api"} <= set(manifest["dependencies"]))
        for p in APP.rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts:
                self.assertIn(p.relative_to(ROOT).as_posix(), build_candidate.FILES)
        for size, name in [(256, "icon.png"), (512, "icon@2x.png")]:
            data = (APP/"brand"/name).read_bytes()
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(struct.unpack(">II", data[16:24]), (size, size))
        asset = "www/viomi-native-map-card.js"
        self.assertEqual((APP/asset).read_bytes(), (ROOT/asset).read_bytes())
        self.assertIn(manifest["version"], (APP/"dashboard.py").read_text())
        for lang in ("en", "pl"):
            fields = json.loads((APP/f"translations/{lang}.json").read_bytes())["config"]["step"]["user"]["data"]
            self.assertTrue({"auto_dashboard", "sidebar", "token", "host"} <= fields.keys())

    def test_missing_registry_device_cannot_pair_anonymous_entities(self):
        rows = entities("vacuum.beta")
        for row in rows:
            row.pop("device_id")
        with self.assertRaises(panels.Refused):
            panels.discover(rows)

    def test_panel_bound_to_one_device(self):
        rows = entities("vacuum.beta")
        config = panels.dashboard(panels.discover(rows))
        self.assertEqual([v["path"] for v in config["views"]], ["robot","maps","service"])
        self.assertEqual(config["views"][1]["cards"][0]["entity"], "vacuum.beta")
        for text in ("unita", "token", "/config/", "ssh", "192.168."):
            self.assertNotIn(text, json.dumps(config))
        with self.assertRaises(panels.Refused):
            panels.discover(rows+entities("vacuum.other","b"))
