# SPDX-License-Identifier: Apache-2.0
# Viomi format reference: Piotr Machowski / halfbakery; see NOTICE.md and licenses/.
# Modified renderer: standalone PNG/SVG and Viomi pixel/coordinate conventions.
"""Offline renderers for the grid and metadata returned by parse_map()."""
import base64
import colorsys
import os
from pathlib import Path
import stat
import struct
from tempfile import NamedTemporaryFile
import textwrap
import xml.etree.ElementTree as ET
import zlib


# ViomiImageParser's cell codes. Selected and ordinary cells share a room ID.
CELL_TYPES = {0: ("Outside map", "#f2f4f6"), 1: ("Scanned area", "#a0b1bd"),
              2: ("New area", "#d4dce1"), 255: ("Wall", "#293942")}
UNKNOWN = ("Unknown cell type", "#c04093")
RESTRICTED = "#bd2735"
CLEANING = "#176246"


def make_palette():
    colors = [UNKNOWN[1]] * 256
    for code, (_, color) in CELL_TYPES.items():
        colors[code] = color
    for room in range(10, 60):
        hue = ((room - 10) * 137.508 + 185) % 360
        rgb = colorsys.hls_to_rgb(hue / 360, 0.71, 0.62)
        colors[room] = colors[room + 50] = "#" + bytes(round(c * 255) for c in rgb).hex()
    return colors


def project(point):
    # V8 reference transform on the 800 x 800 grid (5 cm per cell).
    if point is None:
        return None
    x = 400 + 20 * point["x"]
    y = 799 - (400 + 20 * point["y"])
    if 0 <= x < 800 and 0 <= y < 800:
        return x, y
    return None


def zone_shapes(sections, width, height, notes):
    shapes = []
    incomplete = 0
    for key in ("restricted_areas", "cleaning_areas"):
        for area in sections.get(key, {}).get("entries", []):
            if (width, height) != (800, 800):
                incomplete += 1
                continue
            points = [project(p) for p in area["points"]]
            if key == "cleaning_areas" or area["wall"]:
                a, b = points[0], points[2]
                if a is not None and b is not None:
                    if key == "cleaning_areas":
                        shapes.append(("cleaning zone", [a, (b[0], a[1]), b, (a[0], b[1])]))
                    else:
                        shapes.append(("virtual wall", [a, b]))
                    continue
            elif all(p is not None for p in points):
                shapes.append(("no-go area", points))
                continue
            incomplete += 1
    if incomplete:
        notes.append(f"Skipped zones or walls: {incomplete}. Unverified coordinates on this grid.")
    return shapes


def visible_box(pixels, width, height, shapes):
    # Read rows in display order. The first stored row is the bottom of the map.
    left, top, right, bottom = width, height, -1, -1
    for y in range(height):
        start = (height - 1 - y) * width
        row = pixels[start:start + width]
        extent = len(row.rstrip(b"\0"))
        if extent:
            left = min(left, width - len(row.lstrip(b"\0")))
            right = max(right, extent - 1)
            top, bottom = min(top, y), y
    for _, points in shapes:
        for x, y in points:
            left, right = min(left, int(x)), max(right, int(x))
            top, bottom = min(top, int(y)), max(bottom, int(y))
    if right < left:
        return 0, 0, width, height
    # Exclusive right and bottom edges, with a small margin around the floor.
    return max(0, left - 3), max(0, top - 3), min(width, right + 4), min(height, bottom + 4)


def png_chunk(tag, body):
    return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))


def grid_png(pixels, width, height, box, colors, digest):
    left, top, right, bottom = box
    header = struct.pack(">IIBBBBB", right - left, bottom - top, 8, 3, 0, 0, 0)
    palette = bytes.fromhex("".join(color[1:] for color in colors))
    encoder = zlib.compressobj()
    compressed = bytearray()
    for y in range(top, bottom):
        start = (height - 1 - y) * width
        compressed.extend(encoder.compress(b"\0" + pixels[start + left:start + right]))
    compressed.extend(encoder.flush())
    return (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", header) + png_chunk(b"PLTE", palette)
            + png_chunk(b"tEXt", b"Viomi archive SHA-256\0" + digest.encode("ascii"))
            + png_chunk(b"IDAT", bytes(compressed)) + png_chunk(b"IEND", b""))


def svg_text(parent, x, y, value, size=16, **attrs):
    elem = ET.SubElement(parent, "text", x=str(x), y=str(y), **{"font-size": str(size), **attrs})
    # Some archive names contain NUL padding which XML 1.0 cannot represent.
    elem.text = "".join(ch if ch.isprintable() else " " for ch in value)


def detailed_svg(source, report, pixels, png, box, colors, shapes, notes):
    image = report["sections"]["image"]
    left, top, right, bottom = box
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg",
                     **{"xmlns:xlink": "http://www.w3.org/1999/xlink",
                        "font-family": "sans-serif", "fill": "#24343d", "width": "680"})
    ET.SubElement(svg, "title").text = "Viomi V8 · Archive preview"
    ET.SubElement(svg, "desc").text = "Archive SHA-256: " + report["sha256"]
    ET.SubElement(svg, "rect", width="100%", height="100%", fill="#ffffff")
    svg_text(svg, 24, 38, "Viomi V8 · Archive preview", 26, **{"font-weight": "bold"})
    y = 65
    for line in textwrap.wrap(source.name, 58):
        svg_text(svg, 24, y, line)
        y += 23
    svg_text(svg, 24, y, f'Grid {image["width"]} × {image["height"]}  ·  Map ID {report["map_header_id"]}', 14)
    plot = ET.SubElement(svg, "svg", x="24", y=str(y + 16), width="632", height="388",
                         viewBox=f"{left} {top} {right-left} {bottom-top}")
    ET.SubElement(plot, "image", x=str(left), y=str(top), width=str(right - left),
                  height=str(bottom - top), style="image-rendering:pixelated",
                  **{"xlink:href": "data:image/png;base64," + base64.b64encode(png).decode("ascii")})
    for kind, points in shapes:
        color = CLEANING if kind == "cleaning zone" else RESTRICTED
        tag = "polyline" if len(points) == 2 else "polygon"
        shape = ET.SubElement(plot, tag, points=" ".join(f"{x:.2f},{y:.2f}" for x, y in points),
                              stroke=color, fill="none" if tag == "polyline" else color,
                              **{"stroke-width": "2", "vector-effect": "non-scaling-stroke",
                                 "fill-opacity": ".18"})
        if kind == "cleaning zone":
            shape.set("stroke-dasharray", "6 3")
        ET.SubElement(shape, "title").text = kind

    rooms = report["sections"].get("rooms", {}).get("rooms", [])
    if (image["width"], image["height"]) == (800, 800):
        font_size = 15 * max((right - left) / 632, (bottom - top) / 388)
        for room in rooms:
            point = project(room["label_position"])
            if point is None or room["id"] not in image["room_cells"]:
                continue
            x, y_pos = point
            if pixels[(799 - int(y_pos)) * 800 + int(x)] in (room["id"], room["id"] + 50):
                svg_text(plot, x, y_pos, str(room["id"]), font_size,
                         **{"text-anchor": "middle", "dominant-baseline": "central",
                            "stroke": "white", "stroke-width": str(font_size / 5),
                            "paint-order": "stroke", "font-weight": "bold"})

    y += 434
    svg_text(svg, 24, y, "Legend", 20, **{"font-weight": "bold"})
    names = {r["id"]: r["name"] for r in rooms}
    entries = []
    for room in image["room_cells"]:
        entries.append((f'{room} · {names.get(room) or "Room"}', colors[room]))
    histogram = image["pixel_histogram"]
    entries.extend(CELL_TYPES[c] for c in CELL_TYPES if c in histogram)
    if any(c not in CELL_TYPES and not 10 <= c <= 109 for c in histogram):
        entries.append(UNKNOWN)
    for kind in dict.fromkeys(kind for kind, _ in shapes):
        entries.append((kind.capitalize(), CLEANING if kind == "cleaning zone" else RESTRICTED))
    for label, color in entries:
        y += 24
        ET.SubElement(svg, "rect", x="25", y=str(y - 13), width="16", height="16", rx="3", fill=color)
        for n, line in enumerate(textwrap.wrap(label, 47)):
            if n:
                y += 22
            svg_text(svg, 52, y, line)
    notes.append("Offline preview only. Map restoration is not supported.")
    y += 16
    for note in notes:
        for line in textwrap.wrap(note, 76):
            y += 21
            svg_text(svg, 24, y, line, 14)
    svg.set("height", str(y + 24))
    svg.set("viewBox", f"0 0 680 {y + 24}")
    return ET.tostring(svg, encoding="utf-8", xml_declaration=True)


def already_saved(path, data):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if stat.S_ISREG(info.st_mode) and info.st_size == len(data):
        with path.open("rb") as existing:
            if existing.read(len(data) + 1) == data:
                return True
    raise ValueError(f"Output already exists: {path}. Choose another directory.")


def save_once(path, data):
    # Publish complete bytes atomically, without replacing any existing file.
    with NamedTemporaryFile(dir=path.parent) as temp:
        temp.write(data)
        temp.flush()
        try:
            os.link(temp.name, path)
        except FileExistsError:
            if not already_saved(path, data):
                raise


def write_previews(archive: Path, directory: Path, report, pixels):
    sections = report["sections"]
    if pixels is None or "image" not in sections:
        raise ValueError("No complete image section in archive.")
    notes = []
    inferred = [name for name, info in sections.items() if info.get("boundary") == "inferred"]
    if inferred:
        notes.append("Inferred section boundaries: " + ", ".join(inferred) + ".")
    if "unknown_1" in inferred and "rooms" in sections:
        notes.append("Room labels after inferred boundaries are provisional.")
    if not report["layout_consumed"]:
        section = report.get("parse_error", {}).get("section")
        notes.append("Partial archive decode. " +
                     (f"Error in section {section}." if section else "Section layout contains unrecognized data."))
    width, height = sections["image"]["width"], sections["image"]["height"]
    shapes = zone_shapes(sections, width, height, notes)
    box = visible_box(pixels, width, height, shapes)
    colors = make_palette()
    png = grid_png(pixels, width, height, box, colors, report["sha256"])
    svg = detailed_svg(archive, report, pixels, png, box, colors, shapes, notes)
    directory.mkdir(parents=True, exist_ok=True)
    stem = directory / archive.name
    outputs = {stem.with_suffix(".png"): png, stem.with_suffix(".svg"): svg}
    missing = [path for path, data in outputs.items() if not already_saved(path, data)]
    for path in missing:
        save_once(path, outputs[path])
    return tuple(outputs)
