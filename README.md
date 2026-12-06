# Viomi V8 Local Map Manager for Home Assistant

[![Offline checks](https://github.com/petec999/viomi-v8-local-map-manager/actions/workflows/viomi-public.yml/badge.svg)](https://github.com/petec999/viomi-v8-local-map-manager/actions/workflows/viomi-public.yml)

**Release candidate: 0.1.0-rc.4 (offline toolkit, owner setup and HA deployment architecture).** Licensed under [Apache-2.0](LICENSE); see [third-party attribution](NOTICE.md). No stable hardware-control release is asserted.

Inspect archived Viomi V8 visualization maps, generate standalone PNG/SVG previews and audit virtual wall records without connecting to a vacuum, Home Assistant or Xiaomi Cloud. This is the first portable module of a larger project investigating stock-firmware map management.

## Features

- Bounded zlib decoding with section-level diagnostics and SHA-256 source fingerprints.
- PNG and self-contained SVG floor previews, room labels, virtual walls and cleaning areas where coordinates can be interpreted.
- Restriction-record inspection: absent section is not the same as an explicitly empty list; duplicates and unknown metadata are retained.
- Strict mode rejects partial layouts, unknown flags and inferred section boundaries.
- No third-party Python runtime dependencies. No embedded household addresses, credentials or private maps. The offline parsers do not issue device commands. The separate optional owner setup script does modify authentication and startup configuration when explicitly invoked on the authorized device.

## Home Assistant deployment

[Home Assistant installation path and architecture](docs/HOME-ASSISTANT.md) describes the local MiIO integration, map-image provider, dedicated SSH connection and HA-side native map controller. The reference household deployment is not yet a portable public HA integration; the current candidate does not install it. Temporary transaction code executes on the robot through SSH, without a required resident map daemon.

## Getting started with native access (optional)

[**USB ADB → SSH setup for Viomi V8 (Windows / stock firmware)**](docs/ADB-SSH.md) — a consolidated guide and [guarded interactive setup script](tools/prepare-ssh.sh) covering the brief ADB window, maintenance boot, the stock boot-time password overwrite, persistent password setup and optional dedicated key authentication. The manual fix and reboot marker were documented on the reference unit, and the owner confirmed password persistence after reboot. The new wrapper has offline tests; independent physical reproduction remains pending. SSH is not required for the offline tools below.

## Quick start

Requirements: Python 3.10 or later on Linux (CI verified on 3.10 and 3.13), and a local exported **zlib-compressed visualization map**. The output directory must support hard links for atomic publication. Other platforms are not yet qualified. Clone this standalone repository or check out a pinned candidate checkpoint. All commands below run from the repository root.

```sh
python3 audit-map-sections.py --self-test
python3 audit-wall-readback.py --self-test
python3 -m unittest discover -s tests -v
python3 audit-map-sections.py floor.bin
python3 audit-map-sections.py --strict floor.bin
python3 audit-map-sections.py --preview-dir ./previews floor.bin
python3 audit-wall-readback.py floor.bin
```

Normal inspection may return partial results with explicit warnings. Strict mode is conservative, not a proof of format correctness. Overlays use the reference 800 × 800 grid (0.05 m/cell); other grid sizes omit overlays. PNG/SVG are visualization files, not a navigation backup. The tools do not overwrite existing conflicting preview files. Identical previews can be reused. Input streams are capped at 32 MiB (compressed and decompressed), list records at 10,000, map names at 256 and history points at 1,000,000. These are toolkit resource limits, not claims about firmware capabilities.

## Compatibility and evidence

Research hardware: Viomi V8, firmware 3.5.3_0017. Compatibility with other variants and all firmware revisions has not been established. The test corpus is synthetic; it checks malformed inputs, orientations, masks, SVG escaping, output conflicts, inferred boundaries and restriction records. Public test fixtures do not contain real floor plans.

Original source CI: [run 47632080088](https://github.com/petec999/home-iot-telemetry/actions/runs/47632080088), source commit `87105afa3d27cd201eca1d27fb8f76a9ec106293`: both Python versions passed compilation, two parser self-tests and 15 unittest cases. No hardware commands were issued by CI. The original source candidate also passed [packaging and extracted-archive tests](https://github.com/petec999/home-iot-telemetry/actions/runs/47632399385). Standalone CI is configured to repeat these checks.

## What this release candidate does NOT do

- Export maps from the cloud or device, install a Home Assistant integration, or control the vacuum.
- Restore native SLAM data, switch between floors, edit firmware or enforce virtual walls.
- Verify that an archived visualization map matches the current physical or navigation map.

The broader project's same-map native replay on stock firmware has separate hardware evidence; it does not establish two-floor restoration. The public integration and interactive HA card need their own installation, regression and hardware gates before release.

## Development and privacy

This standalone repository contains the portable deliverable only. It was extracted from the [tested source checkpoint](https://github.com/petec999/home-iot-telemetry/tree/f3d868f0ef4e08bebdd391f9c6521209dbab124d/home_assistant/viomi/public). No household history, live map archives, SSH configuration or experimental device-control installers are imported. The home deployment continues independently. Report errors with synthetic/redacted fixtures, Python version, firmware version and minimal steps. Never attach credentials, tokens, SSH keys, actual home geometry or private screenshots. See [release policy](RELEASE.md), [credits and license notices](NOTICE.md) and [changelog](CHANGELOG.md).

## Internal packaging

The [candidate manifest](candidate-manifest.json) pins every included source file to its Git blob hash. To check or build a local review archive (not publish a release):

```sh
python3 build_candidate.py --self-test
python3 build_candidate.py --output /tmp/viomi-offline-0.1.0-rc.4.zip
```

The archive is deterministic and contains only explicitly allowlisted files. Existing output files are not overwritten. The project license and upstream notices are included in the archive. This is a candidate for review, not a stable release.
