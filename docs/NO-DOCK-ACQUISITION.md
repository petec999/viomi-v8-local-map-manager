# Off-dock acquisition experiment (reference V8)

Experimental, opt-in adapter for the existing xiaomi_viomi HA installation with the V1 direct-position coordinator patch. Not installed by the portable component. No firmware modifications, fake charge state, native writes over SSH, map deletion, or automatic cleaning start.

## Evidence and limits

Static inspection of the owner-collected 3.5.3_0017 binaries identifies the MiIO set_newmap parser, DeviceSetWaitingMapParam and handleSetSaveWaitingMapInfoReq. A nonzero save parameter selects the saveSchemeInfo path; the idle and returning state classes share this handler. A success reply does not demonstrate persistent native data. The unfinished-map path also contains saveDockDeque and other validity checks, so off-dock full persistence is NOT established. Observe has_newmap and real native bytes; never send set_newmap [0], synthesize a charger signal or bypass validity checks.

The historical upstairs-labelled archive had the same ID and exact grid as the ground floor. A distinct, internally consistent candidate must have a different catalog ID AND grid fingerprint. Even that does not prove correct physical floor or restore/switch behavior.

## Read-only capability check before changing HA

On the existing reference integration only, an administrator can use the HA web page's browser developer console to query its existing read-only diagnostics:

```javascript
document.querySelector("home-assistant").hass.callWS({
  type: "xiaomi_viomi/map_diagnostics",
  entity_id: "vacuum.REPLACE_WITH_YOUR_ENTITY"
}).then(r => console.log(r.properties.has_newmap)).catch(console.error)
```

Substitute the actual existing entity. Firefox: Ctrl+Shift+K opens the web console. This is not a service call or a write. It may take time because the underlying diagnostics probe several properties/methods. The reference unit returned `[0]` on December 6. This confirms a readable property and no pending map at that moment, not a proven save procedure. A null, missing or rejected response is not a zero. Do not send a save command just to test the response. The portable component does not expose this reference-specific WebSocket endpoint.

## Prepare and probe

This adapter assumes that the existing trusted capture configuration and private map-manager directory are already present and that the reference ground archive and matching normal-service report were obtained separately. It is not a recipe for converting a fresh standalone installation to the reference domain.

From the verified candidate root, copy tools/no_dock_experiment.py into the existing private reference map-manager directory only if that destination is absent. If the file exists, first retain a private backup and verify that no experiment is running.

```sh
test -d /config/viomi-map-manager &&
test ! -e /config/viomi-map-manager/no-dock-experiment.py &&
test ! -L /config/viomi-map-manager/no-dock-experiment.py &&
cp tools/no_dock_experiment.py /config/viomi-map-manager/no-dock-experiment.py &&
chmod 600 /config/viomi-map-manager/no-dock-experiment.py &&
python3 /config/viomi-map-manager/no-dock-experiment.py prepare
```

This step is only for the existing reference integration, not the standalone component. Back up HA and record the existing integration files first. The script checks exact anchors and compiles both modified modules before changing them. Original coordinator.py and vacuum.py are retained in a private timestamped rollback directory. If preparation refuses, stop rather than broadening its patch anchors. Restart HA Core only after successful preparation, then:

```sh
python3 /config/viomi-map-manager/no-dock-experiment.py probe
```

Probe uses the existing authorized SSH identity and a temporary HA telemetry lease. Check fresh has_newmap, charge, run state, firmware, native inventory. No map write is requested. Unknown/missing telemetry refuses acquisition. Additional MiIO queries stop after the lease ends (or expires). There is no need to change the robot startup or SSH configuration.

## Supervised acquisition — observation first

Keep the dock downstairs. Start with a charged robot, Standard suction, single ordinary full cleaning and remember-map enabled. Protect stairs physically. Place the robot upstairs and keep it stationary. Confirm adequate Wi-Fi and room to complete the run. The watcher requires a fresh off-dock idle report, at least 80% battery, `has_newmap=0`, remember-map enabled, and a live native baseline matching the saved ground map shape. Use the already validated ground archive and matching normal-service report (not a legacy archive). The following example is observation-only; replace both placeholder filenames and floor label with your own. The output directory must already exist and be private (0700); this example uses the existing qualification directory. If you choose a new directory, prepare it first and pass --output-dir with that actual path:

```sh
python3 /config/viomi-map-manager/no-dock-experiment.py watch \
    --ground /config/viomi-public-qualification/GROUND.zip \
    --normal-report /config/viomi-public-qualification/NORMAL.json \
    --label upstairs --confirm-floor upstairs
```

Wait for READY before manually starting a full clean. Do not lift or reset the robot while mapping. Keep this terminal active and supervise the run. The defaults are 20 seconds between checks and a maximum of three hours; actual reads and HA availability affect timing. Ctrl-C ends the monitor and retains evidence. Nothing automatically returns the robot to the dock.

## Optional actions (not required for observation)

First supervise the read-only run. Pause the robot manually with sufficient battery reserve if it cannot complete; do not let it continue searching for the absent dock until depleted. The optional `--pause-at 35` allows a single battery-reserve pause request without authorizing a map save. In rc.24 returning code 2102 is accepted for pause only when activity and raw run-state agree; it remains refused for idle save eligibility.

Only for a deliberately authorized save experiment, add `--accept-when-idle`; adding `--pause-on-waiting` also allows one pause request during return-to-dock with a pending map. The two pause triggers share a single request budget. These flags are not enabled by default. The save path may request `set_newmap [1]` once after cleaning was observed and two distinct fresh stationary pending samples. The coordinator rechecks local firmware, battery >=30%, off-dock, remember-map, idle state, error and pending flag immediately before writing. A durable per-session intent prevents repeated writes even when the response is uncertain. Only use these flags if you authorize a possible replacement of the currently saved map; the validated ground archive is retained, but restoring it is not yet hardware-qualified. Omit all three flags for read-only observation. If a candidate appears without a write, preserve it and do not send a redundant acceptance command. A positive flag alone does not establish a distinct map. A pause is a requested action, not an assurance of a stop; supervise physically and intervene before depletion.

Native snapshots include partial or changing files without claiming consistency. The monitor retains each changed byte set, baseline and source evidence in a private bounded session directory. A candidate is only written for a distinct, structurally consistent exact five-file set with two matching stationary reads and a fresh post-read idle confirmation. It is not automatically imported or restored. If no candidate appears, preserve the logs and snapshots; do not reset, send arbitrary save commands, or repeatedly attempt the write.

## Stop, recover and report

Ctrl+C stops the foreground observer; its normal lease cleanup removes the temporary lease, and a crashed observer's lease expires after 180 seconds. This does not stop a physically moving robot or return it to the dock. Check the robot yourself. Preserve the private acquisition directory and one-shot intent file; an interrupted or uncertain save must not be repeated automatically. If rolling back the HA patch, end all experiment activity, verify the printed private backup belongs to that installation, restore the two original files as a pair and restart HA Core. Do not restore robot-side map bytes using this guide.

The experiment is offline-tested only until a real probe and supervised acquisition succeed. The adapter loads the explicitly pinned rc.22 verification helpers. It does not change the portable HA component, rendering or room controls.
