"""Offline regression fixtures; no real map, SSH server or HA installation."""
import importlib.util
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT/path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

native = load("viomi_native", "tools/native_capture.py")
telemetry = load("viomi_telemetry", "custom_components/viomi_v8_local/telemetry.py")
BOOT = "12345678-1234-1234-1234-123456789abc"
MAC = "02:00:00:00:00:01"
FILES = {n: b"synthetic-" + n.encode() for n in native.FIXED}
FILES.update({"log/scheme_data.info12345": b"scheme",
              "config/memory_map_specail.ini": b""})

def stream(files, boot=BOOT, extras=()):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.USTAR_FORMAT) as z:
        for name, data in files.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            z.addfile(entry, io.BytesIO(data))
        for entry in extras:
            z.addfile(entry)
    return boot.encode() + b"\n" + buf.getvalue()

class NativeTests(unittest.TestCase):
    def test_exact_native_allowlist(self):
        boot, files = native.parse_capture(stream(FILES))
        self.assertEqual(boot, BOOT)
        self.assertEqual(files, FILES)

    def test_refuse_traversal_duplicates_nonregular_and_unknown(self):
        for name in ("../escape", "/etc/passwd", "log/unknown", "log/scheme_data.infoBAD"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                native.parse_capture(stream(dict(FILES, **{name: b"x"})))
        entry = tarfile.TarInfo("log/unfinished_carto_slam.data")
        entry.type = tarfile.SYMTYPE
        entry.linkname = "/etc/passwd"
        with self.assertRaises(ValueError):
            native.parse_capture(stream(FILES, extras=(entry,)))
        duplicate = tarfile.TarInfo("config/memory_map_specail.ini")
        with self.assertRaises(ValueError):
            native.parse_capture(stream(FILES, extras=(duplicate,)))

    def test_refuse_missing_truncated_and_invalid_boot(self):
        for raw in (stream(FILES)[:-1024], stream(FILES, boot="not-a-boot-id"),
                    stream({k: v for k,v in FILES.items() if not k.startswith("log/scheme")})):
            # A tar may contain trailing block padding; remove enough to invalidate it.
            if raw == stream(FILES)[:-1024]:
                raw = raw[:100]
            with self.assertRaises(ValueError):
                native.parse_capture(raw)

    def test_two_matching_reads_and_atomic_private_archive(self):
        first = native.parse_capture(stream(FILES))
        other = native.parse_capture(stream(dict(FILES, **{"log/scheme_data.info12345": b"changed"})))
        with self.assertRaises(ValueError):
            native.confirm_same(first, other)
        with self.assertRaises(ValueError):
            native.confirm_same(first, ("12345678-1234-1234-1234-123456789abd", FILES))
        with tempfile.TemporaryDirectory() as d:
            output = Path(d)/"floor.zip"
            m = native.save_archive(output, first, first, "ground")
            self.assertFalse(m["restore_verified"])
            self.assertFalse(m["structure_verified"])
            self.assertEqual(m["matching_read_passes"], 2)
            self.assertEqual(output.stat().st_mode & 0o077, 0)
            with zipfile.ZipFile(output) as z:
                self.assertEqual(json.loads(z.read("manifest.json")), m)
                self.assertEqual(z.read("files/log/scheme_data.info12345"), b"scheme")
            with self.assertRaises(ValueError):
                native.save_archive(output, first, first, "ground")

    def test_docked_fresh_matching_ha_entity_required(self):
        now = 1234567
        attrs = dict(charging="on", firmware="3.5.3_0017", device_mac=MAC,
                     has_map="on", error_code=2105, sampled_at=now-20)
        native.validate_ha_state({"state": "docked", "attributes": attrs}, MAC, now)
        for key, value in (("firmware", "other"), ("has_map", None), ("charging", "off"),
                           ("error_code", 2100), ("sampled_at", now-100), ("device_mac", "wrong")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                native.validate_ha_state({"state": "docked", "attributes": dict(attrs, **{key: value})}, MAC, now)
        with self.assertRaises(ValueError):
            native.validate_ha_state({"state": "cleaning", "attributes": attrs}, MAC, now)

    def test_readonly_command_transport_options(self):
        args = native.ssh_args("192.0.2.10", 22, "/tmp/key", "/tmp/known", False)
        self.assertIn("StrictHostKeyChecking=yes", args)
        self.assertIn("PasswordAuthentication=no", args)
        self.assertNotIn("HostKeyAlgorithms=+ssh-rsa", args)
        self.assertEqual(args[-1], "sh -s")
        self.assertIn("HostKeyAlgorithms=+ssh-rsa", native.ssh_args("192.0.2.10", 22, "/tmp/key", "/tmp/known", True))
        with self.assertRaises(ValueError):
            native.ssh_args("-oProxyCommand=bad", 22, "/tmp/key", "/tmp/known", False)

class TelemetryTests(unittest.TestCase):
    def test_statuses_and_unknown(self):
        for code, label in ((2102, "Returning to dock"), (2103, "Charging"), (2105, "Battery charged")):
            data = telemetry.decode({"run_state": 5, "err_state": code, "battary_life": 90})
            self.assertEqual(data["activity"], "docked")
            self.assertEqual(data["error_message"], label)
        self.assertEqual(telemetry.decode({"run_state": 0, "err_state": 2100})["activity"], "error")
        self.assertEqual(telemetry.decode({"run_state": 3, "err_state": 999})["activity"], "error")
        self.assertIsNone(telemetry.decode({})["battery_level"])

    def test_single_property_polling(self):
        class Device:
            def __init__(self): self.calls = []
            def send(self, command, args, retry_count):
                self.calls.append((command, args, retry_count))
                return [5]
        d = Device()
        self.assertEqual(telemetry.read_props(d, ("run_state", "err_state")), {"run_state":5, "err_state":5})
        self.assertEqual(d.calls, [("get_prop", ["run_state"], 1), ("get_prop", ["err_state"], 1)])

    def test_consumable_values(self):
        data = telemetry.consumables([404, 404, 404, 15])
        self.assertEqual(data["main_brush_left"], 0)
        self.assertEqual(data["main_brush_remaining_pct"], 0)
        self.assertEqual(data["mop_remaining_pct"], 91.7)

if __name__ == "__main__":
    unittest.main()
