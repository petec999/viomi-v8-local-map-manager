# Reference hardware evidence — 2026-12-06

Scope: stock V8 reference unit, firmware 3.5.3_0017, existing owner SSH setup and Home Assistant. The owner supplied terminal screenshot of the successful rc.21 scratch test. No raw image, connection parameters, identifiers, private map data or logs are published.

- Pinned implementation: 28c9897d70e7a37a493ace2c25d39401c56530de (rc.21).
- One-shot adapter: ee9851fc39f0e9a1d5271c7000972d595b6f36a2.
- All required commands (tar, cmp, cp, mv, mkdir, rm, rmdir, wc, cat, sync, readlink, grep) present.
- sha256sum and stat absent.
- cmp equality and inequality test passed.
- Fresh docked HA reports: 0.0 s reported age in terminal.
- 16,384 synthetic bytes sent and returned exactly through SSH; scratch cleanup acknowledgement passed.
- Scope: generated synthetic data in /tmp only. No native map write requested, no service change, no restoration or power-loss/physical-localization qualification.
- The owner-provided output is supporting hardware evidence for this specific reference unit, not an independently repeated or signed attestation.

The next gate is a fresh, complete source capture and a second distinct native floor archive. The existing household integration does not expose the portable component's sampled_at/device_mac attributes. The optional existing-installation adapter uses fresh HA last_reported checks and the already established, independently checked SSH endpoint. It stores a separate private qualification catalog and never writes to the robot. Do not start a mapping run or reset an existing map just to satisfy the qualification.

The new adapter is an unexecuted hardware-check candidate, separate from the rc.21 packaged allowlist. It must not be presented as a qualified restoration procedure.

## Native source capture

Subsequent owner-provided terminal output confirmed three fresh docked reports,
two matching native reads, a five-file structurally consistent capture and
successful insertion of the first named slot in the isolated portable catalog.
The normal-service preflight then refused the observed process layout. That
refusal did not invalidate the completed capture or change the device. The
precise process-count discrepancy is pending read-only investigation. No raw
maps, floor geometry, identifiers, private paths or terminal images are published.
A diagnostic-only adapter can now compare two observations against the saved
archive and report the known process counts without relaxing the reference guard.

## Normal-service discrepancy resolved in candidate code

The next owner-provided read-only observation confirmed exactly one of all six watched processes, stable identities, unchanged boot and matching file fingerprints. The original guard incorrectly rejected the resident upgrade process. Earlier lifecycle evidence recorded the full Monitor parent/child topology with sleeping upgrade. The new rc.22 implementation e29da12cf47411c15f87f8ff6d04da45a12004aa checks that topology and requires sleeping upgrade in each sample; maintenance still requires all six absent. The adapter now loads the pinned rc.22 manifest and reports sampled states and parentage without publishing identifiers. The corrected hardware observation is still pending.

## Corrected normal-service observation — PASS

The owner subsequently ran the pinned rc.22 topology diagnostic against the
retained complete native source capture. Both observations showed exactly one
of each of the six watched processes, all sampled sleeping, Monitor parented
by init and all helpers direct children of Monitor. The two samples had the
same boot, process identities and file fingerprints; the observation gap was
11.39 seconds. The native map bytes and service-manager fingerprint matched.
Fresh docked HA reports bracketed the read. The new private v2 normal-service
observation report was written successfully. This confirms the corrected
normal-mode guard on the reference unit. It does not demonstrate maintenance
isolation, exclusion of active firmware updates, restoration, or physical
localization. All private paths and identifiers remain private.

The current HA status confirms only the first saved floor; a second distinct
native floor capture is still required. Do not reset the existing map merely
to obtain this evidence. A previously saved archive, if available, should be
reviewed before any new mapping run or restoration operation.

## Historical upper-floor candidate inspection — correctly refused

The owner ran the read-only legacy archive inspector against a previously
retained emergency upstairs capture and the qualified portable ground-floor
capture. Both legacy manifest checksum validation and the portable native
structural parser passed. However, the catalog map ID and the finished-grid
fingerprint (including dimensions) matched the ground-floor reference.
The archived floor label and filename did not establish a separate map.
The inspector refused distinct-floor eligibility and did not add a slot,
modify either archive, or contact the robot. The old format also lacks a
recorded device binding and boot identity. No cross-floor target exists
for hardware restoration qualification yet.

The preceding upstairs run had ended without a confirmed saved map. The
Mi Robot Vacuum-Mop P manual describes smart mapping as updating the map
following a completed cleaning and recharging cycle. A supervised ordinary
completed cycle with the charging dock temporarily on the second floor is
a reasonable next acquisition experiment; do not assume success, do not
factory-reset or delete the current map, and retain the verified source
backup. Physical stairs must be protected independently of stored virtual
walls. Check the new native catalog ID and grid against the saved source
before labeling it as a different floor. No such acquisition or restoration
has been performed by this inspection.
