"""Runtime import and polling-contract smoke test using installed HA libraries.

Run in a separate supported HA Python environment. No live network calls.
"""
import asyncio
import importlib
import json
from pathlib import Path
from types import SimpleNamespace
import unittest

from homeassistant.components.vacuum import VacuumEntityFeature
from homeassistant.const import CONF_HOST, CONF_TOKEN
from homeassistant.exceptions import HomeAssistantError

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "custom_components.viomi_v8_local"
component = importlib.import_module(PACKAGE)
coordinator = importlib.import_module(PACKAGE+".coordinator")
vacuum = importlib.import_module(PACKAGE+".vacuum")
flow = importlib.import_module(PACKAGE+".config_flow")

class RuntimeSmoke(unittest.TestCase):
    def test_domain_and_controls(self):
        manifest = json.loads((ROOT/"custom_components/viomi_v8_local/manifest.json").read_text())
        self.assertEqual(manifest["domain"], component.DOMAIN)
        self.assertTrue(manifest["config_flow"])
        fake = SimpleNamespace(uid="fixture", device_info={"identifiers": {(component.DOMAIN, "fixture")}},
                               last_update_success=True, data={"activity":"docked","fan_speed":"Standard"})
        entity = vacuum.ViomiVacuumEntity(fake, SimpleNamespace(title="Fixture", data={}))
        # HA 2026.12 converts class-level _attr_* fields to descriptors.
        # Test the public entity API on an instance instead of a class descriptor.
        flags = entity.supported_features
        self.assertEqual(entity.activity.value, "docked")
        self.assertEqual(entity.fan_speed, "Standard")
        self.assertTrue(entity.available)
        self.assertTrue(flags & VacuumEntityFeature.START)
        self.assertFalse(flags & VacuumEntityFeature.SEND_COMMAND)
        self.assertTrue(callable(component.async_setup_entry))
        self.assertTrue(callable(component.async_unload_entry))

    def test_config_schema(self):
        value = flow.SCHEMA({CONF_HOST:"192.0.2.10", CONF_TOKEN:"ab"*16})
        self.assertEqual(value[CONF_TOKEN], "ab"*16)
        with self.assertRaises(Exception):
            flow.SCHEMA({CONF_HOST:"192.0.2.10", CONF_TOKEN:"invalid"})

    def test_reference_poll_and_stale_pose(self):
        class Robot:
            def __init__(self): self.calls=[]; self.state=3; self.pose=True
            def send(self, command, args, retry_count=1):
                self.calls.append((command,args))
                if command == "get_consumables": return [10,20,30,15]
                self.assert_prop(command,args)
                return [{"run_state": self.state, "err_state":0, "battary_life":90,
                         "s_time":5, "s_area":3, "suction_grade":1, "sw_info":"3.5.3_0017",
                         "has_map":1, "is_charge":0}.get(args[0])]
            def assert_prop(self,command,args):
                if command!="get_prop" or len(args)!=1: raise AssertionError("Unexpected RPC")
            def dnd_status(self): return SimpleNamespace(enabled=False,start="22:00",end="08:00")
            def get_current_position(self):
                return SimpleNamespace(pos_x=1,pos_y=2,phi=0.5) if self.pose else None
        fake = SimpleNamespace(device=Robot(), slow_at=-1e20, slow={}, mac="02:00:00:00:00:01")
        result = coordinator.ViomiCoordinator._poll(fake)
        self.assertEqual(result["firmware"],"3.5.3_0017")
        self.assertEqual(result["position_x"],1)
        self.assertEqual(result["map_support"],"legacy_single_map")
        fake.device.pose=False
        result = coordinator.ViomiCoordinator._poll(fake)
        self.assertIsNone(result["position_x"])
        self.assertIsNone(result["position_sampled_at"])
        self.assertFalse(any(c in ("get_map","set_map","set_wall") for c,_ in fake.device.calls))

if __name__ == "__main__":
    unittest.main()
