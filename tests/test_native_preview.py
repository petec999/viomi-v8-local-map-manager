"""Offline publisher/reader tests with synthetic native map archives."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from tools import native_capture as capture
from tools import publish_native_preview as publisher
from test_native_inspect import fixtures, BOOT, GRID

preview = publisher.preview
MAC = "02:00:00:00:00:01"
OTHER = "02:00:00:00:00:02"

class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.files, self.cells = fixtures()
        self.source = self.root / "source.zip"
        first = (BOOT, self.files)
        self.manifest = capture.save_archive(self.source, first, first, "ground", device_mac=MAC)

    def test_device_bound_snapshot_and_local_png(self):
        original = self.source.read_bytes()
        m, cells = publisher.prepare(self.source, MAC.upper())
        self.assertEqual(cells, self.cells)
        self.assertEqual(m["captured_at"], self.manifest["captured_at"])
        self.assertEqual(m["source_manifest_sha256"], preview.sha(preview.canonical(self.manifest)))
        path = preview.publish(self.root, m, cells, MAC)
        self.assertEqual(path, preview.device_path(self.root, MAC))
        self.assertEqual(path.stat().st_mode & 0o077, 0)
        self.assertEqual(path.parent.stat().st_mode & 0o077, 0)
        self.assertEqual(preview.read_bundle(self.root, MAC), (m, cells))
        image = preview.render_png(m, cells)
        self.assertTrue(image.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertIn(b"not calibrated", image)
        self.assertEqual(self.source.read_bytes(), original)
        attrs = preview.snapshot_attributes(m)
        self.assertTrue(attrs["snapshot_only"])
        self.assertFalse(attrs["active_map_verified"])
        self.assertFalse(attrs["calibrated_navigation_image"])
        self.assertNotIn("device_mac", attrs)

    def test_reject_foreign_or_unbound_archive(self):
        with self.assertRaisesRegex(ValueError, "matching captured MAC"):
            publisher.prepare(self.source, OTHER)
        source = self.root / "old.zip"
        first = (BOOT, self.files)
        capture.save_archive(source, first, first, "ground")
        with self.assertRaisesRegex(ValueError, "recapture"):
            publisher.prepare(source, MAC)
        with self.assertRaises(ValueError):
            preview.device_path(self.root, "../wrong")

    def test_reject_tamper_and_invalid_claim(self):
        m, cells = publisher.prepare(self.source, MAC)
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            preview.publish(self.root, m, b"x"*len(cells), MAC)
        for key in ("active_map_verified", "calibrated_navigation_image"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                preview.publish(self.root, dict(m, **{key: True}), cells, MAC)
        path = preview.publish(self.root, m, cells, MAC)
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("metadata.json", preview.canonical(m))
            z.writestr("grid.raw", b"x"*len(cells))
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            preview.read_bundle(self.root, MAC)
        with self.assertRaises(ValueError):
            preview.publish(self.root, m, cells, MAC, replace=True)

    def test_replace_is_explicit_and_never_uses_symlink(self):
        m, cells = publisher.prepare(self.source, MAC)
        path = preview.publish(self.root, m, cells, MAC)
        with self.assertRaisesRegex(ValueError, "already exists"):
            preview.publish(self.root, m, cells, MAC)
        replacement = dict(m, floor_label="upper")
        preview.publish(self.root, replacement, cells, MAC, replace=True)
        self.assertEqual(preview.read_bundle(self.root, MAC)[0]["floor_label"], "upper")
        path.unlink()
        path.symlink_to(self.source)
        with self.assertRaises(ValueError):
            preview.read_bundle(self.root, MAC)
        with self.assertRaises(ValueError):
            preview.publish(self.root, m, cells, MAC, replace=True)

    def test_old_snapshot_never_claims_live_state(self):
        m, cells = publisher.prepare(self.source, MAC)
        now = datetime.now(timezone.utc)
        m["captured_at"] = (now - timedelta(hours=2)).isoformat()
        preview.validate(m, cells, MAC, now)
        attrs = preview.snapshot_attributes(m, now)
        self.assertEqual(attrs["capture_age_category"], "older_than_15_minutes")
        self.assertTrue(attrs["snapshot_only"])
        self.assertFalse(attrs["active_map_verified"])
        m["captured_at"] = (now + timedelta(hours=1)).isoformat()
        with self.assertRaisesRegex(ValueError, "future"):
            preview.validate(m, cells, MAC, now)

    def test_inconsistent_map_cannot_be_published(self):
        from test_native_inspect import grid
        files = dict(self.files)
        files[GRID] = grid(b"x"*len(self.cells))
        bad = self.root/"inconsistent.zip"
        first = (BOOT, files)
        capture.save_archive(bad, first, first, "ground", device_mac=MAC)
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            publisher.prepare(bad, MAC)

if __name__ == "__main__":
    unittest.main()
