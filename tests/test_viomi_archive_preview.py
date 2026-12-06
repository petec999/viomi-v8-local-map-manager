"""Offline CLI regression tests with generated archives only."""
import base64
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zlib

AUDIT = Path(__file__).resolve().parents[1] / "audit-map-sections.py"
SVG = "{http://www.w3.org/2000/svg}"
MID = struct.pack("<I", 0x71579ADC)


def uint(n):
    return struct.pack("<I", n)


def section(flags, *sections):
    return zlib.compress(uint(flags) + b"".join(MID + data for data in sections))


def grid(width, height, cells):
    return bytes(8) + struct.pack("<II", height, width) + bytes(20) + bytes(cells)


def rooms(label):
    name = label.encode("utf-8")
    return (b"\x01F" + uint(1) + uint(1) + bytes([10, len(name)]) + name
            + bytes(1 + 8 + 6))


def areas(*entries):
    data = bytes(4) + uint(len(entries))
    for points in entries:
        data += bytes(12) + b"".join(struct.pack("<ff", *p) for p in points) + bytes(48)
    return data


def read_png(data):
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos = 8
    chunks = {}
    while pos < len(data):
        length = struct.unpack_from(">I", data, pos)[0]
        tag = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + length]
        crc = struct.unpack_from(">I", data, pos + 8 + length)[0]
        assert crc == zlib.crc32(tag + body)
        chunks.setdefault(tag, bytearray()).extend(body)
        pos += length + 12
    width, height = struct.unpack_from(">II", chunks[b"IHDR"])
    rows = zlib.decompress(chunks[b"IDAT"])
    assert len(rows) == (width + 1) * height
    return width, height, rows, chunks[b"PLTE"]


class PreviewTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.out = self.root / "media" / "Viomi"

    def archive(self, name, data):
        path = self.root / name
        path.write_bytes(data)
        return path

    def cli(self, *args, ok=True):
        proc = subprocess.run([sys.executable, str(AUDIT), *map(str, args)],
                              capture_output=True, text=True, cwd=self.root)
        self.assertEqual(proc.returncode == 0, ok, proc.stderr)
        return proc

    def preview(self, *archives, ok=True):
        return self.cli("--preview-dir", self.out, *archives, ok=ok)

    def test_orientation_palette_and_offline_svg(self):
        # Unequal dimensions and distinct corner cells expose transposition and flips.
        data = section(2 | 0x1000, grid(4, 2, [0, 10, 1, 255, 60, 11, 2, 127]), rooms("Łazienka <&>"))
        archive = self.archive("pietro.bin", data)
        self.preview(archive)
        png = (self.out / "pietro.png").read_bytes()
        w, h, rows, palette = read_png(png)
        self.assertEqual((w, h), (4, 2))
        self.assertEqual(rows, bytes([0, 60, 11, 2, 127, 0, 0, 10, 1, 255]))
        self.assertEqual(palette[30:33], palette[180:183])  # rooms 10 and 60
        self.assertNotEqual(palette[30:33], palette[33:36])
        svg = ET.parse(self.out / "pietro.svg")
        texts = list(svg.getroot().itertext())
        self.assertIn("10 · Łazienka <&>", texts)
        self.assertIn("11 · Room", texts)
        self.assertIn("Unknown cell type", texts)
        image = svg.find(f".//{SVG}image")
        uri = image.attrib["{http://www.w3.org/1999/xlink}href"]
        self.assertEqual(uri, "data:image/png;base64," + base64.b64encode(png).decode())
        self.assertIsNone(svg.find(f".//{SVG}script"))
        self.assertIn("Map restoration", " ".join(texts))

    def test_v8_zone_projection_and_crop(self):
        cells = bytearray(800 * 800)
        cells[400 * 800 + 400] = 10
        wall = [(0, 0), (0, 0), (1, 1), (1, 1)]
        no_go = [(0, 0), (0, 1), (1, 1), (1, 0)]
        # The reference cleaning rectangle uses opposite corners 1 and 3.
        cleaning = [(0, 0), (1100, 1100), (-1, -1), (1100, 1100)]
        data = section(2 | 16 | 32 | 0x1000, grid(800, 800, cells),
                       areas(wall, no_go), areas(cleaning, [(1100, 1100)] * 4), rooms("Hol"))
        archive = self.archive("parter.bin", data)
        self.preview(archive)
        svg = ET.parse(self.out / "parter.svg")
        plot = svg.find(SVG + "svg")
        self.assertEqual(plot.get("viewBox"), "377 376 47 47")
        self.assertEqual(plot.find(SVG + "text").text, "10")
        self.assertEqual(plot.find(SVG + "polyline").get("points"), "400.00,399.00 420.00,379.00")
        polygons = plot.findall(SVG + "polygon")
        self.assertEqual(len(polygons), 2)
        self.assertEqual(polygons[1].get("points"), "400.00,399.00 380.00,399.00 380.00,419.00 400.00,419.00")
        self.assertIn("Skipped zones or walls: 1", " ".join(svg.getroot().itertext()))
        self.assertEqual(read_png((self.out / "parter.png").read_bytes())[:2], (47, 47))

    def test_inferred_boundaries_are_visible_and_json_stays_compatible(self):
        data = section(2 | 0x800 | 0x1000 | 0x2000, grid(1, 1, [60]), b"opaque",
                       rooms("Pokój"), b"more")
        path = self.archive("parter.bin", data)
        report = json.loads(self.cli(path).stdout)
        self.assertTrue(report["layout_consumed"])
        self.assertFalse(report["restore_supported"])
        self.assertEqual(report["sections"]["image"]["room_cells"], {"10": 1})
        self.preview(path)
        text = " ".join(ET.parse(self.out / "parter.svg").getroot().itertext())
        self.assertIn("unknown_1, unknown_2", text)
        self.assertIn("provisional", text)
        self.assertIn("Pokój", text)

    def test_late_error_keeps_confirmed_grid_with_warning(self):
        data = section(2 | 0x1000, grid(2, 1, [0, 255]), b"\xff")
        self.preview(self.archive("partial.bin", data))
        text = " ".join(ET.parse(self.out / "partial.svg").getroot().itertext())
        self.assertIn("Partial archive decode", text)
        self.assertIn("rooms", text)

    def test_other_grid_size_skips_unverified_overlay_transform(self):
        area = [(0, 0), (1, 0), (1, 1), (0, 1)]
        data = section(2 | 16, grid(4, 3, bytes(12)), areas(area))
        self.preview(self.archive("small.bin", data))
        svg = ET.parse(self.out / "small.svg")
        self.assertIsNone(svg.find(f".//{SVG}polygon"))
        self.assertIn("Skipped zones or walls: 1", " ".join(svg.getroot().itertext()))
        self.assertEqual(read_png((self.out / "small.png").read_bytes())[:2], (4, 3))

    def test_invalid_inputs_create_no_outputs(self):
        stream = section(2, grid(1, 1, [255]))
        for data in (b"not zlib", stream[:-1], stream + b"tail", section(1, bytes(40)),
                     section(2, grid(2, 2, [255])), section(2, grid(16385, 1, []))):
            with self.subTest(data=data[:12]):
                self.preview(self.archive("broken.bin", data), ok=False)
                self.assertFalse(self.out.exists())

    def test_floor_batch_is_repeatable_and_source_archives_are_unchanged(self):
        paths = [self.archive(name + ".bin", section(2, grid(2, 1, [0, value])))
                 for name, value in [("parter", 10), ("pietro", 11)]]
        original = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
        self.preview(*paths)
        stats = {p.name: p.stat().st_mtime_ns for p in self.out.iterdir()}
        self.assertEqual(set(stats), {"parter.png", "parter.svg", "pietro.png", "pietro.svg"})
        self.assertNotEqual((self.out / "parter.png").read_bytes(), (self.out / "pietro.png").read_bytes())
        self.preview(*paths)
        self.assertEqual(stats, {p.name: p.stat().st_mtime_ns for p in self.out.iterdir()})
        self.assertEqual(original, [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths])

    def test_existing_target_or_symlink_never_overwritten(self):
        path = self.archive("parter.bin", section(2, grid(1, 1, [1])))
        original = path.read_bytes()
        self.out.mkdir(parents=True)
        target = self.out / "parter.png"
        target.write_bytes(b"keep")
        self.preview(path, ok=False)
        self.assertEqual(target.read_bytes(), b"keep")
        target.unlink()
        target.symlink_to(path)
        self.preview(path, ok=False)
        self.assertTrue(target.is_symlink())
        self.assertEqual(path.read_bytes(), original)

    def test_existing_svg_does_not_leave_half_a_pair(self):
        path = self.archive("parter.bin", section(2, grid(1, 1, [10])))
        self.out.mkdir(parents=True)
        (self.out / "parter.svg").write_text("keep")
        self.preview(path, ok=False)
        self.assertFalse((self.out / "parter.png").exists())


if __name__ == "__main__":
    unittest.main()
