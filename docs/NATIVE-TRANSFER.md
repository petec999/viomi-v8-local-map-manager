# Native floor transfer: offline planning and interruption model

This page documents a development tool. For the separate rc.30 dashboard workflow see [supervised operations and recovery](OPERATIONS.md). Its private transaction journal is independent of the rehearsal workspace.

## Scope and evidence

rc.16 ports planning invariants from the household controller
(`home_assistant/viomi/viomi-floor-control.py`, source checkpoint
`005148c0391548bbed06a635c6a09da4c71c5146`, Git blob
`6fd9f0b821f34b69f9ffbfddf27c0e728d582ed5`).
The reference same-map replay on stock 3.5.3_0017 demonstrated byte-identical
readback before and after a normal reboot. It did not establish distinct-floor
restoration or physical localization.

The new tool is an offline planner and exact-byte interruption model, not an
executor. It generates no shell commands, communicates with no robot or HA API,
and never enables services, writes device files, or restarts anything.

## Prepare a private plan

Use two distinct named slots imported via [NATIVE-FLOORS.md](NATIVE-FLOORS.md).
Supply a separate complete device-bound capture representing the exact source
rollback bytes for the model. The saved source slot is used to match the map ID
and grid, not as the rollback source: the new capture can have different opaque
resume state or plan contents.

```sh
python3 tools/native_transfer_plan.py --config-dir /config \
    --mac 02:00:00:00:00:01 --source-slot ground --target-slot upper \
    --source-capture /config/viomi-private/current.zip \
    --output /config/viomi-private/transfer-plan.json
```

All examples are placeholders. The planner requires valid archive hashes, MAC
binding, structurally consistent single-map data, distinct IDs and grids, and
the narrow five-file candidate inventory observed in the earlier replay:
finished grid, resume file, map catalog, one scheme, and a present empty
lifecycle marker. Unexpected optional files, a missing/nonempty marker,
inconsistent structure, foreign devices and unrecognized maps cause refusal.
This inventory is not proof of every runtime dependency. The opaque resume
file is retained byte-for-byte; its cross-floor semantics remain unqualified.

Output is a new private JSON report with archive hashes, exact rollback/target
file fingerprints, abstract replacement order and simulation results. Retain
the actual source ZIP; fingerprints alone are not a recoverable backup.
The source is not asserted to be fresh or currently installed on the robot.

## Model and interruption recovery

The abstract model replaces changed grid and resume data, introduces the
target scheme, quarantines only the old scheme and commits the catalog last.
It preserves the empty lifecycle marker. At every modeled atomic boundary it
checks completion and rollback to the exact target and source bytes. Unknown
or torn states, altered markers and premature catalog changes are refused.

These are in-memory transitions. They do not model filesystem durability,
power loss during a write, firmware startup cleanup, permissions, concurrent
writers or hardware motion. No abstract step should be interpreted as a device
command. Reports always set execution_allowed=false, device_restore_verified=false,
writer_isolation_verified=false, complete_native_backup_verified=false and
physical_localization_verified=false.

## Local filesystem rehearsal (rc.17)

The [journal simulator](NATIVE-TRANSFER-JOURNAL.md) exercises the same prefix model using dedicated local filesystem state, fsynced intents, atomic staging and abrupt process interruption. It is still offline and does not qualify power loss or a real device executor.

## Integrated service evidence (rc.19)

The [transfer session](NATIVE-TRANSFER-SESSION.md) checks the source service observation chain against the exact local rehearsal archives, and can compare separately collected target maintenance and normal observations. It is not a device executor.

## Shell execution rehearsal (rc.20)

The [shell executor rehearsal](NATIVE-TRANSFER-EXECUTOR.md) tests fixed local POSIX shell staging, byte comparison, rename and quarantine under a durable controller journal. This rehearsal uses only local files.

## Remaining qualification

A supervised executor would require fresh runtime inventory, an exact verified
rollback archive, writer isolation, durable staging/journal behavior, real
restart and recovery tests, and independent physical localization. The HA
selector remains display-only. The stationary off-dock capture option is
documented in [NATIVE-FLOORS.md](NATIVE-FLOORS.md); it is read-only and does not
qualify any native restore.
