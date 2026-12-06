"""Offline publisher/reader tests with synthetic native map archives."""
from datetime import datetime, timedelta, timezone
import json
import math
import struct
import zlib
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


    def test_reference_signed_lut_and_row_orientation(self):
        lut = preview.REFERENCE_LUT
        self.assertEqual(len(lut), 256)
        self.assertEqual(lut[0], 127)
        self.assertEqual(lut[127], 254)
        self.assertEqual(lut[128], lut[129])
        self.assertEqual(lut[129], 0)
        self.assertTrue(all(lut[i] <= lut[i+1] for i in range(127)))
        self.assertTrue(all(lut[i] <= lut[i+1] for i in range(128,255)))
        for b in range(256):
            signed = max(-127, b if b < 128 else b-256)
            expected = int(255/(1+math.exp(-signed/16)))
            self.assertLessEqual(abs(lut[b]-expected),1)
        m, cells = publisher.prepare(self.source, MAC)
        self.assertEqual(m["format"], preview.REFERENCE_FORMAT)
        self.assertEqual(preview.snapshot_attributes(m)["display_model"],"mrpt_1_5_7_reference")
        def rows(data):
            off=8; chunks={}
            while off<len(data):
                size=struct.unpack_from(">I",data,off)[0]
                tag=data[off+4:off+8]
                chunks[tag]=data[off+8:off+8+size]
                off+=size+12
            return zlib.decompress(chunks[b"IDAT"])
        self.assertEqual(rows(preview.render_png(m,cells)),
                         b"\0"+cells[3:].translate(lut)+b"\0"+cells[:3].translate(lut))
        raw, original = publisher.prepare(self.source, MAC, "raw")
        self.assertEqual(raw["format"],preview.FORMAT)
        self.assertNotIn("bounds_and_resolution",raw)
        self.assertEqual(preview.snapshot_attributes(raw)["display_model"],"raw_storage_order")
        self.assertEqual(rows(preview.render_png(raw,original)),b"\0"+cells[:3]+b"\0"+cells[3:])
        path=preview.publish(self.root,raw,original,MAC)
        self.assertEqual(preview.read_bundle(self.root,MAC),(raw,original))
        preview.publish(self.root,m,cells,MAC,replace=True)
        self.assertEqual(preview.read_bundle(self.root,MAC),(m,cells))

    def test_reference_frame_roundtrip_and_boundary_rejection(self):
        m,cells=publisher.prepare(self.source,MAC)
        self.assertEqual(m["bounds_and_resolution"],[-1,2,-1,1,1])
        self.assertEqual(preview.reference_pixel(m,-1,-1),(0,1))
        self.assertEqual(preview.reference_pixel(m,1.9,0.9),(2,0))
        for row in range(m["height"]):
            for col in range(m["width"]):
                self.assertEqual(preview.reference_pixel(m,*preview.pixel_center(m,col,row)),(col,row))
        for x,y in ((2,0),(0,1),(-1.01,0),(0,-1.01),(float("nan"),0)):
            with self.subTest(x=x,y=y), self.assertRaises(ValueError):
                preview.reference_pixel(m,x,y)
        with self.assertRaises(ValueError):
            preview.pixel_center(m,3,0)
        for b in ([-1,2,-1,1,0],[-1,99,-1,1,1],[-1,2,-1,1,float("inf")],
                  [-1,2,-1,1,True]):
            with self.subTest(bounds=b), self.assertRaises(ValueError):
                preview.validate(dict(m,bounds_and_resolution=b),cells,MAC)
        raw,_=publisher.prepare(self.source,MAC,"raw")
        with self.assertRaises(ValueError):
            preview.reference_pixel(raw,0,0)


    def test_content_crop_five_percent_of_long_side(self):
        m,_ = publisher.prepare(self.source,MAC)
        w,h=100,80
        cells=bytearray(w*h)
        # Storage rows y=10..29; x=20..59. Reference image rows 50..69.
        for y in range(10,30):
            cells[y*w+20:y*w+60] = b"\xff"*40
        cells=bytes(cells)
        frame=dict(m,width=w,height=h,bounds_and_resolution=[0,100,0,80,1],
                   grid_sha256=preview.sha(cells))
        self.assertEqual(preview.content_crop(frame,cells),[18,48,62,72])
        raw=dict(frame,format=preview.FORMAT)
        del raw["bounds_and_resolution"]
        self.assertEqual(preview.content_crop(raw,cells),[18,8,62,32])
        # Larger extent: 5 percent of 80 cells = 4, not 5 percent of full frame.
        cells=bytearray(w*h)
        for y in range(25,35):
            cells[y*w+10:y*w+90]=b"\x01"*80
        cells=bytes(cells)
        frame["grid_sha256"]=preview.sha(cells)
        self.assertEqual(preview.content_crop(frame,cells),[6,41,94,59])

    def test_crop_empty_clamped_and_source_unchanged(self):
        m,_=publisher.prepare(self.source,MAC)
        cells=bytes(100)
        frame=dict(m,width=10,height=10,bounds_and_resolution=[0,10,0,10,1],
                   grid_sha256=preview.sha(cells))
        self.assertEqual(preview.content_crop(frame,cells),[0,0,10,10])
        cells=b"\x80"+bytes(99)
        frame["grid_sha256"]=preview.sha(cells)
        self.assertEqual(preview.content_crop(frame,cells),[0,7,3,10])
        self.assertEqual(preview.sha(cells),frame["grid_sha256"])
        with self.assertRaises(ValueError):
            preview.content_crop(frame,bytes(100))

if __name__ == "__main__":
    unittest.main()
