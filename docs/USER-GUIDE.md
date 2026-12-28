# User manual — Viomi V8 Local Map Manager

**[Marketplace · PL / EN](MARKETPLACE.md)** — The automatic dashboard is included. Use the manual installation instructions below only for a separate installation.

**Edition: 0.2.0 toolkit; HA component 0.2.0.** Start here, not with the changelog. This is the regular release for the stock Viomi V8 (model viomi.vacuum.v8), firmware 3.5.3_0017. Independent hardware qualification remains pending; native-map restore is not a verified solution. Each chapter points to its detailed procedure and defines the result required before proceeding.

**[Install and create the dashboard](TESTERS.md)** · [Rooms, map switch and recovery](OPERATIONS.md) · [Instrukcja po polsku](TESTERS.md#instalacja-po-polsku)

## Contents

1. [Scope and preparation](#1-scope-and-preparation)
2. [Get a verified candidate](#2-get-a-verified-candidate)
3. [Optional native access and SSH keys](#3-optional-native-access-and-ssh-keys)
4. [Install and configure Home Assistant](#4-install-and-configure-home-assistant)
5. [Collect and inspect a native map](#5-collect-and-inspect-a-native-map)
6. [Display maps and candidate rooms](#6-display-maps-and-candidate-rooms)
7. [Named floors and automatic refresh](#7-named-floors-and-automatic-refresh)
8. [Daily use and troubleshooting](#8-daily-use-and-troubleshooting)
9. [Updates and rollback](#9-updates-and-rollback)
10. [Advanced diagnostics and experiments](#10-advanced-diagnostics-and-experiments)
11. [Compatibility and development](#11-compatibility-and-development)

## 1. Scope and preparation

Choose one route:

| Goal | Chapters |
| --- | --- |
| Local basic vacuum control only | 1, 2, 4, 8, 9. Skip SSH if the local MiIO token is already available. |
| Local native archive and dashboard | 1–9. Authorized SSH is required for capture, but not for viewing an existing compatible archive. |
| Inspect an existing exported map offline | 1, 2, 5 or 6. No HA/device connection required. |
| Maintain an existing reference xiaomi_viomi installation | 1, 9, 11; use only explicitly compatible diagnostic/experiment instructions. Do not install a competing local poller. |

Confirm the actual model and firmware in the vendor application, normal robot operation, a stable LAN address and access to your HA administrator account. Pair normally; do not factory-reset or re-pair a working robot merely to install this project. Back up HA and any existing private device/map data. The robot must be stationary and on a safe level surface before device access or maintenance. Do not rely on virtual walls as physical stair protection. The public tools do not guarantee that a native map can be restored.

**Where to run commands**

| Environment | Use |
| --- | --- |
| Windows PowerShell with official Android SDK Platform-Tools | USB/ADB commands in chapter 3 only |
| Authorized robot root shell | Only the exact stock-layout checks and explicitly authorized SSH setup in chapter 3 |
| HA SSH terminal add-on or suitable Linux host | Obtain the project; run Python/SSH tools with access to the actual HA configuration directory |
| HA web interface | Add integration, verify entities, create dashboard cards and manage restarts |
| Offline Linux/Python workstation | Inspect copies of archives and run synthetic tests; no device access |

Python 3.10+ and OpenSSH are required for the terminal tools; the CI matrix covers Python 3.10 and 3.13, plus an HA 2026.12.0 import/poll smoke test. The component's Python dependencies are managed by HA. Git is optional if downloading the source ZIP. Never publish keys, tokens, full private configuration or floor plans.

## 2. Get a verified candidate

For manual setup follow the [tester installation](TESTERS.md). Record the exact 0.2.0 tag commit and keep one complete revision. From your Linux/HA terminal, choose a private location outside HA's www directory. If Git is installed:

```sh
git clone --branch 0.2.0 --single-branch \
    https://github.com/petec999/viomi-v8-local-map-manager.git viomi-release
cd viomi-release
git rev-parse HEAD
python3 build_candidate.py --self-test
```

Alternatively, download Source code (zip) from the [0.2.0 release](https://github.com/petec999/viomi-v8-local-map-manager/releases/tag/0.2.0), and extract the source into a private directory on the terminal host. Change into the directory containing candidate-manifest.json and build_candidate.py, and run the same self-test. A Git clone is not needed for this route. Compare the selected revision with the recorded commit; the manifest verifies file integrity, not the authenticity of an untrusted download.

All relative Python/tool paths in this manual and linked procedures assume that **current working directory is the candidate root**. Keep the candidate source for later updates and rollback. The optional deterministic review ZIP can be built with a new output path:

```sh
python3 build_candidate.py --output /tmp/viomi-0.2.0.zip
```

Expected: PASS from self-test. Refusal, missing source or hash mismatch means stop and obtain the complete pinned candidate; do not edit the manifest.

## 3. Optional native access and SSH keys

Skip USB/password changes if authorized SSH already works. Basic MiIO controls and offline inspection do not require root SSH. If your local MiIO token is unavailable, you may need the authorized SSH setup before chapter 4.

Read the [restart budget](ADB-SSH.md#restart-budget--read-before-beginning) and follow the complete [ADB and persistent SSH procedure](ADB-SSH.md) in order: confirm model/root and recovery, catch the USB boot window, temporary maintenance only if needed, exact startup-hook/password configuration, normal reboot and password-only check, then dedicated HA key enrollment and host verification. This changes stock authentication/startup behavior only when explicitly selected; no firmware replacement. Do not use the setup on a different firmware or with uncertain USB recovery. A stable authorized ADB session needs one final normal reboot after consolidated configuration; a short unstable ADB window may require a separate maintenance boot. Client-key enrollment needs no immediate reboot; persistence is checked at the next planned reboot. The detailed guide records the owner-confirmed micro-USB service connector inside the battery compartment, visible after battery removal, as well as the Windows WinUSB connection and interactive shell procedure. The universal battery-removal/powered-session sequence remains unqualified.

Use a consistent private layout for all following examples:

| Path | Purpose |
| --- | --- |
| /config/.viomi-ssh/id_rsa | HA's client private key, never copied to robot |
| /config/.viomi-ssh/id_rsa.pub | HA's public key, enrolled in /etc/dropbear/authorized_keys on robot |
| /config/.viomi-ssh/known_hosts | Independently verified robot public host key |
| /config/viomi-private/ | Retained private captures/reports, directory mode 0700 |
| /config/viomi-native-previews/ | Private preview bundles created by publisher |
| /config/viomi-native-floors/ | Private immutable named floor slots |

On HA OS /config may be a symlink; resolve the actual config directory if necessary. Substitute the corresponding real path consistently when using a nonstandard mount. The following variables are examples, not real connection parameters. Replace the documentation IPv4, port, MAC and vacuum entity with your own before use; shell variables apply only to that terminal session.

```sh
HOST=192.0.2.10
PORT=22
MAC=02:00:00:00:00:01
CFG="$(readlink -f /config)"
KEY="$CFG/.viomi-ssh/id_rsa"
KNOWN="$CFG/.viomi-ssh/known_hosts"
DATA="$CFG/viomi-private"
VAC=vacuum.your_viomi
mkdir -p "$DATA"
chmod 700 "$DATA"
```

After the key enrollment, run the root/MAC check (no HA API required):

```sh
python3 tools/check-ha-access.py \
    --host "$HOST" --port "$PORT" --mac "$MAC" \
    --key "$KEY" --known-hosts "$KNOWN"
```

Only when required by the verified stock server, use `--legacy-v8` for access checks and capture. The operations bridge uses `--legacy` instead. Do not disable host verification. Expected: PASS for trusted host key, authorized root and matching Wi-Fi MAC. A new host key, wrong MAC or password prompt in key-only mode is a failure, not a reason to bypass checks.

## 4. Install and configure Home Assistant

Read [HA deployment](HOME-ASSISTANT.md#2-install-the-standalone-ha-component) for the full procedure. The local MiIO token (32 hex characters) is distinct from the SSH password/key. Use your own trusted token source. If necessary, chapter 3's access tool supports the explicitly interactive --show-miio-token option; see [token instructions](HOME-ASSISTANT.md#3-ssh-setup-for-native-capture). Never screenshot or paste the token into an issue.

For the automated installation and all three dashboard tabs follow [the tester guide](TESTERS.md). For a manual installation, copy the complete custom_components/viomi_v8_local directory from this candidate into HA's custom_components directory. Do not merge it with an existing xiaomi_viomi directory. If another local integration is already polling this robot, disable that integration first. Follow the [exact copy and restart instructions](HOME-ASSISTANT.md#2-install-the-standalone-ha-component), then in Settings → Devices & services → Add integration choose Viomi V8 Local Map Manager, supply the address, token and display name. HA checks the model and unique MAC.

In the entity list confirm the actual vacuum entity ID (update VAC in chapter 3 if necessary), battery, firmware and normal state while stationary. Confirm normal start/pause/stop/return/fan-speed controls only under safe supervision. Fresh capture-related telemetry must be available before native capture. Expected: normal local controls, no duplicate local poller. Archive image entities are initially unavailable until publication.

## 5. Collect and inspect a native map

The [capture procedure](HOME-ASSISTANT.md#4-capture-native-map-files-read-only) requires the standalone component's fresh MAC-bound telemetry and two matching read-only captures, while the robot is docked and charging with a known map. Use the actual variables from chapter 3. The HA terminal must have SUPERVISOR_TOKEN available; for an external authorized HTTPS HA API, provide --ha-url and set HA_TOKEN privately (see the detailed guide).

```sh
python3 tools/native_capture.py \
    --host "$HOST" --port "$PORT" --mac "$MAC" \
    --key "$KEY" --known-hosts "$KNOWN" --entity "$VAC" \
    --label ground --output "$DATA/ground-native.zip"
python3 tools/native_inspect.py "$DATA/ground-native.zip"
```

Use a new archive filename for each capture; add --legacy-v8 to the capture command if required. Expected: two matching reads followed by a structurally consistent single-map report. Keep the ZIP privately even if the inspector refuses. Do not call a captured file a verified restorable backup. The opaque resume file and physical localization remain unqualified.

If you only have a historical native ZIP, inspect the original file offline with native_inspect.py if its format is supported. Never invent device MAC or boot evidence, edit the old manifest, or mix files from different maps. For a separate zlib-compressed visualization export, use the [offline inspection quick start](../README.md#offline-toolkit-quick-start). These formats are not interchangeable.

## 6. Display maps and candidate rooms

The [private preview publisher](HOME-ASSISTANT.md#4c-display-the-private-native-archive-in-ha) needs a valid device-bound archive and the same configured MAC:

```sh
python3 tools/publish_native_preview.py "$DATA/ground-native.zip" \
    --mac "$MAC" --config-dir "$CFG"
```

Expected: PASS and a private Native map archive (uncalibrated) image entity after HA polling. Use the normal HA image entity; never put maps, tokens or preview bundles in www. The default is grayscale MRPT-reference rendering. After the first successful publication, optionally request candidate room colors with --render rooms --replace; an ambiguous reconstruction refuses rather than replacing the valid preview. See [room colors, 5% crop and complete dashboard setup](NATIVE-CARD.md). Only static card JavaScript belongs in www.

The archive is not the active navigation map. The red position marker remains withheld on archives even though active MiIO sampling targets 15 seconds. Do not attach room or zone commands to it. See [rendering](NATIVE-RENDERING.md), [boundary evidence](NATIVE-ROOMS.md) and [candidate room interiors](NATIVE-INTERIORS.md) for diagnostic interpretation.

## 7. Named floors and automatic refresh

Save an actual, separately captured floor as a named slot:

```sh
python3 tools/native_floor_library.py --config-dir "$CFG" --mac "$MAC" \
    save ground "$DATA/ground-native.zip" --render rooms
python3 tools/native_floor_library.py --config-dir "$CFG" --mac "$MAC" list
python3 tools/native_floor_library.py --config-dir "$CFG" --mac "$MAC" verify ground
```

Follow [the floor library guide](NATIVE-FLOORS.md) to add a separate image and Select entity. A duplicate native ID or grid is refused. Selecting a floor **changes the displayed archive only**, never the robot. Do not rename a duplicate map or reset the robot to manufacture a second slot.

A second floor may be captured while stationary off-dock only under the explicit [off-dock capture prerequisites](NATIVE-FLOORS.md#capture-an-upper-floor-without-a-dock-rc16); this reads persisted bytes and does not create/save a new map. Actual acquisition of a distinct map without docking remains an experiment, not part of this chapter.

Optional [archive refresh](NATIVE-REFRESH.md) runs only while docked and uses private publication. Begin with a single attempt; use --watch --interval 300 --replace only after success, and stop with Ctrl+C. This is not a live image or backup-history service; never run multiple workers for the same device.

## 8. Daily use and troubleshooting

For [supervised room selection and floor changes](OPERATIONS.md) use the separate operations card in Maps. One matched archive is enough for room control. For two floors, complete a round trip before cleaning. A changed native file after a run can cause the next exact comparison to fail. Check the [recovery procedure](OPERATIONS.md#recovery) before attempting a transfer.

| Result | Next safe action |
| --- | --- |
| Device unavailable or stale | Check LAN and actual token; wait for fresh telemetry before capture or control |
| Model, firmware or MAC mismatch | Stop; confirm the actual configured device, do not bypass the guard |
| SSH authentication or host-key failure | Follow the [SSH troubleshooting and recovery guide](ADB-SSH.md#troubleshooting); do not remove a pinned key just to retry |
| Capture refuses / two native reads differ | Keep robot stationary; preserve earlier backups and inspect eligibility/inventory |
| Image missing | Verify published private bundle, matching device and entity; try grayscale if candidate room colors fail |
| Old image or wrong floor | Do not use it to start map-based movement. Review saved-vs-live identity and capture time |
| Duplicate slot/filename | Preserve existing archive and choose a new path only for genuinely distinct new evidence |
| Worker interrupted | Check the physical robot, retain private evidence; stop worker before updating or manually moving bundles |

See [supervised room control and physical transfer](OPERATIONS.md) for the optional bridge. Zone editing, virtual wall writes and history remain outside this build.

## 9. Updates and rollback

Read the candidate's changelog and manifest, and compare the HA component version separately from the toolkit number. Stop all foreground workers/experiments, keep the robot idle, make a complete HA backup plus private copies of the old component, static card and private data. Use a single pinned source, not individual historical installers. Follow [standalone update/rollback](HOME-ASSISTANT.md#2-install-the-standalone-ha-component); verify existing entity IDs, device identity, telemetry and image availability after restart. If a check fails, restore the previous matching component/resource/configuration from the backup and retain all source captures. Do not delete device or map data to repair an HA update.

Reference xiaomi_viomi owners must use reviewed compatible individual adapters, not overwrite their working installation with the portable domain. Native map restore is a different problem from HA rollback and is not qualified.

## 10. Advanced diagnostics and experiments

These are optional, not steps in a normal installation. Read-only diagnostics and local simulations do not enable robot writes.

| Topic | Detailed procedure |
| --- | --- |
| Stock SSH tool probe, optional synthetic /tmp roundtrip | [Transport](NATIVE-SSH-TRANSPORT.md) |
| Sampled pose vs. archived MRPT frame | [Pose qualification](NATIVE-POSE.md) |
| Validate normal/previously established maintenance state | [Service preflight](NATIVE-SERVICE-PREFLIGHT.md) |
| Exact-byte transfer plan, no device access | [Transfer planning](NATIVE-TRANSFER.md) |
| Local intent/rollback filesystem model | [Journal rehearsal](NATIVE-TRANSFER-JOURNAL.md) |
| Bind local rehearsal to sampled service reports | [Transfer session](NATIVE-TRANSFER-SESSION.md) |
| Actual shell operations on a generated local fixture only | [Shell executor rehearsal](NATIVE-TRANSFER-EXECUTOR.md) |
| Reference-only experiment to acquire a map without a dock | [Off-dock acquisition](NO-DOCK-ACQUISITION.md) |

Use the stated prerequisites and complete private reports. Do not enter maintenance or attempt a native map write simply to obtain test evidence. The off-dock experiment defaults to read-only observation; explicitly armed acceptance can change the saved map and its success is unproven.

## 11. Compatibility and development

[Reference hardware results](REFERENCE-HARDWARE.md) distinguish observed real behavior from synthetic fixtures. [Feature parity and migration](FEATURE-PARITY.md) records what each implementation still needs. [Release gates](../RELEASE.md), [changelog](../CHANGELOG.md), [attribution](../NOTICE.md) and [license](../LICENSE) are for maintainers and support. Do not attach actual maps, addresses, tokens, private keys or full logs to public issues; use redacted/synthetic reproductions. Independent clean-install, upgrade, distinct-floor restore and physical localization remain open qualification tasks.
