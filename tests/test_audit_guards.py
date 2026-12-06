"""Regression tests for bounded input, conservative audit and strict CLI."""
import importlib.util
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

ROOT = Path(__file__).resolve().parents[1]
def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / file)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj

audit = load("viomi_audit", "audit-map-sections.py")
walls = load("viomi_walls", "audit-wall-readback.py")
MID = 12345

def words(*v):
    return struct.pack("<" + "I"*len(v), *v)

def frame(flags, tail=b""):
    return zlib.compress(words(flags, MID, 0, 0, 1, 1) + bytes(20) + b"\x0a" + tail)

class GuardTests(unittest.TestCase):
    def test_compressed_input_limit_even_for_library_call(self):
        for module, call in ((audit, audit.parse_map), (walls, walls.inspect)):
            with self.subTest(module=module.__name__), patch.object(module, "LIMIT", 8):
                with self.assertRaisesRegex(ValueError, "Compressed map exceeds"):
                    call(b"a"*9)

    def test_decompressed_limit(self):
        for module, call in ((audit, audit.parse_map), (walls, walls.inspect)):
            with self.subTest(module=module.__name__), patch.object(module, "LIMIT", 128):
                with self.assertRaises(ValueError):
                    call(zlib.compress(bytes(129)))

    def test_bounded_restriction_records(self):
        data = frame(2 | 16, words(MID, 0, 2) + bytes(184))
        self.assertEqual(audit.audit(data)["sections"]["restricted_areas"]["count"], 2)
        huge = frame(2 | 16, words(MID, 0, 10001) + bytes(920092))
        report = audit.audit(huge)
        self.assertFalse(report["layout_consumed"])
        self.assertEqual(report["parse_error"]["section"], "restricted_areas")
        with self.assertRaises(ValueError):
            walls.inspect(huge)

    def test_map_names_are_bounded(self):
        data = frame(2 | 0x1000, words(MID) + (b"\x01A" + words(2))*257)
        report = audit.audit(data)
        self.assertFalse(report["layout_consumed"])
        self.assertIn("limit", report["parse_error"]["message"])

    def test_absence_is_not_empty(self):
        self.assertIsNone(walls.inspect(frame(2))["count"])
        self.assertEqual(walls.inspect(frame(2 | 16, words(MID, 0, 0)))["count"], 0)

    def test_strict_cli_accepts_only_complete_noninferred_layout(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = root / "map.bin"
            for data, expected in ((frame(2), 0), (frame(2 | 0x1000, words(MID)+b"\xff"), 1),
                                   (frame(2 | 0x800, words(MID)+b"unknown"), 1),
                                   (frame(2 | 0x8000), 1)):
                with self.subTest(expected=expected, data=data):
                    source.write_bytes(data)
                    p = subprocess.run([sys.executable, str(ROOT/"audit-map-sections.py"), "--strict", source],
                                       capture_output=True, timeout=10)
                    self.assertEqual(p.returncode, expected, p.stderr)
            # Strict rejection must not create previews.
            p = subprocess.run([sys.executable, str(ROOT/"audit-map-sections.py"), "--strict",
                                "--preview-dir", root/"out", source], capture_output=True, timeout=10)
            self.assertNotEqual(p.returncode, 0)
            self.assertFalse((root/"out").exists())

if __name__ == "__main__":
    unittest.main()
