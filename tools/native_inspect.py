#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Inspect a private native_capture ZIP and optionally render its raw grid.

No network, no device writes, no navigation/restore qualification.
The PNG represents serialized cell bytes in storage row order, not a
calibrated occupancy image or a safe basis for navigation commands.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import tempfile
import zipfile
import zlib

if __package__:
    from . import native_capture as capture
    from . import native_mrpt as mrpt
else:
    import native_capture as capture
    import native_mrpt as mrpt

MAX_ZIP = capture.MAX_TOTAL + 2 * 1024 * 1024
MAX_MANIFEST = 64 * 1024
FORMAT = "viomi-native-diagnostic-v1"
SHA = re.compile(r"[0-9a-f]{64}\Z")

def require(ok, message):
    if not ok:
        raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def distinct_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate manifest key")
        result[key] = value
    return result

def reject_constant(_):
    raise ValueError("Invalid manifest number")

def read_member(z, info, limit):
    require(0 <= info.file_size <= limit, "ZIP member exceeds limit")
    require(info.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
            "Unsupported ZIP compression")
    require(not info.is_dir() and not info.flag_bits & 1 and
            stat.S_IFMT(info.external_attr >> 16) in (0, stat.S_IFREG),
            "Unexpected ZIP member type")
    with z.open(info) as f:
        data = f.read(limit + 1)
    require(len(data) == info.file_size and len(data) <= limit, "ZIP size mismatch")
    return data

def read_snapshot(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= MAX_ZIP,
            "Expected a bounded, private regular ZIP")
    with zipfile.ZipFile(path, "r") as z:
        entries = z.infolist()
        names = {i.filename: i for i in entries}
        require(2 <= len(entries) <= capture.MAX_FILES + 1 and len(names) == len(entries),
                "Duplicate or excessive ZIP members")
        require("manifest.json" in names, "Missing manifest")
        m = json.loads(read_member(z, names["manifest.json"], MAX_MANIFEST),
                       object_pairs_hook=distinct_pairs, parse_constant=reject_constant)
        require(isinstance(m, dict) and m.get("format") == FORMAT and
                m.get("firmware") == "3.5.3_0017" and m.get("matching_read_passes") == 2 and
                m.get("restore_verified") is False and m.get("structure_verified") is False,
                "Unexpected capture format or claims")
        require(isinstance(m.get("boot_id"), str) and capture.BOOT.fullmatch(m["boot_id"]),
                "Invalid capture boot identity")
        files = m.get("files")
        require(isinstance(files, dict) and 1 <= len(files) <= capture.MAX_FILES and
                capture.FIXED <= files.keys(), "Missing or unexpected manifest files")
        require(all(capture.allowed(n) for n in files), "Unknown native file in manifest")
        require(any(capture.SCHEME.fullmatch(n) for n in files), "Missing scheme file")
        require(set(names) == {"manifest.json"} | {"files/" + n for n in files},
                "Archive contents differ from manifest")
        total = 0
        out = {}
        for name, metadata in files.items():
            require(isinstance(metadata, dict) and set(metadata) == {"bytes", "sha256"} and
                    type(metadata["bytes"]) is int and 0 <= metadata["bytes"] <= capture.MAX_FILE and
                    isinstance(metadata["sha256"], str) and SHA.fullmatch(metadata["sha256"]),
                    "Invalid file metadata")
            require(metadata["bytes"] > 0 or name == "config/memory_map_specail.ini",
                    "Unexpected empty map file")
            total += metadata["bytes"]
            require(total <= capture.MAX_TOTAL, "Total native bytes exceed limit")
            member = names["files/" + name]
            require(member.file_size == metadata["bytes"], "Manifest size mismatch")
            data = read_member(z, member, capture.MAX_FILE)
            require(sha(data) == metadata["sha256"], "Manifest hash mismatch")
            out[name] = data
    return m, out

def geometry(grid):
    return {k: grid[k] for k in ("width", "height", "bounds_and_resolution_raw", "cells_sha256")}

def inspect_files(files):
    """Conservative reconstructed-grammar and single-map consistency check."""
    require(capture.FIXED <= files.keys(), "Missing mandatory native files")
    listing = mrpt.map_list(files["log/customer_map_list_path.plan"])
    mid = listing["current"]["map_id"]
    require(type(mid) is int and 0 < mid <= 0xffffffff and listing["map_ids"] == [mid],
            "Expected exactly one active nonzero map ID")
    name = "log/scheme_data.info" + str(mid)
    require({n for n in files if capture.SCHEME.fullmatch(n)} == {name},
            "Scheme filename/catalog mismatch or multiple schemes")
    scheme = mrpt.scheme_file(files[name])
    finished, cells = mrpt.grid_cells(files["log/carto_slam.data"])
    flags = list(listing["warnings"])
    if listing["current"] != listing["maps"][0]:
        flags.append("Current plan object differs from catalog entry")
    if geometry(scheme["grid"]) != geometry(finished):
        flags.append("Scheme and finished SLAM grid differ")
    parsed = {"log/customer_map_list_path.plan", "log/carto_slam.data", name}
    optional = {}
    if "log/unfinished_carto_slam.data" in files:
        optional["unfinished_grid"] = geometry(mrpt.grid_file(files["log/unfinished_carto_slam.data"]))
        parsed.add("log/unfinished_carto_slam.data")
    if "config/memory_map_specail.ini" in files and files["config/memory_map_specail.ini"]:
        flags.append("Lifecycle marker differs from reference empty marker")
    report = {
        "format": "viomi-native-inspection-v1",
        "map_id": mid,
        "plan_id": listing["current"]["current_plan_id"],
        "room_count": len(listing["current"]["rooms"]),
        "scheme_areas": len(scheme["areas"]),
        "scheme_doors": len(scheme["doors"]),
        "scheme_walls": len(scheme["walls"]),
        "finished_grid": geometry(finished),
        "scheme_grid": geometry(scheme["grid"]),
        "cell_histogram": finished["cell_histogram"],
        "parsed_optional": optional,
        "opaque_files": sorted(files.keys()-parsed),
        "review_flags": flags,
        "reconstructed_grammar_consumed": True,
        "consistent_map_set": not flags,
        "restore_verified": False,
        "complete_native_backup_verified": False,
        "calibrated_navigation_image": False,
        "preview_semantics": "raw unsigned byte values 0..255; storage row order; no occupancy classification",
    }
    return report, cells

def chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag+data))

def raw_grid_png(grid, cells):
    w, h = grid["width"], grid["height"]
    require(type(w) is int and type(h) is int and w > 0 and h > 0 and
            w*h <= mrpt.MAX_CELLS and len(cells) == w*h and sha(cells) == grid["cells_sha256"],
            "Grid data does not match validated metadata")
    # Grayscale 8-bit, no inferred occupancy probability, no orientation flip.
    encoded = zlib.compressobj()
    pieces = []
    for y in range(h):
        pieces.append(encoded.compress(b"\0" + cells[y*w:(y+1)*w]))
    pieces.append(encoded.flush())
    hdr = struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)
    note = b"Description\0Raw MRPT cell bytes; storage row order; not calibrated for navigation"
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", hdr) + chunk(b"tEXt", note) + chunk(b"IDAT", b"".join(pieces)) + chunk(b"IEND", b"")

def save_png(path, data):
    parent = path.parent
    require(path.suffix.lower() == ".png" and parent.is_dir() and not parent.is_symlink() and
            stat.S_IMODE(parent.stat().st_mode) & 0o077 == 0,
            "Use a new PNG in an existing private directory (chmod 700)")
    require(not path.exists() and not path.is_symlink(), "Output already exists")
    fd, tmp = tempfile.mkstemp(prefix=".viomi-preview-", dir=parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(tmp, path)
    finally:
        os.unlink(tmp)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("--preview", type=Path, help="New diagnostic raw-grid PNG in private directory")
    args = p.parse_args()
    _, files = read_snapshot(args.archive)
    report, cells = inspect_files(files)
    print(json.dumps(report, indent=2, allow_nan=False))
    if not report["consistent_map_set"]:
        return 2
    if args.preview:
        save_png(args.preview, raw_grid_png(report["finished_grid"], cells))
    return 0

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile, RuntimeError) as err:
        raise SystemExit("ERROR: " + (str(err) if isinstance(err, ValueError) else "Invalid or unreadable local archive")) from None
