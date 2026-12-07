# Viomi V8: USB ADB → persistent SSH

**Reference device:** Viomi V8, stock firmware 3.5.3_0017. Windows, Android SDK Platform-Tools 35.0.2. The offline map toolkit does not require these modifications. This guide is for an owner with authorized physical root ADB access to their own robot, not for accessing other devices.

## Evidence and compatibility

| Step | Reference-device result, 2026-12-05 |
| --- | --- |
| USB enumeration | Android ADB Interface / WinUSB, VID:PID 18D1:D002, roughly 1–3 s boot window |
| Legacy ADB shell | Root UID 0 with shell -x -tt |
| Maintenance boot | robotManager autostart temporarily disabled; ADB stable after reboot |
| Password reset cause | /etc/rc.local invoked miio_device_key_check at boot, which set the root password again |
| Final repair | Exact boot invocation commented out; passwd; three Dropbear UCI options enabled; robotManager restored; VIOMI_SSH_OK observed |
| Password after normal reboot | Successful, as subsequently confirmed by the owner |
| Dedicated RSA key | Also verified across reboot |

This is a consolidated reproduction of the successful manual procedure, not proof that the new wrapper has been run on a second physical unit. The reference firmware layout must match exactly. The original password-only SSH terminal output after reboot is not preserved in the available record; the final password result is owner-confirmed. Different firmware and hardware revisions are unqualified.

## 0. Preparation

If your own robot already has working authorized SSH with the correct host key and normal application, do not repeat ADB/password setup. Use the [HA access check](HOME-ASSISTANT.md#3-ssh-setup-for-native-capture) instead.

- Back up maps and configuration privately. Keep physical USB recovery available, sufficient battery charge and the robot stationary on a flat surface away from stairs.
- Use only a known USB data/service connection appropriate to your hardware, and do not open a powered unit or connect unknown internal pins. Universal connector/disassembly instructions have not been verified.
- Keep the robot on a trusted isolated LAN. Never forward SSH ports to the Internet. Use a unique strong password, never a shared/default password. This changes vendor startup/authentication behavior and may affect support or other vendor functions.
- Download [official Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools) and the [prepare-ssh.sh](../tools/prepare-ssh.sh) script from the same pinned candidate. Save the shell script with LF line endings in the Platform-Tools directory.
- Do not use factory reset, Wi-Fi reset, FEL/firmware flashing or undocumented button sequences. If ADB reports unauthorized, stop; do not bypass authentication.

## 1. Catch the ADB boot window (Windows)

Open PowerShell in Platform-Tools:

```powershell
.\adb.exe version
.\adb.exe start-server
.\adb.exe devices -l
```

Connect the data cable to the robot and perform a normal power cycle. Windows should show the ADB interface, not just a bootloader device. The reference unit's ADB connection disappeared cyclically; that did not mean the driver or cable was faulty.

Disconnect other Android devices. If you have not captured the actual device serial yet:

```powershell
.\adb.exe wait-for-device shell -x -tt id
```

If it does not appear, cancel with Ctrl+C and check the cable, driver and normal boot window. Once the actual serial is known from adb devices, target it explicitly:

```powershell
$Serial = 'REPLACE_WITH_YOUR_ADB_SERIAL'
.\adb.exe -s $Serial wait-for-device shell -x -tt id
```

Wait before the next normal boot so the command can catch the short window. The confirmed result was uid=0(root) gid=0(root). The legacy -x option means the remote exit code is not reliable. Use actual command output. Stop if the serial or root identity does not match your device.

## 2. Make ADB stable only if necessary

If the root ADB session is already stable, skip disabling the service. In the short boot window inspect the stock service and its enabled startup link:

```powershell
.\adb.exe -s $Serial wait-for-device shell -x -tt "id; ls -l /etc/init.d/robotManager /etc/rc.d/S*robotManager"
```

Only if you confirmed root, the expected service and original enabled link, and the robot is stationary, prepare the following command before the next normal boot window:

```powershell
.\adb.exe -s $Serial wait-for-device shell -x -tt "/etc/init.d/robotManager disable && sync && echo VIOMI_OK"
```

The positive marker is VIOMI_OK. The reference procedure used wait-for-disconnect and a new normal boot to catch a fresh window. Do not repeatedly issue writes without checking their result. After a controlled normal power cycle ADB should remain available. Do not start cleaning while robotManager is disabled. Preserve the recovery path; section 3 restores its original enabled startup state.

## 3. One consolidated password setup

The critical difference from simply running passwd is that stock rc.local called the vendor password-setting helper on every boot. The recovered procedure disabled **only its exact invocation**, not the entire rc.local file, and enabled all three Dropbear authentication settings.

Run these commands from PowerShell after obtaining stable authorized root ADB:

```powershell
.\adb.exe -s $Serial push .\prepare-ssh.sh /tmp/viomi-prepare-ssh.sh
.\adb.exe -s $Serial shell -x -tt "sh /tmp/viomi-prepare-ssh.sh --check"
```

Expect Preflight PASS. The script checks the exact startup-hook layout, an existing Dropbear service and its enabled startup link, one UCI Dropbear instance, and absence of pending UCI changes. It does not automatically attest the firmware version; you must confirm 3.5.3_0017 and that robotManager was enabled before entering maintenance (it may currently be disabled after section 2; the wrapper restores it). Stop if any check fails.

```powershell
.\adb.exe -s $Serial shell -x -tt "sh /tmp/viomi-prepare-ssh.sh --apply"
```

Read the confirmation, type APPLY, and enter a new strong root password interactively when prompted by passwd. Never include a password in a command, script, chat or log.

The wrapper consolidates the successful changes in this order:

1. Saves and compares private copies of /etc/rc.local and /etc/config/dropbear in a unique /etc/viomi-ssh-backup.* directory; records its path.
2. Comments out the single exact /usr/bin/miio_device_key_check invocation in rc.local; preserves other lines and refuses ambiguous layouts. A previously commented exact invocation is recognized.
3. Runs passwd interactively.
4. Sets and commits Dropbear PasswordAuth=on, RootPasswordAuth=on and RootLogin=on, then reads them back.
5. Restores robotManager autostart, verifies its startup link and syncs persistent storage.

Expected marker:

```text
VIOMI_SSH_OK: file settings saved and robotManager startup restored.
```

This marker certifies file configuration, **not** a successful login. The new wrapper adds checks and backups to the manual procedure, and never reboots automatically. It does not install firmware, retrieve tokens, copy password hashes or alter map files.

The vendor helper was observed to overwrite the password; its other possible vendor duties are not comprehensively qualified. Do not apply this procedure if the firmware or layout differs.

## 4. Normal reboot and mandatory password-only test

Keep USB recovery available. After the marker, reboot normally. Check that the normal robot application and existing maps return, with the robot stationary. Find the current IP in the router's DHCP table and confirm the device identity; use the actual configured SSH port.

Verify the SSH host key against the device locally through authorized USB access before trusting it. Use the actual host-key path and dropbearkey -y -f to inspect the public fingerprint, not the private key contents. Do not ignore a changed or unknown key.

From PowerShell on the trusted LAN (192.0.2.10 is a documentation placeholder):

```powershell
$RobotIp = '192.0.2.10'
$SshPort = 22
ssh -p $SshPort -o PubkeyAuthentication=no -o KbdInteractiveAuthentication=no -o PreferredAuthentications=password "root@$RobotIp"
```

Enter the chosen password, then run id. Success means UID 0 with password-only authentication **after normal reboot**; do not mistake a cached/key login for password verification.

If the trusted server explicitly offers only the old RSA host-key signature, add -o HostKeyAlgorithms=+ssh-rsa for that connection only. Add other legacy options only when the negotiation explicitly requires them (see [OpenSSH legacy guidance](https://www.openssh.org/legacy.html)). Never disable host verification or weaken global SSH defaults.

If authentication fails, stop and inspect rc.local, the three saved UCI options and the service using the authorized recovery route. Do not guess or repeatedly try passwords. Do not start cleaning if normal services or maps have not returned.

## 5. Optional: dedicated key for Home Assistant

After verifying the password route, a separate SSH key is recommended for unattended HA automation. On the intended HA/Linux client, generate a dedicated key (RSA worked on the reference unit; prefer modern key types if supported):

```sh
umask 077
mkdir -p ~/.ssh
ssh-keygen -t rsa -b 3072 -f ~/.ssh/viomi_v8
```

Never upload the private key. Use a passphrase for interactive access or an appropriately protected dedicated key for unattended automation. Transfer only the .pub file securely. On the reference Dropbear installation authorized_keys was /etc/dropbear/authorized_keys. Verify this exact layout and preserve existing entries; the authorized root owner can append their own public key through the verified SSH session. Use the standard SSH public-key format and appropriate file permissions (0600); do not replace the file or the host keys.

Test a second session with the dedicated key, strict host verification and password authentication disabled. For unattended use also test BatchMode=yes. If necessary add the specifically negotiated per-host legacy RSA options, not global defaults. The key must work after reboot.

Once key and recovery have been independently confirmed, owners may choose to disable password authentication for hardening. This is optional and is not part of the password-first procedure. Do not disable your only working access method.

## Recovery

If the script fails or the expected marker is missing, keep the authorized ADB session open. Do not proceed to normal cleaning or blindly repeat the script. It prints the actual private backup directory after verifying the copies. Inspect it before restoring anything.

Restore only the two files from the actual backup directory printed by this invocation, in the authorized root maintenance shell. Revert pending Dropbear changes first. Example (replace the placeholder with the actual directory):

```sh
BACKUP=/etc/viomi-ssh-backup.REPLACE_ME
test -f "$BACKUP/rc.local.ssh-backup" &&
test -f "$BACKUP/dropbear.ssh-backup" &&
uci revert dropbear &&
cp -p "$BACKUP/rc.local.ssh-backup" /etc/rc.local &&
cp -p "$BACKUP/dropbear.ssh-backup" /etc/config/dropbear &&
/etc/init.d/robotManager enable &&
sync
```

Check both files against the backups and confirm the original enabled startup link before leaving maintenance. Restoring rc.local also restores its original vendor boot behavior if the helper was active at backup time. This does not independently recover a former password; passwd has changed it, and the vendor helper may reset it again on reboot. No original password hashes are exported by the script. For a password reset use your authorized recovery route. Do not reboot with uncertain robotManager startup.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| No ADB interface | Data cable, WinUSB driver, correct service interface and boot window |
| ADB appears for a few seconds | Pre-start wait-for-device; use legacy shell -x -tt |
| Preflight rejects rc.local | Different/ambiguous startup layout: stop, do not broaden the patch |
| SSH refused | Correct IP/port, Wi-Fi and Dropbear startup |
| Password works only before reboot | Verify exact boot hook disabled and all three committed UCI settings |
| Host-key warning | Independently verify device identity; never bypass the warning |
| Normal robot application absent | Restore original robotManager startup and verify before operating |

## Reporting and evidence

Never publish passwords, private keys, tokens, password hashes, MAC/serial identifiers or floor plans. Provide firmware, Windows/ADB version and redacted pass/fail results for root ADB, maintenance boot, VIOMI_SSH_OK, normal startup and password-only SSH after reboot. Independent physical reproductions are welcome.

References: [official ADB documentation](https://developer.android.com/tools/adb), [OpenWrt Dropbear configuration](https://openwrt.org/docs/guide-user/base-system/dropbear), [OpenSSH legacy algorithms](https://www.openssh.org/legacy.html). The owner-confirmed result applies to the reference device, not all Viomi variants.
