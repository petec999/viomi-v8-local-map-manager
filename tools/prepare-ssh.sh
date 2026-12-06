#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# For an owner's already authorized root ADB shell on V8 3.5.3_0017.
# No flashing, default password, password guessing, or automatic reboot.
set -eu
umask 077
HOOK=/usr/bin/miio_device_key_check
RC=/etc/rc.local
CFG=/etc/config/dropbear
DB=/etc/init.d/dropbear
RM=/etc/init.d/robotManager

die() { printf '%s\n' "ERROR: $*" >&2; exit 1; }

# Accept only one exact invocation or its single commented counterpart.
hook_state() {
    awk '
        $0 == "/usr/bin/miio_device_key_check" { active++; next }
        /^#[[:blank:]]*\/usr\/bin\/miio_device_key_check$/ { disabled++; next }
        /\/usr\/bin\/miio_device_key_check/ && $0 !~ /^[[:blank:]]*#/ { unexpected++ }
        END {
            if (unexpected || active + disabled != 1) exit 2
            if (active == 1) print "active"; else print "disabled"
        }' "$1"
}

patch_hook() {
    [ "$(hook_state "$1")" = active ] || return 1
    sed 's|^/usr/bin/miio_device_key_check$|# /usr/bin/miio_device_key_check|' "$1"
}

enabled() {
    found=0
    for link in /etc/rc.d/S*"$1"; do
        [ -e "$link" ] || continue
        [ -L "$link" ] || return 1
        [ "$(readlink -f "$link")" = "/etc/init.d/$1" ] || return 1
        found=$((found + 1))
    done
    [ "$found" -eq 1 ]
}

preflight() {
    [ "$(id -u)" = 0 ] || die "Authorized root ADB required"
    for cmd in awk sed cp cmp mktemp readlink uci passwd sync; do
        command -v "$cmd" >/dev/null 2>&1 || die "Missing $cmd"
    done
    for file in "$RC" "$CFG"; do
        [ -f "$file" ] && [ ! -L "$file" ] || die "Unexpected file: $file"
        [ -w "$file" ] || die "Not writable: $file"
    done
    [ -x "$HOOK" ] && [ -x "$DB" ] && [ -x "$RM" ] ||
        die "Unexpected firmware service layout"
    state=$(hook_state "$RC") || die "Unexpected or ambiguous password-reset hook; stop"
    [ "$(uci -q get 'dropbear.@dropbear[0]')" = dropbear ] ||
        die "Unexpected Dropbear configuration"
    if uci -q get 'dropbear.@dropbear[1]' >/dev/null 2>&1; then
        die "Multiple Dropbear sections; manual review required"
    fi
    [ -z "$(uci changes dropbear)" ] || die "Pending Dropbear UCI changes"
    enabled dropbear || die "Expected enabled Dropbear startup link not found"
    printf 'Preflight PASS: expected layout; startup hook=%s\n' "$state"
}

selftest() (
    dir=$(mktemp -d)
    trap 'rm -rf "$dir"' EXIT
    trap 'exit 1' HUP INT TERM
    printf '%s\n' '#!/bin/sh' 'echo keep-first' "$HOOK" 'echo keep-last' 'exit 0' > "$dir/original"
    printf '%s\n' '#!/bin/sh' 'echo keep-first' "# $HOOK" 'echo keep-last' 'exit 0' > "$dir/expected"
    [ "$(hook_state "$dir/original")" = active ]
    patch_hook "$dir/original" > "$dir/new"
    cmp "$dir/new" "$dir/expected"
    [ "$(hook_state "$dir/new")" = disabled ]
    if patch_hook "$dir/new" > "$dir/unused"; then die "Second patch accepted"; fi
    for bad in "" " $HOOK" "$HOOK &" "$HOOK
$HOOK" "$HOOK
# $HOOK" "# $HOOK
if true; then $HOOK; fi"; do
        printf '%s\n' "$bad" > "$dir/bad"
        if hook_state "$dir/bad" >/dev/null; then die "Unexpected hook accepted"; fi
    done
    echo "PASS: exact-line patch, preserved adjacent commands, idempotent detection and ambiguous-hook rejection"
)

[ "$#" -le 1 ] || die "Unexpected arguments"
mode=--check
if [ "$#" -eq 1 ]; then mode=$1; fi
case "$mode" in
    --self-test) selftest; exit 0 ;;
    --check|--apply) ;;
    *) die "Use --check, --apply or --self-test" ;;
esac
preflight
[ "$mode" = --apply ] || exit 0

[ -t 0 ] && [ -t 1 ] || die "Interactive ADB terminal required; never pipe a password"
printf '%s\n' \
    "CONFIRM: this is your Viomi V8 3.5.3_0017, with authorized root ADB." \
    "Robot stationary, away from stairs; private map/config backups available." \
    "robotManager was enabled before maintenance (the script restores it)." \
    "The boot helper is disabled to stop overwriting the root password." \
    "It may have other vendor duties; only the reference layout is qualified." \
    "Use a unique password and isolated LAN; do not expose SSH to the Internet." \
    "Type APPLY to continue:"
read -r answer
[ "$answer" = APPLY ] || die "Cancelled"
preflight

backup=$(mktemp -d /etc/viomi-ssh-backup.XXXXXX)
chmod 700 "$backup"
cp -p "$RC" "$backup/rc.local.ssh-backup"
cp -p "$CFG" "$backup/dropbear.ssh-backup"
cmp "$RC" "$backup/rc.local.ssh-backup"
cmp "$CFG" "$backup/dropbear.ssh-backup"
sync
printf 'Private backup: %s\n' "$backup"
ok=no
tmp=
cleanup() {
    [ -z "$tmp" ] || rm -f "$tmp"
    if [ "$ok" != yes ]; then
        printf '%s\n' "Incomplete: keep ADB open. Restore configuration from $backup as documented before leaving maintenance." >&2
    fi
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

if [ "$(hook_state "$RC")" = active ]; then
    tmp=$(mktemp /etc/.viomi-rc-local.XXXXXX)
    cp -p "$RC" "$tmp"
    patch_hook "$RC" > "$tmp"
    [ "$(hook_state "$tmp")" = disabled ] || die "Patch check failed"
    cmp "$RC" "$backup/rc.local.ssh-backup" || die "rc.local changed concurrently"
    mv -f "$tmp" "$RC"
    tmp=
fi
[ "$(hook_state "$RC")" = disabled ] || die "Hook still active"

# Prompt locally. Never accept a password as a script parameter.
passwd
uci set 'dropbear.@dropbear[0].PasswordAuth=on'
uci set 'dropbear.@dropbear[0].RootPasswordAuth=on'
uci set 'dropbear.@dropbear[0].RootLogin=on'
uci commit dropbear
for key in PasswordAuth RootPasswordAuth RootLogin; do
    [ "$(uci -q get "dropbear.@dropbear[0].$key")" = on ] ||
        die "Dropbear option not saved: $key"
done
[ "$(hook_state "$RC")" = disabled ] || die "Boot hook changed"
"$RM" enable
enabled robotManager || die "robotManager startup was not restored"
sync
ok=yes
echo "VIOMI_SSH_OK: file settings saved and robotManager startup restored."
echo "This does not prove a successful SSH login. Reboot normally and force password-only SSH as documented."
