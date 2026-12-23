"""Runtime import and polling-contract smoke test using installed HA libraries.

Run in a separate supported HA Python environment. No live network calls.
"""
import asyncio
import importlib
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from datetime import datetime, timezone
import tempfile

from homeassistant.components.vacuum import VacuumEntityFeature
from homeassistant.const import CONF_HOST, CONF_TOKEN
from homeassistant.exceptions import HomeAssistantError

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "custom_components.viomi_v8_local"
component = importlib.import_module(PACKAGE)
coordinator = importlib.import_module(PACKAGE+".coordinator")
vacuum = importlib.import_module(PACKAGE+".vacuum")
flow = importlib.import_module(PACKAGE+".config_flow")
image = importlib.import_module(PACKAGE+".image")
preview = importlib.import_module(PACKAGE+".native_preview")

class RuntimeSmoke(unittest.TestCase):
    def test_private_registry_snapshot(self):
        from jinja2.sandbox import ImmutableSandboxedEnvironment
        from tools.native_capture import STATE_TEMPLATE, verify_binding

        eid = "vacuum.test"
        mac = "02:00:00:00:00:01"
        robot = SimpleNamespace(entity_id=eid, state="docked", attributes={"charging": "on"},
                                last_changed=datetime.now(timezone.utc))
        env = ImmutableSandboxedEnvironment()
        env.filters["to_json"] = json.dumps
        template = env.from_string(STATE_TEMPLATE.replace("@ENTITY@", eid))
        result = json.loads(template.render(
            states={eid: robot}, config_entry_id=lambda entity: "test",
            config_entry_attr=lambda entry, key: component.DOMAIN,
            device_attr=lambda entity, key: {("other", "ignored"), (component.DOMAIN, mac)},
        ))
        self.assertEqual(result["entity_id"], eid)
        self.assertEqual(result["attributes"], robot.attributes)
        verify_binding(result, mac)

    def test_domain_and_controls(self):
        manifest = json.loads((ROOT/"custom_components/viomi_v8_local/manifest.json").read_text())
        self.assertEqual(manifest["domain"], component.DOMAIN)
        self.assertTrue(manifest["config_flow"])
        fake = SimpleNamespace(uid="fixture", device_info={"identifiers": {(component.DOMAIN, "fixture")}},
                               last_update_success=True, data={"activity":"docked","fan_speed":"Standard"})
        entity = vacuum.ViomiVacuumEntity(fake, SimpleNamespace(title="Fixture", data={}))
        fake.data["device_mac"] = "02:00:00:00:00:01"
        self.assertNotIn("device_mac", entity.extra_state_attributes)
        self.assertNotIn(fake.data["device_mac"], json.dumps(entity.extra_state_attributes))
        self.assertEqual(entity.extra_state_attributes["status"], "docked")
        self.assertEqual(entity.unique_id, fake.uid)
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
        self.assertEqual(result["position_source"],"get_curpos")
        self.assertEqual(result["position_poll_interval"],15)
        self.assertEqual(result["map_support"],"legacy_single_map")
        self.assertNotIn("device_mac", result)
        self.assertNotIn(fake.mac, json.dumps(result))
        fake.device.pose=False
        result = coordinator.ViomiCoordinator._poll(fake)
        self.assertIsNone(result["position_x"])
        self.assertIsNone(result["position_sampled_at"])
        self.assertIsNone(result["position_source"])
        self.assertFalse(any(c in ("get_map","set_map","set_wall") for c,_ in fake.device.calls))


class ImageRuntimeSmoke(unittest.IsolatedAsyncioTestCase):
    async def test_native_image_entity_available_and_invalidated(self):
        mac = "02:00:00:00:00:01"
        cells = b"\x00\x01\x80\xff"
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            metadata = {
                "format": preview.FORMAT, "device_mac": mac,
                "captured_at": datetime.now(timezone.utc).isoformat(),
                "map_id": 12345, "floor_label": "fixture",
                "width": 2, "height": 2, "grid_sha256": preview.sha(cells),
                "source_manifest_sha256": "a"*64, "snapshot_only": True,
                "calibrated_navigation_image": False, "active_map_verified": False,
            }
            async def executor(fn, *args):
                return fn(*args)
            hass = SimpleNamespace(config=SimpleNamespace(path=lambda: str(root)),
                                   async_add_executor_job=executor)
            coordinator = SimpleNamespace(uid="fixture", mac=mac,
                            device_info={"identifiers": {(component.DOMAIN, "fixture")}})
            # Actual HA ImageEntity constructor and API, with HTTP client mocked.
            with patch("homeassistant.components.image.entity.get_async_client", return_value=object()):
                entity = image.ViomiNativeArchiveImage(hass, coordinator)
            entity.hass = hass
            self.assertFalse(entity.available)
            await entity.async_update()
            self.assertIsNone(await entity.async_image())
            path = preview.publish(root, metadata, cells, mac)
            await entity.async_update()
            self.assertTrue(entity.available)
            self.assertTrue(entity.should_poll)
            self.assertEqual(entity.content_type, "image/png")
            self.assertEqual(entity.image_last_updated, datetime.fromisoformat(metadata["captured_at"]))
            self.assertTrue(entity.extra_state_attributes["snapshot_only"])
            self.assertEqual(entity.extra_state_attributes["content_crop"],[0,0,2,2])
            self.assertEqual(entity.extra_state_attributes["crop_margin_percent"],5)
            self.assertFalse(entity.extra_state_attributes["active_map_verified"])
            self.assertTrue((await entity.async_image()).startswith(b"\x89PNG\r\n\x1a\n"))
            self.assertEqual(entity.extra_state_attributes["display_model"],"raw_storage_order")
            reference = dict(metadata, format=preview.REFERENCE_FORMAT,
                             bounds_and_resolution=[-1,1,-1,1,1])
            preview.publish(root,reference,cells,mac,replace=True)
            await entity.async_update()
            self.assertTrue(entity.available)
            self.assertEqual(entity.extra_state_attributes["display_model"],"mrpt_1_5_7_reference")
            self.assertIn(b"MRPT 1.5.7 reference",(await entity.async_image()))
            self.assertFalse(entity.extra_state_attributes["calibrated_navigation_image"])
            # v3 labels cover only selected-threshold eligible cells.
            colored_cells=b"\x7f\x7f\x00\xff"
            labels=b"\x01\x00\x00\x00"
            colored=dict(reference, format=preview.ROOM_FORMAT,
                         grid_sha256=preview.sha(colored_cells), labels_sha256=preview.sha(labels),
                         rooms=[{"room_id":10,"cells":1,"weak_cells":1,"strong_cells":1}],
                         unassigned_free_cells=1,boundary_free_cells=0,
                         candidate_interiors_only=True,room_masks_verified=False)
            preview.publish(root,colored,colored_cells,mac,replace=True,labels=labels)
            await entity.async_update()
            self.assertTrue(entity.available)
            self.assertEqual(entity.extra_state_attributes["candidate_rooms"][0]["room_id"],10)
            self.assertFalse(entity.extra_state_attributes["room_masks_verified"])
            self.assertIn(b"Inferred candidate room interiors",(await entity.async_image()))
            self.assertEqual(entity.extra_state_attributes["unassigned_area_m2"],1.0)
            stamp=datetime.now(timezone.utc).isoformat()
            status={"format":"viomi-native-refresh-v1","attempt_started_at":stamp,
                    "attempt_finished_at":stamp,"result":"published",
                    "published_revision":preview.current_revision(root,mac)}
            preview.write_refresh_status(root,mac,status)
            await entity.async_update()
            self.assertEqual(entity.extra_state_attributes["refresh_last_result"],"published")
            self.assertTrue(entity.extra_state_attributes["refresh_matches_preview"])
            self.assertEqual(entity.image_last_updated, datetime.fromisoformat(metadata["captured_at"]))
            preview.write_refresh_status(root,mac,dict(status,result="not_ready",published_revision=None))
            await entity.async_update()
            self.assertEqual(entity.extra_state_attributes["refresh_last_result"],"not_ready")
            self.assertFalse(entity.extra_state_attributes["refresh_matches_preview"])
            self.assertTrue(entity.available)
            self.assertFalse(entity.extra_state_attributes["active_map_verified"])
            path.unlink()
            await entity.async_update()
            self.assertFalse(entity.available)
            self.assertIsNone(await entity.async_image())
            self.assertIsNone(entity.image_last_updated)
            self.assertEqual(entity.extra_state_attributes["preview_status"], "missing_or_invalid")


class FloorRuntimeSmoke(unittest.IsolatedAsyncioTestCase):
    async def test_saved_floor_selection_and_stale_load_guard(self):
        from tools import native_floor_library as library
        from test_native_floors import make_archive, MID, MAC
        selection = importlib.import_module(PACKAGE+".select")
        floors = importlib.import_module(PACKAGE+".native_floors")
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            first,second=root/"ground.zip",root/"upper.zip"
            make_archive(first)
            make_archive(second,mid=MID+1,variant=True)
            library.save(root,MAC,"ground",first,"rooms")
            library.save(root,MAC,"upper",second)
            hold=asyncio.Event()
            entered=asyncio.Event()
            delay=False
            async def executor(fn,*args):
                result=fn(*args)
                if delay and fn is image.load_saved_image:
                    entered.set()
                    await hold.wait()
                return result
            hass=SimpleNamespace(config=SimpleNamespace(path=lambda:str(root)),
                                 async_add_executor_job=executor)
            coord=SimpleNamespace(uid="fixture",mac=MAC,
                       device_info={"identifiers":{(component.DOMAIN,"fixture")}})
            with patch("homeassistant.components.image.entity.get_async_client",return_value=object()):
                viewer=image.ViomiSavedFloorImage(hass,coord)
            chooser=selection.ViomiFloorSelect(hass,coord)
            viewer.hass=chooser.hass=hass
            with patch.object(viewer,"async_write_ha_state"), \
                 patch.object(viewer,"async_schedule_update_ha_state"), \
                 patch.object(chooser,"async_write_ha_state"):
                remove=viewer._view.listen(viewer._selection_changed)
                self.addCleanup(remove)
                await chooser.async_update()
                self.assertEqual(chooser.options,[floors.NONE,"ground","upper"])
                self.assertEqual(chooser.current_option,floors.NONE)
                await viewer.async_update()
                self.assertIsNone(await viewer.async_image())
                await chooser.async_select_option("ground")
                await viewer.async_update()
                self.assertTrue(viewer.available)
                self.assertEqual(chooser.current_option,"ground")
                self.assertEqual(chooser.state,"ground")
                self.assertEqual(viewer.extra_state_attributes["selected_floor"],"ground")
                self.assertFalse(viewer.extra_state_attributes["active_map_verified"])
                self.assertTrue(viewer.extra_state_attributes["saved_floor_view"])
                self.assertIn(b"Inferred candidate room interiors",await viewer.async_image())
                delay=True
                old_load=asyncio.create_task(viewer.async_update())
                await entered.wait()
                await chooser.async_select_option("upper")
                self.assertFalse(viewer.available)
                self.assertIsNone(await viewer.async_image())
                hold.set()
                await old_load
                self.assertIsNone(await viewer.async_image())
                delay=False
                await viewer.async_update()
                self.assertEqual(viewer.extra_state_attributes["selected_floor"],"upper")
                self.assertEqual(viewer.extra_state_attributes["archive_map_id"],MID+1)
                self.assertTrue(viewer.available)
                with self.assertRaises(HomeAssistantError):
                    await chooser.async_select_option("missing")
                await chooser.async_select_option(floors.NONE)
                self.assertFalse(viewer.available)
                self.assertIsNone(await viewer.async_image())
                self.assertFalse(preview.device_path(root,MAC).exists())

if __name__ == "__main__":
    unittest.main()
