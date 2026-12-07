# Viomi V8: USB ADB → persistent SSH

**Reference device:** Viomi V8, stock firmware 3.5.3_0017. Windows, Android SDK Platform-Tools 35.0.2. The offline map toolkit does not require these modifications. This guide is for an owner with authorized physical root ADB access to their own robot, not for accessing other devices.

Part of [chapter 3 in the user manual](USER-GUIDE.md#3-optional-native-access-and-ssh-keys). PowerShell, robot-shell and HA-terminal blocks are labeled; commands must be run in the stated environment.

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

After verifying the password route, enroll a separate client key from the actual HA/Linux terminal that will run the native tools. Two different keys are involved:

- **HA client key:** its private half stays on HA, and only its public half is added to the robot's /etc/dropbear/authorized_keys.
- **Robot SSH host key:** its public half is independently verified and pinned in HA's known_hosts file. It identifies the server; do not copy the robot's private host key.

These examples use POSIX shell in the HA terminal and the reference Dropbear layout. Replace the documentation IPv4 address and port with your own. Do not run these commands against a different or unidentified device.

### 5a. Generate the dedicated HA key

```sh
HOST=192.0.2.10
PORT=22
KEY_DIR="$(readlink -f /config)/.viomi-ssh"
umask 077
mkdir -p "$KEY_DIR"
chmod 700 "$KEY_DIR"
test ! -e "$KEY_DIR/id_rsa" && test ! -L "$KEY_DIR/id_rsa" &&
test ! -e "$KEY_DIR/id_rsa.pub" && test ! -L "$KEY_DIR/id_rsa.pub" &&
ssh-keygen -t rsa -b 3072 -f "$KEY_DIR/id_rsa"
```

If id_rsa already exists, stop and inspect the existing key instead of overwriting it. RSA was verified on the reference unit; other key types are unqualified. For interactive use prefer a passphrase. For unattended BatchMode operation, a dedicated restricted-access key must be usable without an interactive prompt (or through a configured SSH agent). Keep the private key readable only by the HA client account. Never transfer id_rsa to the robot.

### 5b. Pin the robot's host key

Through the independently trusted root USB/ADB session, identify the installed public host-key output. On a stock Dropbear installation with the following actual RSA key path, the read-only command is:

```sh
dropbearkey -y -f /etc/dropbear/dropbear_rsa_host_key
```

If the path differs, inspect the installed configuration instead of guessing. Record the public key type/base64 or fingerprint privately; do not read or export the private key file.

In the HA terminal (reuse HOST, PORT and KEY_DIR from 5a), collect a candidate host key:

```sh
(set -C; ssh-keyscan -T 5 -p "$PORT" -t rsa "$HOST" > "$KEY_DIR/known_hosts.candidate") &&
ssh-keygen -lf "$KEY_DIR/known_hosts.candidate"
```

ssh-keyscan by itself does **not** authenticate the host. Compare the candidate RSA public key type and base64, or a fingerprint in the same format, against the independently obtained robot public key. If they differ, the output is empty, or identity is uncertain, stop. Only after a match, and only if a dedicated known_hosts file does not already exist, install the candidate:

```sh
test -s "$KEY_DIR/known_hosts.candidate" &&
test ! -e "$KEY_DIR/known_hosts" &&
test ! -L "$KEY_DIR/known_hosts" &&
mv "$KEY_DIR/known_hosts.candidate" "$KEY_DIR/known_hosts" &&
chmod 600 "$KEY_DIR/known_hosts"
```

If the legacy server does not negotiate with ssh-keyscan, the independently obtained public ssh-rsa line from dropbearkey can instead be used to form a known_hosts candidate. Prefix that exact public key type and base64 with the actual hostname/IP (or [host]:port for a non-default port), separated by a space. Verify the resulting fingerprint with ssh-keygen -lf before installing it by the same no-overwrite procedure. Do not copy the private host-key file or guess its contents.

For an existing pinned known_hosts file, preserve its entries and independently verify the relevant host entry; never silently replace it after a key warning.

### 5c. Enroll only the HA public key

First confirm through your verified password session that /etc/dropbear is the correct existing directory and authorized_keys is a regular file or is absent. Keep the existing session/USB recovery available. The following command appends the single generated RSA public-key line if absent, preserves existing entries, and refuses symlinks. It prompts for the already chosen password using the terminal, not the piped public-key data.

```sh
cat "$KEY_DIR/id_rsa.pub" | ssh -F /dev/null -p "$PORT" \
    -o StrictHostKeyChecking=yes \
    -o UserKnownHostsFile="$KEY_DIR/known_hosts" \
    -o GlobalKnownHostsFile=/dev/null \
    -o PubkeyAuthentication=no \
    -o PreferredAuthentications=password \
    -o KbdInteractiveAuthentication=no \
    "root@$HOST" 'set -eu
    d=/etc/dropbear
    f=$d/authorized_keys
    [ "$(id -u)" = 0 ]
    [ -d "$d" ] && [ ! -L "$d" ]
    [ ! -L "$f" ]
    IFS= read -r key
    case "$key" in ssh-rsa\ *) ;; *) exit 1;; esac
    umask 077
    if [ ! -e "$f" ]; then : > "$f"; fi
    [ -f "$f" ] && [ ! -L "$f" ]
    rc=0
    grep -F -x -q "$key" "$f" || rc=$?
    case "$rc" in
        0) ;;
        1) printf "\n%s\n" "$key" >> "$f";;
        *) exit "$rc";;
    esac
    chmod 600 "$f"
    sync
    grep -F -x -q "$key" "$f"
    echo VIOMI_PUBLIC_KEY_ENROLLED'
```

Use the already verified per-connection legacy host-key/MAC options if the stock server needs them (see section 4 and the legacy-v8 option below). Do not weaken global SSH settings. If any step fails or the marker is missing, inspect the actual file through the retained authorized session; do not blindly repeat writes.

### 5d. Verify key-only access and persistence

From the same HA terminal, open a second connection using the dedicated key:

```sh
ssh -F /dev/null -p "$PORT" -i "$KEY_DIR/id_rsa" \
    -o IdentitiesOnly=yes -o BatchMode=yes \
    -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no \
    -o StrictHostKeyChecking=yes \
    -o UserKnownHostsFile="$KEY_DIR/known_hosts" \
    -o GlobalKnownHostsFile=/dev/null \
    "root@$HOST" 'id -u; cat /sys/class/net/wlan0/address'
```

Expected: UID 0 and the robot's independently confirmed Wi-Fi MAC. Do not publish the MAC. If the verified stock server requires old algorithms, add the required connection-specific options, e.g. -o HostKeyAlgorithms=+ssh-rsa, -o PubkeyAcceptedAlgorithms=+ssh-rsa and -o MACs=+hmac-sha1. The repository's check-ha-access.py and native collectors offer --legacy-v8 for this known reference setup. See [HA access check](HOME-ASSISTANT.md#3-ssh-setup-for-native-capture) for the automated root/MAC verification.

Repeat the key-only test after a controlled normal reboot and confirm the normal robot application and maps are available. The underlying dedicated RSA login was verified on the reference unit; this consolidated command sequence is documented for reproduction and has not been independently repeated end-to-end on another device.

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
