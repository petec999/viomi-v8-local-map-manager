# Named native floor archives (display only)

**[Marketplace · PL / EN](MARKETPLACE.md)** — The automatic dashboard is included. Use the manual installation instructions below only for a separate installation.

The selector on this page changes the archive view only. For actual room cleaning and map transfer see [the separate operations card](OPERATIONS.md). Reuse existing verified slots. Never import the same floor twice.

rc.15 separates the periodically refreshed latest archive from a private library of explicitly named immutable floor snapshots. Each saved slot retains a byte-for-byte copy of the complete device-bound native diagnostic capture, its derived grayscale or candidate-room preview and a private index with the archive SHA-256 and preview revision. No robot-side map load, restore or automatic physical floor recognition is implemented.

## Save a named floor

Follow the normal device-bound docked capture procedure in [HOME-ASSISTANT.md](HOME-ASSISTANT.md). Choose a different actual capture for each physically observed floor. The names are supplied by the owner; they are not inferred from the native map ID.

Examples with placeholder MAC and paths (replace them with your own):

```sh
python3 tools/native_floor_library.py --config-dir /config --mac 02:00:00:00:00:01 \
    save ground /config/viomi-private/ground-native.zip --render rooms

python3 tools/native_floor_library.py --config-dir /config --mac 02:00:00:00:00:01 \
    save upper /config/viomi-private/upper-native.zip --render rooms
```

Names use lowercase ASCII letters, digits, hyphens and underscores; length 1–40, first character alphanumeric. The private source ZIP must have restricted permissions. The default preview is grayscale; choose rooms only if the reconstruction checks pass. At most 12 slots per device. The native archive must pass the complete current capture and consistency checks. Imports take an exclusive lock and use a private staging directory. A saved name cannot be overwritten. A duplicate native map ID, or identical dimensions and raw grid hash under another name, is refused. Distinct IDs and grids still do not prove physical floor identity. If the stock device reused the same ID for another genuine floor, this conservative implementation will refuse the import; that case is not supported yet.

The automatic refresh worker and the existing latest-preview publisher do not modify this library. A refresh never guesses a saved floor name. Preserve separate external backups: this is a local library, not a backup retention service.

## Capture an upper floor without a dock (rc.16)

When an ordinary supervised cleaning run on a floor without a dock has ended,
keep the robot stationary on a safe level surface, away from stairs or hazards.
It must report idle, not charging, a present map, stock 3.5.3_0017 and no error.
Do not start a cleaning run or reset an existing map simply to satisfy this
diagnostic. Do not move the robot or issue other commands during capture.

Use the same verified SSH/HA setup and private directory as in
[HOME-ASSISTANT.md](HOME-ASSISTANT.md). Substitute actual IP, MAC, key paths
and local vacuum entity. Use a new archive filename; the label and confirmation
must agree. Add --legacy-v8 only if needed for the verified stock server.

```sh
python3 tools/native_capture.py \
    --host 192.0.2.10 --mac 02:00:00:00:00:01 \
    --key /config/.viomi-ssh/id_rsa \
    --known-hosts /config/.viomi-ssh/known_hosts \
    --entity vacuum.your_viomi --label upper \
    --stationary-off-dock --confirm-floor upper \
    --output /config/viomi-private/upper-native.zip
```

Inspect the resulting ZIP as described in the HA guide before attempting a named slot import.

This is a manual one-shot read-only mode, not a method of forcing an unsaved map to persist. The separate [reference-only acquisition experiment](NO-DOCK-ACQUISITION.md) is not part of normal capture or the standalone component. Two matching SSH reads are required;
after each read the collector waits up to 45 seconds for a genuinely newer
idle HA report. A changed activity marker, missing/stale report, conflicting
device, error or differing bytes/boot identity causes refusal. The HA and
terminal clocks must agree. The resulting capture records capture_mode
stationary_off_dock; the floor label remains an operator assertion, not
automatic physical localization. The default docked capture and periodic
refresh worker retain their existing docked-only rules.

These guards rely on sampled telemetry, not a physical motion interlock.
The portable off-dock path has synthetic tests; hardware validation remains
pending. It never writes native files, restarts services or restores a map.

## Inspect and verify

```sh
python3 tools/native_floor_library.py --config-dir /config --mac 02:00:00:00:00:01 list
python3 tools/native_floor_library.py --config-dir /config --mac 02:00:00:00:00:01 verify ground
```

Verification reads the original archive, checks the stored archive SHA-256 and reconstructs the preview for exact comparison. HA's ordinary image load verifies the preview bytes, metadata, device binding and preview revision, and requires a private regular source archive, but does not rehash/reconstruct the entire original ZIP every poll. Run verify before trusting the integrity of a saved archival copy. Integrity hashes are not signatures against a malicious local administrator. A missing or malformed selected preview is unavailable rather than replaced with another floor.

## View in Home Assistant

Install the complete standalone custom component (current component version 0.2.0-beta.3) from the same pinned toolkit and restart HA as described in [the installation/update guide](HOME-ASSISTANT.md#2-install-the-standalone-ha-component). The integration adds a Select entity named **Saved floor to view (archive only)** and a separate Image entity named **Saved floor archive (uncalibrated)**. The existing latest archive image remains independent. After HA discovers the saved names, choose one using the standard Entities card. The selection starts at (none) after reload/restart; this avoids carrying forward an assumed physical floor.

To use the existing read-only native card, update its JavaScript resource to rc.15, then add a separate dashboard card for the saved-floor image. Example (substitute actual entity IDs):

```yaml
type: vertical-stack
cards:
  - type: entities
    entities:
      - select.your_saved_floor_to_view
  - type: custom:viomi-native-map-card
    map_entity: image.your_saved_floor_archive
    vacuum_entity: vacuum.your_viomi
    full_map: false
```

Choosing a floor changes the display only. It clears the old image immediately, discards any stale in-flight image load, and loads the newly selected archive. The view retains 5% padding, full-frame toggle and optional room colors. The red position marker remains withheld on every saved archive. No commands are sent to the vacuum and the latest preview does not switch.

## Offline transfer planning

[rc.16 transfer planning](NATIVE-TRANSFER.md) checks distinct archives, a separate exact source capture and byte-level completion/rollback in memory. It does not change the selector, load a map into the robot or authorize a restore.

## Recovery and limitations

Private slots live under viomi-native-floors in the HA configuration directory. Never place their contents in www. No automatic deletion, rename, replacement or restore command is shipped. To retire a slot, stop the relevant view/import activity, back up and move that exact directory out of the library, then refresh HA. Keep private incomplete-import leftovers separate after inspecting them; do not delete arbitrary lock files while an import is active. If atomic publication is interrupted, inspect the catalog and run verify; the error message is not a claim of rollback.

The library tests use two synthetic distinct native archives and cover duplicate IDs/grids, foreign devices, tampering and generation changes. The HA runtime smoke test checks selection, clearing the old image and discarding an in-flight load. Physical multi-floor restoration and live pose registration remain separate gates. The reference household prototype's same-map replay is not proof of distinct-floor switching.
