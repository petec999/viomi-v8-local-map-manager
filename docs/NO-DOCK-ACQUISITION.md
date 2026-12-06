# Off-dock acquisition experiment (reference V8)

Experimental, opt-in adapter for the existing xiaomi_viomi HA installation with the V1 direct-position coordinator patch. Not installed by the portable component. No firmware modifications, fake charge state, native writes over SSH, map deletion, or automatic cleaning start.

## Evidence and limits

Static inspection of the owner-collected 3.5.3_0017 binaries identifies the MiIO set_newmap parser, DeviceSetWaitingMapParam and handleSetSaveWaitingMapInfoReq. A nonzero save parameter selects the saveSchemeInfo path; the idle and returning state classes share this handler. A success reply does not demonstrate persistent native data. The unfinished-map path also contains saveDockDeque and other validity checks, so off-dock full persistence is NOT established. Observe has_newmap and real native bytes; never send set_newmap [0], synthesize a charger signal or bypass validity checks.

The historical upstairs-labelled archive had the same ID and exact grid as the ground floor. A distinct, internally consistent candidate must have a different catalog ID AND grid fingerprint. Even that does not prove correct physical floor or restore/switch behavior.

## Prepare and probe

Copy tools/no_dock_experiment.py into the existing private HA map-manager directory. Run:

    python3 /config/viomi-map-manager/no-dock-experiment.py prepare

The script checks exact anchors and compiles both modified modules before changing them. Original coordinator.py and vacuum.py are retained in a private timestamped rollback directory. Restart HA Core only after successful preparation. Then:

    python3 /config/viomi-map-manager/no-dock-experiment.py probe

Probe uses the existing authorized SSH identity and a temporary HA telemetry lease. Check fresh has_newmap, charge, run state, firmware, native inventory. No map write is requested. Unknown/missing telemetry refuses acquisition. Additional MiIO queries stop after the lease ends (or expires). There is no need to change the robot startup or SSH configuration.

## Supervised acquisition

Keep the dock downstairs. Start with a charged robot, Standard suction, single ordinary full cleaning and remember-map enabled. Protect stairs physically. Place the robot upstairs and keep it stationary. Use the already validated ground archive and matching normal-service report (not a legacy archive):

    python3 /config/viomi-map-manager/no-dock-experiment.py watch \
      --ground /config/viomi-public-qualification/GROUND.zip \
      --normal-report /config/viomi-public-qualification/NORMAL.json \
      --label upstairs --confirm-floor upstairs \
      --pause-at 35 --pause-on-waiting --accept-when-idle

Wait for READY before manually starting a full clean. Do not lift or reset the robot while mapping. Keep this terminal active and supervise the run. The defaults are 20 seconds between checks and a maximum of three hours; actual reads and HA availability affect timing. Ctrl-C ends the monitor and retains evidence. Nothing automatically returns the robot to the dock.

The explicit flags allow one pause at the battery threshold or during a return-to-dock with a waiting map, and one conditional set_newmap [1] after cleaning was observed and two distinct fresh stationary pending samples. The coordinator rechecks local firmware, battery >=30%, off-dock, remember-map, idle state, error and pending flag immediately before writing. A durable per-session intent prevents repeated writes even when the response is uncertain. Only use these flags if you authorize a possible replacement of the currently saved map; the validated ground archive is retained, but restoring it is not yet hardware-qualified. Omit all three flags for read-only observation. A pause is a requested action, not an assurance of a stop; supervise physically and intervene before depletion.

Native snapshots include partial or changing files without claiming consistency. The monitor retains each changed byte set, baseline and source evidence in a private bounded session directory. A candidate is only written for a distinct, structurally consistent exact five-file set with two matching stationary reads and a fresh post-read idle confirmation. It is not automatically imported or restored. If no candidate appears, preserve the logs and snapshots; do not reset, send arbitrary save commands, or repeatedly attempt the write.

The experiment is offline-tested only until a real probe and supervised acquisition succeed. The adapter loads the explicitly pinned rc.22 verification helpers. It does not change the portable HA component, rendering or room controls.
