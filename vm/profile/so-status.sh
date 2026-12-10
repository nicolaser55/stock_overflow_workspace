# /etc/profile.d/so-status.sh (vm/profile/so-status.sh, 2026-12-10): login notice for nico's interactive shells.
# Prints confirmed alerts from /var/lib/so_watch/alerts.txt when non-empty, and warns if status.json is missing or
# older than 60 minutes. Silent otherwise; never fails, never exits the shell, leaves no variable behind.
case $- in
    *i*)
        if [ "$(id -un 2>/dev/null)" = "nico" ]; then
            if [ -s /var/lib/so_watch/alerts.txt ]; then
                cat /var/lib/so_watch/alerts.txt 2>/dev/null || true
            fi
            if [ ! -f /var/lib/so_watch/status.json ] \
                || [ -n "$(find /var/lib/so_watch/status.json -maxdepth 0 -mmin +60 2>/dev/null)" ]; then
                printf '%s\n' 'so-vm: the watcher has not run for over an hour'
            fi
        fi
        ;;
esac
