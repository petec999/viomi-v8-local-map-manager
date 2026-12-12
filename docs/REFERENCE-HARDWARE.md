# Reference V8 hardware observations, December 5–12, 2026

These are summarized owner-provided terminal and prior runtime observations of
one stock firmware 3.5.3_0017 reference unit. Private raw archives and device
identifiers are not published. Later results are recorded separately from the historical baseline. The portable rc.28 component is unchanged.

## Historical baseline: December 5–6

- On December 5, an authorized read-only lifecycle capture observed Monitor
  parented by init, and RobotApp, AuxCtrl, everest-server, upgrade and
  log-server as its direct children. All six were sampled in sleeping state;
  PID/start-time identities were stable in two observations.
- On December 6, the rc.21 pinned SSH implementation passed a 16,384-byte
  synthetic scratch roundtrip in /tmp, including exact byte readback and
  cleanup. All required commands were present; sha256sum and stat were absent.
- The owner then produced two matching reads of a complete five-file native
  map, with fresh docked HA reports. Structural validation and the first named
  portable floor archive succeeded.
- The normal-service preflight incorrectly refused the resident upgrade
  process. A subsequent read-only diagnostic found exactly one instance of
  all six watched processes, identical process identities, identical map
  and configuration fingerprints, unchanged boot identity, and matching
  robotManager fingerprint in two observations about ten seconds apart.

rc.22 corrects the observed normal topology instead of assuming that process
presence alone means an active firmware update. It verifies all six process
names, singleton counts, Monitor parentage, start times and sampled states;
the upgrade process must be sleeping in both samples. No claim is made that
two samples exclude an active update or unknown writer. The maintenance
guard still requires all six watched processes and the autostart link to be
absent. Existing map bytes, boot and configuration checks remain required.

The owner then ran the actual rc.22 diagnostic against the retained source
archive: PASS. Both observations contained exactly one of each of the six
watched processes, all sleeping, with Monitor parented by init and all other
watched processes as its direct children. The boot, process identities,
configuration/map fingerprints and manager fingerprint agreed. Fresh docked
HA reports bracketed the read; the sample gap was 11.39 seconds. A new private
v2 normal-mode report was saved. Earlier reports cannot be promoted by
editing their JSON.

A separate offline inspection of the emergency upstairs-labelled legacy
archive passed integrity and structural checks but found the same map ID and
grid as the ground-floor reference. The duplicate was correctly rejected.
At that point no second distinct native floor archive had been established. The existing
read-only HA WebSocket probe returned has_newmap=[0]; this demonstrates a
readable property, not an off-dock save. No synthetic charger signal, reset,
or map acceptance was attempted by that diagnostic. Device map writes, native restoration, power-loss
recovery and physical localization remain unqualified.

## Subsequent reference results: December 7–12

These observations were made on the existing household/reference integration, not on a newly installed portable rc.28 component.

- Two distinct native floor archives were established, with independent private previews and a gallery. Controlled transfers to the upper floor and back were completed; the target's five-file inventory and exact bytes were verified after normal boot, with the source backup retained. One full upper-floor cleaning cycle completed without a reported device error. The owner confirmed physical location for the transfers. This does not demonstrate automatic floor discovery, arbitrary restoration, power-loss recovery or calibrated room navigation.
- A later finished-only SLAM checkpoint retained matching static scheme/catalogue evidence but differed in finished-grid content. The strict validator refused qualification. This is not a claim of corruption or permission to navigate. Independent localization and interruption testing remain necessary.
- V3 of the reference cloud-map adapter repaired two observed parser cursor cases for unknown charger and realtime positions. Actual HA logs confirmed full section decoding. The independent identity gate can withhold an image that does not match the currently qualified native floor. Live tracking V4 is installed; V5 remains a candidate.
- Local voice language: owner-confirmed Polish speech, actual PL → EN and EN → PL readback, and eleven selectable options in the reference HA dashboard. Voice V3 preserves the existing serial read channel, uses normal 300-second polling, and adds bounded refreshes every 30 seconds during an owner-initiated operation. One EN → PL confirmation took 8.895 seconds from script start to a genuine sample (previous PL → EN V2 observation: about 247 seconds); this is not a promised installation time.
- The vendor archive audit checked all eleven downloads, nine complete 81-file sets and 889/889 present audio files against their internal manifests. Two incomplete packs (PT/TR) remain excluded. ZH and eight newly selectable languages are not hardware-qualified. The in-volume-panel UI integration is only a candidate.

See [reference status](https://github.com/petec999/home-iot-telemetry/blob/8ca8a6cac35befc625605a25b9fdcf693fe23a1f/home_assistant/viomi/native-preview/STATUS.md), [voice evidence](https://github.com/petec999/home-iot-telemetry/blob/8ca8a6cac35befc625605a25b9fdcf693fe23a1f/home_assistant/viomi/native-preview/voice-language/VOICE-CATALOG.md) and [feature parity](FEATURE-PARITY.md). No new portable code, release promotion, native remote-write adapter or general navigation qualification follows from these reference observations.
