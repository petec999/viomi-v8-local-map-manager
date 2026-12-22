#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Read-only comparison with known reference code. Never import HA or read map data."""
import argparse
from hashlib import sha256
import os
from pathlib import Path

EXPECTED = {
    "custom_components/xiaomi_viomi/__init__.py": "fb0227c0db712187562a05b2aacb407cae5fd7e1991861736afadb33306a0db1",
    "custom_components/xiaomi_viomi/manifest.json": "535a8e6d8674a50bca55b4aedc871c128262b3480c4c5608128a432f035449ac",
    "viomi-map-manager/floor-bridge.py": "4604d24aadd88f1c981d010fb0073e1466f669ddc3af1debb302feaaf030f044",
    "viomi-map-manager/viomi_native_preview.py": "bc75ffe5ea2356b2fd8bd45702577abeaf012f266942587518a278057ee3c001",
    "www/viomi/viomi-room-map.js": "d55bcc0a5544ceed57aac2a3b722a165329aa27eb177fcfb518a3c031b76a198",
    "www/viomi/viomi-parter-5489b092708b.js": "5489b092708bfea6275641b7e97977f0307591e21c1b55434ecf47f8388efa31",
    "viomi-map-manager/floor-bridge-control.py": "4013b9f2ccfbf7bcf1c37e4558614cfe3ef5bcf99d7a43f75d6f044870d311a3"
}


def verify(base, expected=EXPECTED):
    base = base.resolve(strict=True)
    for name in ("viomi-map-manager/floor-control/pending.json",
                 "custom_components/viomi_v8_local"):
        if os.path.lexists(base / name):
            raise ValueError("Check pending transfer or duplicate integration before maintenance")
    for name, digest in expected.items():
        relative = Path(name)
        path = base / relative
        if any((base / p).is_symlink() for p in (relative, *relative.parents)):
            raise ValueError("Symlink in reference path")
        if not path.is_file() or path.stat().st_size > 2_000_000:
            raise ValueError("Missing or unexpected file: " + name)
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("Version differs: " + name)
    return len(expected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("/config"))
    args = parser.parse_args()
    try:
        print(verify(args.config), "reference files match")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
