#!/usr/bin/env python3
"""Build a reproducible INTERNAL candidate ZIP from an explicit file allowlist.

This is not a publication command. Review NOTICE.md before redistribution.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parent
VERSION = "0.2.0-beta.1"
FILES = (
    "hacs.json", "docs/MARKETPLACE.md", "tests/test_marketplace.py",
    "custom_components/viomi_v8_local/dashboard.py",
    "custom_components/viomi_v8_local/panel_model.py",
    "custom_components/viomi_v8_local/www/viomi-native-map-card.js",
    "custom_components/viomi_v8_local/brand/icon.png",
    "custom_components/viomi_v8_local/brand/icon@2x.png",
    "install.py", "panels.py", "docs/TESTERS.md", "tests/test_tester_setup.py",
    "tools/floor_bridge.py", "tools/floor_transfer.py", "tests/test_floor_bridge.py",
    "custom_components/viomi_v8_local/operations.py", "docs/OPERATIONS.md",
    "README.md", "CHANGELOG.md", "RELEASE.md", "NOTICE.md", "LICENSE",
    "licenses/viomi-parser-LICENSE.txt", "licenses/xiaomi-cloud-map-extractor-LICENSE.txt",
    "docs/ADB-SSH.md", "docs/HOME-ASSISTANT.md", "tools/prepare-ssh.sh",
    "audit-map-sections.py", "audit-wall-readback.py", "viomi_archive_preview.py",
    "tests/test_audit_guards.py", "tests/test_viomi_archive_preview.py",
    "custom_components/viomi_v8_local/__init__.py",
    "custom_components/viomi_v8_local/const.py",
    "custom_components/viomi_v8_local/manifest.json",
    "custom_components/viomi_v8_local/config_flow.py",
    "custom_components/viomi_v8_local/telemetry.py",
    "custom_components/viomi_v8_local/vacuum.py",
    "custom_components/viomi_v8_local/sensor.py",
    "custom_components/viomi_v8_local/strings.json",
    "custom_components/viomi_v8_local/translations/en.json",
    "custom_components/viomi_v8_local/translations/pl.json",
    "custom_components/viomi_v8_local/LICENSE",
    "custom_components/viomi_v8_local/coordinator.py",
    "tools/native_capture.py",
    "tools/check-ha-access.py",
    "tests/test_native_capture.py",
    "tests/ha_runtime_smoke.py",
    "tools/native_mrpt.py",
    "tools/native_inspect.py",
    "tests/test_native_inspect.py",
    "custom_components/viomi_v8_local/native_preview.py",
    "tools/publish_native_preview.py",
    "custom_components/viomi_v8_local/image.py",
    "tests/test_native_preview.py",
    "docs/NATIVE-RENDERING.md",
    "tools/native_room_overlay.py",
    "tests/test_native_room_overlay.py",
    "docs/NATIVE-ROOMS.md",
    "www/viomi-native-map-card.js",
    "tests/test_native_card.cjs",
    "docs/NATIVE-CARD.md",
    "tools/native_room_masks.py",
    "tests/test_native_room_masks.py",
    "docs/NATIVE-INTERIORS.md",
    "tests/test_colored_native_preview.py",
    "tools/refresh_native_preview.py",
    "tests/test_native_refresh.py",
    "docs/NATIVE-REFRESH.md",
    "tools/observe_native_pose.py",
    "tests/test_native_pose_observation.py",
    "docs/NATIVE-POSE.md",
    "custom_components/viomi_v8_local/native_floors.py",
    "custom_components/viomi_v8_local/select.py",
    "tools/native_floor_library.py",
    "tests/test_native_floors.py",
    "docs/NATIVE-FLOORS.md",
    "tools/native_transfer_plan.py",
    "tests/test_native_transfer_plan.py",
    "tests/test_native_off_dock.py",
    "docs/NATIVE-TRANSFER.md",
    "tools/native_transfer_journal.py",
    "tests/test_native_transfer_journal.py",
    "docs/NATIVE-TRANSFER-JOURNAL.md",
    "tools/native_service_preflight.py",
    "tests/test_native_service_preflight.py",
    "docs/NATIVE-SERVICE-PREFLIGHT.md",
    "tools/native_transfer_session.py",
    "tests/test_native_transfer_session.py",
    "docs/NATIVE-TRANSFER-SESSION.md",
    "tools/native_transfer_executor.py",
    "tests/test_native_transfer_executor.py",
    "docs/NATIVE-TRANSFER-EXECUTOR.md",
    "tools/native_ssh_transport.py",
    "tests/test_native_ssh_transport.py",
    "docs/NATIVE-SSH-TRANSPORT.md",
    "docs/REFERENCE-HARDWARE.md",
    "tools/no_dock_experiment.py", "tests/test_no_dock_experiment.py",
    "docs/NO-DOCK-ACQUISITION.md", "docs/FEATURE-PARITY.md",
    "docs/USER-GUIDE.md", "tests/test_documentation.py",
    "build_candidate.py",
)
MANIFEST = "candidate-manifest.json"
LIMIT = 1024 * 1024

def require(condition, message):
    if not condition:
        raise ValueError(message)

def read(root, name):
    path = root / name
    # Check each component below the trusted root, including the tests directory.
    p = root
    for part in Path(name).parts:
        p = p / part
        require(not p.is_symlink(), "Symlink source: " + name)
    require(path.is_file(), "Missing file: " + name)
    with path.open("rb") as f:
        data = f.read(LIMIT + 1)
    require(len(data) <= LIMIT, "Oversized source: " + name)
    return data

def git_blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()

def bundle(root=ROOT):
    raw = read(root, MANIFEST)
    m = json.loads(raw)
    require(m["version"] == VERSION and m["classification"] == "internal-release-candidate",
            "Wrong candidate version/classification")
    require(bool(re.fullmatch(r"[a-f0-9]{40}", m["source_commit"])), "Invalid source pin")
    require(set(m["files"]) == set(FILES), "Unexpected manifest entries")
    content = {}
    for name in sorted(FILES):
        expected = m["files"][name]
        data = read(root, name)
        require(git_blob(data) == expected, "Source hash mismatch: " + name)
        if name.endswith(".py"):
            compile(data, name, "exec", dont_inherit=True)
        content[name] = data
    content[MANIFEST] = raw
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_STORED) as z:
        for name, data in sorted(content.items()):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, data)
    return out.getvalue()

def selftest():
    data = bundle()
    require(data == bundle(), "Non-reproducible ZIP")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        require(z.testzip() is None, "ZIP CRC check failed")
        require(set(z.namelist()) == set(FILES) | {MANIFEST}, "Unexpected ZIP entries")
        for name in z.namelist():
            require(z.read(name) == read(ROOT, name), "ZIP content mismatch")
    print("PASS: allowlist, source hashes and deterministic candidate ZIP")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--self-test", action="store_true")
    g.add_argument("--output", type=Path)
    a = p.parse_args()
    if a.self_test:
        selftest()
    else:
        data = bundle()
        with a.output.open("xb") as f:
            f.write(data)
        print("INTERNAL candidate:", a.output)
        print("SHA256:", hashlib.sha256(data).hexdigest())

if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, SyntaxError) as e:
        raise SystemExit("ERROR: " + str(e)) from None
