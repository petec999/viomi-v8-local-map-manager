# Public release policy

Two separate tracks are maintained:

| Track | Branch | Scope |
| --- | --- | --- |
| Household/development | home-iot-telemetry / viomi/stabilization | Existing HA, native map experiments, dashboard and individual migrations |
| Standalone release candidates | viomi-v8-local-map-manager / main | Portable, documented and separately validated modules only |

The production HA remains pinned to known source revisions. Do not merge development code into a release candidate wholesale or use a public candidate to overwrite a working home installation. The standalone repository has independent history. Only reviewed portable files and explicitly identified reference-only experiment tools are imported; household runtime state and secrets stay outside it. See [feature parity and convergence](docs/FEATURE-PARITY.md) for the audited backlog and migration direction. The standalone project uses Apache-2.0 for its own contributions; upstream notices remain applicable. Repository visibility alone does not grant rights.

## Promotion gates

Use the [numbered user manual](docs/USER-GUIDE.md) as the entry point; keep advanced qualification procedures separate from normal installation. At each checkpoint check internal documentation links/anchors, POSIX shell syntax and documented Python CLI argument parsing without executing any device operations. These checks complement, rather than replace, supervised hardware reproduction.

Toolkit release rc.28 does not change the packaged HA component version (0.1.0rc15). Document reference hardware evidence separately from synthetic CI and do not infer installation from repository contents. Review the [feature-parity checklist](docs/FEATURE-PARITY.md) at each release and preserve existing HA entity IDs, controls and history during migration.

1. **Offline toolkit 0.1.0-rc.28:** builds on the standalone rc.2 synthetic CI; adds the consolidated owner setup guide and offline tests of the exact startup-line patch. Apache-2.0 project license and upstream Apache/MIT texts are included; the exact historical parser reference revision was not recorded. Before calling it stable, record independent smoke tests on redacted/consented real exports, verify the new packaged files and CI, and review any additional third-party material before inclusion.
2. **Portable HA integration:** a distinct-domain candidate now exists with config flow, basic standard vacuum controls and telemetry. A read-only native diagnostic collector uses owner-authorized SSH and current HA state. Complete real HA installation/upgrade/rollback and supervised control/capture qualification before promoting to stable. The reconstructed native structural decoder is now shipped with a raw-grid diagnostic preview and synthetic tests. The local HA archive image is included. A read-only native dashboard card is now shipped; the interactive room controls, verified live/calibrated map image provider and restore controller are not shipped.
3. **Map management:** native backup, distinct-floor archives and observed guarded transfers on the reference installation are supporting evidence. Portable execution, independent reproduction, fresh map/image identity, controlled relocation and navigation, restriction enforcement and interruption recovery remain promotion gates. Native multi-floor restoration is not a supported portable feature.
4. **Publishing:** immutable source commit, manifest, changelog, support matrix, reproducible tests, documented limitations and privacy review. Release artifacts include only the portable allowlist, not the household branch or firmware.

## Native access documentation

The optional [USB ADB / SSH guide](docs/ADB-SSH.md) records the identified boot-time password overwrite and the successful manual fix on the reference firmware, including the observed VIOMI_SSH_OK marker. The owner subsequently confirmed password-only access after reboot; the exact post-reboot terminal transcript is not preserved. The new [interactive wrapper](tools/prepare-ssh.sh) is separate from the offline parsers. It performs guarded device writes only when explicitly invoked by the authorized root owner. Its fixture tests do not establish hardware compatibility. Independently reproduce the entire ADB-to-password workflow on a second physical device before promoting it to stable.

## Home Assistant architecture

See [the HA deployment guide](docs/HOME-ASSISTANT.md) for the reference sequence, the two complementary local connections, the location of persistent and temporary code, and the remaining portability gates. The portable component, read-only collector and offline native inspector are included; no state-changing native restore controller is promoted. The optional rc.23 reference-only acquisition adapter is not a general installer or a qualified write path.

## Native snapshot inspection gate

The inspector validates capture ZIP contents/hashes, consumes the reconstructed stock 0017 list/scheme/grid grammar, requires the single active map ID to match its scheme filename, and compares the scheme and finished grid. The raw PNG uses serialized unsigned bytes in storage row order; it is deliberately not a calibrated navigation image. Opaque native files (including resume_data.info) and completeness/physical localization remain unqualified. Test independently on private real captures before any map control or restore promotion.

## Local archive image gate

The HA image entity reads a private, per-device preview bundle published explicitly from a consistent captured native ZIP. rc.7 records the verified device MAC; older captures may be inspected but are refused by the publisher. A source-manifest fingerprint and cell hash detect inconsistent data, not malicious fabrication by a trusted local administrator. The image retains the capture timestamp, always reports snapshot-only/unverified calibration and active-map identity, and becomes unavailable after invalid/missing local data is detected. No automatic SSH capture, floor switch, live-map selection, or navigation command is associated with this entity. The MRPT-reference renderer has supporting evidence from one private native capture and an earlier HA screenshot; the vendor pose frame, current floor identity and physical calibration still need qualification. See [native rendering evidence](docs/NATIVE-RENDERING.md). Do not publish private geometry or enable interactive controls from this evidence alone.

## Native room diagnostic gate

The area/room overlay has archive-based evidence on one stock V8: matching candidate identifiers/anchors and packed-cell corroboration for every point of the first pose lists. The public CLI is offline and fail-closed; it marks points without closing or filling contours. Room interiors, unassigned free space, pose registration and physical navigation remain unqualified. See [native room evidence](docs/NATIVE-ROOMS.md).

## Native dashboard display gate

The rc.10 card implements a display-only 5% crop and a guarded red-marker projection. Archive views never assert current pose registration or active-map identity. A qualified live producer is still required; synthetic projection tests are not physical evidence. See [native dashboard card](docs/NATIVE-CARD.md).

## Candidate room interiors gate

The rc.11 offline tool uses packed boundary coordinates and independently separated seeded free-space components at three thresholds. The reference archived stock sample demonstrated stable separate components. Candidate masks remain explicitly unverified, and ambiguous or unstable components are refused; unassigned areas stay unassigned. See [native interior evidence](docs/NATIVE-INTERIORS.md). No interactive room action or live pose qualification is enabled.

## Colored archive publication gate

rc.12 optionally publishes reconstructed candidate interiors into the private HA image entity; v3 labels, grid, counts and flags are validated. The read-only card displays estimated room areas and unassigned space. The display crop prefers stronger signed cells but preserves all source bytes and a full-frame view. A private archived grid supported the crop improvement; actual live pose registration remains unverified. No room actions or live source have been enabled. A clean HA installation and independent physical comparison remain release gates.

## Automatic native archive refresh gate

rc.13 adds an explicitly started Linux/HA-terminal worker combining the existing read-only docked capture and private publisher. A per-device worker lock and compare-and-swap publication revision guard prevent overlapping workers and unintended concurrent overwrites. Status never upgrades an archive to a live map. Synthetic tests qualify the orchestration; supervised real-device operation, host persistence, live identity and pose registration remain separate gates. See [NATIVE-REFRESH.md](docs/NATIVE-REFRESH.md).

## Native pose observation gate

rc.14 adds one-shot, bounded, owner-operated hash-bracketed pose evidence collection and private SVG projection. It uses a complete device-bound same-boot capture and fresh HA active-state telemetry. Synthetic tests check the observation contract. Matching disk files and a plausible projected position do not verify the active in-memory map or physical localization. Physical observations and independent registration remain mandatory before the live marker is enabled. See [NATIVE-POSE.md](docs/NATIVE-POSE.md).

## Named floor archive gate

rc.15 adds private, immutable device-bound archive slots with collision checks and a separate read-only HA selector/image. Selection invalidates old pixels and does not issue map or movement commands. Full archive reconstruction is an explicit verification operation. Synthetic distinct archives and HA runtime tests qualify the software path; physical distinct-floor navigation, restoration, and live pose registration remain unqualified. See [NATIVE-FLOORS.md](docs/NATIVE-FLOORS.md).

## Native transfer model and off-dock capture gate

rc.16 validates distinct-map inputs and models exact-byte completion and rollback at every atomic step, preserving the lifecycle marker and replacing the catalog last. Unknown interruption states are rejected. This is an in-memory model, not a hardware transaction or durability test. The separate opt-in stationary off-dock capture requires fresh idle reports between and after matching reads; automatic refresh remains docked-only. Both additions require physical qualification. See [NATIVE-TRANSFER.md](docs/NATIVE-TRANSFER.md) and [NATIVE-FLOORS.md](docs/NATIVE-FLOORS.md).

## Local transfer journal gate

rc.17 adds a dedicated local filesystem simulator with exact archive binding, durable intent and stable journal records, atomic staging and quarantine, and prefix-checked restart recovery. Synthetic child-process interruption tests exercise the local filesystem path in both directions. This is not a power-cut test, remote executor, or qualification of device flash, service isolation or physical localization. See [NATIVE-TRANSFER-JOURNAL.md](docs/NATIVE-TRANSFER-JOURNAL.md).

## Read-only service-state observation gate

rc.18 adds a bounded, fixed-inventory SSH observation of the known reference service layout, process identities, boot and locally hashed native/configuration bytes. The device does not need a SHA-256 utility. Two matching observations and a changed boot with unchanged file fingerprints are supporting evidence only. Full writer isolation, durable hardware transactions, physical pose and distinct-floor restore remain unqualified. See [NATIVE-SERVICE-PREFLIGHT.md](docs/NATIVE-SERVICE-PREFLIGHT.md).

## Service-bound transfer session gate

rc.19 binds the local journal and the exact source and target archives to the source normal/maintenance observation pair. It adds target read-only observations with same-maintenance-boot and new-normal-boot checks, unchanged configuration fingerprints and exact target bytes. Offline comparison preserves false hardware-execution and localization flags. This joins evidence and rehearsal; it does not qualify or implement physical transfer. See [NATIVE-TRANSFER-SESSION.md](docs/NATIVE-TRANSFER-SESSION.md).

## Local shell transfer executor gate

rc.20 adds actual POSIX shell operations in a generated private fixture, exact pre/post bytes, atomic replacements/quarantine and durable controller intent recovery. The synthetic service/boot guard, shell interruption tests and independent readback qualify the local fixture only. No live write adapter or hardware power-cut/restore/localization qualification is included. See [NATIVE-TRANSFER-EXECUTOR.md](docs/NATIVE-TRANSFER-EXECUTOR.md).

## Stock-shell transport qualification gate

rc.21 adds bounded full-duplex SSH subprocess I/O and a fixed tool probe, with an explicit optional generated-byte scratch roundtrip in /tmp. Pose observation now hashes bounded native tar reads locally to avoid the unsupported remote sha256sum assumption. Local pipe/shell fixtures and parser tests do not establish actual stock compatibility or native-map write qualification. See [NATIVE-SSH-TRANSPORT.md](docs/NATIVE-SSH-TRANSPORT.md).

## Reference normal-service topology correction

rc.22 incorporates the owner-provided reference evidence: a successful 16 KiB synthetic SSH roundtrip and a complete native source capture. Normal preflight now requires all six observed singleton processes in the reference Monitor topology, with the upgrade daemon sampled sleeping. All watched processes must still be absent in maintenance. This is sampled service evidence, not proof of no update, full writer isolation or safe restoration. New observation formats require fresh measurements. See [REFERENCE-HARDWARE.md](docs/REFERENCE-HARDWARE.md).

## Evidence classes

Offline compilation and synthetic tests prove only the tested software behavior. Device readback is not navigation validation. Reference distinct-floor transfers with exact post-boot bytes are evidence for that unit only, not a portable restore qualification. UI availability or heartbeat does not prove a fresh map. Archive MD5 verification and selectable language options do not prove physical playback. Each public release must state which evidence applies.

## Upgrade strategy

Users of the offline toolkit may retain their previous version in a separate directory and run the new one against copies of exported map files. No device state changes or HA restart are required. No migration to this candidate is needed on the household installation.

For the portable HA component, use the manual setup in docs/HOME-ASSISTANT.md on a test instance. Keep the legacy integration/backup intact; no automatic migration or simultaneous polling is supported.

The rc.23 experimental adapter is a separately invoked reference-integration patch, not a portable component deployment or household configuration. Its hardware acceptance is pending. No private device identifiers or maps are bundled.

## Reference changes awaiting portability review (December 12)

The existing reference installation has two distinct floor archives, guarded native transfers, V3 cloud-map cursor corrections and image identity gating, V4 tracking, and an eleven-option voice selector with confirmed PL/EN readback. See [REFERENCE-HARDWARE.md](docs/REFERENCE-HARDWARE.md) and [FEATURE-PARITY.md](docs/FEATURE-PARITY.md). All are separate from the unchanged public component. Porting, licensing review where applicable, hardware reproduction and explicit release approval remain necessary. Documentation refreshes must not replace the pinned rc.28 checkpoint or create a new release under the same label.
