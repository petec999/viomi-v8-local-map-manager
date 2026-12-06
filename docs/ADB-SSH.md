# Viomi V8: USB ADB → SSH (stock firmware)

**Audience:** owners servicing their own robot. **Test unit:** Viomi V8, firmware `3.5.3_0017`; Windows PowerShell with Android SDK Platform-Tools 35.0.2. Other firmware, USB drivers, boards and password behavior may differ. This is a manual research/setup guide, not a supported automatic rooting installer.

SSH is useful for future native-map diagnostics and backup work. The current offline toolkit does **not** require ADB, SSH, root access or any device modification.

## What was observed

| Check | Evidence on the reference unit (2026-12-05) |
| --- | --- |
| USB ADB during normal boot | Brief device window; legacy shell returned root UID 0 |
| Stable ADB maintenance session | Disabling robotManager autostart, then rebooting, was confirmed |
| Built-in SSH server | Dropbear, OpenWrt-style configuration and init script observed |
| Password-only authentication after returning to normal boot | **Not confirmed; failed after restart on the test unit** |
| RSA public key in /etc/dropbear/authorized_keys | SSH access from HA and access after reboot confirmed |
| Full native map replay | Same-map byte-level replay only; different-floor restoration not established |

The password setup below uses the observed Dropbear configuration layout and standard UCI operations. Do not treat it as a tested persistent password solution on every V8. The verified persistent route on the reference unit was key authentication.

## Before you begin

- Use the procedure only on a device you own or have explicit authority to administer. Stop if ADB reports unauthorized; do not bypass an authorization prompt, guess credentials, flash firmware or install a different image.
- Stop cleaning and keep the robot stationary on a flat surface away from stairs. Have sufficient battery charge and a way to regain physical USB access. Do not operate the robot with its normal control services disabled.
- Use the robot's actual USB service/data connection and a known-good data cable, not a charging-only lead. This guide does not establish a universal disassembly or USB pinout. Do not open a powered unit or connect unknown internal pins; consult the appropriate hardware/service documentation.
- Preserve existing maps, configuration and a recovery route before modifying startup or authentication. Store backups outside this repository, privately. Do not use factory reset or button combinations to obtain ADB; these may erase Wi-Fi settings or maps.
- Keep SSH restricted to an isolated local network. Never forward port 22 to the Internet, enable remote exposure or use a shared/default root password. Changing root access may affect vendor support and security.

## 1. Install ADB on Windows

Download [official Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools) and extract them to a directory. Open PowerShell in that directory.

```powershell
.\adb.exe version
.\adb.exe start-server
.\adb.exe devices -l
```

Connect the robot via USB. During a normal power cycle the reference unit briefly enumerated as an Android ADB device. Check Windows Device Manager if nothing appears. Use a trusted compatible USB/ADB driver if one is needed. A bootloader/FEL device is not ADB; do not send flashing commands.

On some units the ADB window lasts only about a second. If there is exactly one connected ADB target, start this read-only check before a normal power cycle:

```powershell
.\adb.exe wait-for-device shell -x -tt id
```

Cancel with Ctrl+C if the expected device does not appear. Disconnect other Android devices first. The legacy options were needed on the reference unit; `-x` means the remote exit status cannot be relied on. The important positive result is `uid=0(root)`. If ADB is unauthorized, the result is not root or you are unsure which device is attached, **stop**. There is no password cracking or authentication bypass in this guide.

Once you know the actual ADB serial from `adb devices -l`, set it for the rest of the session:

```powershell
$Serial = 'REPLACE_WITH_YOUR_ADB_SERIAL'
.\adb.exe -s $Serial wait-for-device shell -x -tt id
```

Do not copy the serial from another robot.

## 2. Optional maintenance boot when ADB disappears

Skip this section if you can already keep a root ADB shell open. Disabling robotManager is a **state-changing maintenance action**, not a requirement for using the offline toolkit.

On the reference stock firmware the normal robot application was started by `/etc/init.d/robotManager` with an enabled link under `/etc/rc.d/`. During the brief ADB window inspect it first:

```powershell
.\adb.exe -s $Serial wait-for-device shell -x -tt "id; ls -l /etc/init.d/robotManager /etc/rc.d/S*robotManager"
```

Only continue if root UID and the expected service and startup link are present, the robot is stationary, and you have a plan to restore that exact startup state. On the confirmed firmware, the following command succeeded during the next boot window. Begin waiting before the device appears:

```powershell
.\adb.exe -s $Serial wait-for-device shell -x -tt "/etc/init.d/robotManager disable && sync && echo VIOMI_OK"
```

Look for the actual `VIOMI_OK` sentinel. Do not infer success from the local exit code. If necessary wait for the device to disconnect and initiate a fresh normal reboot; do not blindly repeat writes.

After a controlled normal power cycle, confirm ADB remains available and that the robotManager startup link is no longer enabled. If it is not as expected, stop and investigate rather than changing more services.

```powershell
.\adb.exe -s $Serial shell -x -tt
```

You are now at the robot's shell. Do not send cleaning, movement, map reset or firmware commands in this mode. Before leaving maintenance you **must** restore robotManager autostart as described in section 5.

## 3. Configure Dropbear for password login

In the authorized root ADB shell, inspect the existing service and settings first:

```sh
id
ls -l /etc/init.d/dropbear /etc/config/dropbear
ls -l /etc/rc.d/S*dropbear
uci show dropbear
```

Check that `uci` exists and the expected Dropbear service and config are present. Verify the correct UCI section and port; commands below use the single section `@dropbear[0]`. If multiple instances exist, the section differs, root login is explicitly prohibited, or the firmware uses another layout, stop; this example is not qualified for that configuration.

Save the original configuration privately (do not share its contents). For example, from a separate PowerShell terminal while ADB is stable:

```powershell
New-Item -ItemType Directory -Force "$HOME\viomi-private-backup" | Out-Null
.\adb.exe -s $Serial pull /etc/config/dropbear "$HOME\viomi-private-backup\dropbear.original"
```

Confirm the backup exists before changing anything. Do not save an original password hash in a shared folder or publish any system credentials.

From the root ADB shell, set a **new unique strong password interactively**. Never put it in a command, script, issue or log. Changing the password can affect vendor service access; only do it if you understand that and have a recovery route.

```sh
passwd
```

Wait for the password-change success message. Then permit password authentication temporarily on the verified Dropbear instance:

```sh
uci set 'dropbear.@dropbear[0].PasswordAuth=on'
uci set 'dropbear.@dropbear[0].RootPasswordAuth=on'
uci commit dropbear
/etc/init.d/dropbear restart
uci show dropbear
sync
```

If any command fails, keep ADB open and restore the original settings or seek help. Do not remove the server's original host keys or authorized keys. The reference firmware already had a Dropbear autostart link; no new SSH server was installed. If yours does not, do not enable it blindly.

Find the robot's current LAN IP from the router's DHCP lease or the device's network configuration; verify it is the correct device. The default SSH port is 22, but use the actual configured port. Verify the SSH host key fingerprint using the device's local ADB access: inspect the actual Dropbear host-key file path and use `dropbearkey -y -f /path/to/actual/host-key` to print its public fingerprint, never its private contents. Compare the correct fingerprint (or verified public key) before accepting the host. Do not disable host verification.

From a new Windows PowerShell terminal (replace the example address with the actual LAN IP):

```powershell
$RobotIp = '192.0.2.10'
$SshPort = 22
ssh -p $SshPort -o PubkeyAuthentication=no -o PreferredAuthentications=password "root@$RobotIp"
```

Enter your new password at the prompt. After login, run `id`; check for UID 0. If the SSH client says no matching host-key type and the trusted robot explicitly offers only `ssh-rsa`, a **per-connection** compatibility option may be needed:

```powershell
ssh -p $SshPort -o HostKeyAlgorithms=+ssh-rsa -o PubkeyAuthentication=no -o PreferredAuthentications=password "root@$RobotIp"
```

This enables legacy RSA/SHA-1 host signatures for that connection only. Use it only when necessary on an isolated LAN, after verifying the host key. Never change global SSH defaults or set StrictHostKeyChecking=no. If the server requires keyboard-interactive instead of password, inspect the negotiation (`ssh -v`, redact logs) and use only the method it actually supports. If login fails, do not guess passwords or attempt repeated login; verify the service, port, interface and UCI settings via ADB.

**Important:** a password accepted in maintenance is not proof of persistence. On the reference unit, password-only login failed after normal reboot. Do not leave a password-only setup without a verified recovery route. The next step is a dedicated SSH key.

## 4. Recommended persistent access: dedicated key

Generate a separate SSH key on the client that will need access (e.g. HA Terminal & SSH). RSA was verified on the reference unit; modern key types are preferable if your firmware supports them. In a Linux/HA terminal:

```sh
umask 077
mkdir -p ~/.ssh
ssh-keygen -t rsa -b 3072 -f ~/.ssh/viomi_v8
```

Use a passphrase for interactive access. Unattended automation may need a dedicated unencrypted key stored with restricted permissions and an appropriate security policy. Do not reuse your personal SSH key or expose the private key. Never upload the private key to the robot. Copy **only** the `viomi_v8.pub` public file securely to the computer connected by USB if needed.

On the reference OpenWrt-style Dropbear layout the authorized-key file was `/etc/dropbear/authorized_keys`, not necessarily `/root/.ssh/authorized_keys`. Confirm that path on your device and preserve existing entries. If it exists, back it up privately via ADB before appending. From PowerShell, with the public file in the current directory:

```powershell
.\adb.exe -s $Serial push .\viomi_v8.pub /tmp/viomi_v8.pub
.\adb.exe -s $Serial shell -x -tt
```

In the authorized root shell, verify that the uploaded file is exactly your own public key (one `ssh-rsa` line; not a private key). If the directory/file is absent or symlinked unexpectedly, stop and verify the actual Dropbear layout. With the verified directory:

```sh
umask 077
test -d /etc/dropbear && test ! -L /etc/dropbear
test ! -L /etc/dropbear/authorized_keys
test -s /tmp/viomi_v8.pub
```

Only if all checks succeed, and the uploaded public key is correct, append it without removing other keys:

```sh
touch /etc/dropbear/authorized_keys
chmod 600 /etc/dropbear/authorized_keys
if ! grep -qxF "$(cat /tmp/viomi_v8.pub)" /etc/dropbear/authorized_keys; then
    printf '\n' >> /etc/dropbear/authorized_keys
    cat /tmp/viomi_v8.pub >> /etc/dropbear/authorized_keys
    printf '\n' >> /etc/dropbear/authorized_keys
fi
rm /tmp/viomi_v8.pub
sync
```

Test from the intended client in a **second** session with the matching private key and trusted host key. For a Linux/HA terminal, set the actual IP/port first:

```sh
ROBOT_IP=192.0.2.10
SSH_PORT=22
ssh -p "$SSH_PORT" -i ~/.ssh/viomi_v8 -o IdentitiesOnly=yes \
    -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no \
    -o StrictHostKeyChecking=yes "root@$ROBOT_IP" id
```

For unattended access add `-o BatchMode=yes` and confirm no authentication prompt. A successful result must show UID 0 without a robot password. The reference unit's HA client also needed legacy compatibility for host/user RSA signatures and the offered HMAC. Add only the options indicated by negotiation errors, for this host alone: `-o HostKeyAlgorithms=+ssh-rsa`, `-o PubkeyAcceptedAlgorithms=+ssh-rsa`, or `-o MACs=+hmac-sha1`. See [OpenSSH legacy options](https://www.openssh.org/legacy.html). Keep strict host verification and never use a global legacy configuration.

## 5. Restore normal operation and test after reboot

If you disabled robotManager in section 2, restore its original enabled startup state before leaving ADB:

```sh
/etc/init.d/robotManager enable
ls -l /etc/rc.d/S*robotManager
sync
```

Verify the expected startup link is present. If not, stop; do not run the vacuum with disabled or uncertain control services. If you did not change the service state, leave it unchanged. Reboot normally, reconnect to the usual Wi-Fi network if necessary, find the current IP again and test the dedicated SSH key. Check that the normal robot interface reports a sensible stationary state and existing maps. Do not start cleaning from an unverified map. Avoid button combinations that reset Wi-Fi; the reference unit needed re-pairing after an earlier unsuccessful attempt.

If you need to qualify password-only access, repeat the forced-password command from section 3 **after normal reboot**. Record success or failure separately from the key test. Password persistence failed in the reference experiment; the persistent key route was confirmed instead. If a password stopped working, do not keep trying it. Re-check settings from the authorized maintenance route.

Once key access and recovery are independently confirmed, prefer disabling SSH password login again to reduce exposure (only on the verified single Dropbear instance):

```sh
uci set 'dropbear.@dropbear[0].PasswordAuth=off'
uci set 'dropbear.@dropbear[0].RootPasswordAuth=off'
uci commit dropbear
/etc/init.d/dropbear restart
sync
```

Keep a working recovery session/physical access and immediately retest key login. This hardening is a recommendation, not a verified persistence behavior on every Viomi firmware. If the original configuration differs, restore the original settings with your private backup and verify the service before closing the session. For password rollback, use an authorized recovery route; do not assume the former password can be recovered after `passwd`.

## Troubleshooting and reporting

| Symptom | Next safe check |
| --- | --- |
| No USB ADB entry | Data cable, driver, actual service interface and boot window |
| Brief ADB, no shell | Try the legacy read-only UID check; do not flash FEL |
| SSH timeout/refused | Current IP, correct port, Wi-Fi, service status |
| Host-key mismatch | Verify identity via trusted USB; do not ignore the warning |
| Password fails after restart | Known limitation; verify authorized key and original configuration |
| Service startup not restored | Stop device operation; restore and verify original startup via authorized access |

Do not publish your MAC, IP, serial, root password, tokens, private keys, password hashes, real floor plans or complete configuration. A useful bug report contains model, firmware, host OS, ADB version, redacted command output, and separate pass/fail results for root ADB, maintenance boot, password login before/after reboot, key login before/after reboot and restored normal operation.

### References

- [Official ADB documentation](https://developer.android.com/tools/adb)
- [OpenWrt Dropbear configuration](https://openwrt.org/docs/guide-user/base-system/dropbear)
- [OpenSSH legacy algorithm guidance](https://www.openssh.org/legacy.html)

The commands are based on the maintainer's stock-firmware research and standard OpenWrt/ADB operations. The exact board variants and complete password persistence behavior still need independent reproduction. This document does not modify firmware or claim official vendor support.
