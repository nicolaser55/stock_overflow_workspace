#!/usr/bin/env bash
# so-raw (vm/so_raw.sh, 2026-11-30): the read-only, on-demand mount of nicodesktop's raw zone on so-vm (decided
# 2026-11-29: it replaces the nightly quarantine push of design section 8). The Windows ingest stays the only writer
# of the raw zone; nicodesktop shares that one folder (stock_overflow_infra/vm_share/: share so_raw, account so_vmraw,
# read-only, encrypted) and so-vm mounts it, only while Nicolas refreshes the development view or runs a holdout
# evaluation, at
#
#     /srv/so/quarantine/store01_rawzone        (inside the nico-only quarantine; everything else there is local)
#
# Installed root-owned as /usr/local/lib/so/so-raw by vm/setup_vm.sh; run by nico with sudo:
#   so-raw set-credentials   asks the so_vmraw password twice (hidden; from standard input when that is not a
#                            terminal; any non-empty password, spaces kept) and writes /etc/so/smb/so_raw.credentials (root 0600). Never in a repository
#   so-raw mount             mounts the share read-only (SMB 3.1.1, encryption required, files nico's, 0400/0500,
#                            noexec, no client caching), reads the options back, then runs the check. Refuses a mount point that is not
#                            an empty folder of nico's (the local copy must be moved aside first, vm/README.md)
#   so-raw check [--time-read]  mounted and read-only; no ingest lock or interrupted-merge journal in _ingest/; the
#                            research folders present; counts of files and bytes (never a name or a value). Exit 1 on a
#                            FAIL: do not refresh then. --time-read also reads every file once and prints MB/s
#   so-raw umount            unmounts; the mount point is an empty folder again
#   so-raw status            mounted or not, the options, the settings (never the password)
#
# Settings: /etc/so/smb (root 0700): so_raw.conf (SERVER, SHARE, USER, DOMAIN; written by vm/setup_vm.sh) and
# so_raw.credentials. There is no /etc/fstab line and no automount: after a reboot the share is not mounted. A
# mounted share makes vm/data_acl.sh and vm/check_data_permissions.py stop (unmount before vm/setup_vm.sh or
# vm/set_data_permissions.sh). The VM backup never reads it (restic --one-file-system, and excluded). Each action is
# logged with counts only in /var/log/so/so-raw.log.
set -uo pipefail
umask 077

CONFIG_DIR=/etc/so/smb
CONF_FILE=$CONFIG_DIR/so_raw.conf
CRED_FILE=$CONFIG_DIR/so_raw.credentials
QUARANTINE=/srv/so/quarantine
MOUNT_POINT=$QUARANTINE/store01_rawzone
LOG_FILE=/var/log/so/so-raw.log
# The folders the research reads under the raw zone (infra docs/DATA_CONTRACT.md, version 2)
RESEARCH_FOLDER_LIST=(ibkr_spy_1min ibkr_vix_family fred_dtb3 spy_dividends)

die() { printf 'STOP: %s\n' "$*" >&2; log_line "stop: $*"; exit 1; }
info() { printf '    %s\n' "$*"; }
log_line() {  # best effort; counts and reasons only
    [ -d "$(dirname "$LOG_FILE")" ] || return 0
    printf '%s %s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "${ACTION:-?}" "$*" >> "$LOG_FILE" 2>/dev/null || true
    chmod 640 "$LOG_FILE" 2>/dev/null || true
}
usage() { sed -n '9,21p' "$0" | sed 's/^# \{0,1\}//'; exit 3; }

ACTION="${1:-}"
[ -n "$ACTION" ] || usage
shift
TIME_READ=0
while [ $# -gt 0 ]; do
    case "$1" in
        --time-read) TIME_READ=1 ;;
        *) echo "unknown argument: $1" >&2; exit 3 ;;
    esac
    shift
done
[ "$(id -u)" -eq 0 ] || { echo "run with sudo" >&2; exit 3; }

# The settings: KEY=value lines, read without sourcing; each value checked
conf_value() { grep -m1 "^$1=" "$CONF_FILE" 2>/dev/null | cut -d= -f2- | tr -d '\r'; }
read_conf() {
    [ -f "$CONF_FILE" ] || die "$CONF_FILE is missing (run vm/setup_vm.sh)"
    SERVER="$(conf_value SERVER)"; SHARE="$(conf_value SHARE)"; USER_NAME="$(conf_value USER)"; DOMAIN="$(conf_value DOMAIN)"
    [[ "$SERVER" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]] || die "SERVER in $CONF_FILE must be an IPv4 address"
    [[ "$SHARE" =~ ^[A-Za-z0-9_-]{1,64}$ ]] || die "SHARE in $CONF_FILE is not a plain share name"
    [[ "$USER_NAME" =~ ^[A-Za-z0-9_.-]{1,64}$ ]] || die "USER in $CONF_FILE is not a plain account name"
    [[ "$DOMAIN" =~ ^[A-Za-z0-9_.-]{0,64}$ ]] || die "DOMAIN in $CONF_FILE is not a plain name"
}
is_mounted() { findmnt -rn --mountpoint "$MOUNT_POINT" >/dev/null 2>&1; }
nico_uid() { id -u nico; }
nico_gid() { id -g nico; }

# The options the kernel shows for the mount must hold every one of these
check_options() {
    local fstype_str opt_str want_str missing_str=""
    fstype_str="$(findmnt -rn -o FSTYPE --mountpoint "$MOUNT_POINT")"
    opt_str=",$(findmnt -rn -o OPTIONS --mountpoint "$MOUNT_POINT"),"
    case "$fstype_str" in smb3|cifs) ;; *) printf 'file system type %s, expected smb3\n' "$fstype_str"; return 1 ;; esac
    for want_str in ro nosuid nodev noexec vers=3.1.1 seal "uid=$(nico_uid)" forceuid "gid=$(nico_gid)" forcegid \
                    file_mode=0400 dir_mode=0500; do
        case "$opt_str" in *",$want_str,"*) ;; *) missing_str="$missing_str $want_str" ;; esac
    done
    [ -z "$missing_str" ] && return 0
    printf 'options missing:%s\n' "$missing_str"
    return 1
}

cmd_set_credentials() {
    local pass1_str pass2_str tmp_str
    read_conf
    install -d -m 700 -o root -g root "$CONFIG_DIR"
    if [ -t 0 ]; then
        IFS= read -r -s -p "    password of $USER_NAME on nicodesktop (not shown): " pass1_str; echo
        IFS= read -r -s -p "    the same again: " pass2_str; echo
    else
        IFS= read -r pass1_str || true
        IFS= read -r pass2_str || true
    fi
    [ -n "$pass1_str" ] || die "no password given"
    [ "$pass1_str" = "$pass2_str" ] || die "the two passwords differ; nothing written"
    # Any password that is not empty: the one set on nicodesktop (stock_overflow_infra/vm_share). A carriage return
    # (pasted from Windows) cannot be part of it and is refused; a short one gets a note
    case "$pass1_str" in *$'\r'*) die "the password holds a carriage return (pasted from a Windows text file?); nothing written" ;; esac
    [ "${#pass1_str}" -ge 12 ] || info "note: the password has ${#pass1_str} characters; 12 or more is safer (accepted)"
    tmp_str="$(mktemp "$CONFIG_DIR/.so_raw.credentials.XXXXXX")"
    {
        printf 'username=%s\n' "$USER_NAME"
        printf 'password=%s\n' "$pass1_str"
        [ -z "$DOMAIN" ] || printf 'domain=%s\n' "$DOMAIN"
    } > "$tmp_str"
    unset pass1_str pass2_str
    chown root:root "$tmp_str" && chmod 600 "$tmp_str" && mv "$tmp_str" "$CRED_FILE"
    info "credentials written to $CRED_FILE (root 0600) for $USER_NAME${DOMAIN:+ (domain $DOMAIN)}; the password is not shown"
    log_line "credentials written"
}

cmd_mount() {
    local out_str rc_int option_str
    read_conf
    if is_mounted; then
        info "already mounted at $MOUNT_POINT"
        check_options >/dev/null || die "mounted, but not with the expected options: run so-raw umount, then so-raw mount"
        cmd_check
        return
    fi
    [ -f "$CRED_FILE" ] || die "no credentials yet: sudo /usr/local/lib/so/so-raw set-credentials"
    [ "$(stat -c '%U:%G %a' "$CRED_FILE")" = "root:root 600" ] || die "$CRED_FILE must be root:root 0600"
    command -v mount.cifs >/dev/null || die "mount.cifs is missing (cifs-utils; run vm/setup_vm.sh)"
    modinfo cifs >/dev/null 2>&1 || grep -qw cifs /proc/filesystems \
        || die "the kernel has no cifs module: sudo apt-get install linux-modules-extra-$(uname -r) (vm/setup_vm.sh does this)"
    # The quarantine: nico's only. The mount point: missing (made here) or an empty folder of nico's, never a link
    [ -d "$QUARANTINE" ] && [ ! -L "$QUARANTINE" ] || die "$QUARANTINE is missing"
    [ "$(stat -c '%U:%G %a' "$QUARANTINE")" = "nico:nico 700" ] || die "$QUARANTINE is not nico:nico 0700 (vm/set_data_permissions.sh)"
    if [ -L "$MOUNT_POINT" ]; then die "$MOUNT_POINT is a link"; fi
    if [ ! -e "$MOUNT_POINT" ]; then
        install -d -m 700 -o nico -g nico "$MOUNT_POINT"
        info "made the empty mount point $MOUNT_POINT"
    fi
    [ -d "$MOUNT_POINT" ] || die "$MOUNT_POINT is not a folder"
    if [ -n "$(find "$MOUNT_POINT" -mindepth 1 -maxdepth 1 -print -quit 2>/dev/null)" ]; then
        die "$MOUNT_POINT is not empty (the local copy of 2026-11-22?): move it aside first, see vm/README.md; nothing mounted"
    fi
    [ "$(stat -c '%U:%G %a' "$MOUNT_POINT")" = "nico:nico 700" ] || die "the mount point is not nico:nico 0700"
    option_str="ro,vers=3.1.1,seal,sec=ntlmssp,credentials=$CRED_FILE,uid=$(nico_uid),forceuid,gid=$(nico_gid),forcegid"
    option_str="$option_str,file_mode=0400,dir_mode=0500,noexec,nosuid,nodev,nounix,soft"
    # No client caching of attributes, handles or folder listings: the ingest on nicodesktop can add a lock, a journal or
    # a file while the share is mounted, and the check must see it (CI, PR #71: with the defaults a lock made on the
    # server after the mount stayed invisible). nohandlecache also stops the caching of folder handles and listings
    # (max_cached_dirs=0 is refused by the kernel: mount error 22, PR #71)
    option_str="$option_str,actimeo=0,nohandlecache"
    info "mounting //$SERVER/$SHARE read-only at $MOUNT_POINT"
    out_str="$(mount -t smb3 "//$SERVER/$SHARE" "$MOUNT_POINT" -o "$option_str" 2>&1)"; rc_int=$?
    if [ "$rc_int" -ne 0 ]; then
        printf '%s\n' "$out_str" | sed 's/^/    /' >&2
        dmesg 2>/dev/null | grep -i cifs | tail -5 | sed 's/^/    kernel: /' >&2
        die "mount failed (exit $rc_int): check that nicodesktop is up, the share and account exist (stock_overflow_infra/vm_share), the Tailscale grant so-vm -> nicodesktop tcp:445, and the password (so-raw set-credentials)"
    fi
    if ! out_str="$(check_options)"; then
        umount "$MOUNT_POINT" 2>/dev/null || true
        die "unmounted again: $out_str"
    fi
    info "mounted: $(findmnt -rn -o FSTYPE,OPTIONS --mountpoint "$MOUNT_POINT" | sed 's/credentials=[^,]*,\{0,1\}//')"
    log_line "mounted //$SERVER/$SHARE"
    cmd_check
}

cmd_check() {
    local fail_int=0 lock_int pending_int file_int byte_int folder_str probe_str out_str start_ns end_ns read_bytes_int
    is_mounted || die "not mounted (sudo /usr/local/lib/so/so-raw mount)"
    if out_str="$(check_options)"; then info "OK    mounted read-only, SMB 3.1.1, encrypted, files nico's 0400"
    else info "FAIL  $out_str"; fail_int=$((fail_int + 1)); fi
    # A write must be refused, even by root
    probe_str="$MOUNT_POINT/.so_raw_write_probe.$$"
    if ( : > "$probe_str" ) 2>/dev/null; then
        rm -f -- "$probe_str" 2>/dev/null
        info "FAIL  root could create a file on the share"; fail_int=$((fail_int + 1))
    else
        info "OK    a write is refused"
    fi
    # An ingest run in progress or interrupted: its lock or journal (ingest.records / ingest.raw_files)
    lock_int="$(find "$MOUNT_POINT/_ingest/locks" -mindepth 1 -maxdepth 1 2>/dev/null | wc -l)"
    pending_int="$(find "$MOUNT_POINT/_ingest/pending" -mindepth 1 -maxdepth 1 2>/dev/null | wc -l)"
    if [ "$lock_int" -eq 0 ]; then info "OK    no ingest lock"
    else info "FAIL  $lock_int ingest lock file(s): an ingest is running on nicodesktop (or left a stale lock); wait for it"; fail_int=$((fail_int + 1)); fi
    if [ "$pending_int" -eq 0 ]; then info "OK    no interrupted-merge journal"
    else info "FAIL  $pending_int journal(s) in _ingest/pending: an interrupted merge; restore it on nicodesktop first (infra docs/RUNBOOK.md)"; fail_int=$((fail_int + 1)); fi
    for folder_str in "${RESEARCH_FOLDER_LIST[@]}"; do
        if [ -d "$MOUNT_POINT/$folder_str" ]; then info "OK    $folder_str/ present"
        else info "FAIL  $folder_str/ missing"; fail_int=$((fail_int + 1)); fi
    done
    file_int="$(find "$MOUNT_POINT" -type f 2>/dev/null | wc -l)"
    byte_int="$(find "$MOUNT_POINT" -type f -printf '%s\n' 2>/dev/null | awk '{s += $1} END {printf "%d", s}')"
    info "share: $file_int files, $byte_int bytes"
    if [ "$TIME_READ" -eq 1 ]; then
        start_ns="$(date +%s%N)"
        read_bytes_int="$(find "$MOUNT_POINT" -type f -print0 | xargs -0 -r cat -- | wc -c)"
        end_ns="$(date +%s%N)"
        info "read $read_bytes_int bytes in $(( (end_ns - start_ns) / 1000000 )) ms ($(awk -v b="$read_bytes_int" -v n="$((end_ns - start_ns))" 'BEGIN {printf "%.1f", (n > 0 ? b / 1e6 / (n / 1e9) : 0)}') MB/s)"
    fi
    log_line "check: $fail_int FAIL, $file_int files, $byte_int bytes"
    if [ "$fail_int" -eq 0 ]; then info "check passed"; return 0; fi
    printf 'STOP: %d FAIL: do not refresh or evaluate now\n' "$fail_int" >&2
    exit 1
}

cmd_umount() {
    if ! is_mounted; then info "not mounted"; return 0; fi
    umount "$MOUNT_POINT" 2>/dev/null \
        || die "umount failed: something still uses it (close notebooks and shells there; sudo fuser -vm $MOUNT_POINT)"
    is_mounted && die "still mounted"
    if [ -n "$(find "$MOUNT_POINT" -mindepth 1 -maxdepth 1 -print -quit 2>/dev/null)" ]; then
        die "unmounted, but $MOUNT_POINT is not empty"
    fi
    info "unmounted; $MOUNT_POINT is an empty folder again"
    log_line "unmounted"
}

cmd_status() {
    read_conf
    info "share //$SERVER/$SHARE as $USER_NAME${DOMAIN:+ (domain $DOMAIN)}; credentials $([ -f "$CRED_FILE" ] && echo present || echo 'not set')"
    if is_mounted; then
        info "mounted at $MOUNT_POINT: $(findmnt -rn -o FSTYPE,OPTIONS --mountpoint "$MOUNT_POINT" | sed 's/credentials=[^,]*,\{0,1\}//')"
    else
        info "not mounted ($MOUNT_POINT $([ -d "$MOUNT_POINT" ] && echo 'is a folder' || echo 'does not exist'))"
    fi
}

case "$ACTION" in
    set-credentials) cmd_set_credentials ;;
    mount) cmd_mount ;;
    check) cmd_check ;;
    umount|unmount) cmd_umount ;;
    status) cmd_status ;;
    -h|--help|help) usage ;;
    *) echo "unknown action: $ACTION" >&2; usage ;;
esac
