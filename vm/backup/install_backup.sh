#!/usr/bin/env bash
# vm/backup/install_backup.sh (2026-11-29): install the nightly NAS backup of so-vm (vm/backup/so-backup.sh). Run with
# sudo from nico's clone; without --apply it only prints the plan (a dry run). It does not touch the judge (no service
# stop, no data change) and can be run again: it keeps an existing key, password and host key.
#
#   sudo bash vm/backup/install_backup.sh --repository sftp:USER@NAS:/mnt/POOL/DATASET/restic_vm [--apply]
#   sudo bash vm/backup/install_backup.sh --ci --apply      (the linux-setup CI job: a made-up repository, no NAS)
#
# In order:
#   1. checks: root, Ubuntu 26.04, the argument (sftp:<user>@<host>:<absolute path>; the host is a tailnet name or
#      address, never written into this repository);
#   2. restic $RESTIC_VERSION (vm/versions.env) from its GitHub release, checked against RESTIC_SHA256, into
#      /opt/so/restic/<version>/restic (root, 0755), /opt/so/restic/current pointing to it;
#   3. /etc/so/backup (root 0700): repository.txt; password (32 random bytes, base64, made once); id_ed25519 (made once,
#      no passphrase); known_hosts (the NAS's host key, read once with ssh-keyscan: compare its fingerprint with the one
#      nicodesktop pinned, `ssh-keygen -lf C:\ProgramData\so_backup\known_hosts`); sources.txt, excludes.txt and
#      records.txt from vm/backup/ (replaced on every run);
#   4. /usr/local/lib/so/so-backup, so-backup.service and so-backup.timer (installed; the timer is NOT enabled here:
#      enable it after `so-backup init` and a first run, see vm/README.md).
# It prints the public key for the NAS account (TrueNAS: Credentials > Users > the SFTP user > Authorized Keys).
set -euo pipefail
umask 022

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
VM_DIR="$REPO_DIR/vm"
# shellcheck source=vm/versions.env
. "$VM_DIR/versions.env"
CONFIG_DIR=/etc/so/backup
RESTIC_DIR="/opt/so/restic/$RESTIC_VERSION"
CI_MODE=0
APPLY=0
REPOSITORY=""
while [ $# -gt 0 ]; do
    case "$1" in
        --repository) REPOSITORY="${2:-}"; shift ;;
        --apply) APPLY=1 ;;
        --ci) CI_MODE=1 ;;
        *) echo "unknown argument: $1" >&2; exit 3 ;;
    esac
    shift
done
die() { printf 'STOP: %s\n' "$*" >&2; exit 1; }
info() { printf '    %s\n' "$*"; }

# 1. CHECKS
[ "$(id -u)" -eq 0 ] || die "run with sudo"
. /etc/os-release
[ "${ID:-}" = "ubuntu" ] && [ "${VERSION_ID:-}" = "26.04" ] || die "Ubuntu 26.04 expected, found ${PRETTY_NAME:-unknown}"
if [ "$CI_MODE" -eq 1 ]; then
    REPOSITORY="sftp:ci@nas.invalid:/srv/restic_ci"
elif [ "$(hostname)" != "so-vm" ]; then
    die "this is $(hostname), not so-vm"
fi
[[ "$REPOSITORY" =~ ^sftp:([^@/[:space:]]+)@([^:[:space:]]+):(/[^[:space:]]+)$ ]] \
    || die "--repository must be sftp:<user>@<host>:<absolute path>"
NAS_HOST="${BASH_REMATCH[2]}"
if ! command -v bzip2 >/dev/null; then  # missing from the minimal server image (found 2026-11-29)
    if [ "$APPLY" -eq 1 ]; then DEBIAN_FRONTEND=noninteractive apt-get install -y -qq bzip2 >/dev/null || die "apt-get install bzip2 failed"
    else info "bzip2 is missing: --apply installs it (apt)"; fi
fi
for command_str in ssh-keygen ssh-keyscan systemctl shuf python3; do
    command -v "$command_str" >/dev/null || die "$command_str is missing"
done
echo "Plan:"
info "restic $RESTIC_VERSION -> $RESTIC_DIR/restic (sha256 $RESTIC_SHA256)"
info "settings in $CONFIG_DIR (root 0700): repository $REPOSITORY"
info "sources: $(grep -v '^\s*#' "$VM_DIR/backup/sources.txt" | grep -v '^\s*$' | paste -sd' ' -)"
info "excludes: $(grep -v '^\s*#' "$VM_DIR/backup/excludes.txt" | grep -v '^\s*$' | paste -sd' ' -)"
info "records: $(grep -v '^\s*#' "$VM_DIR/backup/records.txt" | grep -v '^\s*$' | paste -sd' ' -)"
info "/usr/local/lib/so/so-backup, so-backup.service, so-backup.timer (timer not enabled)"
if [ "$APPLY" -eq 0 ]; then echo; echo "[DRY RUN] Nothing changed. Run again with --apply."; exit 0; fi

# 2. RESTIC, PINNED
if [ ! -x "$RESTIC_DIR/restic" ]; then
    tmp_dir="$(mktemp -d)"
    curl -fsSL -o "$tmp_dir/restic.bz2" "https://github.com/restic/restic/releases/download/v$RESTIC_VERSION/restic_${RESTIC_VERSION}_linux_amd64.bz2"
    echo "$RESTIC_SHA256  $tmp_dir/restic.bz2" | sha256sum -c --quiet - || die "restic download: hash mismatch"
    bzip2 -dc "$tmp_dir/restic.bz2" > "$tmp_dir/restic"
    install -d -m 755 -o root -g root "$RESTIC_DIR"
    install -m 755 -o root -g root "$tmp_dir/restic" "$RESTIC_DIR/restic"
    rm -rf -- "${tmp_dir:?}"
fi
ln -sfn "$RESTIC_DIR" /opt/so/restic/current
"$RESTIC_DIR/restic" version | grep -q "restic $RESTIC_VERSION " || die "restic at $RESTIC_DIR is not $RESTIC_VERSION"
info "$("$RESTIC_DIR/restic" version)"

# 3. SETTINGS (KEY, PASSWORD AND HOST KEY MADE ONCE AND KEPT)
install -d -m 700 -o root -g root "$CONFIG_DIR"
printf '%s\n' "$REPOSITORY" > "$CONFIG_DIR/repository.txt"
if [ ! -s "$CONFIG_DIR/password" ]; then
    ( umask 077; python3 -I -c 'import base64, secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())' > "$CONFIG_DIR/password" )
    info "repository password made: copy it into the password manager (sudo cat $CONFIG_DIR/password); without it the backup cannot be read"
fi
if [ ! -s "$CONFIG_DIR/id_ed25519" ]; then
    ssh-keygen -q -t ed25519 -N '' -C "so-vm backup" -f "$CONFIG_DIR/id_ed25519"
fi
if [ "$CI_MODE" -eq 0 ] && [ ! -s "$CONFIG_DIR/known_hosts" ]; then
    keyscan_str="$(ssh-keyscan -T 15 -t ed25519 "$NAS_HOST" 2>/dev/null || true)"
    [ -n "$keyscan_str" ] || die "ssh-keyscan reached no ed25519 host key at $NAS_HOST (tailnet grant so-vm -> NAS:22?)"
    printf '%s\n' "$keyscan_str" > "$CONFIG_DIR/known_hosts.new"
    info "NAS host key: $(ssh-keygen -lf "$CONFIG_DIR/known_hosts.new" | awk '{print $2}')"
    info "compare it with nicodesktop's pin: ssh-keygen -lf C:\\ProgramData\\so_backup\\known_hosts (elevated)"
    mv "$CONFIG_DIR/known_hosts.new" "$CONFIG_DIR/known_hosts"
elif [ "$CI_MODE" -eq 1 ] && [ ! -s "$CONFIG_DIR/known_hosts" ]; then
    printf 'nas.invalid %s\n' "$(cut -d' ' -f1-2 /etc/ssh/ssh_host_ed25519_key.pub)" > "$CONFIG_DIR/known_hosts"
fi
install -m 600 -o root -g root "$VM_DIR/backup/sources.txt" "$CONFIG_DIR/sources.txt"
install -m 600 -o root -g root "$VM_DIR/backup/excludes.txt" "$CONFIG_DIR/excludes.txt"
install -m 600 -o root -g root "$VM_DIR/backup/records.txt" "$CONFIG_DIR/records.txt"
chown -R root:root "$CONFIG_DIR"; chmod 600 "$CONFIG_DIR"/*; chmod 644 "$CONFIG_DIR/id_ed25519.pub"

# 4. THE SCRIPT AND THE UNITS
install -d -m 755 -o root -g root /usr/local/lib/so
install -m 755 -o root -g root "$VM_DIR/backup/so-backup.sh" /usr/local/lib/so/so-backup
install -m 644 -o root -g root "$VM_DIR/systemd/so-backup.service" /etc/systemd/system/so-backup.service
install -m 644 -o root -g root "$VM_DIR/systemd/so-backup.timer" /etc/systemd/system/so-backup.timer
systemctl daemon-reload
systemd-analyze verify /etc/systemd/system/so-backup.service /etc/systemd/system/so-backup.timer \
    || die "systemd-analyze rejected the units"
info "installed; timer $(systemctl is-enabled so-backup.timer 2>/dev/null || true)"
# Record the commit that installed the backup (2026-12-09, audit M10-08 follow-up; outside /etc/so/backup so nico reads it)
backup_commit_str="$(git -c safe.directory="$REPO_DIR" -C "$REPO_DIR" rev-parse HEAD 2>/dev/null || echo unknown)"
if [[ "$backup_commit_str" =~ ^[0-9a-f]{40}$ ]]; then
    backup_status_str="$(git -c safe.directory="$REPO_DIR" -C "$REPO_DIR" status --porcelain -- vm/backup 'vm/systemd/so-backup.*' 2>/dev/null || echo unknown)"
    if [ "$backup_status_str" = "unknown" ]; then
        backup_dirty_str="unknown"
    elif [ -n "$backup_status_str" ]; then
        backup_dirty_str="yes"
    else
        backup_dirty_str="no"
    fi
    backup_utc_str="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    install -d -m 755 -o root -g root /etc/so
    printf 'commit=%s\ndirty=%s\nutc=%s\n' "$backup_commit_str" "$backup_dirty_str" "$backup_utc_str" > /etc/so/backup_install_commit.txt.new
    chown root:root /etc/so/backup_install_commit.txt.new && chmod 644 /etc/so/backup_install_commit.txt.new
    mv /etc/so/backup_install_commit.txt.new /etc/so/backup_install_commit.txt
    info "recorded backup install commit $backup_commit_str (dirty=$backup_dirty_str) in /etc/so/backup_install_commit.txt"
else
    info "could not read git HEAD in $REPO_DIR ($backup_commit_str); /etc/so/backup_install_commit.txt not written"
fi
echo
echo "Public key for the NAS SFTP account (TrueNAS: Credentials > Users > the SFTP user > Authorized Keys, add a line):"
cat "$CONFIG_DIR/id_ed25519.pub"
echo "fingerprint $(ssh-keygen -lf "$CONFIG_DIR/id_ed25519.pub" | awk '{print $2}')"
