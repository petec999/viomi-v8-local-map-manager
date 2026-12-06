# SPDX-License-Identifier: Apache-2.0
"""Private per-device archive preview. No Home Assistant or network dependency.

Only fixed metadata and raw grid bytes are accepted; PNG is generated locally,
not loaded from an arbitrary path or untrusted image URL.
"""
from datetime import datetime, timezone, timedelta
from collections import Counter
from contextlib import contextmanager
import fcntl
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
ROOM_FORMAT = "viomi-native-preview-v3"
ROOM_FIELDS = {"labels_sha256", "rooms", "unassigned_free_cells", "boundary_free_cells",
               "candidate_interiors_only", "room_masks_verified"}
MAX_ROOM_GRID = 2_000_000
MAX_ROOMS = 64
ROOM_PALETTE = ("#0072b2", "#e69f00", "#009e73", "#cc79a7", "#d55e00", "#56b4e9")
CROP_THRESHOLD = 16
ROOT_NAME = "viomi-native-previews"
REFRESH_ROOT = "viomi-native-refresh"
ANY_REVISION = object()
REFRESH_RESULTS = {"published", "not_ready", "capture_failed", "validation_failed", "publication_refused", "publication_uncertain", "local_failure"}
MAC = re.compile(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}\Z", re.I)
SHA = re.compile(r"[0-9a-f]{64}\Z")
LABEL = re.compile(r"[A-Za-z0-9_-]{1,40}\Z")
MAX_CELLS = 8 * 1024 * 1024
MAX_META = 8192
MAX_BUNDLE = MAX_CELLS + MAX_ROOM_GRID + 32 * 1024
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
    return "mrpt_1_5_7_reference" if metadata["format"] in (REFERENCE_FORMAT, ROOM_FORMAT) else "raw_storage_order"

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
    require(metadata.get("format") in (REFERENCE_FORMAT, ROOM_FORMAT), "Reference grid frame required")
    xmin, _, ymin, _, res = validate_frame(metadata)
    w, h = metadata["width"], metadata["height"]
    require(type(column) is int and type(row) is int and 0 <= column < w and 0 <= row < h,
            "Pixel outside grid")
    return xmin+(column+0.5)*res, ymin+(h-row-0.5)*res

def reference_pixel(metadata, x, y):
    """Reference metric-to-image cell index, with half-open bounds."""
    require(metadata.get("format") in (REFERENCE_FORMAT, ROOM_FORMAT), "Reference grid frame required")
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

def validate_rooms(metadata, cells, labels):
    n = metadata["width"] * metadata["height"]
    require(type(labels) is bytes and len(labels) == n and n <= MAX_ROOM_GRID,
            "Missing or excessive candidate room labels")
    require(isinstance(metadata["labels_sha256"], str) and SHA.fullmatch(metadata["labels_sha256"]) and
            sha(labels) == metadata["labels_sha256"], "Room label hash mismatch")
    require(metadata["candidate_interiors_only"] is True and metadata["room_masks_verified"] is False,
            "Unqualified room mask claim")
    rooms = metadata["rooms"]
    require(isinstance(rooms, list) and 0 < len(rooms) <= MAX_ROOMS, "Unexpected candidate room count")
    counts = Counter(labels)
    require(max(counts, default=0) <= len(rooms), "Unknown room label")
    last_id = -1
    for i, room in enumerate(rooms, 1):
        require(isinstance(room, dict) and set(room) == {"room_id","cells","weak_cells","strong_cells"} and
                all(type(v) is int for v in room.values()), "Invalid candidate room metadata")
        rid, count, weak, strong = (room[k] for k in ("room_id","cells","weak_cells","strong_cells"))
        require(last_id < rid <= 255 and 0 < strong <= count <= weak <= n and
                count == counts[i] and strong*10 >= weak*9, "Invalid candidate room counts or stability")
        last_id = rid
    require(all(not label or 16 < cell < 128 for label, cell in zip(labels,cells)),
            "Room labels cover ineligible cells")
    unassigned, boundary = metadata["unassigned_free_cells"], metadata["boundary_free_cells"]
    require(type(unassigned) is int and type(boundary) is int and unassigned >= 0 and boundary >= 0 and
            sum(16 < c < 128 for c in cells) == n-counts[0]+unassigned+boundary,
            "Candidate free-space accounting mismatch")

def validate(metadata, cells, expected_mac, now=None, *, labels=None):
    require(isinstance(metadata, dict), "Unknown preview metadata")
    fmt = metadata.get("format")
    require((fmt == FORMAT and set(metadata) == FIELDS) or
            (fmt == REFERENCE_FORMAT and set(metadata) == FIELDS | REFERENCE_FIELDS) or
            (fmt == ROOM_FORMAT and set(metadata) == FIELDS | REFERENCE_FIELDS | ROOM_FIELDS),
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
    if fmt in (REFERENCE_FORMAT, ROOM_FORMAT):
        validate_frame(metadata)
    if fmt == ROOM_FORMAT:
        validate_rooms(metadata, cells, labels)
    else:
        require(labels is None, "Unexpected candidate room labels")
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

def read_bundle(config_dir, mac, now=None, *, include_labels=False):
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
            names = {i.filename for i in members}
            require(len(members) == len(names) and names in ({"metadata.json", "grid.raw"},
                    {"metadata.json", "grid.raw", "labels.raw"}),
                    "Unexpected or duplicate preview members")
            files = {}
            for i in members:
                limit = {"metadata.json": MAX_META, "grid.raw": MAX_CELLS,
                         "labels.raw": MAX_ROOM_GRID}[i.filename]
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
    labels = files.get("labels.raw")
    validate(m, cells, mac, now, labels=labels)
    if include_labels:
        return m, cells, labels
    require(labels is None, "Room preview requires include_labels=True")
    return m, cells

@contextmanager
def exclusive_file_lock(path):
    """Linux advisory lock with a private regular non-symlink lock file."""
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) & 0o077 == 0,
                "Invalid private lock")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Another native map operation is running") from None
        yield
    finally:
        os.close(fd)

class PreviewConflict(ValueError):
    """The preview revision changed before any publication write."""


def current_revision(config_dir, mac):
    path = device_path(config_dir, mac)
    if not path.exists() and not path.is_symlink():
        return None
    metadata, _, _ = read_bundle(config_dir, mac, include_labels=True)
    return sha(canonical(metadata))

def publish(config_dir, metadata, cells, mac, replace=False, *, labels=None,
            expected_revision=ANY_REVISION):
    """Atomic publication, optionally compare against the pre-capture revision."""
    validate(metadata, cells, mac, labels=labels)
    path = device_path(config_dir, mac)
    require(path.parent.parent.is_dir(), "HA configuration directory must exist")
    private_directory(path.parent, create=True)
    lock = path.with_suffix(".publish.lock")
    with exclusive_file_lock(lock):
        return _publish_locked(config_dir, metadata, cells, mac, replace, labels, expected_revision)

def refresh_path(config_dir, mac, suffix=".json"):
    return Path(config_dir) / REFRESH_ROOT / (normalize_mac(mac).replace(":", "") + suffix)

def validate_refresh_status(data, now=None):
    require(isinstance(data, dict) and set(data) == {
        "format", "attempt_started_at", "attempt_finished_at", "result", "published_revision"},
        "Unknown refresh status")
    require(data["format"] == "viomi-native-refresh-v1" and data["result"] in REFRESH_RESULTS,
            "Invalid refresh result")
    start = captured_at(data["attempt_started_at"], now)
    end = captured_at(data["attempt_finished_at"], now)
    require(end >= start, "Invalid refresh time order")
    revision = data["published_revision"]
    require((data["result"] == "published" and isinstance(revision, str) and SHA.fullmatch(revision))
            or (data["result"] != "published" and revision is None), "Invalid refresh revision")
    return data

def write_refresh_status(config_dir, mac, data):
    validate_refresh_status(data)
    path = refresh_path(config_dir, mac)
    private_directory(path.parent, create=True)
    require(not path.is_symlink(), "Unexpected status symlink")
    fd, temp = tempfile.mkstemp(prefix=".refresh-status-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(canonical(data))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        dfd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def read_refresh_status(config_dir, mac):
    """Optional diagnostic status. Never trust arbitrary strings or path input."""
    path = refresh_path(config_dir, mac)
    try:
        private_directory(path.parent)
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            require(stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) & 0o077 == 0
                    and 0 < info.st_size <= 4096, "Invalid private refresh status")
            raw = stream.read(4097)
        require(len(raw) <= 4096, "Oversized refresh status")
        return validate_refresh_status(json.loads(raw, object_pairs_hook=unique_pairs,
                                                parse_constant=reject_constant))
    except (OSError, ValueError, TypeError, KeyError):
        return None

def refresh_attributes(status, metadata):
    if status is None:
        return {}
    revision = sha(canonical(metadata)) if metadata is not None else None
    return {"refresh_last_result": status["result"],
            "refresh_last_attempt_at": status["attempt_started_at"],
            "refresh_last_finished_at": status["attempt_finished_at"],
            "refresh_matches_preview": bool(revision and status["published_revision"] == revision)}

def _publish_locked(config_dir, metadata, cells, mac, replace, labels, expected_revision):
    validate(metadata, cells, mac, labels=labels)
    require(len(canonical(metadata)) <= MAX_META, "Preview metadata exceeds limit")
    path = device_path(config_dir, mac)
    require(path.parent.parent.is_dir(), "HA configuration directory must exist")
    private_directory(path.parent, create=True)
    revision = current_revision(config_dir, mac)
    if expected_revision is not ANY_REVISION and revision != expected_revision:
        raise PreviewConflict("Preview changed during capture; retry rather than overwrite")
    require(replace or revision is None, "Preview already exists; use --replace explicitly")
    fd, temp = tempfile.mkstemp(prefix=".native-preview-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_STORED) as z:
                z.writestr("metadata.json", canonical(metadata))
                z.writestr("grid.raw", cells)
                if labels is not None:
                    z.writestr("labels.raw", labels)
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

def room_color(index):
    color = ROOM_PALETTE[index % len(ROOM_PALETTE)]
    return tuple(int(color[i:i+2],16) for i in (1,3,5))

def room_lut(count):
    # RGB tables indexed by original cell byte and numeric label.
    gray = tuple(bytes([v])*3 for v in REFERENCE_LUT)
    tables = [gray]
    for i in range(count):
        color = room_color(i)
        tables.append(tuple(bytes((56*v + 44*c + 50)//100 for c in color) for v in REFERENCE_LUT))
    return tables

def render_png(metadata, cells, labels=None):
    validate(metadata, cells, metadata["device_mac"], labels=labels)
    w, h = metadata["width"], metadata["height"]
    encoder = zlib.compressobj()
    reference = metadata["format"] in (REFERENCE_FORMAT, ROOM_FORMAT)
    colored = metadata["format"] == ROOM_FORMAT
    tables = room_lut(len(metadata["rooms"])) if colored else None
    rows = range(h-1,-1,-1) if reference else range(h)
    pieces = []
    for y in rows:
        row = cells[y*w:(y+1)*w]
        if colored:
            row = b"".join(tables[label][cell] for label, cell in zip(labels[y*w:(y+1)*w], row))
        elif reference:
            row = row.translate(REFERENCE_LUT)
        pieces.append(encoder.compress(b"\0" + row))
    pieces.append(encoder.flush())
    hdr = struct.pack(">IIBBBBB", w, h, 8, 2 if colored else 0, 0, 0, 0)
    note = (b"Description\0Inferred candidate room interiors; archived; not verified native masks or calibrated for navigation"
            if colored else b"Description\0Archived MRPT 1.5.7 reference log-odds image; y reversed; not calibrated for navigation"
            if reference else b"Description\0Archived raw native grid; storage row order; not calibrated for navigation")
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", hdr) + chunk(b"tEXt", note)
            + chunk(b"IDAT", b"".join(pieces)) + chunk(b"IEND", b""))

STRONG_CROP_LUT = bytes(1 if CROP_THRESHOLD <= v <= 256-CROP_THRESHOLD else 0 for v in range(256))

def content_crop(metadata, cells, labels=None):
    """Display-only 5% padding. Ignore weak signed MRPT noise if stronger cells exist.

    Reference images use abs(signed cell) >= 16, retaining all disconnected
    strong regions. If none qualify, use non-neutral cells, then full grid.
    Raw diagnostics keep the legacy nonzero crop. Full grid stays available.
    """
    validate(metadata, cells, metadata["device_mac"], labels=labels)
    w, h = metadata["width"], metadata["height"]
    reference = metadata["format"] in (REFERENCE_FORMAT, ROOM_FORMAT)
    def bounds(strong):
        xmin, ymin, xmax, ymax = w, h, 0, 0
        for y in range(h):
            row = cells[y*w:(y+1)*w]
            if strong:
                row = row.translate(STRONG_CROP_LUT)
            if not row.strip(b"\0"):
                continue
            left = w-len(row.lstrip(b"\0"))
            right = len(row.rstrip(b"\0"))
            r = h-1-y if reference else y
            xmin, xmax = min(xmin,left), max(xmax,right)
            ymin, ymax = min(ymin,r), max(ymax,r+1)
        return (xmin,ymin,xmax,ymax) if xmax>xmin and ymax>ymin else None
    box = (bounds(True) if reference else None) or bounds(False)
    if box is None:
        return [0,0,w,h]
    xmin,ymin,xmax,ymax = box
    pad = max(2, math.ceil(max(xmax-xmin,ymax-ymin)*0.05))
    return [max(0,xmin-pad),max(0,ymin-pad),min(w,xmax+pad),min(h,ymax+pad)]

def snapshot_attributes(metadata, now=None):
    now = now or datetime.now(timezone.utc)
    stamp = captured_at(metadata["captured_at"], now)
    attrs = {
        "source": "native_archive",
        "preview_revision": sha(canonical(metadata)),
        "crop_mode": "strong_signed_16_with_nonzero_fallback" if metadata["format"] in (REFERENCE_FORMAT, ROOM_FORMAT) else "raw_nonzero",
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
    if metadata["format"] == ROOM_FORMAT:
        res = metadata["bounds_and_resolution"][4]
        attrs.update(candidate_interiors_only=True, room_masks_verified=False,
                     candidate_rooms=[{"room_id": r["room_id"], "area_m2": round(r["cells"]*res*res,3),
                                       "color": ROOM_PALETTE[i%len(ROOM_PALETTE)]}
                                      for i,r in enumerate(metadata["rooms"])],
                     unassigned_area_m2=round(metadata["unassigned_free_cells"]*res*res,3))
    return attrs
