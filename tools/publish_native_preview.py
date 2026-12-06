#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Publish a verified diagnostic native snapshot for the local HA image entity.

No SSH, device commands, or HA API writes. Only a private local preview file.
"""
import argparse
import importlib.util
from pathlib import Path
import zipfile

if __package__:
    from . import native_inspect
else:
    import native_inspect

# Load the shared pure-Python validator without importing the HA component
# package (whose __init__ requires HA). The path is fixed within this release.
MODULE_PATH = Path(__file__).resolve().parents[1] / "custom_components/viomi_v8_local/native_preview.py"
_spec = importlib.util.spec_from_file_location("viomi_native_preview", MODULE_PATH)
preview = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(preview)

def _prepare_source(archive, expected_mac, render="mrpt-reference"):
    preview.require(render in ("mrpt-reference", "raw"), "Unknown render mode")
    manifest, files = native_inspect.read_snapshot(archive)
    mac = preview.normalize_mac(expected_mac)
    preview.require(manifest.get("device_mac") == mac,
                    "Archive lacks matching captured MAC; recapture with rc.7 or later")
    report, cells = native_inspect.inspect_files(files)
    preview.require(report["consistent_map_set"], "Native map set is inconsistent")
    grid = report["finished_grid"]
    metadata = {
        "format": preview.REFERENCE_FORMAT if render == "mrpt-reference" else preview.FORMAT,
        "device_mac": mac,
        "captured_at": manifest["captured_at"],
        "map_id": report["map_id"],
        "floor_label": manifest["floor_label_user_supplied"],
        "width": grid["width"],
        "height": grid["height"],
        "grid_sha256": grid["cells_sha256"],
        "source_manifest_sha256": preview.sha(preview.canonical(manifest)),
        "snapshot_only": True,
        "calibrated_navigation_image": False,
        "active_map_verified": False,
    }
    if render == "mrpt-reference":
        metadata["bounds_and_resolution"] = grid["bounds_and_resolution_raw"]
    preview.validate(metadata, cells, mac)
    return metadata, cells, files

def prepare(archive, expected_mac, render="mrpt-reference"):
    metadata, cells, _ = _prepare_source(archive, expected_mac, render)
    return metadata, cells

def prepare_rooms(archive, expected_mac):
    # Lazy import avoids the existing offline overlay's dependency on preview.
    if __package__:
        from . import native_room_masks
    else:
        import native_room_masks
    metadata, cells, files = _prepare_source(archive, expected_mac)
    report, labels, _, grid, checked_cells = native_room_masks.inspect(files)
    preview.require(report["map_id"] == metadata["map_id"] and
                    grid["cells_sha256"] == metadata["grid_sha256"] and checked_cells == cells,
                    "Candidate rooms disagree with archive grid")
    preview.require(report["candidate_interiors_only"] is True and report["room_masks_verified"] is False,
                    "Unexpected room reconstruction claims")
    labels = bytes(labels)
    metadata.update(format=preview.ROOM_FORMAT, labels_sha256=preview.sha(labels),
                    rooms=[{k: r[k] for k in ("room_id","cells","weak_cells","strong_cells")}
                           for r in report["rooms"]],
                    unassigned_free_cells=report["unassigned_free_cells"],
                    boundary_free_cells=report["boundary_free_cells"],
                    candidate_interiors_only=True, room_masks_verified=False)
    preview.validate(metadata, cells, metadata["device_mac"], labels=labels)
    return metadata, cells, labels

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--mac", required=True, help="Expected Wi-Fi MAC of the configured HA robot")
    parser.add_argument("--config-dir", type=Path, default=Path("/config"))
    parser.add_argument("--render", choices=("mrpt-reference", "raw", "rooms"), default="mrpt-reference",
                        help="Reference grayscale (default), raw storage display, or diagnostic candidate room colors")
    parser.add_argument("--replace", action="store_true", help="Explicitly replace this device's previous valid preview")
    args = parser.parse_args()
    if args.render == "rooms":
        metadata, cells, labels = prepare_rooms(args.archive, args.mac)
    else:
        metadata, cells = prepare(args.archive, args.mac, args.render)
        labels = None
    preview.publish(args.config_dir, metadata, cells, args.mac, replace=args.replace, labels=labels)
    print("PASS: private native archive preview published; HA image polling will pick it up.")
    print("Historical diagnostic grid only; current map identity and navigation calibration NOT verified.")

if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile, RuntimeError) as err:
        raise SystemExit("ERROR: " + (str(err) if isinstance(err, ValueError) else "Invalid archive or local preview operation failed")) from None
