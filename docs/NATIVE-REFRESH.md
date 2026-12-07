# Automatic local native archive refresh (opt-in)

The rc.13 worker combines the existing authenticated read-only native capture, structural validation, optional room-color reconstruction and private HA preview publication. It runs in an owner-operated Linux/HA terminal, not as an automatically installed HA Core service. It never uses Xiaomi Cloud, changes robot files, sends movement commands, or claims a live calibrated map.

## Prerequisites and first attempt

Complete the SSH key/host-key setup and the portable HA integration installation in [HOME-ASSISTANT.md](HOME-ASSISTANT.md). The terminal must have Python 3, OpenSSH, access to the actual HA configuration directory, the verified private key and known-hosts file, and the authorized HA API. The Supervisor API is the default when SUPERVISOR_TOKEN is available. For a separate HA installation use the authorized HTTPS API base and provide HA_TOKEN privately in the environment (loopback HTTP is also supported by the existing collector). Never put secrets in command arguments, a repository, screenshots or logs.

From the same pinned candidate root, with the actual owner's IP, MAC, paths and configured vacuum entity substituted:

```sh
python3 tools/refresh_native_preview.py \
    --host 192.0.2.10 --mac 02:00:00:00:00:01 \
    --key /config/.viomi-ssh/id_rsa \
    --known-hosts /config/.viomi-ssh/known_hosts \
    --entity vacuum.your_viomi --config-dir /config \
    --render mrpt-reference
```

The example addresses and paths are placeholders. Add --legacy-v8 only if needed for the verified stock SSH server. The first run performs one attempt and exits. The first example deliberately omits --replace. If a valid preview exists, add --replace only after deciding to replace it. Use --render mrpt-reference (default) for grayscale; rooms requires successful candidate-interior reconstruction, with no silent fallback to a different display.

## Repeated operation

After verifying the first attempt, run the optional foreground worker with a five-minute delay after each completed attempt. Watch mode requires explicit --replace; this replaces the previous valid preview, not any separately retained native archive.

```sh
python3 tools/refresh_native_preview.py \
    --host 192.0.2.10 --mac 02:00:00:00:00:01 \
    --key /config/.viomi-ssh/id_rsa \
    --known-hosts /config/.viomi-ssh/known_hosts \
    --entity vacuum.your_viomi --config-dir /config \
    --render mrpt-reference --replace --watch --interval 300
```

 The interval may be 120 to 86400 seconds; the worker does not overlap attempts or catch up on missed runs. This interval is for archive capture, not the existing 15-second MiIO position poll. Stop using Ctrl+C. A persistent installation may supervise the same foreground process externally, but no service, add-on, scheduler, autostart or HA automation is installed here. Closing the terminal or restarting the host can stop it. Do not configure a second concurrent worker for the same robot.

Each attempt:

1. Validate the existing private preview (if any), and remember its revision.
2. Check fresh HA telemetry, firmware, device identity, docked/charging status and map presence. If not eligible, skip without contacting the robot over SSH.
3. Obtain two matching native reads, checking HA state before, between and after, and verify boot identity and every captured file byte.
4. Save a temporary private diagnostic ZIP, validate it through the existing publisher and optionally reconstruct candidate room colors. Check HA state once more before publication.
5. Under a per-device publication lock, atomically publish a validated preview only if the previous revision is unchanged. An intervening manual publication is refused rather than overwritten.

The observed docked state is sampled, not a continuous hardware interlock. This remains a read-only diagnostic operation. The automated floor label is always **unverified_floor**, never copied from the preceding map or inferred from the physical dock. The resulting archive has snapshot_only=true, active_map_verified=false and calibrated_navigation_image=false. No active-cleaning capture or automatic map selection is supported. The red marker stays guarded until the native pose/identity qualification exists.

## Status, storage and recovery

The image entity and card expose the last completed attempt result and time, independently of the actual displayed archive capture time. Results include published, not_ready, capture_failed, validation_failed, publication_refused, publication_uncertain and local_failure. A successful status is matched to the displayed preview revision; it is not proof that the worker is currently running. A skipped or refused capture retains the previous validated preview. If an I/O failure makes an atomic publication outcome uncertain, the worker stops in watch mode; inspect the actual preview and its capture timestamp. A status-write or local cleanup failure likewise does not imply a rollback.

The private configuration subdirectories viomi-native-previews and viomi-native-refresh contain the preview, per-device lock, last status and bounded scratch space. Scratch archives are removed after normal attempts; the worker is **not a backup history service**. Keep separate manually retained diagnostic archives as necessary. If a crash leaves private scratch data, the next worker refuses to accumulate more; inspect and privately move the leftover scratch contents before retrying. Do not delete unknown lock files while a worker is running. Nothing is written to the public www directory, and no credentials or robot output appear in the status JSON.

To stop automatic updates, stop the worker. The last archived preview remains available and retains its real capture timestamp. Remove or move the specific private preview only if you intend to remove the image. Existing preview formats v1-v3 remain readable.

## Qualification

The public tests use simulated SSH captures, HA checks and serialized native fixtures. They test successful publication, skipped states, changed boot identity, interrupted eligibility, ambiguous room reconstruction, concurrent manual publication, lock contention, private status validation, and image/card status display. A clean deployment and real hardware observations are still required. This feature does not qualify navigation, live-map identity, room control or restoration.
