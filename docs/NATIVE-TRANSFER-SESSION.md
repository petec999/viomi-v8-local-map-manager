# Service-bound transfer rehearsal and target evidence

rc.19 joins the local filesystem rehearsal from rc.17 to the service-state
observation from rc.18. It also adds a read-only comparison of target-map
fingerprints after an independently supervised hardware experiment.

**This is not a hardware transfer executor.** No command in this module
disables a service, reboots the robot, writes a native map, starts cleaning,
or authorizes any of those actions. Rehearsal writes occur solely in the
dedicated local simulator directory.

## Inputs and local rehearsal

Use fresh service-observation v2 reports with the rc.22 topology checks. Target-observation reports now use format v2; do not convert older evidence by editing the JSON.

Prepare a local workspace with the journal simulator described in
[NATIVE-TRANSFER-JOURNAL.md](NATIVE-TRANSFER-JOURNAL.md), using the exact
source and distinct target archives. Use the normal and maintenance
source reports described in [NATIVE-SERVICE-PREFLIGHT.md](NATIVE-SERVICE-PREFLIGHT.md).
These must refer to the exact source archive, not an earlier version of
the same physical floor.

Example (all paths are placeholders):

```sh
python3 tools/native_transfer_session.py \
    --workspace /config/viomi-private/rehearsals/viomi-transfer-sim-EXAMPLE \
    --source-normal /config/viomi-private/source-normal.json \
    --source-maintenance /config/viomi-private/source-maintenance.json \
    rehearse finish --output /config/viomi-private/local-finish.json
```

The same command with `rehearse rollback` and a new output path reverses
the local model. The two source reports must have strictly ordered timestamps,
different boot identities and identical native/configuration/service
fingerprints. The archive identity is checked again under the journal lock
before any local change. Reports bind the two archive hashes and the exact
canonical source observations. Local rehearsal does not require the robot
to be currently in maintenance mode; source observations are historical.

## Target readback, not transfer execution

For a separately supervised physical experiment, the tool can observe a
target that has already been installed by an independently qualified
procedure. Such a procedure is not included in this release. Do not attempt
an unqualified physical restore in order to obtain these reports.

The target-maintenance observation requires the same boot identity as the
source-maintenance observation, absence of the known writer process names,
unchanged SLAM configuration/service fingerprints, and two matching
read-only snapshots of the exact target archive bytes. Target-normal
observation requires another boot identity, the expected rc.22 six-process normal service
layout, identical target fingerprints, fresh docked HA state and the
preceding target-maintenance report. The local simulator must have reached
the target endpoint without outstanding intent or scratch files before
collecting a target observation.

The CLI action `observe-target` accepts the expected mode, explicit
stationary confirmation, pinned SSH host/key arguments and a new private
report path. The normal observation additionally requires the HA entity and
the preceding target report. Use `--help` for the argument contract. It
only reads existing device state.

## Offline comparison

Use the same workspace and source-report arguments with:

```sh
compare --target-maintenance /config/viomi-private/target-maintenance.json \
        --target-normal /config/viomi-private/target-normal.json \
        --output /config/viomi-private/transfer-comparison.json
```

The result reports the consistency of the observed source/target chains and
the current local rehearsal status. The historical comparison is permitted
even if the local simulator has since been rolled back. It rejects a
different archive, changed observation binding, unexpected boot sequence,
changed configuration, wrong target map, invalid timestamps or elevated
verification claims. Original reports and ZIPs remain private.

These are local evidence records and not signed attestations. The
observations are sampled and not an atomic inventory or full writer
isolation proof. Consistent target fingerprints do not prove that the
robot has localized correctly, that its in-memory map matches disk, or that
the device is safe to navigate. All execution, device-restore,
full-writer-isolation, full-backup and physical-localization verification
flags remain false. Tests use synthetic archives and service probes, not
a physical robot. No HA integration or frontend behavior is changed.
