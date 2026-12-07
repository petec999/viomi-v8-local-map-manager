# Reference V8 hardware observations, December 5–6, 2026

These are summarized owner-provided terminal and prior runtime observations of
one stock firmware 3.5.3_0017 reference unit. Private raw archives and device
identifiers are not published.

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
No second distinct native floor archive is established. The existing
read-only HA WebSocket probe returned has_newmap=[0]; this demonstrates a
readable property, not an off-dock save. No synthetic charger signal, reset,
or map acceptance was attempted by that diagnostic. Device map writes, native restoration, power-loss
recovery and physical localization remain unqualified.
