# Home Assistant deployment: portable release

**[Marketplace · PL / EN](MARKETPLACE.md)** — The automatic dashboard is included. Use the manual installation instructions below only for a separate installation.

For the automated installation and dashboard setup follow [Testers](TESTERS.md). The manual steps below are an alternative.

**Current public toolkit:** 0.2.0. **Packaged HA component:** 0.2.0. Target: stock Viomi V8 (model viomi.vacuum.v8), firmware 3.5.3_0017. This release contains an actual HA custom component, a local native-map diagnostic collector, reconstructed MRPT inspector and private HA archive image, the owner SSH setup guide and the original offline tools. The public component is adapted from the working household implementation, but it has not yet been installed and exercised on a second physical V8.

Start with the [numbered user manual](USER-GUIDE.md). This page contains the detailed HA procedure. Run relative tool commands from the verified candidate root; see [getting the software](USER-GUIDE.md#2-get-a-verified-candidate).

## Choose the installation path

- Fresh/test HA: install only the complete standalone component described below.
- Existing reference `xiaomi_viomi` installation: retain the working integration and its entities. The CLI tools may be used separately only where their telemetry/archive prerequisites are met; do not install the portable component on top of it. Review [feature parity and migration priorities](FEATURE-PARITY.md).
- Offline inspection only: no HA integration, device credentials or SSH access is necessary when working with an existing private archive.

## What is included

| Layer | Public candidate |
| --- | --- |
| Local MiIO vacuum | Native HA config flow, serialized polling, basic start/pause/stop/dock/fan-speed controls |
| Telemetry | Battery, cleaning time/area, status/error codes, accessories, consumables, firmware and fresh active position |
| Dedicated SSH | Owner-configured stock Dropbear, strict host verification and separate key |
| Native map collector | Two matching read-only captures, private ZIP, SHA-256 manifest |
| Map images | Offline PNG/SVG tools for exported visualization maps; private MRPT-reference HA archive image (raw mode optional); no calibrated live image provider shipped |
| Selected rooms, physical floor changes | [Experimental admin card and companion](OPERATIONS.md). Wall writes remain unsupported. |
| Persisted cleaning history / last successful status | Reference installation has separate entities; public component does not yet include them |

Basic vacuum telemetry and control use MiIO. The collector reads native files over SSH. The optional bridge uses SSH for map identity and separately enabled transfers. Room commands use the IDs verified by the bridge. Never infer that a cloud image matches the current native map solely because the image is available.

## 1. Prepare the device

Pair the robot normally, confirm its model, LAN IP, firmware and normal operation. Do not factory-reset a functioning device to install this component. Use a reserved DHCP lease if possible.

For ordinary MiIO setup you need the **local MiIO token** of your own paired device. It is not the SSH password. Use an authorized private source and never share it. The optional helper described in section 3 can retrieve it over an already authorized SSH connection, if you do not already have it. If needed, perform section 3 and the token check before adding the integration in section 2; the SSH access helper does not require the HA integration to be installed. Re-pairing may change the token.

## 2. Install the standalone HA component

This is the alternative manual installation route for the regular 0.2.0 release; do not combine it with HACS installation. Use a test HA instance first. The household component used HA 2026.11/12; the standalone HA runtime job imports HA 2026.12.0 and exercises mocked polling. This is not a physical clean-install/upgrade test. See the candidate's Actions result before deploying.

1. Back up HA and record the component version/source commit. Download or extract one pinned candidate source (see the README manifest/build instructions), not a random collection of old installers. Save the original component directory, HA backup, and the dashboard/resource configuration if upgrading.
2. Copy the complete directory custom_components/viomi_v8_local into your HA configuration directory under custom_components. On HA OS this usually becomes /config/custom_components/viomi_v8_local. Include the manifest, translations and MIT attribution file.
3. If you already have another local integration polling this robot, disable it in the HA UI before enabling this candidate. This component deliberately uses the distinct domain viomi_v8_local so it does not overwrite the household xiaomi_viomi component. No automatic entity-ID migration is offered. Do not run two local polling integrations for one device.
4. Restart HA Core through Settings → System. If the component cannot load, stop and inspect the logs; do not install arbitrary dependencies or overwrite the legacy component. HA reads the pinned requirements from manifest.json.
5. In Settings → Devices & services → Add integration, search for **Viomi V8 Local Map Manager**. Supply your robot's own address, local token (32 hex characters) and display name. The config flow checks the actual device model and unique MAC before creating an entry.
6. Verify the vacuum and diagnostic sensor entities. Check that the reported state, battery and firmware match the real stationary robot. Test only normal built-in vacuum controls under supervision on a safe floor. For the optional admin card and its separate local companion see [room and floor operations](OPERATIONS.md).

For step 2 on a fresh HA OS installation, run the following in the HA terminal, from the pinned candidate root. This intentionally refuses an existing target; for upgrades use the backed-up complete-directory procedure below instead. If the robot already has a local poller, first disable it in the HA UI.

```sh
CFG="$(readlink -f /config)"
test -d "$CFG" &&
test -f custom_components/viomi_v8_local/manifest.json &&
test ! -e "$CFG/custom_components/viomi_v8_local" &&
test ! -L "$CFG/custom_components/viomi_v8_local" &&
mkdir -p "$CFG/custom_components" &&
cp -R custom_components/viomi_v8_local "$CFG/custom_components/"
```

If the terminal does not have /config, substitute the actual HA configuration mount; do not copy the files into an unrelated add-on's filesystem. Confirm the directory contains manifest.json, translations and Python modules before restarting. The source copy alone does not create an integration entry.

If the token/address changes, remove/re-add this candidate entry using the HA UI; entity IDs and automations may need updating. No manual editing of .storage is necessary.

**Update and rollback (standalone only):** Check for an [interrupted transfer](OPERATIONS.md#recovery) before stopping the idle bridge. Stop any foreground preview worker or acquisition experiment and keep the robot idle. Make a full HA backup and a private copy of the complete current component directory. Review the new release's manifest, component version, compatibility notes and preview format before replacing the complete `viomi_v8_local` directory; do not overwrite `xiaomi_viomi`. Restart Core once, verify the existing entity IDs, device identity, fresh telemetry and image availability before allowing normal controls. If verification fails, disable the candidate, restore the backed-up component and matching resource version/configuration, restart, and re-enable only the intended integration. Retain private archives separately. Downgrade preview formats only as documented in the relevant preview/card instructions. If migrating between domains, update entity references explicitly and keep the old integration disabled until rollback or migration is complete.

## 3. SSH setup for native capture

If an authorized SSH key already works, skip the ADB/password modifications and run the access check below. Otherwise follow [USB ADB → SSH](ADB-SSH.md) for owner-authorized access on the reference stock firmware. Confirm both the normal robot application and SSH after a normal reboot. Configure a separate RSA key for HA using the [complete enrollment and host-key pinning sequence](ADB-SSH.md#5-optional-dedicated-key-for-home-assistant). The private key remains on the HA client; the public key is enrolled on the vacuum. Do not upload a private key to the vacuum or put SSH credentials in the component's config flow.

Use the Advanced SSH & Web Terminal add-on (reference deployment) or a Linux terminal with Python 3 and OpenSSH, access to the candidate source files, and authorized access to HA's API. Core installations or other add-ons may have different configuration mounts. On HA OS `/config` may be a symlink to the real configuration directory; use `readlink -f /config` to identify it if a path check fails. Do not relax private-file or symlink guards on archives. A dedicated client key and trusted known_hosts file are required. Obtain and verify the host key independently through authorized device access; never use StrictHostKeyChecking=no.

The optional [check-ha-access.py](../tools/check-ha-access.py) validates key login, root UID and the owner's expected Wi-Fi MAC. The default check reads no MiIO token. Use the actual IP/MAC and actual private-key and known-hosts paths; examples are placeholders:

```sh
python3 tools/check-ha-access.py \
    --host 192.0.2.10 --mac 02:00:00:00:00:01 \
    --key /config/.viomi-ssh/id_rsa \
    --known-hosts /config/.viomi-ssh/known_hosts \
    --legacy-v8
```

Omit --legacy-v8 unless the specific trusted stock server requires old RSA/HMAC compatibility. If you need your own local MiIO token, the same tool has an explicit --show-miio-token mode requiring an interactive private terminal and typed confirmation. Do not record, screenshot or publish its output; enter the token directly into the HA UI. To use it, run the same access-check command with `--show-miio-token` appended and type the requested confirmation in a private interactive terminal. This does not change HA or the robot, and is not required if the integration is already configured.

## 4. Capture native map files (read-only)

Starting with 0.2.0, the optional tools read the vacuum state and registry binding in a single authenticated request to `POST /api/template`. This renders a read-only template. Use an account authorized for the template API. The collector requires the `viomi_v8_local` config entry and exactly one matching device identifier in that domain. A legacy state attribute cannot substitute for registry identity. The private response and native archives contain the identifier. Keep them out of public logs and issue reports. Use the same toolkit version as the component. No new account or extra API token is needed for ordinary dashboard use.

The [native collector](../tools/native_capture.py) is a separate CLI for the HA/Linux terminal, not a HA service. It requires the public component's live vacuum entity and the actual Wi-Fi MAC matching the SSH endpoint. The vacuum must stay docked, charging, with a known map, normal state and fresh telemetry during both captures. Keep it stationary, away from stairs; do not start a cleaning run or change maps during collection.

In an HA terminal with SUPERVISOR_TOKEN available, prepare a private directory:

```sh
mkdir -p /config/viomi-private
chmod 700 /config/viomi-private
python3 tools/native_capture.py \
    --host 192.0.2.10 --mac 02:00:00:00:00:01 \
    --key /config/.viomi-ssh/id_rsa \
    --known-hosts /config/.viomi-ssh/known_hosts \
    --entity vacuum.REPLACE_WITH_YOUR_ENTITY \
    --label ground \
    --output /config/viomi-private/ground-native.zip \
    --legacy-v8
```

Replace the example address, MAC, entity and paths. Use a new ZIP filename and a simple label each time. Omit legacy options if not needed. If using a separate authorized HA API, provide --ha-url with the HTTPS API base (ending in /api) and set HA_TOKEN privately in your shell environment. Never pass an HA token on the command line or use an untrusted API URL.

The collector checks the fresh HA state before, between and after captures, verifies the SSH server key and Wi-Fi MAC, uses bounded read-only shell code, rejects symlinks/nonregular files, compares the boot ID and byte content from two independent captures, and stores the allowlisted native files with SHA-256 hashes. It saves no credentials or device firmware. The ZIP is private and is not overwritten.

**Important:** this portable collector captures the tested stock file set, not every possible navigation dependency. It does not decode MRPT structures, identify physical localization or prove restorable map contents. Its manifest explicitly sets structure_verified=false and restore_verified=false. The file format is distinct from the household research archive; never feed it into the old floor restore controller. A separate offline inspector now performs the reconstructed structural checks below; the original capture manifest is intentionally not rewritten.

## 4b. Inspect the captured native archive (offline)

```sh
python3 tools/native_mrpt.py --self-test
python3 tools/native_inspect.py /config/viomi-private/ground-native.zip
python3 tools/native_inspect.py /config/viomi-private/ground-native.zip \
    --preview /config/viomi-private/ground-raw.png
```

No SSH or HA connection is needed. The inspector verifies the capture manifest, hashes, member types and sizes; decodes the reconstructed list/plan/scheme/grid objects; requires exactly one nonzero active map ID and matching scheme filename; compares the scheme and finished SLAM grid bytes and coordinate fields. An inconsistent set returns a nonzero exit status and does not create a preview. Files whose grammar is not established (notably resume_data.info) remain explicitly opaque. The report never asserts a complete backup or verified restore.

The PNG represents unsigned serialized 8-bit values in storage row order, not calibrated wall/free-space probabilities, physical orientation or room boundaries. It is the first local native-grid diagnostic, not yet a substitute for the live map image in HA. Keep the ZIP and PNG in a private directory; do not attach them to public issues. The reference hardware capture and native decoder also succeeded on a real five-file archive; see [reference evidence](REFERENCE-HARDWARE.md). Independent physical installations and restore remain unqualified.

## 4c. Display the private native archive in HA

Install/update the complete standalone component from the same pinned toolkit as described in section 2 and restart HA. Its current manifest version is 0.2.0. The integration creates a separate image entity named **Native map archive (uncalibrated)** for the configured robot. It is initially unavailable. It never issues SSH or MiIO commands and does not infer a live floor from a stored image.

Capture a new archive with rc.7 or later using section 4. The collector records the verified Wi-Fi MAC. Old archives without that field remain valid inputs to the offline inspector, but cannot be published as a device-bound preview. Do not edit an old manifest to add a MAC; recapture instead.

From the same release directory in the HA terminal:

```sh
python3 tools/publish_native_preview.py /config/viomi-private/ground-native.zip \
    --mac 02:00:00:00:00:01 --config-dir /config
```

Replace the example MAC and archive path with your own. The publisher checks archive hashes, native structural consistency and device identity, then atomically writes a private per-device preview in `viomi-native-previews` within the HA config directory. It does not alter the source archive, robot, `.storage`, dashboards or public `/config/www`. On a subsequent publication use `--replace` explicitly; a missing/invalid or foreign preview will never be silently accepted. To remove an invalid local preview, stop using it and move the specific per-device ZIP to a private backup manually before publishing again. Keep directory/file permissions restricted to the HA installation.

After HA polls the local image entity, open the entity in HA to see the grayscale MRPT-reference grid. The default renderer uses signed 8-bit log-odds, scale 16, and reverses the row order (largest y at top); `--render raw` keeps the legacy unsigned storage-order representation. Both formats remain readable in rc.8. Use the actual image entity ID when adding an image/picture card to a dashboard. Do not configure map-click actions. The entity state is the original capture timestamp; attributes include `archive_map_id`, `floor_label`, `capture_age_category`, `snapshot_only=true`, `calibrated_navigation_image=false` and `active_map_verified=false`. An older-than-15-minute label is an age hint only; even a recent archive is not live. Deleting the local preview or replacing it with invalid data makes the image unavailable on the next poll. Access is through HA's normal image-entity mechanism, not a publicly served static file; protect HA access and do not share image proxy tokens.

A private real-map comparison supports the reference renderer, but does not establish exact pose-frame registration or current floor identity. The entity exposes `display_model` as well as the unchanged false navigation/active-map flags. See [native rendering evidence](NATIVE-RENDERING.md). Do not connect this image to room selection, navigation or floor switching. For opt-in automatic docked capture and publication in rc.13 see [NATIVE-REFRESH.md](NATIVE-REFRESH.md). The integration itself never starts an SSH worker. Republish a valid device-bound archive using `--replace` to opt into the new default image. To roll back to rc.7 first republish with `--render raw` or move the preview bundle to a private backup; rc.7 does not understand the v2 bundle.

See [native dashboard card](NATIVE-CARD.md) for the read-only card, 5% content padding, full-frame option, and guarded 15-second position marker projection. The current archive source never enables the live dot.

## 4d. Inspect native room boundary candidates (offline)

See [native room evidence and SVG overlay](NATIVE-ROOMS.md). The optional diagnostic CLI checks catalog/area identifiers, anchor consistency and packed-cell corroboration and writes only a private SVG. It does not alter the HA image, edit rooms, infer closed masks or enable navigation.

## 4e. Inspect candidate room interiors (offline)

See [native room interior reconstruction](NATIVE-INTERIORS.md). The optional CLI generates diagnostic candidate interior cells and reports unassigned space, with an optional private colored SVG. The CLI itself does not modify the image entity, map card or robot and is not qualified for navigation. To display the candidate colors in HA, use the explicit private preview publisher described in [NATIVE-CARD.md](NATIVE-CARD.md#colored-candidate-rooms).

## 4f. Optional automatic local archive refresh

The [native refresh worker](NATIVE-REFRESH.md) provides one-shot and periodic foreground capture/publication while docked. It uses the same validated local map, optional room colors and private image entity, with status and concurrency guards. It is not a live navigation map provider.

## 4g. Optional supervised native pose observation

The [pose qualification aid](NATIVE-POSE.md) collects one new local position bracketed by matching persisted native map hashes, with a private report and optional red-point SVG. It requires a complete same-boot capture and an already-running supervised cleaning/returning session. This is diagnostic only and never enables a live marker or navigation.

## 4h. Save and view named floor archives

Use the [floor library](NATIVE-FLOORS.md) to import complete device-bound captures as immutable named slots. A separate HA Select and Image allow review without replacing the latest snapshot or sending a robot command. Duplicate IDs/grids are refused; physical floor identity and native restore remain unverified.

## 4i. Off-dock capture and offline transfer planning

See [stationary off-dock capture](NATIVE-FLOORS.md#capture-an-upper-floor-without-a-dock-rc16) for a manual, explicitly confirmed upper-floor capture. The default collector and refresh worker still require docking. The [transfer planner](NATIVE-TRANSFER.md) checks two named archives and separate exact source bytes and exercises recovery in memory. It never writes to the robot. Physical validation remains pending.

## 4j. Optional local transfer rehearsal

The [durable local simulator](NATIVE-TRANSFER-JOURNAL.md) exercises the transfer journal, staging and recovery on its own private filesystem directory. It does not connect to HA or the robot, and is not an installation or restore procedure.

## 4k. Optional read-only service-state preflight

The [service-state observation tool](NATIVE-SERVICE-PREFLIGHT.md) compares boot identity, known service processes, autostart and file fingerprints against the same-map reference. It does not enter maintenance, restart services or qualify native restore.

## 4l. Service-bound transfer rehearsal

The [transfer session](NATIVE-TRANSFER-SESSION.md) associates the local journal with source service observations, and can compare read-only target observations after an independently supervised experiment. It does not change the robot or authorize physical restoration.

## 4m. Local shell transfer executor rehearsal

The [shell executor rehearsal](NATIVE-TRANSFER-EXECUTOR.md) performs actual shell operations in a private generated fake device layout. It uses durable intents and exact readback, not a real robot connection. No live restore is enabled.

## 4n. Stock-shell and SSH transport qualification

The [transport probe](NATIVE-SSH-TRANSPORT.md) is read-only by default and offers an explicit stationary docked scratch roundtrip of generated bytes in /tmp. No native map or service write is enabled. The pose observer now hashes bounded native reads on the controller.

## 5. Device-side code and supervised transactions

The collector reads files over SSH. The optional [operations bridge](OPERATIONS.md) runs beside HA Core and serves one device through a private Unix socket. It does not install a daemon on the robot. Room control sends a checked MiIO command. Enabling `--allow-transfer` additionally permits the administrator to confirm a map transfer. This writes files on the robot and restarts it twice. Keep both backups and resolve any pending journal before upgrading or uninstalling.

Reference native files include carto_slam.data, resume_data.info, customer_map_list_path.plan, map-specific scheme_data.info files and the lifecycle marker memory_map_specail.ini. They are not equivalent to a visualization map. See [release gates](../RELEASE.md) for the distinction between the confirmed identical-map replay and not-yet-qualified multi-floor navigation. Never restore an unknown map or start cleaning from unverified geometry.

## 6. Status and troubleshooting

| Result | Next safe action |
| --- | --- |
| Config flow refuses model/token | Confirm model and current local token; avoid repeated guessing |
| SSH host mismatch | Verify identity via authorized physical access |
| Native capture refuses HA state | Confirm the correct entity, fresh telemetry, firmware, dock and map |
| Two reads differ | Keep robot stationary; investigate, do not treat as restorable backup |
| Existing archive path | Choose a new filename; preserve prior copies |
| Native archive image unavailable | Verify the private device-bound preview bundle and matching image entity; use a grayscale publication if room reconstruction is refused |
| Cloud image disagrees with saved native map | Treat the displayed cloud map as unverified, do not start room/zone cleaning; use the native archive for read-only comparison |
| Legacy archive or unknown MAC/timestamps | Do not edit the manifest or invent fresh samples. Use the supported collector or reference-specific acquisition path |
| Same ID or grid for two floor labels | Preserve the archives; do not create a second slot by renaming the same map |

Never publish real maps, device identifiers, passwords, tokens, private keys or full HA configuration/logs. Report model, firmware, component version, HA version and redacted pass/fail results. The household development project stays independent; no deployment or changes to it are performed by this release.

## Reference-only off-dock experiment

See [NO-DOCK-ACQUISITION.md](NO-DOCK-ACQUISITION.md). The optional adapter requires the existing xiaomi_viomi coordinator patch and explicit operator preparation; it is not part of the portable component. Read-only observation and map acceptance are distinct steps; do not run the optional write flags during a normal installation.
