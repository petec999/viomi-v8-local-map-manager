# Feature parity and migration roadmap

Audit baseline: reference development checkpoint 2026.12.06-1 (source 005148c0391548bbed06a635c6a09da4c71c5146; stabilization checkpoint 4889dea3706d7d80a59f50c17cbd62456b44236d), standalone rc.23 (340196fbb81c42f180281968e4f54db1ff5b2315), reviewed 2026-12-07. The rc.24 review records differences; it is not a deployment or a claim that the implementations have been merged.

## Two implementations, not two interchangeable installers

| Area | Household/reference | Standalone public candidate |
| --- | --- | --- |
| HA integration | Existing xiaomi_viomi deployment and incremental installers | Separate viomi_v8_local domain, config flow, pinned dependencies, no automatic entity-ID migration |
| Core controls and telemetry | Local start/pause/stop/dock/fan speed, diagnostic sensors | Basic controls, MAC binding and fresh core timestamp; fresh has_map/is_charge rather than relying on five-minute cache |
| Position | get_curpos with 15-second active polling, existing cloud-image projection | 15-second active polling, sample timestamp/source; archive red marker intentionally withheld |
| Map display and crop | Interactive card with cloud-derived image, 5% crop; image can disagree with native floor | Private local MRPT archive, 5% crop, full-frame toggle, grayscale or candidate room colors; not a live navigation image |
| Rooms and cleaning zones | Existing checked room/zone commands and profile UI; additional-room 0.1.14 installer is a candidate, not confirmed installed | Read-only native room reconstruction; no room/zone command or editor |
| Virtual walls | Reference mixed restriction readback; actual enforcement still requires physical tests | Offline inspection only, no restriction writes |
| History and last known status | Separate persistent history and last-status entities confirmed present in reference HA | Not included; port and test persistence separately |
| Named floor archives | Reference SSH capture, floor bridge and same-content replay controller; only one distinct native floor confirmed | MAC-bound immutable library, duplicate ID/grid rejection, private image/selector (display only), optional docked refresh |
| Transfer and recovery | Same-map byte replay confirmed on reference hardware; no verified different-floor restoration | Structural checks, service-state preflight, archive-bound intent journal, local shell fixture and recovery tests; no remote map-write executor |
| SSH transport | Existing authorized key and normal service topology | Synthetic /tmp roundtrip and normal-service observation confirmed on reference unit; no SHA-256/stat applet required |
| Acquisition without dock | Read-only has_newmap query returned [0]; no distinct native upstairs map confirmed | Reference-only experimental adapter with lease and guarded optional save; not part of portable component or proven hardware save |

The standalone toolkit release number and the component manifest version are independent. The packaged HA component remains 0.1.0rc15; later toolkit revisions add command-line tools, tests or documentation. No second local poller should be installed for the same robot just to obtain the newer toolkit.

## Prioritized convergence

### Public improvements to bring to the existing home installation

1. **High — trustworthy telemetry.** Fresh status and charging observations, explicit sample times and verified device binding. Add read-only waiting-map telemetry only after checking the installed integration. Unknown/stale data must stay unknown. Do not lose existing entities or history.
2. **High — native archive view independent of Xiaomi Cloud.** Add a separate private, read-only MRPT image and 5% padded view. Retain the interactive card separately until a qualified live provider proves map identity and pose alignment. Never use a saved image to authorize room/zone commands.
3. **High — identity and navigation guard.** Require the correct current native map and verified physical floor; hide stale/unverified pose markers; prevent actions against mismatched or archive-only images. A cloud image, an archive ID or a manual label alone is insufficient.
4. **Next — archives and recovery.** Reuse the validated private archive library and explicit verification, preserve the existing reference backups; never feed new-format ZIPs into the old controller. Port journal/recovery work only after reference maintenance and different-map hardware tests pass.
5. **Next — display quality.** Candidate room colors, coverage/accounting, crop and explicit captured-at/last-attempt status. Do not promote inferred room masks to navigation.
6. **Next — update/rollback.** One reviewed code base with a versioned home adapter; retain backups, entity-ID continuity and individual rollback steps. No wholesale overwrite of the working integration.

### Reference features to port to the public component

- Checked room and zone commands, cleaning profiles and an interactive card; require verified live map identity and coordinate registration first.
- Restriction readback and controlled wall editing, with hardware enforcement tests before promotion.
- Persist cleaning history and last successful telemetry across unavailability/restart without importing private data.
- Additional user-defined rooms after validation of the reference migration; retain explicit distinction from native room IDs.

## Release gates and ownership

The public repository is the intended shared portable implementation, not yet a replacement for the reference installation. Keep reference-specific adapters separate until the behavior is portable. For each feature: document the source and compatible target, add regression tests, verify installation on the reference unit with rollback, then update the status table. Keep private captures, geometry, keys and runtime configuration out of the public repository. Existing household archive/bridge operations and portable display-only operations are deliberately separate.

The off-dock acquisition experiment is a separate investigation, not a prerequisite for the read-only native display or telemetry improvements. A missing second native map still blocks different-floor transfer qualification. See [release gates](../RELEASE.md), [HA installation](HOME-ASSISTANT.md), [reference evidence](REFERENCE-HARDWARE.md) and [off-dock experiment](NO-DOCK-ACQUISITION.md).
