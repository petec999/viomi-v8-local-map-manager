# SPDX-License-Identifier: Apache-2.0
"""Private per-device archive preview. No Home Assistant or network dependency.

Only fixed metadata and raw grid bytes are accepted; PNG is generated locally,
not loaded from an arbitrary path or untrusted image URL.
"""
from datetime import datetime, timezone, timedelta
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import struct
import tempfile
import zipfile
import zlib

FORMAT = "viomi-native-preview-v1"
REFERENCE_FORMAT = "viomi-native-preview-v2"
REFERENCE_FIELDS = {"bounds_and_resolution"}
ROOT_NAME = "viomi-native-previews"
MAC = re.compile(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}\Z", re.I)
SHA = re.compile(r"[0-9a-f]{64}\Z")
LABEL = re.compile(r"[A-Za-z0-9_-]{1,40}\Z")
MAX_CELLS = 8 * 1024 * 1024
MAX_META = 8192
MAX_BUNDLE = MAX_CELLS + 32 * 1024
FIELDS = {
    "format", "device_mac", "captured_at", "map_id", "floor_label",
    "width", "height", "grid_sha256", "source_manifest_sha256",
    "snapshot_only", "calibrated_navigation_image", "active_map_verified",
}

def require(ok, message):
    if not ok:
        raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")

def captured_at(value, now=None):
    require(isinstance(value, str) and len(value) <= 64, "Invalid capture timestamp")
    stamp = datetime.fromisoformat(value)
    require(stamp.tzinfo is not None, "Capture timestamp needs timezone")
    now = now or datetime.now(timezone.utc)
    require(stamp <= now + timedelta(minutes=5), "Capture timestamp is in the future")
    return stamp.astimezone(timezone.utc)

def normalize_mac(mac):
    require(isinstance(mac, str) and MAC.fullmatch(mac), "Invalid device MAC")
    return mac.lower()

def device_path(config_dir, mac):
    return Path(config_dir) / ROOT_NAME / (normalize_mac(mac).replace(":", "") + ".zip")


def display_model(metadata):
    return "mrpt_1_5_7_reference" if metadata["format"] == REFERENCE_FORMAT else "raw_storage_order"

def validate_frame(metadata):
    """Check the upstream metric grid frame; do not attest the vendor pose frame."""
    b = metadata["bounds_and_resolution"]
    require(isinstance(b, list) and len(b) == 5 and
            all(type(v) in (float, int) and abs(v) <= 100000 and math.isfinite(v) for v in b),
            "Invalid metric grid frame")
    xmin, xmax, ymin, ymax, res = b
    w, h = metadata["width"], metadata["height"]
    require(type(w) is int and type(h) is int and 0 < w <= 16384 and 0 < h <= 16384 and
            0 < res <= 100 and xmin < xmax and ymin < ymax and
            math.isclose(xmax-xmin, w*res, rel_tol=1e-5, abs_tol=res*0.05) and
            math.isclose(ymax-ymin, h*res, rel_tol=1e-5, abs_tol=res*0.05),
            "Metric grid extent does not match dimensions/resolution")
    return xmin, xmax, ymin, ymax, res

def pixel_center(metadata, column, row):
    """Reference MRPT pixel center, not a calibrated navigation coordinate."""
    require(metadata.get("format") == REFERENCE_FORMAT, "Reference grid frame required")
    xmin, _, ymin, _, res = validate_frame(metadata)
    w, h = metadata["width"], metadata["height"]
    require(type(column) is int and type(row) is int and 0 <= column < w and 0 <= row < h,
            "Pixel outside grid")
    return xmin+(column+0.5)*res, ymin+(h-row-0.5)*res

def reference_pixel(metadata, x, y):
    """Reference metric-to-image cell index, with half-open bounds."""
    require(metadata.get("format") == REFERENCE_FORMAT, "Reference grid frame required")
    xmin, xmax, ymin, ymax, res = validate_frame(metadata)
    require(all(type(v) in (int,float) and abs(v) <= 100000 and math.isfinite(v) for v in (x,y)),
            "Invalid metric coordinate")
    require(xmin <= x < xmax and ymin <= y < ymax, "Coordinate outside grid")
    w, h = metadata["width"], metadata["height"]
    col, cy = math.floor((x-xmin)/res), math.floor((y-ymin)/res)
    require(0 <= col < w and 0 <= cy < h, "Coordinate outside represented grid")
    return col, h-1-cy

def _f32(value):
    return struct.unpack("<f", struct.pack("<f", value))[0]

def reference_lut():
    """Signed 8-bit MRPT 1.5.7 log-odds reference, scale 16; clamp -128 to -127."""
    result = []
    for byte in range(256):
        cell = byte if byte < 128 else byte-256
        probability = _f32(1.0 / (1.0 + math.exp(-max(-127,cell)/16.0)))
        result.append(int(_f32(probability*255.0)))
    return bytes(result)

REFERENCE_LUT = reference_lut()

def validate(metadata, cells, expected_mac, now=None):
    require(isinstance(metadata, dict), "Unknown preview metadata")
    fmt = metadata.get("format")
    require((fmt == FORMAT and set(metadata) == FIELDS) or
            (fmt == REFERENCE_FORMAT and set(metadata) == FIELDS | REFERENCE_FIELDS),
            "Unknown preview metadata")
    require(metadata["device_mac"] == normalize_mac(expected_mac), "Preview belongs to another device")
    stamp = captured_at(metadata["captured_at"], now)
    require(type(metadata["map_id"]) is int and 0 < metadata["map_id"] <= 0xffffffff,
            "Invalid map ID")
    require(isinstance(metadata["floor_label"], str) and LABEL.fullmatch(metadata["floor_label"]),
            "Invalid floor label")
    w, h = metadata["width"], metadata["height"]
    require(type(w) is int and type(h) is int and 0 < w <= 16384 and 0 < h <= 16384 and
            w*h <= MAX_CELLS and len(cells) == w*h, "Invalid raw grid dimensions")
    require(isinstance(metadata["grid_sha256"], str) and SHA.fullmatch(metadata["grid_sha256"]) and
            sha(cells) == metadata["grid_sha256"], "Raw grid hash mismatch")
    require(isinstance(metadata["source_manifest_sha256"], str) and
            SHA.fullmatch(metadata["source_manifest_sha256"]), "Invalid source manifest fingerprint")
    require(metadata["snapshot_only"] is True and metadata["calibrated_navigation_image"] is False
            and metadata["active_map_verified"] is False, "Unqualified navigation or live-map claims")
    if fmt == REFERENCE_FORMAT:
        validate_frame(metadata)
    return stamp

def private_directory(path, create=False):
    if create:
        path.mkdir(mode=0o700, exist_ok=True)
    require(path.is_dir() and not path.is_symlink() and
            stat.S_IMODE(path.stat().st_mode) & 0o077 == 0,
            "Preview directory must be private (0700), not a symlink")

def unique_pairs(items):
    result = {}
    for key, value in items:
        require(key not in result, "Duplicate preview metadata key")
        result[key] = value
    return result

def reject_constant(_):
    raise ValueError("Invalid metadata number")

def read_bundle(config_dir, mac, now=None):
    path = device_path(config_dir, mac)
    private_directory(path.parent)
    require(not path.is_symlink(), "Preview is a symlink")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) & 0o077 == 0
                and 0 < info.st_size <= MAX_BUNDLE, "Expected bounded private preview")
        with zipfile.ZipFile(stream, "r") as z:
            members = z.infolist()
            require(len(members) == 2 and {i.filename for i in members} == {"metadata.json", "grid.raw"},
                    "Unexpected or duplicate preview members")
            files = {}
            for i in members:
                limit = MAX_META if i.filename == "metadata.json" else MAX_CELLS
                require(not i.flag_bits & 1 and not i.is_dir()
                        and i.compress_type == zipfile.ZIP_STORED
                        and stat.S_IFMT(i.external_attr >> 16) in (0, stat.S_IFREG)
                        and 0 < i.file_size <= limit, "Unexpected preview member")
                with z.open(i) as member:
                    raw = member.read(limit+1)
                require(len(raw) == i.file_size, "Preview member size mismatch")
                files[i.filename] = raw
    m = json.loads(files["metadata.json"], object_pairs_hook=unique_pairs, parse_constant=reject_constant)
    cells = files["grid.raw"]
    validate(m, cells, mac, now)
    return m, cells

def publish(config_dir, metadata, cells, mac, replace=False):
    validate(metadata, cells, mac)
    path = device_path(config_dir, mac)
    require(path.parent.parent.is_dir(), "HA configuration directory must exist")
    private_directory(path.parent, create=True)
    if replace and (path.exists() or path.is_symlink()):
        # Do not silently overwrite an invalid/foreign preview or symlink.
        read_bundle(config_dir, mac)
    else:
        require(not path.exists() and not path.is_symlink(), "Preview already exists; use --replace explicitly")
    fd, temp = tempfile.mkstemp(prefix=".native-preview-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_STORED) as z:
                z.writestr("metadata.json", canonical(metadata))
                z.writestr("grid.raw", cells)
            stream.flush()
            os.fsync(stream.fileno())
        if replace:
            os.replace(temp, path)
        else:
            os.link(temp, path)
        dfd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    return path

def chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag+data))

def render_png(metadata, cells):
    validate(metadata, cells, metadata["device_mac"])
    w, h = metadata["width"], metadata["height"]
    encoder = zlib.compressobj()
    reference = metadata["format"] == REFERENCE_FORMAT
    rows = range(h-1,-1,-1) if reference else range(h)
    pieces = []
    for y in rows:
        row = cells[y*w:(y+1)*w]
        if reference:
            row = row.translate(REFERENCE_LUT)
        pieces.append(encoder.compress(b"\0" + row))
    pieces.append(encoder.flush())
    hdr = struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)
    note = (b"Description\0Archived MRPT 1.5.7 reference log-odds image; y reversed; not calibrated for navigation"
            if reference else b"Description\0Archived raw native grid; storage row order; not calibrated for navigation")
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", hdr) + chunk(b"tEXt", note)
            + chunk(b"IDAT", b"".join(pieces)) + chunk(b"IEND", b""))


def content_crop(metadata, cells):
    """Display-only crop of non-neutral cells, padded by 5% of the longer side.

    Return half-open [left, top, right, bottom] in the rendered image frame.
    A neutral (zero) cell is not proof of unseen space; the original full
    grid and coordinates are retained. Empty content falls back to full map.
    """
    validate(metadata, cells, metadata["device_mac"])
    w, h = metadata["width"], metadata["height"]
    xmin, ymin, xmax, ymax = w, h, 0, 0
    reference = metadata["format"] == REFERENCE_FORMAT
    for y in range(h):
        row = cells[y*w:(y+1)*w]
        trimmed = row.strip(b"\0")
        if not trimmed:
            continue
        left = w-len(row.lstrip(b"\0"))
        right = len(row.rstrip(b"\0"))
        r = h-1-y if reference else y
        xmin, xmax = min(xmin,left), max(xmax,right)
        ymin, ymax = min(ymin,r), max(ymax,r+1)
    if xmax <= xmin or ymax <= ymin:
        return [0,0,w,h]
    pad = max(2, math.ceil(max(xmax-xmin,ymax-ymin)*0.05))
    return [max(0,xmin-pad),max(0,ymin-pad),min(w,xmax+pad),min(h,ymax+pad)]

def snapshot_attributes(metadata, now=None):
    now = now or datetime.now(timezone.utc)
    stamp = captured_at(metadata["captured_at"], now)
    return {
        "source": "native_archive",
        "display_model": display_model(metadata),
        "archive_captured_at": stamp.isoformat(),
        "archive_map_id": metadata["map_id"],
        "floor_label": metadata["floor_label"],
        "grid_width": metadata["width"],
        "grid_height": metadata["height"],
        "capture_age_category": "older_than_15_minutes" if now-stamp > timedelta(minutes=15) else "recent_archive",
        "snapshot_only": True,
        "calibrated_navigation_image": False,
        "active_map_verified": False,
    }
