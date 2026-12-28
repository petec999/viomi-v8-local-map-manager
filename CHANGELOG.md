# Changelog

## 0.2.0 — Regular release

- Publish the portable Home Assistant integration, packaged dashboard and matching local toolkit as a regular non-prerelease distribution. No beta opt-in is required.
- Include the beta.3 privacy and first-position fixes, matching script and card versions, and installation documentation pinned to this release.
- Basic local control does not require the optional SSH bridge. Native archive/room operations remain separately configured; physical map transfer is experimental and disabled by default.
- Independent real-device installation, upgrade, rollback and supervised control/capture qualification remain pending; this release does not claim that those gates have passed.

## 0.2.0-beta.3 — Vacuum state privacy and first position

- Remove `device_mac` from new vacuum states. Existing registry identities, entity IDs and private archive bindings are unchanged. Historical states or exports can still contain the address.
- Use the HA device registry to verify the robot in capture, refresh and pose tools. Upgrade the optional toolkit with the integration. Refuse missing, ambiguous or mismatched identities. The card now checks the registry device ID when matching a future live image to a vacuum.
- Skip a possible initial `(0, 0)` placeholder during cleaning or return. Preserve later origin crossings. Archive images remain snapshots.
- Keep this a supervised preview. Independent physical testing is still needed.

## 0.2.0-beta.2 — Marketplace validation

- Let Home Assistant manage shared dependency versions, with minimums for python-miio and construct.
- Declare config-entry-only setup, local network connectivity and the cleaning category.
- Run HACS and hassfest checks on each public build. The three-tab dashboard and optional bridge remain unchanged.
- Keep this a supervised preview pending independent hardware testing.

## 0.2.0-beta.1 — Marketplace preview

- Package the three-tab Viomi dashboard, both JavaScript cards, branding and translations inside the integration. No separate panel installer is required for new Marketplace entries.
- Build the view from that robot's current entity registry. Preserve existing dashboards, offer an optional sidebar shortcut, and remove only the owned view on unload.
- Keep physical map transfers separately gated. Supervised verification with an independent robot is pending. See [installation and rollback](docs/MARKETPLACE.md).

## 0.1.0-rc.30 — supervised floor operations

- Add an admin-only Maps card with one-use inspections, checked room selection and normal-mode MiIO dispatch.
- Add the optional Linux bridge, separately enabled native transfer, rollback pair, recovery and synthetic checks. HA 0.1.0rc16. Physical validation pending.

## 0.1.0-rc.29 — independent tester setup

- Add first-install checks, conflict protection and rollback for new files.
- Discover renamed entities and create a separate admin dashboard through HA WebSocket.
- Include English and Polish setup, repeat-install tests and a sanitized feedback checklist. HA integration remains 0.1.0rc15.

## 0.1.0-rc.28 — physical ADB connector clarification

- Record the reference owner's confirmation that the micro-USB service connector is visible inside the battery compartment after battery removal. Add safe power-off and battery-access prerequisites; do not infer USB-only power or an unverified battery reconnection procedure.
- Documentation and package metadata only; no device or component changes. The connector location is owner-confirmed on the reference V8, not independently reproduced on every hardware revision.

## 0.1.0-rc.27 — ADB connection and restart budget

- Describe the observed micro-USB data connection, Windows WinUSB/Android ADB interface, device identification, pre-armed wait-for-device and interactive root shell. The exact physical port location and universal driver installation remain unqualified.
- Distinguish initial discovery, conditional maintenance boot and the single final normal reboot after stable ADB configuration. Record the public host key before the final reboot; enroll and test the HA client key after password verification without mandating an additional immediate reboot. A separate persistence check is still required at a later planned reboot.
- Documentation and package metadata only. No device, firmware, component or setup-script changes. The single-final-reboot sequence is not an independently reproduced end-to-end hardware result.

## 0.1.0-rc.26 — complete chapter-based documentation review

- Replace the chronological README with a user-oriented entry point and numbered eleven-chapter manual. Separate basic control, optional ADB/SSH, archive display, daily operation, updates and advanced experiments. Document prerequisites, execution environment, pinned source, expected outcomes and refusal/rollback steps.
- Standardize private key and archive paths; complete initial HA/card copy, off-dock capture and transfer comparison examples. Clarify legacy host-key pinning fallback, token ordering and actual hardware evidence.
- Add offline documentation checks for internal links/anchors, POSIX shell syntax and Python CLI argument parsing. Commands are not executed against HA or a robot. No HA component, firmware, native map or household change.

## 0.1.0-rc.25 — SSH enrollment instruction completion

- Document the distinct HA client public key and robot host public key; add concrete HA-side key generation, independently verified known_hosts pinning, append-only authorized_keys enrollment and key-only login/reboot checks.
- Keep existing keys and host entries, retain the password/USB recovery route, and use only connection-specific legacy options. The underlying RSA access was confirmed on the reference V8; the consolidated instructions have not been independently repeated end-to-end. Documentation only; no HA component, firmware or robot changes.

## 0.1.0-rc.24 — feature parity and instruction audit

- Document differences between the existing reference deployment and portable component, prioritized convergence in both directions, installation/update/rollback and separate component/toolkit versions. Retain private state and avoid duplicate polling integrations.
- Record the actual rc.22 normal-mode hardware PASS, rejection of duplicate upstairs-labelled geometry and read-only `has_newmap=[0]` observation. No different-floor restoration or save qualification.
- Make off-dock acquisition instructions observation-first and explicitly separate pause/save options from normal installation. Correct returning code 2102 for pause guards only; keep it refused for idle save and add regression coverage. No HA deployment or robot change.

## 0.1.0-rc.23 — guarded off-dock acquisition experiment

- Add an optional reference-integration telemetry lease, one-shot guarded waiting-map acceptance, battery reserve pause, and bounded partial native snapshot monitor. Preserve ground evidence and require distinct consistent stationary readbacks before a candidate is produced.
- Add offline guard, lease, patch, shell and state-machine tests. No firmware or robot map change is performed by preparation; no off-dock hardware result or restore qualification is asserted.

## 0.1.0-rc.22 — reference normal-service topology

- Record the owner-reported successful reference SSH scratch roundtrip and native source capture, without publishing private maps or identifiers.
- Correct normal service preflight to match the observed six singleton processes, Monitor parentage, direct children, PID/start-time stability and sleeping upgrade samples. Retain the strict maintenance absence guard and all native/configuration fingerprint checks.
- Version the service wire/report and target-report formats; require fresh observations rather than promoting old evidence. Add topology and process-state regression coverage. rc.21 passed all CI jobs; no map writes, restart or household deployment.

## 0.1.0-rc.21 — SSH binary transport and stock-shell probe

- Add bounded full-duplex binary SSH exchange and a read-only tool/cmp capability probe, with an explicit docked synthetic /tmp scratch roundtrip and exact byte/cleanup acknowledgement.
- Remove remote sha256sum dependency from native pose observation: validate bounded three-file tar reads and hash locally, preserving observation deadlines and unverified pose-frame flags.
- Add transport and pose parser regression tests and documentation. rc.20 completed all CI jobs. No native map write adapter, device service change or household deployment.

## 0.1.0-rc.20 — local shell transfer executor rehearsal

- Execute fixed POSIX shell staging, byte comparisons, atomic rename and scheme quarantine against a generated private device fixture. Verify exact pre/post state and synthetic service/boot/MAC/configuration guards.
- Bind the local shell executor to a durable adjacent-boundary intent journal. Reopen after injected shell interruption and finish or roll back only recognized states. Preserve source/target ZIPs and bound staging accumulation.
- Add actual shell fixture regression tests and documentation. rc.19 completed all CI jobs. No production SSH write transport, live restore, service change or household deployment.

## 0.1.0-rc.19 — service-bound transfer rehearsal

- Bind the isolated local transfer journal to exact source/target archive identities and ordered source normal/maintenance evidence, with another archive check under the journal lock.
- Add read-only target observations in maintenance and normal mode for independently supervised experiments. Check boot sequence, exact target fingerprints, unchanged service/configuration files and observation binding.
- Add offline comparison and synthetic integration/refusal tests. rc.18 completed all CI jobs. No device write, reboot, service change, HA component change or physical transfer qualification.

## 0.1.0-rc.18 — read-only service-state preflight

- Add a fixed-inventory stock V8 service observation, reference service-script fingerprint, known-process PID/start-time checks, and same-map boot-transition comparisons.
- Hash bounded tar reads locally to avoid assuming a device-side SHA-256 utility; reject unknown, duplicate, nonregular and inconsistent members and unmatched final boot IDs.
- Add actual shell fixture tests and synthetic transition/refusal tests. rc.17 completed all CI jobs. No device restart, service changes, native writes, HA component changes or household deployment.

## 0.1.0-rc.17 — local filesystem transfer rehearsal

- Add an isolated private filesystem simulator with copied source/target ZIPs, intent journal, fsynced staging, atomic replacements, quarantine and exact-state restart reconciliation.
- Exercise abrupt child-process interruption before and after each modeled change, journal write windows, interrupted rollback, tampering and lock contention. Preserve source/target archives and the lifecycle marker.
- Document the distinct process-crash and power-loss evidence gates. rc.16 completed all CI jobs. No device executor, live restore, HA component change or household deployment.

## 0.1.0-rc.16 — off-dock capture and offline floor transfer planning

- Port reference household transfer invariants into an offline planner. Require distinct device-bound archives, exact source rollback input and narrow five-file inventory; preserve the empty marker and commit the catalog last.
- Exercise exact-byte completion and rollback at every modeled atomic boundary; refuse torn or unknown partial states. Save private reports with execution disabled.
- Add opt-in stationary off-dock read-only capture with explicit floor confirmation, fresh idle reports after both reads, matching boot and file bytes. Default docked capture and refresh remain unchanged.
- Add synthetic regression tests and provenance/limitations documentation. rc.15 completed all CI jobs. No device executor, live restore, navigation, HA component change or household deployment.

## 0.1.0-rc.15 — named floor archive library

- Save complete device-bound native diagnostic ZIPs and private previews under explicit immutable names; retain integrity index and explicit reconstruction verification. Refuse duplicate native map IDs and identical grids under different names.
- Add separate HA floor selector and saved-floor image, independent of the latest archive/automatic refresh. Clear old image on selection, discard stale load, preserve crop and room-color support. Start unselected after reload.
- Add synthetic library and HA runtime selection tests and documentation. rc.14 passed all CI jobs. No device restore, navigation, live marker or household deployment.

## 0.1.0-rc.14 — native pose qualification aid

- Add a supervised one-shot observation tool bracketing a new local get_curpos sample with matching SHA-256 hashes of the persisted catalog, finished grid and scheme from the same boot. Bound reads and timing; reject mismatches, stale telemetry and changing HA activity.
- Save a private report and optional recorded red-point SVG on the full-frame reference image. Do not attest active map identity, pose calibration or enable the live HA dot.
- Reuse the bounded SSH transport and HA state reader; preserve the docked capture workflow. Add synthetic observation tests and documentation. No HA component/card change or household deployment. rc.13 completed all CI jobs.

## 0.1.0-rc.13 — automatic local native archive refresh

- Add an optional one-shot/periodic foreground worker for authenticated read-only native capture, validation and private grayscale or candidate-room preview publication while the robot is docked. Default five-minute delay; no automatic service installation.
- Serialize per-device operations and guard against concurrent manual preview publication; keep prior previews on skipped/invalid captures. Report uncertain local publication separately rather than claiming rollback.
- Expose the last completed refresh result and revision association in HA and the card, independently of the archive capture time. Automatic labels remain unverified_floor; no live position or navigation claims.
- Add synthetic worker/concurrency/status tests and runtime/card checks. rc.12 completed all CI jobs; no household deployment or robot changes.

## 0.1.0-rc.12 — colored native archive dashboard

- Add optional private v3 candidate-interior image publication, RGB rendering, strict label/hash/count/free-space checks and backward-compatible v1/v2 reading. Preserve raw grid and capture timestamp; refuse ambiguous reconstruction before replacing a preview.
- Show candidate room legend and approximate areas including unassigned space in the read-only HA card. Refresh image on preview revision even with the same archive timestamp. Add a full-frame / fitted-frame toggle.
- Prefer stronger signed MRPT cells for the 5% content crop; preserve weak cells in the full image and fall back safely if all content is weak. Tested extent comparison on a private reference archive; no private maps are shipped.
- Add end-to-end serialized native fixture publication tests, frontend legend/revision checks and runtime image tests. rc.11 completed all CI jobs. The guarded red dot remains withheld on archive images, with no live identity/pose registration claim or household deployment.

## 0.1.0-rc.11 — candidate room interiors

- Reconstruct conservative candidate interior cells from packed native boundaries and signed SLAM freeness, using separate four-connected seed components across three thresholds. Refuse shared or unstable components; retain unassigned free-space counts.
- Add private colored diagnostic SVG and synthetic tests. One private archived real sample supported the approach; exact vendor masks and physical navigation remain unqualified.
- rc.10 completed all CI jobs; the 5% crop and guarded red-marker card are unchanged. No household deployment, live control or restore.

## 0.1.0-rc.10 — native dashboard card

- Port the household 5% longer-side display padding (minimum two cells), using non-neutral native grid bounds, and preserve the original frame.
- Include a standalone read-only HA card with a full-frame option, strict local image proxy handling and a guarded 13-pixel red position marker. Position polls target 15 seconds during cleaning/returning, and failure clears the sample. The current archive source never enables the live marker.
- Add crop/position regression tests, HA runtime checks and manual dashboard resource instructions. Actual live map identity and pose-frame registration remain unqualified; no room/navigation/restore commands or household deployment.

## 0.1.0-rc.9 — native room boundary diagnostics

- Retain packed area records only on explicit decoder request; preserve the default JSON contract.
- Corroborate candidate room IDs, anchors and cell-centered boundary points against native packed-cell coordinates. On one private archived stock V8 sample all 1352 points across three areas were corroborated.
- Render an optional private SVG using a reference grayscale image and isolated colored cell marks, without inventing closed polygons or interior room masks. Add synthetic regression tests and evidence/usage documentation.
- No live capture, room control, restore, calibration or household deployment. HA image behavior is unchanged.

## 0.1.0-rc.8 — MRPT-reference local rendering

- Derive an independent signed 8-bit log-odds grayscale lookup from MRPT 1.5.7 parameters (scale 16); flip rows for a conventional image y-down view. Verify on a privately archived real stock V8 grid, visually compared to an earlier HA screenshot. No private map or screenshot is committed.
- Default the private HA preview publisher to the v2 reference format, preserve raw v1 rendering and original cell bytes, and reject inconsistent grid bounds. Add reference pixel/metric conversions for diagnostics only.
- Add regression tests for all byte values, rectangular orientation, boundary rejection, coordinate round trips, v1/v2 transition and the HA image entity. rc.7's entire CI passed before this change.
- Document the reference and limits. Still no claim of live map, exact physical localization, room mask or navigation calibration.

## 0.1.0-rc.7 — local HA archive image

- Record the device MAC verified by the native collector in new archive manifests. Retain inspection compatibility with older archives; refuse unbound or foreign archives for HA preview publication.
- Add a private per-device preview publisher and an HA image entity with the original capture timestamp, map ID, user floor label and explicit snapshot-only/uncalibrated status. Image data comes from native raw cells, not Xiaomi Cloud or a public web directory.
- Reject inconsistent archives, invalid dimensions, unexpected entries, wrong device, tampered cells and invalid live/navigation claims. Remove cached image when the local preview is missing or invalid at the next poll.
- Add offline publisher/reader tests, actual HA image-entity runtime smoke checks and setup instructions. rc.6's full CI passed; rerun the matrix for rc.7.
- No live capture scheduling, calibrated geometry, device restore, cleaning commands or household deployment.

## 0.1.0-rc.6 — native map inspection

- Extract the reconstructed MRPT list, plan, scheme and v5 occupancy-grid inspector from the project's earlier evidence bundle; preserve provenance and apply bounded object/file limits.
- Validate the portable native-capture ZIP manifest, hashes and exact single-map catalog/scheme/finished-grid consistency. Render a private diagnostic PNG of raw serialized cell values; no calibrated navigation claims or restore path.
- Add synthetic grammar, archive-integrity, inconsistency, object-limit and PNG tests.
- Correct the rc.5 HA runtime smoke check: HA 2026.12 exposes class-level entity attributes as descriptors; test the supported features through a real entity instance instead. The earlier runtime check failed, although config flow and mock polling passed. Re-run the full CI matrix.
- No deployment to household HA or robot; independent physical verification remains pending.

## 0.1.0-rc.5 — portable HA and native capture

- Extract the reference MiIO integration into a standalone `viomi_v8_local` component with its own config flow, basic vacuum controls, diagnostics and translations; preserve MIT attribution.
- Include guarded, read-only native map capture over authorized SSH with fresh HA-state/MAC verification, two matching reads, bounded files and private SHA-256 archive.
- Add optional local access check, synthetic fixtures, HA runtime smoke check and complete manual setup instructions.
- No interactive room control, restore, floor switching, native structural decoder or household deployment. Hardware and clean HA installation still require qualification.

## 0.1.0-rc.4 — 2026-12-06

- Document the reference Home Assistant installation, separate MiIO and SSH channels, map-image provider and temporary device-side map transaction code.
- Clarify prerequisites, confirmed hardware evidence and the remaining portable integration gates.
- No new live device or HA changes; the public offline toolkit and SSH setup logic are unchanged.

## 0.1.0-rc.3 — 2026-12-06

- Recover the successful 3.5.3_0017 password-persistence procedure from the previous maintenance session; the boot helper in /etc/rc.local was the password overwrite cause. The owner confirms password login after normal reboot.
- Consolidate the procedure into an explicit, interactive owner-only ADB setup script with read-only preflight, private backups, exact-line checks, all three Dropbear UCI options, normal startup restoration and a final marker. No automatic reboot or token extraction.
- Replace earlier incomplete password instructions; separate the observed manual result from the new wrapper's offline tests and require independent physical reproduction.
- Add shell syntax/fixture checks to CI and pin the new guide and script in the package manifest.
- No changes to parser logic, home HA or the live robot.


## 0.1.0-rc.2 — 2026-12-06

- Adopt Apache-2.0 for project contributions and retain the original upstream Apache-2.0 and MIT license texts, copyright notices and references.
- Document USB ADB discovery and maintenance boot, optional password setup, dedicated SSH-key authorization, normal startup restoration and safe troubleshooting for the reference Viomi V8 firmware.
- The rc.2 guide recorded the earlier failed password-only attempt; this incomplete account is superseded by rc.3, which documents the subsequent repair and owner-confirmed result.
- Include the guide and license texts in the exact-file candidate manifest and reproducible archive.
- No changes to parser logic, device state, HA installation or firmware. Re-run the standalone CI on this candidate.


## 0.1.0-rc.1 — 2026-12-06

First independently qualified public offline-toolkit candidate, derived from source checkpoint 2026.12.06-1.

- Separate portable directory; no dependency on a household HA configuration.
- English user-facing SVG labels and documentation.
- Bounded compressed/decompressed input and section record counts; strict audit mode for incomplete or inferred layouts.
- Read-only restriction audit retaining duplicate and opaque metadata.
- Regression tests for PNG/SVG orientation, escaping, output conflicts, partial map layouts and malformed input limits.
- GitHub Actions matrix: Python 3.10 and 3.13, both passed compilation, two self-tests and 15 unittest cases at commit 87105afa3d27cd201eca1d27fb8f76a9ec106293.
- No changes to home HA, device firmware, vacuum state or native archives.

Known limits: synthetic test data; real-map qualification, licensing review and packaging verification pending. No HA installation, navigation control or native multi-floor restore in this candidate.
