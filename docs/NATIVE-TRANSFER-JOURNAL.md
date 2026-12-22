# Local filesystem transfer rehearsal

This page documents a development tool. For the separate rc.30 dashboard workflow see [supervised operations and recovery](OPERATIONS.md). Its private transaction journal is independent of the rehearsal workspace.

rc.17 extends the rc.16 exact-byte transfer model with durable intent records,
staging and recovery in a dedicated local Linux filesystem simulator. It is
not a robot executor: it has no network connection, SSH, HA API, process
control or knowledge of the robot's live filesystem path. It creates its
own private directory with flat synthetic names; never point it at a live
robot or an actual map directory.

## Start a rehearsal

Use two distinct, complete, same-device private archive ZIPs. Both must pass
the narrow candidate inventory and structural checks in
[NATIVE-TRANSFER.md](NATIVE-TRANSFER.md). The source is the exact rollback
input for the simulator, not an attestation of the current robot state.
Example paths and MAC below are placeholders:

```sh
mkdir -m 700 /config/viomi-private/rehearsals
python3 tools/native_transfer_journal.py prepare \
    --parent /config/viomi-private/rehearsals \
    --source /config/viomi-private/current.zip \
    --target /config/viomi-private/upper-native.zip \
    --mac 02:00:00:00:00:01
```

Preparation returns a new viomi-transfer-sim-* directory. Keep both original
archives and the dedicated workspace private. Substitute the returned path
for WORKSPACE in the following examples.

```sh
python3 tools/native_transfer_journal.py status WORKSPACE
python3 tools/native_transfer_journal.py finish WORKSPACE
python3 tools/native_transfer_journal.py rollback WORKSPACE
```

Finish and rollback operate only inside the generated local simulator.
No commands are sent to a robot. The workspace holds byte-identical copies
of the original source and target ZIPs, synthetic state files, quarantine,
staging, a private lock and a JSON journal.

## Journal and recovery model

Before each atomic simulated map-file change, the journal durably records an
intent from one reachable prefix boundary to an adjacent one. The staged
file is fsynced, then renamed. The source-only scheme is atomically moved to
a separate quarantine directory; reverse recovery returns it. The original
archives remain unchanged. The directories are fsynced, the resulting bytes
are checked, and a stable journal boundary is recorded. The empty lifecycle
marker is never changed. The catalog is committed last in the forward model.

On reopening, both archive identities, the reconstructed plan, the exact
reachable byte state, quarantine contents and journal are validated together.
An interrupted intent may correspond to the old or the new boundary. Known
uncommitted scratch files may be discarded, then the actual boundary is
reconciled and the chosen direction resumed. Unknown state, unexpected
files, symlinks, archive corruption or lock contention cause refusal rather
than guessed recovery. Status does not clear scratch files.

The simulator permits a reverse operation at any reachable boundary.
Repeated finish/rollback on an already reached endpoint is idempotent.
A crash during preparation may leave an incomplete workspace; retain the
original input ZIPs, inspect the incomplete directory privately, and start
a separate new rehearsal. Do not repair unknown files by guessing.

## Evidence and limits

The regression suite includes real local filesystem writes and abrupt
child-process exits before or after simulated atomic changes and journal
updates, including an interruption of recovery itself. It checks exact
source/target readback, preserved originals, private file permissions and
refusal of tampered state. These tests use synthetic map archives only.

Process termination on a Linux test filesystem is not a hardware power-cut
test. It does not qualify the robot's flash storage, service isolation,
device-specific boot behavior, full native dependencies, localization or
physical navigation. The report always sets device_execution_allowed,
device_restore_verified and power_loss_durability_verified to false.
The actual HA integration, map viewer, automatic refresh and 15-second pose
poll are unchanged. The simulator has no remote executor.
