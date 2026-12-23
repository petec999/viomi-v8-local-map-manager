# Native pose observation — physical qualification aid

rc.14 adds a one-shot, owner-operated, read-only diagnostic during an already running supervised cleaning or return-to-dock session. It compares a freshly sampled local MiIO get_curpos position with the reference MRPT image and brackets that sample by SHA-256 observations of three persisted native files. It does not start, stop, move, reconfigure or write to the robot. It does not publish an HA preview or enable the live position marker.

The beta.3 integration suppresses the first valid position of a new observed cleaning or return session only when both coordinates are exactly zero. A missing or invalid sample leaves this check pending. The next valid fix is eligible even at the origin. A transition directly from cleaning to returning keeps the same session. Reloading the integration resets the filter. This precaution can hide a genuine first fix at the origin. It cannot establish calibration or correct coordinate drift. Use the [matching toolkit and HA registry checks](HOME-ASSISTANT.md#4-capture-native-map-files-read-only).

## Prerequisites

Use the portable local integration (do not duplicate the polling integration for a device), stock firmware 3.5.3_0017, the existing owner-authorized SSH key and pinned known-hosts setup, Python 3 and OpenSSH on the HA/Linux terminal, and the authorized HA API. The terminal and HA clocks must agree. Since rc.21, the robot needs only the bounded read-only tar path, not sha256sum: hashes are computed on the controller. This command path still requires supervised hardware qualification. No extra software is installed on the robot. If a prerequisite is missing, stop; do not substitute a different remote command or disable host verification.

Create a complete device-bound native diagnostic ZIP using the existing native_capture.py workflow while docked. Keep it private. The reference must be from the same robot boot as the observation; a reboot requires a fresh docked capture. The archived map catalog, finished SLAM grid and single scheme must pass the existing structural consistency checks. The periodic refresh worker produces a preview, not a retained full reference archive.

## Collect one observation

Only use during ordinary, already-running supervised cleaning or returning. Do not start a new cleaning run just to satisfy this diagnostic. Use the actual owner's IP, MAC, paths and local vacuum entity:

```sh
python3 tools/observe_native_pose.py /config/viomi-private/reference.zip \
    --host 192.0.2.10 --mac 02:00:00:00:00:01 \
    --key /config/.viomi-ssh/id_rsa \
    --known-hosts /config/.viomi-ssh/known_hosts \
    --entity vacuum.your_viomi \
    --output /config/viomi-private/pose-01.json \
    --svg /config/viomi-private/pose-01.svg
```

All example addresses and paths are placeholders. The output parent must exist with private permissions (0700); each output must be new. The SVG is optional. The Supervisor API is used by default if SUPERVISOR_TOKEN is available. See the existing capture instructions for --ha-url and privately supplied HA_TOKEN when using a separate authorized HA API. Add --legacy-v8 only if needed for the verified stock SSH server.

The diagnostic requires fresh HA telemetry with the correct device, firmware, map present, normal active status, no reported map conflict and a stable HA activity transition marker. It runs two bounded native tar reads (maximum 12 seconds each). The SSH script checks MAC, regular file types, expected byte lengths, exact single scheme inventory and boot identity. It reads no unrelated file content. Each of the two reads transfers the exact catalog, grid and scheme in a bounded tar stream; hashes are computed on the controller, and the final boot identity must match. A slow transfer is refused rather than extending the observation window. The three hashes must match the reference at both ends. The diagnostic waits up to 25 seconds for a genuinely new get_curpos timestamp after the first hash read, checking existing HA state without issuing extra MiIO queries. It requires the same activity marker, rejects a conflicting reported MiIO map ID (an unavailable ID is explicitly allowed), and refuses an observation outside a bounded 60-second bracket.

The private report records timestamps, reference identity fingerprints, pose, full-frame fractional image projection, containing cell and signed log-odds classification. The optional SVG depicts the recorded candidate as a red point on the archived full-frame reference image. It is not a live image. A failed observation creates no report; if only the optional SVG fails after a successful JSON write, the JSON is retained. The tool does not overwrite existing output files. It prints no pose, geometry, secrets or raw device output in terminal logs.

## Interpret and qualify

Matching persisted files are necessary supporting evidence, not proof of the active in-memory SLAM map. The two hashes also cannot rule out intervening changes that return to the same bytes. Positive cell values are only a diagnostic sanity check, not physical pose verification. Even successful observations retain candidate_observation_only=true, active_map_verified=false, pose_frame_verified=false, calibrated_navigation_image=false and physical_landmark_verified=false.

For later physical qualification, compare recorded candidate points against independent observations of the robot's actual center at the corresponding sample time. Use several separated, non-collinear recognizable positions in the reference frame; record timing uncertainty (the robot may move between observation and sample) and measured error. Include an independent check of actual active native identity, especially after floor change or reboot. Do not infer identity or calibration from a matching disk hash, a plausible image or a point in free space alone. A stale/failed sample must remain absent. Never manually set the live-card verification flags on the basis of this tool.

Current public status: the existing 15-second MiIO position poll, 5% crop, colored candidate room views and archive refresh are unchanged. The new observation workflow is qualified by synthetic tests only. The physical run and pose-frame registration remain open; the HA red dot remains withheld on native archives. All real reports and images are private, never public fixtures.
