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
#   so-backup restore-test --records  restores every file under the paths listed in /etc/so/backup/records.txt from
#                            the latest snapshot into a root-only temporary folder and checks each against the live
#                            file (identical, grown, changed, gone, not restored); fails on not restored or on a path
#                            with files live but none in the snapshot; an empty folder passes (2026-12-09, M12-04, PR-V2)
#   so-backup restore-test [n]  restores n (default 30) random files of the latest snapshot into a root-only temporary
#                            folder and compares their SHA-256 with the live files (counts only; files changed since the
#                            snapshot are counted apart); the folder is removed afterwards
#
# Settings in /etc/so/backup (root 0700; never in the repository): repository.txt (sftp:<user>@<host>:<absolute path>),
# password (the repository password; a copy belongs in the password manager), id_ed25519 (no passphrase: the run is
# unattended), known_hosts (the NAS's host key, pinned), sources.txt, excludes.txt and records.txt (one path per line).
# The password reaches restic only through RESTIC_PASSWORD_FILE, never a command line. Last run/init result:
# /var/lib/so_backup/last_result.txt; restore test log (appended, never overwrites last_result.txt; 2026-12-09, M12-04):
# /var/lib/so_backup/restore_tests.log; and the journal (journalctl -u so-backup.service); a failed nightly run also
# sends one email through the local relay to SO_EMAIL_TO of /etc/so/runner.env (subject "Stock Overflow: so-vm backup FAILED").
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
record() {  # exit code, message: last_result.txt for run/init; append restore_tests.log for restore-test (2026-12-09, M12-04)
    install -d -m 700 "$STATE_DIR"
    case "${command_str:-}" in
        run|init)
            printf '%s exit %s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$1" "$2" > "$STATE_DIR/last_result.txt"
            ;;
        restore-test)
            printf '%s exit %s %s %s snapshot %s\n' \
                "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$1" "${restore_mode_str:-unknown}" "$2" "${restore_snap_str:-unknown}" \
                >> "$STATE_DIR/restore_tests.log"
            ;;
    esac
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
get_latest_snapshot_short_id() {
    restic_run snapshots latest --json 2>/dev/null | python3 -I -c 'import json, sys
try:
    snaps = json.load(sys.stdin)
except ValueError:
    snaps = []
if isinstance(snaps, list) and snaps:
    s = snaps[-1]
    print(s.get("short_id") or (s.get("id") or "")[:8] or "unknown")
else:
    print("unknown")' 2>/dev/null || echo unknown
}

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
        restore_snap_str="unknown"
        if [ "${2:-}" = "--records" ]; then
            restore_mode_str="records"
            [ -s "$CONFIG_DIR/records.txt" ] || die "$CONFIG_DIR/records.txt is missing or empty (vm/backup/install_backup.sh)"
            mapfile -t RECORD_LIST < <(grep -v '^\s*#' "$CONFIG_DIR/records.txt" | grep -v '^\s*$')
            [ "${#RECORD_LIST[@]}" -gt 0 ] || die "records.txt lists nothing"
            for rec_path_str in "${RECORD_LIST[@]}"; do
                [ -e "$rec_path_str" ] || die "record path not found live: $rec_path_str"
            done
            restore_snap_str="$(get_latest_snapshot_short_id)"
            test_dir="$(mktemp -d /var/tmp/so_restore_test.XXXXXX)"; chmod 700 "$test_dir"
            trap 'rm -rf -- "$test_dir"' EXIT
            mapfile -t match_list < <(restic_run ls latest --json 2>/dev/null \
                | python3 -I -c 'import json, sys
rec_list = [p.rstrip("/") or "/" for p in sys.argv[1:]]
matched = {i: [] for i in range(len(rec_list))}
for line in sys.stdin:
    try: node = json.loads(line)
    except ValueError: continue
    if node.get("type") != "file" or not node.get("path"): continue
    p = node["path"]
    for i, r in enumerate(rec_list):
        if p == r or p.startswith(r + "/"):
            matched[i].append(p)
for i in range(len(rec_list)):
    for p in matched[i]:
        print(f"{i}\t{p}")' "${RECORD_LIST[@]}")
            declare -a rec_counts
            for ((i = 0; i < ${#RECORD_LIST[@]}; i++)); do rec_counts[$i]=0; done
            for entry_str in "${match_list[@]}"; do
                idx_str="${entry_str%%$'\t'*}"
                rec_counts[$idx_str]=$((rec_counts[$idx_str] + 1))
            done
            for ((i = 0; i < ${#RECORD_LIST[@]}; i++)); do
                if [ "${rec_counts[$i]}" -eq 0 ]; then
                    rec_path_str="${RECORD_LIST[$i]}"
                    if [ -f "$rec_path_str" ] || [ -n "$(find "$rec_path_str" -type f -print -quit 2>/dev/null)" ]; then
                        die "record path has files live but none in the latest snapshot: $rec_path_str"
                    fi
                fi
            done
            include_list=()
            for rec_path_str in "${RECORD_LIST[@]}"; do include_list+=(--include "$rec_path_str"); done
            restic_run restore latest --target "$test_dir" "${include_list[@]}" >/dev/null || die "restic restore failed"
            tot_files_int=0; tot_same_int=0; tot_grown_int=0; tot_changed_int=0; tot_gone_int=0; tot_missing_int=0
            for ((i = 0; i < ${#RECORD_LIST[@]}; i++)); do
                if [ "${rec_counts[$i]}" -eq 0 ]; then
                    echo "  ${RECORD_LIST[$i]}: 0 files (empty)"
                    continue
                fi
                p_same=0; p_grown=0; p_changed=0; p_gone=0; p_missing=0
                for entry_str in "${match_list[@]}"; do
                    [ "${entry_str%%$'\t'*}" = "$i" ] || continue
                    file_path_str="${entry_str#*$'\t'}"
                    tot_files_int=$((tot_files_int + 1))
                    if [ ! -f "$test_dir$file_path_str" ]; then
                        p_missing=$((p_missing + 1))
                    elif [ ! -f "$file_path_str" ]; then
                        p_gone=$((p_gone + 1))
                    elif cmp -s "$test_dir$file_path_str" "$file_path_str"; then
                        p_same=$((p_same + 1))
                    else
                        restored_size_int="$(stat -c %s "$test_dir$file_path_str")"
                        live_size_int="$(stat -c %s "$file_path_str")"
                        if [ "$live_size_int" -gt "$restored_size_int" ] && { [ "$restored_size_int" -eq 0 ] || cmp -s -n "$restored_size_int" "$test_dir$file_path_str" "$file_path_str"; }; then
                            p_grown=$((p_grown + 1))
                        else
                            p_changed=$((p_changed + 1))
                        fi
                    fi
                done
                echo "  ${RECORD_LIST[$i]}: $p_same identical, $p_grown grown, $p_changed changed, $p_gone gone, $p_missing not restored"
                tot_same_int=$((tot_same_int + p_same))
                tot_grown_int=$((tot_grown_int + p_grown))
                tot_changed_int=$((tot_changed_int + p_changed))
                tot_gone_int=$((tot_gone_int + p_gone))
                tot_missing_int=$((tot_missing_int + p_missing))
            done
            summary_str="$tot_files_int files: $tot_same_int identical, $tot_grown_int grown, $tot_changed_int changed, $tot_gone_int gone, $tot_missing_int not restored"
            echo "restore test (records): $summary_str"
            [ "$tot_missing_int" -eq 0 ] || die "$summary_str"
            record 0 "$summary_str"
        else
            count_int="${2:-30}"
            restore_mode_str="random $count_int"
            [[ "$count_int" =~ ^[0-9]+$ ]] && [ "$count_int" -gt 0 ] || die "restore-test takes --records or a positive count"
            restore_snap_str="$(get_latest_snapshot_short_id)"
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
            summary_str="${#pick_list[@]} files: $same_int identical, $changed_int changed or gone, $missing_int not restored"
            echo "restore test: ${#pick_list[@]} files: $same_int identical, $changed_int changed or gone since the snapshot, $missing_int not restored"
            [ "$missing_int" -eq 0 ] || die "$summary_str"
            record 0 "$summary_str"
        fi
        ;;
    *)
        echo "usage: so-backup run | init | snapshots | restore-test [--records | n]" >&2; exit 3
        ;;
esac
