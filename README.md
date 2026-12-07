# Viomi V8 Local Map Manager for Home Assistant

[![Offline checks](https://github.com/petec999/viomi-v8-local-map-manager/actions/workflows/viomi-public.yml/badge.svg)](https://github.com/petec999/viomi-v8-local-map-manager/actions/workflows/viomi-public.yml)

**Release candidate: 0.1.0-rc.25 (complete SSH key enrollment guide).** Licensed under [Apache-2.0](LICENSE); see [third-party attribution](NOTICE.md). No stable hardware-control release is asserted.

Connect the stock Viomi V8 to Home Assistant over local MiIO, monitor its telemetry and basic controls, and collect diagnostic native-map files over owner-authorized SSH and inspect their reconstructed MRPT structures entirely offline. Offline tools also inspect visualization archives, generate PNG/SVG previews and audit restriction records. Native restoration and interactive map controls are not yet shipped.

## Features

- Bounded zlib decoding with section-level diagnostics and SHA-256 source fingerprints.
- PNG and self-contained SVG floor previews, room labels, virtual walls and cleaning areas where coordinates can be interpreted.
- Restriction-record inspection: absent section is not the same as an explicitly empty list; duplicates and unknown metadata are retained.
- Strict mode rejects partial layouts, unknown flags and inferred section boundaries.
- Offline parsers and native collector use Python's standard library; the HA component uses pinned python-miio requirements. No embedded household addresses, credentials or private maps. The optional owner setup script modifies authentication/startup configuration only when explicitly invoked on the authorized device.

## Home Assistant deployment

**Choose the appropriate track.** The current public toolkit is rc.25; the packaged HA component remains 0.1.0rc15. A newer toolkit does not imply a newer HA component. Existing reference installations should not be overwritten with this standalone component or run a second local poller for the same robot. See [feature comparison, missing functions and migration priorities](docs/FEATURE-PARITY.md).

[**Install and configure the HA component**](docs/HOME-ASSISTANT.md) — a manual candidate installation for a fresh/test HA instance, with its own domain and config flow. Includes the native collector and access check; no resident map daemon or firmware replacement. Do not run two local polling integrations for one device. Independent clean-install and hardware qualification remain pending.

## Getting started with native access (optional)

[**USB ADB → SSH setup for Viomi V8 (Windows / stock firmware)**](docs/ADB-SSH.md) — a consolidated guide and [guarded interactive setup script](tools/prepare-ssh.sh) covering the brief ADB window, maintenance boot, the stock boot-time password overwrite, persistent password setup, dedicated HA key enrollment, independently verified host-key pinning and key-only authentication. The manual fix and reboot marker were documented on the reference unit, and the owner confirmed password persistence after reboot. The new wrapper has offline tests; independent physical reproduction remains pending. SSH is not required for the offline tools below.

## Local native archive image in Home Assistant

The new image entity is populated by the [private archive publisher](tools/publish_native_preview.py). Capture a new native ZIP with rc.7 or later (records the verified device MAC), then publish the validated archive from the HA terminal. The entity displays an MRPT-reference grayscale map from signed 8-bit log-odds and reversed storage rows by default, without fetching a cloud image. Use `--render raw` to retain the old unsigned storage-order image. It is an archive image, not a live or navigation-calibrated map; its original capture time and explicit status flags remain visible. Missing or invalid preview data makes the entity unavailable. See [native rendering evidence](docs/NATIVE-RENDERING.md) and the [complete instructions](docs/HOME-ASSISTANT.md#4c-display-the-private-native-archive-in-ha).

## Native dashboard card

The new [read-only HA card](docs/NATIVE-CARD.md) fits the native archive with 5% padding and retains a full-frame option. The MiIO position poll targets 15 seconds while active; the red marker is implemented but withheld for archives until a separate live source verifies matching map identity and pose registration. No map commands are attached.

## Reference hardware observations

The [reference hardware evidence](docs/REFERENCE-HARDWARE.md) records the successful synthetic SSH roundtrip and real native source capture. rc.22 corrects normal-service preflight to require the observed six-process Monitor topology, including a sleeping supervised upgrade daemon. The corrected normal-mode guard subsequently passed on the reference unit. Maintenance remains strictly guarded and unqualified for a distinct-map transfer.

## SSH transport and stock-shell qualification

The [SSH transport probe](docs/NATIVE-SSH-TRANSPORT.md) checks command availability and can explicitly test a generated binary tar/copy/compare/rename/readback roundtrip in /tmp. The pose observer now computes native fingerprints locally, without requiring remote sha256sum. No live map-write adapter is enabled.

## Local shell transfer executor rehearsal

The [shell executor rehearsal](docs/NATIVE-TRANSFER-EXECUTOR.md) exercises actual POSIX shell staging, byte comparisons, atomic rename, quarantine, readback and durable-intent recovery in a generated local fixture. No live SSH write transport is included.

## Service-bound transfer session

The [transfer session](docs/NATIVE-TRANSFER-SESSION.md) binds the isolated local journal rehearsal to source normal/maintenance evidence, and compares separately observed target fingerprints before and after a normal reboot. It does not execute a hardware transfer or establish physical localization.

## Read-only service-state preflight

The [service observation tool](docs/NATIVE-SERVICE-PREFLIGHT.md) checks reference autostart, known process identities, boot transitions and native/configuration file fingerprints using bounded SSH reads and local SHA-256. It observes an existing normal or maintenance state; it never changes services, reboots or writes device maps. Full isolation and physical restoration are not qualified.

## Durable local transfer rehearsal

The [local filesystem simulator](docs/NATIVE-TRANSFER-JOURNAL.md) adds an intent journal, atomic staging, quarantine and restart recovery to the offline transfer model. Synthetic tests abruptly terminate a child process during forward transfer and rollback, then verify exact archived bytes. This is not a robot executor or a power-loss qualification.

## Native floor transfer planning (offline only)

The [transfer planner](docs/NATIVE-TRANSFER.md) validates distinct named archives and a separate exact source capture, then exercises rollback and completion at every modeled atomic file boundary. It produces a private report, not a device command. The new supervised [off-dock capture option](docs/NATIVE-FLOORS.md) supports a stationary upper floor without a dock. Real distinct-floor restore and physical localization remain unqualified.

## Named floor archives

The new [private floor library](docs/NATIVE-FLOORS.md) retains complete device-bound snapshots under owner-supplied names, rejects duplicate native IDs and identical grids, and exposes a separate HA select and image for reviewing saved floors. Latest automatic refresh stays independent. Selection never loads a map into the robot, and archive images do not show a live marker.

## Native pose observation

The optional [read-only pose observation](docs/NATIVE-POSE.md) brackets a fresh MiIO position with matching hashes of the persisted native map, catalog and scheme from the same boot. It saves a private diagnostic report and optional red-point SVG; it does not attest physical registration or enable the live marker. Run only during an existing supervised cleaning/returning session.

## Automatic local archive refresh

The optional [read-only refresh worker](docs/NATIVE-REFRESH.md) combines docked-state checks, two matching SSH captures, native validation and atomic private preview publication. Run a single attempt or opt into periodic foreground operation (default five-minute delay). It retains previous previews on skipped/invalid captures and refuses a concurrent manual change. HA displays the last attempt status separately from the captured map timestamp. No background service is installed, and archives never enable the live position marker.

## Colored native archive in HA

Publish a device-bound, consistent capture with `tools/publish_native_preview.py --render rooms` to display reconstructed candidate room interiors in the private image entity, with room-area legend and unassigned space. Ambiguous reconstruction fails without replacing the existing preview. The card now ignores weak signed log-odds when stronger content is available, preserves 5% padding, and has a full-frame toggle. See [card instructions](docs/NATIVE-CARD.md). No live-map or navigation claim is made.

## Native room interiors (diagnostic)

The new [room-interior tool](docs/NATIVE-INTERIORS.md) reconstructs candidate interior cells using native packed barriers and four-connected seed components at three freeness thresholds. It refuses overlapping room components and unstable areas, leaves unassigned space untouched, and can write a private colored SVG. It does not assert verified native masks or enable navigation.

## Native room-boundary diagnostics

The new [room overlay tool](tools/native_room_overlay.py) matches reconstructed native area IDs and anchors to catalog rooms and corroborates boundary candidates against packed grid cells. It writes a private standalone SVG with isolated colored cell marks on the local MRPT-reference image. No contours are filled or closed; no room masks or navigation claims are made. See [evidence and usage](docs/NATIVE-ROOMS.md).

## Inspect native map snapshots

The new [native inspector](tools/native_inspect.py) validates the exact diagnostic ZIP manifest and hashes, decodes the reconstructed stock 0017 MRPT map list, scheme and finished grid, and compares their geometry. It can write a private grayscale PNG of the serialized cell bytes without Xiaomi Cloud. The raw preview is not calibrated for navigation and makes no occupancy-probability or room-boundary claim. Native restore, live rendering and physical localization remain unqualified.

```sh
python3 tools/native_mrpt.py --self-test
python3 tools/native_inspect.py /path/to/private/ground-native.zip
# The destination directory must exist and have private permissions (0700).
python3 tools/native_inspect.py /path/to/private/ground-native.zip --preview /path/to/private/raw-grid.png
```

See the [HA deployment guide](docs/HOME-ASSISTANT.md) for capture and inspection prerequisites. Never treat a successful grammar check as proof of a complete restorable map.

## Offline toolkit quick start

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

Original source CI: [run 47632080088](https://github.com/petec999/home-iot-telemetry/actions/runs/47632080088), source commit `87105afa3d27cd201eca1d27fb8f76a9ec106293`: both Python versions passed compilation, two parser self-tests and 15 unittest cases. No hardware commands were issued by CI. The original source candidate also passed [packaging and extracted-archive tests](https://github.com/petec999/home-iot-telemetry/actions/runs/47632399385). Standalone CI repeats these checks and adds synthetic native-capture/telemetry/MRPT fixtures and a separate HA runtime import/poll smoke test. The rc.6 CI completed successfully, including the HA 2026.12 runtime smoke test ([run 47646914477](https://github.com/petec999/viomi-v8-local-map-manager/actions/runs/47646914477)). rc.23 completed both offline Python jobs and the HA runtime job ([run 47691643437](https://github.com/petec999/viomi-v8-local-map-manager/actions/runs/47691643437)). See Actions for actual outcomes of newer commits.

## What this release candidate does NOT do

- Fetch live cloud map images, implement room/zone controls, expose arbitrary MiIO commands or install a HACS release.
- Provide a qualified native SLAM restore executor, switch between floors, edit firmware or enforce virtual walls.
- Verify that an archived visualization map matches the current physical or navigation map.

The broader project's same-map native replay on stock firmware has separate hardware evidence; it does not establish two-floor restoration. The public component and collector are release candidates. The local archive image entity includes MRPT-reference rendering. A private archived stock 0017 capture produced a recognizable floor plan consistent in orientation with an earlier HA screenshot; physical pose-to-map alignment, room masks, live refresh, the interactive HA card and safe distinct-floor restore remain unqualified. The reconstructed structural inspector has offline tests; independent physical reproduction remains pending.

## Development and privacy

This standalone repository contains the portable deliverable only. It was extracted from the [tested source checkpoint](https://github.com/petec999/home-iot-telemetry/tree/f3d868f0ef4e08bebdd391f9c6521209dbab124d/home_assistant/viomi/public). No household history, live map archives, credentials or runtime SSH configuration are imported. The optional reference-only off-dock adapter is explicitly identified as experimental; it is not the portable component or a general installer. The home deployment continues independently. Track convergence in [FEATURE-PARITY.md](docs/FEATURE-PARITY.md). Report errors with synthetic/redacted fixtures, Python version, firmware version and minimal steps. Never attach credentials, tokens, SSH keys, actual home geometry or private screenshots. See [release policy](RELEASE.md), [credits and license notices](NOTICE.md) and [changelog](CHANGELOG.md).

## Internal packaging

The [candidate manifest](candidate-manifest.json) pins every included source file to its Git blob hash. To check or build a local review archive (not publish a release):

```sh
python3 build_candidate.py --self-test
python3 build_candidate.py --output /tmp/viomi-0.1.0-rc.25.zip
```

The archive is deterministic and contains only explicitly allowlisted files. Existing output files are not overwritten. The project license and upstream notices are included in the archive. This is a candidate for review, not a stable release.

## Experimental off-dock acquisition

The optional [owner-operated experiment](docs/NO-DOCK-ACQUISITION.md) monitors partial native map evidence and fresh waiting-map telemetry on the existing reference integration. The initial read-only console probe returned has_newmap=[0] on the reference unit. Start with read-only observation; pause or save flags are explicit optional experiments, and acceptance may replace the existing saved map. No off-dock hardware save, restore or switching success is claimed.
