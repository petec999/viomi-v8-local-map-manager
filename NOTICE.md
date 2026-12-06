Viomi V8 Local Map Manager
Copyright 2026 petec999 and project contributors (original contributions only).
Licensed under the Apache License, Version 2.0; see LICENSE.

## Third-party attribution

The Viomi visualization format interpretation in audit-map-sections.py and
viomi_archive_preview.py is based on the Viomi map parser by Piotr Machowski.
The upstream library credits halfbakery for its original implementation in
Xiaomi Cloud Map Extractor. The map flag definitions, coordinate conventions
and pixel codes are informed by that work. This project adds its own bounded
section auditing, restriction-record inspection, standalone PNG/SVG rendering,
synthetic tests, documentation and reproducible packaging. Those changes do
not transfer ownership of the upstream work.

- vacuum-map-parser-viomi v0.1.3 (reference version reviewed):
  Copyright 2023 Piotr Machowski; Apache-2.0.
  Source: https://github.com/PiotrMachowski/Python-package-vacuum-map-parser-viomi/tree/v0.1.3
  Original license: licenses/viomi-parser-LICENSE.txt
  Relevant upstream files: src/vacuum_map_parser_viomi/map_data_parser.py,
  src/vacuum_map_parser_viomi/image_parser.py.
  Upstream LICENSE Git blob: 52aa60176d15fa98c5b245eb748645d269dac00b.
- Historical predecessor, Xiaomi Cloud Map Extractor:
  Copyright (c) 2020 Piotr Machowski; MIT License.
  Source: https://github.com/PiotrMachowski/Home-Assistant-custom-components-Xiaomi-Cloud-Map-Extractor
  Original license: licenses/xiaomi-cloud-map-extractor-LICENSE.txt
  Reviewed LICENSE Git blob: 6d56b8e0ad3c0fbad40d655fb7ef8acabee7d6b5.
  Attribution: halfbakery (original Viomi implementation).

The reviewed v0.1.3 reference is not asserted to be the exact historical
revision used for every earlier development change. The original source
checkpoint did not record that revision. We preserve both upstream licenses
and attribution and document the files reviewed; there is no blanket claim
over all upstream intellectual property. The standalone toolkit imports no
third-party Python packages at runtime. No vendor firmware, binaries, maps,
tokens, private SSH keys, Google Platform-Tools or Dropbear distributions
are included; ADB/SSH commands in the documentation refer to external tools.

The portable custom_components/viomi_v8_local component is adapted from the
household install-viomi-local.py source at home-iot-telemetry commit
005148c0391548bbed06a635c6a09da4c71c5146 (0.1.11 baseline). It preserves the
embedded MIT text, Copyright (c) 2021 Artem Poliukhovych, in its own LICENSE.
Modifications include a distinct config domain, narrowed commands, status
and polling fixes, fresh position validation and portable packaging. The
HA component depends on Home Assistant and python-miio/construct; those
packages are not vendored. The native collector is a new bounded read-only
implementation based on the verified stock map file inventory; the legacy
write controller is not shipped. The portable native_mrpt.py inspector is
extracted from inspect-viomi-native-snapshot.py in the project's historical
v0.16 evidence bundle (viomi-native-ssh-capture.py, Git blob
1f722d06c80cb10ef02de229c5a31c65f80e93ea at the same household checkpoint).
The parser grammar was reconstructed from stock 0017 serialization routines;
MRPT framing and CPose2D encoding follow the upstream MRPT 1.5.7 format.
This package includes no vendor binary or MRPT library source. Modifications
add bounded object counts, a standalone ZIP inspector and raw-grid preview. The rc.8 renderer independently implements the MRPT 1.5.7 log-odds formula and metric frame conventions described by the upstream headers (see docs/NATIVE-RENDERING.md); no MRPT C++ implementation or library is redistributed. Additional bundled
third-party material requires provenance/license review. Trademarks belong to their
respective owners; this is an independent project, not vendor support.

## Scope of the project license

Apache-2.0 applies to original project contributions and modifications for
which the maintainers have rights. Existing third-party licenses and notices
remain applicable to their respective material. No rights are asserted over
proprietary firmware or private data. See the full texts under licenses/.
