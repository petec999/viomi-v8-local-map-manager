# Local shell transfer executor rehearsal

This page documents a development tool. For the separate rc.30 dashboard workflow see [supervised operations and recovery](OPERATIONS.md). Its private transaction journal is independent of the rehearsal workspace.

rc.20 adds an experimental executor that performs actual POSIX shell operations
in a newly generated private fixture of the stock V8 layout. Unlike the prior
Python-only filesystem rehearsal, each individual replacement goes through
shell staging, byte comparison, rename/quarantine and readback. The controller
records a durable intent before each shell step and reconciles the actual
fixture bytes after interruptions.

**This rehearsal has no SSH write transport.** The command accepts only its
own generated local workspace, never a live device or existing map root.
The fixture has synthetic service files, process inventory and boot identity.
It does not establish compatibility of the device's BusyBox tools, flash,
service isolation or localization.

## Run locally

Use complete, validated private diagnostic ZIPs for two distinct maps of the
same device. The source must contain the exact intended rollback bytes.
The following paths and MAC are examples. Create the private parent first, or reuse it only after confirming its ownership and mode:

```sh
mkdir -m 700 /config/viomi-private/rehearsals
python3 tools/native_transfer_executor.py prepare \
    --parent /config/viomi-private/rehearsals \
    --source /config/viomi-private/current.zip \
    --target /config/viomi-private/upper-native.zip \
    --mac 02:00:00:00:00:01
```

Preparation returns a new private viomi-shell-exec-* workspace. It contains
the original ZIP copies, a local journal, and a generated nested fake device
root. Substitute that returned directory for WORKSPACE:

```sh
python3 tools/native_transfer_executor.py status WORKSPACE
python3 tools/native_transfer_executor.py finish WORKSPACE
python3 tools/native_transfer_executor.py rollback WORKSPACE
```

No command contacts the robot. The workspace lock serializes cooperating
controller processes. Every step validates the complete expected map state,
the fixture boot/MAC, absence of the watched service processes and
autostart, and the synthetic support files. It generates a controlled tar
containing only its own flat staging aliases. A same-filesystem rename
replaces a file; obsolete schemes are moved out of the fake map directory,
not deleted. The marker is preserved. The catalog is committed last in the
forward direction. The shell checks the resulting files and the Python
controller independently reads back the new boundary.

The source and target ZIP copies remain unchanged. The retained per-step
staging directories contain private copies of map data and quarantined
schemes. A bounded limit of 32 staging directories prevents indefinite
accumulation. Start a fresh rehearsal when this limit is reached; retain
failed workspaces privately for inspection. This is a test workspace, not a
backup history or a production storage design.

## Restart and recovery

The controller records an adjacent-boundary intent before a shell step.
After interruption, the validated fixture must exactly match either the
old or the intended new boundary. Reopening reconciles that boundary and
allows finish or rollback. Unknown inventory, changed bytes, unexpected
service state or an inconsistent journal cause refusal. The regression
suite injects local shell termination before a rename, after a rename,
and after readback. It also checks actual cmp-based refusal of a
same-size changed source, and preserves quarantined bytes and archives.

Process interruption and fsync/sync calls in a test filesystem do not
prove power-cut durability on the robot. There is no remote staging
cleanup, service-control action, restart action, or physical transfer
command. Reports always retain false device-execution, device-restore,
power-loss and physical-localization verification flags.

The [rc.21 transport probe](NATIVE-SSH-TRANSPORT.md) adds a read-only tool check and an explicit synthetic /tmp scratch roundtrip, not a native-map write adapter.

The reference scratch SSH roundtrip and normal-service observation have since passed. The remaining hardware gates include maintenance-state qualification, a separately qualified native-map write transport and real different-map recovery tests. Do
not manually adapt the fixture script into a live restore command.
