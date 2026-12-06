# Home Assistant deployment architecture

Viomi V8 Local Map Manager is intended for Home Assistant (HA), with an independent offline map toolkit. The reference hardware is the stock Viomi V8 running 3.5.3_0017. This page documents the reference deployment and the remaining public integration work; it is **not** a complete installable HA release.

## Two complementary connections

| Layer | Transport | Purpose |
| --- | --- | --- |
| Local vacuum integration | MiIO, using the owner's local device token | Status, battery, cleaning controls, telemetry |
| Map image provider | Separate compatible map integration | Visualization map and room metadata; the reference deployment still uses cloud-backed imagery |
| Native map management | Owner-authorized SSH to stock Dropbear | Read native SLAM files; future qualified archive restoration |
| HA interface | Local HA component, dashboard and bridge | Room selection, zones, history and floor management |

The reference installation uses the local domain `xiaomi_viomi` and separate map provider domain `robot_vacuum_map`. A generic cloud-only vacuum entity does not guarantee these capabilities. Public installation should eventually be possible with a fresh HA instance; an existing working local integration is currently a prerequisite for the experimental household bridge, not an assumption that all users already have our custom integration.

## Deployment sequence

1. Pair the robot normally, confirm its firmware, stable LAN connection and normal operation. Do not reset a functioning device simply to install this project.
2. Install or configure a compatible local HA vacuum integration using the owner's own device address and local MiIO token. Use an authorized private source of the token, never post it in issues or logs. Re-pairing may invalidate it; reconfigure affected integrations if necessary.
3. Configure a compatible map-image provider, where supported. Verify that its image and room metadata actually describe the intended floor. An available image entity alone is not proof of fresh native geometry.
4. For native map access, follow [USB ADB → SSH](ADB-SSH.md). The reference device uses the original Dropbear server; a dedicated HA public key is enrolled for unattended authorized access. Keep the private key only in the HA client environment, with restricted permissions and independently verified host identity. Confirm key access after a normal reboot.
5. The HA-side native collector obtains read-only snapshots, verifies device identity, firmware and consistent map contents, and saves the archives privately. The reference implementation is `viomi-native-ssh-capture.py`.
6. The HA-side floor controller and bridge are separate experimental components, `viomi-floor-control.py` and `install-native-floor-bridge.py`. They require confirmed backups and a compatible local HA integration. A public portable installation of these modules is not yet provided. Do not run household-specific installers from the research repository on a new installation.

## What runs on the vacuum?

Persistent changes confirmed for the reference setup are the owner-controlled SSH authentication/startup configuration and public-key enrollment. A dedicated permanent map daemon, extra runtime package or replacement firmware has **not** been established as necessary or installed.

There **is** code executed on the vacuum during native map transactions. The controller runs on HA and sends temporary shell code through SSH; it uses the stock system utilities to enter a controlled maintenance state, stage and verify map-file changes, restore normal service startup and confirm the result. A transaction journal and rollback archive stay on HA. This is different from installing a resident map-management agent. Temporary transaction staging can remain after an interruption; recovery must be guided by the journal, not by deleting unknown files.

The reference native snapshot includes stock navigation files such as `carto_slam.data`, `resume_data.info`, `customer_map_list_path.plan` and the map-specific scheme file. Native files and the visualization image are distinct artifacts; a PNG or SVG cannot restore navigation state.

## Qualification status

| Capability | Evidence |
| --- | --- |
| Persistent SSH password and dedicated key on reference device | Owner-confirmed password result; key route tested |
| Native read-only capture and private archive | Confirmed on reference device |
| Replay of identical native map files | Verified before and after normal reboot |
| Switching two genuinely distinct native floors | Not qualified |
| Native image / cloud image identity, physical localization, room navigation | Require independent validation |
| Fresh portable HA installation, UI and upgrade/rollback | Not yet qualified |

Only the offline toolkit and owner setup guide are in this public candidate. The historical HA scripts contain household assumptions and must be refactored, tested and reviewed for licensing before public inclusion. The reference implementation used an HA OS Terminal & SSH add-on; support for other deployment types needs testing. Future work: portable HA config flow, a read-only native capture adapter, native visualization, then guarded floor management.

## Privacy and maintenance

Never commit private maps, credentials, SSH private keys, tokens, full HA state exports or device identifiers. Preserve working HA and native map backups. Do not start cleaning while normal robot services or map identity are uncertain. No migration of an existing installation is performed by this document or by installing the offline toolkit.

The separate household project remains the research and device-validation environment; only reviewed, portable components are promoted to this repository.
