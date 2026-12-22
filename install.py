#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Install only the standalone component and dashboard asset. Dry run by default."""
import argparse
import os
from pathlib import Path
import tempfile

import build_candidate as build

COMPONENT = "custom_components/viomi_v8_local"
CARD = "www/viomi-native-map-card.js"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def install(config, apply=False):
    build.bundle()  # Check the entire allowlist before any writes.
    base = config.resolve(strict=True)
    check((base / "configuration.yaml").is_file(), "Expected an HA configuration directory")
    for folder in ("custom_components", "www", COMPONENT):
        p = base / folder
        check(not p.is_symlink() and (not p.exists() or p.is_dir()), f"Unsafe path: {folder}")
    check(not os.path.lexists(base / "custom_components/xiaomi_viomi"),
          "Existing xiaomi_viomi installation. Use a separate HA instance.")
    files = {f: build.read(build.ROOT, f) for f in build.FILES
             if f.startswith(COMPONENT + "/") or f == CARD}
    if (base / COMPONENT).exists():
        for path in (base / COMPONENT).rglob("*"):
            rel = path.relative_to(base).as_posix()
            check(not path.is_symlink(), "Unexpected link: " + rel)
            if path.is_file() and "__pycache__" not in path.parts:
                check(rel in files, "Unrecognized installation: " + rel)
    missing = []
    for name, data in files.items():
        dest = base / name
        for parent in dest.relative_to(base).parents:
            check(not (base / parent).is_symlink(), "Unexpected link: " + str(parent))
        if os.path.lexists(dest):
            check(not dest.is_symlink() and dest.is_file() and dest.read_bytes() == data,
                  "Conflict, no overwrite: " + name)
        else:
            missing.append(name)
    if not apply or not missing:
        return missing
    created = []
    try:
        # Publish complete files with no-clobber semantics on the target filesystem.
        for name in sorted(missing, key=lambda n: n.endswith("manifest.json")):
            dest = base / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=dest.parent) as tmp:
                tmp.write(files[name])
                tmp.flush()
                os.fchmod(tmp.fileno(), 0o644)
                os.fsync(tmp.fileno())
                os.link(tmp.name, dest)
                created.append((dest, os.fstat(tmp.fileno())))
        for name, data in files.items():
            check((base / name).read_bytes() == data, "Readback failed: " + name)
    except BaseException:
        for path, info in reversed(created):
            if path.exists() and os.path.samestat(path.lstat(), info):
                path.unlink()
        raise
    return missing


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("/config"))
    parser.add_argument("--apply", action="store_true", help="Write missing files")
    args = parser.parse_args()
    try:
        changes = install(args.config, args.apply)
    except (ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))
    print("Installed and verified" if args.apply else "Plan only", len(changes), "new files")
    for path in changes:
        print(path)
    if args.apply and changes:
        print("Restart HA Core once, add Viomi V8 Local Map Manager, then run panels.py.")


if __name__ == "__main__":
    main()
