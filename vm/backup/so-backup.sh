#!/usr/bin/env bash
# so-backup (vm/backup/so-backup.sh, 2026-11-29): the nightly NAS backup of so-vm, with restic over SFTP to its own
# repository on the TrueNAS (decided 2026-11-29: separate from nicodesktop's, own password, own SSH key, the same SFTP
# account; the NAS is reached over Tailscale). The VM's part of what nicodesktop's "SO Backup" did for the Windows
# runner: since the switch the live research records are on so-vm.
#
# Installed root-owned as /usr/local/lib/so/so-backup by vm/backup/install_backup.sh; run as root:
#   so-backup run            the nightly run (so-backup.timer): backup, then check; Sundays forget and prune
#                            (14 daily, 8 weekly, 24 monthly, 10 yearly, as on Windows); the 1st of the month a check
#                            that reads 1/12 of the data
#   so-backup init           once, after the VM's public key is on the NAS account: creates the repository
#   so-backup snapshots      lists the snapshots
#   so-backup restore-test [n]  restores n (default 30) random files of the latest snapshot into a root-only temporary
#                            folder and compares their SHA-256 with the live files (counts only; files changed since the
#                            snapshot are counted apart); the folder is removed afterwards
#
# Settings in /etc/so/backup (root 0700; never in the repository): repository.txt (sftp:<user>@<host>:<absolute path>),
# password (the repository password; a copy belongs in the password manager), id_ed25519 (no passphrase: the run is
# unattended), known_hosts (the NAS's host key, pinned), sources.txt and excludes.txt (one path per line). The password
# reaches restic only through RESTIC_PASSWORD_FILE, never a command line. Last result: /var/lib/so_backup/last_result.txt
# and the journal (journalctl -u so-backup.service); a failed nightly run also sends one email through the local relay
# to SO_EMAIL_TO of /etc/so/runner.env (subject "Stock Overflow: so-vm backup FAILED").
#
# A backup is not a snapshot of one instant: a job that runs during the backup may append to the trial log while it is
# read. Such a snapshot is tagged "job-running"; the next night's run has the file whole again (accepted 2026-11-29).
set -uo pipefail
umask 077

CONFIG_DIR=/etc/so/backup
STATE_DIR=/var/lib/so_backup
CACHE_DIR=/var/cache/so-backup
RESTIC=/opt/so/restic/current/restic
RUNNING_DIR=/srv/so/data/store04_experiments/queue/running

die() { printf 'STOP: %s\n' "$*" >&2; record 1 "$*"; mail_failure "$*"; exit 1; }
mail_failure() {  # best effort: one email through the local relay to the runner's address (only for the nightly run)
    [ "${command_str:-}" = run ] || return 0
    local to_str; to_str="$(grep -s '^SO_EMAIL_TO=' /etc/so/runner.env | cut -d= -f2 | tr -d '\r')"
    [ -n "$to_str" ] && [ -x /usr/sbin/sendmail ] || return 0
    printf 'To: %s\nSubject: Stock Overflow: so-vm backup FAILED\n\n%s\n\nLast result: %s\nDetails: journalctl -u so-backup.service\n' \
        "$to_str" "$1" "$(cat "$STATE_DIR/last_result.txt" 2>/dev/null)" | /usr/sbin/sendmail -t 2>/dev/null || true
}
record() {  # exit code, message: last_result.txt (time, code, message)
    install -d -m 700 "$STATE_DIR"
    printf '%s exit %s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$1" "$2" > "$STATE_DIR/last_result.txt"
}

[ "$(id -u)" -eq 0 ] || { echo "run as root" >&2; exit 3; }
command_str="${1:-run}"
for name_str in repository.txt password id_ed25519 known_hosts sources.txt excludes.txt; do
    [ -s "$CONFIG_DIR/$name_str" ] || [ "$name_str" = excludes.txt ] || die "$CONFIG_DIR/$name_str is missing or empty (vm/backup/install_backup.sh)"
done
[ -x "$RESTIC" ] || die "no restic at $RESTIC (vm/backup/install_backup.sh)"
REPOSITORY="$(tr -d '\r\n' < "$CONFIG_DIR/repository.txt")"
[[ "$REPOSITORY" =~ ^sftp:([^@/[:space:]]+)@([^:[:space:]]+):(/[^[:space:]]+)$ ]] \
    || die "repository.txt is not sftp:<user>@<host>:<absolute path>"
USER_HOST="${BASH_REMATCH[1]}@${BASH_REMATCH[2]}"
export RESTIC_REPOSITORY="$REPOSITORY" RESTIC_PASSWORD_FILE="$CONFIG_DIR/password" RESTIC_CACHE_DIR="$CACHE_DIR"
SFTP_COMMAND="ssh -i $CONFIG_DIR/id_ed25519 -o UserKnownHostsFile=$CONFIG_DIR/known_hosts -o StrictHostKeyChecking=yes -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=30 -o ServerAliveInterval=60 $USER_HOST -s sftp"
restic_run() { "$RESTIC" -o "sftp.command=$SFTP_COMMAND" "$@"; }

# The sources: every listed path must exist (a missing source is a STOP, not a silent gap)
mapfile -t SOURCE_LIST < <(grep -v '^\s*#' "$CONFIG_DIR/sources.txt" | grep -v '^\s*$')
[ "${#SOURCE_LIST[@]}" -gt 0 ] || die "sources.txt lists nothing"

case "$command_str" in
    init)
        restic_run init && record 0 "init" && echo "repository created: $REPOSITORY" || die "restic init failed"
        ;;
    snapshots)
        restic_run snapshots
        ;;
    run)
        for path_str in "${SOURCE_LIST[@]}"; do [ -e "$path_str" ] || die "source not found: $path_str"; done
        tag_list=(--tag so-vm)
        if [ -d "$RUNNING_DIR" ] && compgen -G "$RUNNING_DIR/*.json" >/dev/null; then tag_list+=(--tag job-running); fi
        exclude_list=()
        [ -s "$CONFIG_DIR/excludes.txt" ] && exclude_list=(--exclude-file "$CONFIG_DIR/excludes.txt")
        echo "backup of ${#SOURCE_LIST[@]} sources to $REPOSITORY (tags: ${tag_list[*]})"
        restic_run backup --one-file-system --no-scan "${tag_list[@]}" "${exclude_list[@]}" "${SOURCE_LIST[@]}" \
            || die "restic backup failed (exit $?)"
        if [ "$(date +%u)" = 7 ]; then
            echo "Sunday: forget and prune"
            restic_run forget --tag so-vm --keep-daily 14 --keep-weekly 8 --keep-monthly 24 --keep-yearly 10 --prune \
                || die "restic forget/prune failed"
        fi
        if [ "$(date +%d)" = 01 ]; then
            echo "1st of the month: check reading 1/12 of the data"
            restic_run check --read-data-subset="$(( ($(date +%-m) - 1) % 12 + 1 ))/12" || die "restic check (data) failed"
        else
            restic_run check || die "restic check failed"
        fi
        record 0 "backup and check done (${tag_list[*]})"
        echo "done"
        ;;
    restore-test)
        count_int="${2:-30}"
        [[ "$count_int" =~ ^[0-9]+$ ]] && [ "$count_int" -gt 0 ] || die "restore-test takes a positive count"
        test_dir="$(mktemp -d /var/tmp/so_restore_test.XXXXXX)"; chmod 700 "$test_dir"
        trap 'rm -rf -- "$test_dir"' EXIT
        # Regular files of the latest snapshot (restic ls --json: one node per line)
        mapfile -t pick_list < <(restic_run ls latest --json 2>/dev/null \
            | python3 -I -c 'import json,sys
for line in sys.stdin:
    try: node=json.loads(line)
    except ValueError: continue
    if node.get("type")=="file" and node.get("path"): print(node["path"])' | shuf -n "$count_int")
        [ "${#pick_list[@]}" -gt 0 ] || die "no files listed in the latest snapshot"
        include_list=(); for path_str in "${pick_list[@]}"; do include_list+=(--include "$path_str"); done
        restic_run restore latest --target "$test_dir" "${include_list[@]}" >/dev/null || die "restic restore failed"
        same_int=0; changed_int=0; missing_int=0
        for path_str in "${pick_list[@]}"; do
            if [ ! -f "$test_dir$path_str" ]; then missing_int=$((missing_int + 1)); continue; fi
            if [ ! -f "$path_str" ]; then changed_int=$((changed_int + 1)); continue; fi
            if [ "$(sha256sum < "$test_dir$path_str")" = "$(sha256sum < "$path_str")" ]; then same_int=$((same_int + 1))
            else changed_int=$((changed_int + 1)); fi
        done
        echo "restore test: ${#pick_list[@]} files: $same_int identical, $changed_int changed or gone since the snapshot, $missing_int not restored"
        [ "$missing_int" -eq 0 ] || die "restore test: $missing_int files not restored"
        record 0 "restore test: $same_int identical, $changed_int changed, 0 missing"
        ;;
    *)
        echo "usage: so-backup run | init | snapshots | restore-test [n]" >&2; exit 3
        ;;
esac
