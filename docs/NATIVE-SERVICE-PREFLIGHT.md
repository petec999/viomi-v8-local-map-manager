# Native service-state preflight (read-only qualification)

rc.18 introduces a supervised observation tool for the previously tested
stock 3.5.3_0017 service-state transition. It does not enter or leave
maintenance mode, disable services, reboot, write maps, or authorize
restoration. It has no automatic executor.

## Basis

The household controller and earlier same-map replay established the
reference robotManager autostart layout, native map inventory and process
names. The archived runtime evidence contains the exact 294-byte
robotManager script with SHA-256
cca3694e4814dcd0ca532ce68633f4d582c13778679673c7f01c7daefa9880aa.
The archived observation did not find a device-side hashing utility.
The portable preflight therefore uses the existing bounded SSH transport
and tar, computing SHA-256 locally. It does not require installing a
hashing tool on the robot. The script hash is an intentionally narrow
reference match, not a proof of firmware authenticity.

## Normal-mode observation

Use an existing complete, device-bound, consistent same-map capture from
the known five-file reference inventory, including the empty lifecycle
marker. Keep the owner-authorized SSH key and pinned known-hosts setup
from [HOME-ASSISTANT.md](HOME-ASSISTANT.md). The robot must already be
stationary and docked, with fresh normal HA status. Do not start a
cleaning run to satisfy the diagnostic. All example addresses and paths
are placeholders. Use an existing private output directory and new report paths; add --legacy-v8 only if needed for the verified stock server.

```sh
python3 tools/native_service_preflight.py /config/viomi-private/current.zip \
    --host 192.0.2.10 --mac 02:00:00:00:00:01 \
    --key /config/.viomi-ssh/id_rsa \
    --known-hosts /config/.viomi-ssh/known_hosts \
    --entity vacuum.your_viomi --expect normal \
    --output /config/viomi-private/service-normal.json
```

The normal mode requires the reference autostart symlink and exactly one
instance of each of the six observed processes: Monitor, RobotApp, AuxCtrl,
everest-server, upgrade and log-server. Monitor must be parented by init;
the other five must be direct children with non-earlier start times. All
must be sampled runnable or sleeping, and upgrade must be sleeping in both
observations. Ordinary R/S transitions of other processes are permitted;
PID, parent and start-time identities must remain stable. Two sleeping
samples do not prove that no firmware update is in progress. This corrects
the former assumption that upgrade must be absent in normal mode. See
[reference evidence](REFERENCE-HARDWARE.md). In maintenance mode, absence
of every watched process (including upgrade) remains mandatory.
Report format v2 and wire format v3 require fresh observations; earlier
reports are not accepted as equivalent evidence. The fixed read-only probe checks candidate directory layout,
regular-file types and the map-related name inventory, and obtains
bounded copies of the five native files, three known SLAM configuration
hints and the reference service script. The response includes process
IDs/start ticks and boot identity. The parser accepts only the expected
tar members, without extracting paths. Local hashing checks the map
bytes against the reference archive and the service script against the
observed reference digest. Two matching observations are separated by
at least eight seconds; a changed file/process fingerprint causes refusal.
Fresh docked HA state is checked before and after the normal observation.

## Compare an existing maintenance observation

This tool can inspect a robot already in a separately established
supervised maintenance state. It does not provide commands to enter that
state. Do not enter maintenance merely to obtain a report. For an already
established maintenance boot, use the same archive, the earlier normal
report and new output path:

```sh
python3 tools/native_service_preflight.py /config/viomi-private/current.zip \
    --host 192.0.2.10 --mac 02:00:00:00:00:01 \
    --key /config/.viomi-ssh/id_rsa \
    --known-hosts /config/.viomi-ssh/known_hosts \
    --expect maintenance --previous /config/viomi-private/service-normal.json \
    --confirm-stationary --output /config/viomi-private/service-maintenance.json
```

The operator must independently confirm the stationary safe placement.
The probe requires
absence of the observed autostart link and all six watched process names,
a changed boot identity, and identical native/configuration/service
fingerprints across the compared observations.

After a separately supervised return to normal service, with fresh docked
HA state, a new normal observation with the maintenance report as
`--previous` checks the next boot and unchanged files again:

```sh
python3 tools/native_service_preflight.py /config/viomi-private/current.zip \
    --host 192.0.2.10 --mac 02:00:00:00:00:01 \
    --key /config/.viomi-ssh/id_rsa \
    --known-hosts /config/.viomi-ssh/known_hosts \
    --entity vacuum.your_viomi --expect normal \
    --previous /config/viomi-private/service-maintenance.json \
    --output /config/viomi-private/service-returned.json
```

Prior reports must match the same device, archive and mode transition. Do not edit a report to bypass
any check. A refused observation is not permission to change a service
or map.

## Limits

This is a fixed known-candidate inventory and sampled process-name
observation, not a complete filesystem inventory, an executable
identity attestation, a physical motion interlock or proof that no
unrecognized process can write map files. The process/configuration
observations are not an atomic snapshot and cannot rule out changes
between samples. Boot reports are private local evidence, not signed
attestations. Unexpected map-related candidate names, alternate roots,
modified service scripts, missing required files, malformed responses,
or differing fingerprints are refused. Other firmware/layouts and
modified service scripts remain unsupported. The corrected normal-mode preflight passed on the reference unit (see [hardware observations](REFERENCE-HARDWARE.md)). This does not qualify every BusyBox command or a maintenance transition for a different-map transfer.

All reports preserve device_execution_allowed=false,
full_writer_isolation_verified=false, complete_native_backup_verified=false,
device_restore_verified=false and physical_localization_verified=false.
The public tests exercise actual POSIX shell fixtures, bounded tar parsing,
normal/maintenance/normal boot transitions, malformed metadata, unknown
paths, duplicate members, symlinks and configuration/process changes.
No actual robot was contacted by these tests. The HA integration, card,
5% crop, 15-second pose polling and archive viewer remain unchanged.
