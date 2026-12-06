#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Offline diagnostic room-boundary overlay for a private native V8 archive.

Uses the reconstructed 0017 scheme grammar and corroborates the first
CAreaGeneration pose list against the packed-cell coordinates. Draws points
only: these are not verified closed polygons, room masks or navigation data.
"""
import argparse
import base64
import json
import math
import os
from pathlib import Path
import stat
import struct
import tempfile
import zipfile
import zlib

if __package__:
    from . import native_inspect, native_mrpt
    from .publish_native_preview import preview
else:
    import native_inspect
    import native_mrpt
    from publish_native_preview import preview

MAX_ROOMS = 64
MAX_PACKED = 200000
MAX_POINTS = 50000
PALETTE = ("#0072b2", "#e69f00", "#009e73", "#cc79a7", "#d55e00", "#56b4e9")

def require(ok, message):
    if not ok:
        raise ValueError(message)

def analyze_areas(listing, scheme, grid):
    """Fail closed on unknown identity or inconsistent coordinate evidence.

    'room_id' and 'boundary_candidate' describe the observed stock layout,
    not an authoritative vendor semantic contract.
    """
    require(not listing["warnings"] and len(listing["maps"]) == 1 and
            listing["current"] == listing["maps"][0] and
            listing["map_ids"] == [listing["current"]["map_id"]] and
            listing["current"]["map_id"] > 0, "Inconsistent single-map catalog")
    require(native_inspect.geometry(scheme["grid"]) == native_inspect.geometry(grid),
            "Scheme and finished grid differ")
    rooms, areas = listing["current"]["rooms"], scheme["areas"]
    require(0 < len(rooms) == len(areas) <= MAX_ROOMS, "Unexpected room/area counts")
    frame = {"format": preview.REFERENCE_FORMAT, "width": grid["width"],
             "height": grid["height"], "bounds_and_resolution": grid["bounds_and_resolution_raw"]}
    _, _, _, _, res = preview.validate_frame(frame)
    by_id = {}
    for room in rooms:
        rid = room["field_4"]
        require(type(rid) is int and 0 <= rid <= 255 and rid not in by_id, "Ambiguous catalog room ID")
        by_id[rid] = room
    seen = set()
    indices = set()
    packed_total = point_total = 0
    results = []
    for area in areas:
        index, rid = area["two_uints"]
        require(type(index) is int and 0 <= index < len(areas) and index not in indices,
                "Ambiguous area index")
        require(rid in by_id and rid not in seen, "Area cannot be matched to catalog room")
        indices.add(index)
        seen.add(rid)
        anchor = by_id[rid]["two_floats"]
        require(math.dist(anchor, area["pose"][:2]) <= res*0.1, "Room and area anchors disagree")
        anchor_pixel = preview.reference_pixel(frame, *anchor)
        packed = area["packed_cells"]
        raw = packed.get("raw")
        packed_total += packed["count"]
        require(type(raw) is bytes and 0 < packed["count"] and packed_total <= MAX_PACKED and
                len(raw) == packed["count"]*5, "Packed area cells missing or exceed limit")
        packed_xy = set()
        for x, y, _ in struct.iter_unpack("<hhb", raw):
            require(0 <= x < frame["width"] and 0 <= y < frame["height"],
                    "Packed cell outside grid")
            packed_xy.add((x, frame["height"]-1-y))
        points = area["pose_lists"][0]
        point_total += len(points)
        require(0 < len(points) and point_total <= MAX_POINTS, "Boundary candidates missing or exceed limit")
        pixels = []
        for x, y, _ in points:
            pixel = preview.reference_pixel(frame, x, y)
            cx, cy = preview.pixel_center(frame, *pixel)
            require(abs(cx-x) <= res*0.1 and abs(cy-y) <= res*0.1,
                    "Candidate point not at reference cell center")
            require(pixel in packed_xy, "Candidate point has no packed-cell corroboration")
            pixels.append(pixel)
        results.append({"room_id": rid, "anchor_pixel": anchor_pixel,
                        "candidate_pixels": sorted(set(pixels)),
                        "candidate_point_count": len(points),
                        "packed_cell_count": packed["count"]})
    require(seen == set(by_id) and indices == set(range(len(areas))), "Missing room/area match")
    return {"map_id": listing["current"]["map_id"], "width": frame["width"], "height": frame["height"],
            "rooms": sorted(results, key=lambda a:a["room_id"]),
            "all_points_corroborated": True, "closed_polygons_verified": False,
            "room_masks_verified": False, "snapshot_only": True, "active_map_verified": False,
            "calibrated_navigation_image": False, "restore_verified": False}

def inspect(files):
    report, cells = native_inspect.inspect_files(files)
    require(report["consistent_map_set"], "Native map set is inconsistent")
    listing = native_mrpt.map_list(files["log/customer_map_list_path.plan"])
    scheme = native_mrpt.scheme_file(files["log/scheme_data.info"+str(report["map_id"])], include_area_cells=True)
    finished = native_mrpt.grid_file(files["log/carto_slam.data"])
    return analyze_areas(listing, scheme, finished), finished, cells

def render_svg(report, grid, cells):
    w, h = report["width"], report["height"]
    require((w,h) == (grid["width"],grid["height"]), "Overlay dimensions differ from grid")
    # Render the upstream reference image with exactly the same full frame.
    # This local diagnostic has no fabricated device binding or capture date.
    require(len(cells)==w*h and preview.sha(cells)==grid["cells_sha256"], "Source grid mismatch")
    lut = preview.REFERENCE_LUT
    encoder = zlib.compressobj()
    pieces = [encoder.compress(b"\0" + cells[y*w:(y+1)*w].translate(lut))
              for y in range(h-1,-1,-1)]
    pieces.append(encoder.flush())
    hdr = struct.pack(">IIBBBBB",w,h,8,0,0,0,0)
    chunk = native_inspect.chunk
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR",hdr)
           + chunk(b"tEXt",b"Description\0MRPT reference; archived; not navigation calibrated")
           + chunk(b"IDAT",b"".join(pieces)) + chunk(b"IEND",b""))
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {w} {h}">',
        '<title>Archived native room boundary candidates - no navigation calibration</title>',
        f'<image width="{w}" height="{h}" xlink:href="data:image/png;base64,{base64.b64encode(png).decode("ascii")}"/>',
    ]
    for i, room in enumerate(report["rooms"]):
        color = PALETTE[i % len(PALETTE)]
        # Separate unit-cell marks. Never join consecutive points or close gaps.
        path = "".join(f"M{x} {y}h1v1h-1z" for x,y in room["candidate_pixels"])
        x,y = room["anchor_pixel"]
        rid = room["room_id"]
        parts.extend([f'<path fill="{color}" d="{path}"/>',
                      f'<circle cx="{x+0.5}" cy="{y+0.5}" r="2" fill="{color}" stroke="#fff" stroke-width="0.5"/>',
                      f'<text x="{x+3}" y="{y}" fill="{color}" stroke="#fff" stroke-width="0.3" paint-order="stroke" font-size="5">{rid}</text>'])
    parts.append('</svg>')
    return ("\n".join(parts)+"\n").encode("utf-8")

def save_svg(path, data):
    require(path.suffix.lower()==".svg" and path.parent.is_dir() and not path.parent.is_symlink() and
            stat.S_IMODE(path.parent.stat().st_mode)&0o077==0, "Use a private directory (0700)")
    require(not path.exists() and not path.is_symlink(), "Output already exists")
    fd, temp = tempfile.mkstemp(prefix=".room-overlay-", dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temp,path)
    finally:
        os.unlink(temp)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--svg", type=Path, help="New SVG inside a private directory")
    args = parser.parse_args()
    _, files = native_inspect.read_snapshot(args.archive)
    report, grid, cells = inspect(files)
    if args.svg:
        save_svg(args.svg, render_svg(report,grid,cells))
    # Do not dump private geometry into terminal logs.
    summary = dict(report, rooms=[{k:v for k,v in r.items() if k not in ("candidate_pixels","anchor_pixel")}
                                  for r in report["rooms"]])
    print(json.dumps(summary,indent=2,allow_nan=False))

if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile, RuntimeError) as err:
        raise SystemExit("ERROR: "+(str(err) if isinstance(err,ValueError) else "Invalid local archive or overlay")) from None
