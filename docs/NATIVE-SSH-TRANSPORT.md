# SSH binary transport and stock-shell qualification

rc.21 adds a bounded full-duplex binary SSH exchange, fixed read-only tool
probe and an explicitly selected synthetic scratch roundtrip. It also removes
the remote sha256sum dependency from the pose observation tool. There is
still no native-map write transport wired into the hardware controller.

## Read-only capability probe

Use the already verified owner SSH key and pinned known-hosts setup from
[HOME-ASSISTANT.md](HOME-ASSISTANT.md). The robot does not need to be restarted,
and the probe does not change it. Substitute actual private connection
parameters for these placeholders. Use an existing private output directory (0700) and a new report filename. Add --legacy-v8 only if needed for the verified stock server.

```sh
python3 tools/native_ssh_transport.py \
    --host 192.0.2.10 --mac 02:00:00:00:00:01 \
    --key /config/.viomi-ssh/id_rsa \
    --known-hosts /config/.viomi-ssh/known_hosts \
    --output /config/viomi-private/transport-tools.json
```

The existing capture transport uses a pinned SSH host key, an explicit key,
no password prompts, no TTY, and optional explicitly requested legacy V8
algorithm compatibility. The probe checks the expected MAC, boot identity,
presence of tar, cmp, cp, mv, mkdir, rm, rmdir, wc, cat, sync, readlink and
grep, plus optional sha256sum and stat. It exercises cmp for equal and
different read-only inputs. Command presence is not proof of every option's
compatibility or of actual flash behavior.

## Optional scratch roundtrip

Only after a supervised decision to test the transport, with the robot
stationary and charging in its dock, run the following command using a
new private report path. This optional action explicitly writes temporary
synthetic bytes, not native map data:

```sh
python3 tools/native_ssh_transport.py \
    --host 192.0.2.10 --mac 02:00:00:00:00:01 \
    --key /config/.viomi-ssh/id_rsa \
    --known-hosts /config/.viomi-ssh/known_hosts \
    --scratch-roundtrip --entity vacuum.your_viomi \
    --output /config/viomi-private/transport-scratch.json
```

Fresh eligible HA state is checked before and after the operation. The
existing authorized HA API configuration is reused.

This action explicitly permits temporary synthetic data in /tmp. It does
not upload an actual map, token, private key, firmware or user archive.
The controller generates a 16 KiB random binary payload and a same-size
different comparison payload, in a controlled flat tar. The fixed script
creates a new private /tmp/.viomi-ssh-test-* directory, tests tar extraction,
copy, equal and unequal cmp, rename, and byte-exact readback. It removes
only its four known scratch files and its own directory, verifies the boot
identity again, and returns a bounded acknowledgement. The controller
checks every returned byte. A pre-existing scratch directory is refused,
not overwritten or automatically removed.

The transport keeps shell code in the remote command argument and binary
data in stdin. A bounded full-duplex subprocess exchange avoids the pipe
deadlock of sending an entire payload before reading stdout. Timeout,
broken pipe, oversized reply, nonzero exit, incomplete acknowledgement
or inconsistent subsequent observation are not retried automatically.
If interrupted, an exact scratch directory name may be printed for the
owner to inspect. Do not remove other files or bypass the guard.

A successful scratch test qualifies this narrow command/data roundtrip and
cleanup on the observed boot, not persistence on /mnt/UDISK, full service
isolation, native restoration, physical localization, or power-loss
recovery. Reports retain false native-map-write and restore flags. The
local shell executor is still restricted to its generated fixture.

## Position observation compatibility

Earlier archived runtime evidence did not detect a device-side hashing
utility. The rc.14 pose observer previously assumed sha256sum. rc.21 instead
reads only the exact catalog, finished grid and scheme from the existing
reference inventory with a bounded tar stream, checks the boot at both
ends, and computes SHA-256 on the HA/Linux controller. The existing
12-second per-read limit, 25-second new-pose wait, 60-second observation
bracket and rejection of changed native bytes are retained. The increased
read volume can cause an observation to be refused on a slow device; do
not increase time limits to conceal stale evidence.

See [NATIVE-POSE.md](NATIVE-POSE.md). This does not establish active-map
identity or physical pose registration, and it does not enable the live
red marker on an archive.

## Test evidence

CI exercises actual local binary pipes, size/time bounds, command quoting,
a generated local scratch filesystem with real POSIX shell commands,
malformed probe responses, cleanup/refusal, and the new bounded pose tar
parser. On the reference stock V8, the 16 KiB scratch SSH roundtrip, command probe and cleanup subsequently passed; sha256sum and stat were absent. See [reference hardware results](REFERENCE-HARDWARE.md). Independent reproduction, persistence on the native map partition and device restoration remain unqualified. No native map writes,
service changes or household deployment have been performed by CI.
