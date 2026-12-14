# Runbooks: what to do when something breaks

Each entry says what you see, what to check and how to fix it. Labels: **[VM]** = bash on so-vm as nico;
**[D]** = normal PowerShell on nicodesktop; **[A]** = administrator PowerShell on nicodesktop; **[L]** = the laptop.

## 1. The first five minutes

**[VM]** This prints the whole state on one screen: the watcher's alerts, STOP, the queue, the commits.

```bash
cd ~/workspace && python3 -I vm/so_status.py
```

If `ssh so-vm` itself fails, go to 2.6. If nothing should start while you look, set STOP (a running job finishes):

```bash
touch /srv/so/data/control/STOP
```

**What to paste into a Claude chat.** Safe: the output of `so_status.py`, of the checks below, and CI logs.
**Never: a result e-mail, a run log, a report, a grade, or a file from `queue/failed/`.** They hold results.

**Three things never to do:** restore a VM snapshot to fix something (it rolls the trial log back too); restart or stop
`nftables` (it deletes Tailscale's rules); delete or edit a file under `store04_experiments` by hand.

The watcher's alert names, and the entry for each:

| Alert | Entry | Alert | Entry |
|---|---|---|---|
| `runner`, `runner_restarts`, `heartbeat` | 2.14 | `host_status` | 2.12 |
| `waiting` | 2.4 | `update_pause` | 4.1 |
| `services`, `mail_queue`, `outbox` | 2.15 | `token` | 4.2 |
| `backup` | 2.10 | `clock` | 2.5 |
| `restore_test` | 3.1 | `memory`, `disk` | 2.16 |

The watcher cannot report that so-vm itself is off. Silence is not proof that all is well.

## 2. Failures

### 2.1 A job failed

**See:** an e-mail that a run failed. **Check [VM]:** the newest status file (numbers already removed), and whether the
machine ran out of memory.

```bash
cat "$(ls -t /srv/so/data/store04_experiments/visible/status/*.json | head -1)"
sudo journalctl -k --since -3days | grep -ciE 'out of memory|oom-kill'
```

| Cause | Fix |
|---|---|
| The machine: power loss, "gave up" after a third interruption | Retry, below. It resumes the same run with the same code |
| The second command counts more than 0: out of memory | Do not retry before thinking: the same design needs the same memory. The heaviest one known, exp01, fits in 48 GB with little to spare |
| `"rejected"` | The job never ran. Fix what the reason says and queue it again |
| The design's own error | A retry gives the same error. The fix is a pull request, and a new version unless it failed before its first trial row |
| A rerun for an equivalence check | Follow its `RULE_` document, not this page |

```bash
read -r -p "job id: " JOB && cd ~/workspace && SO_DATA_PATH=/srv/so/data /opt/so/venvs/main/bin/python -I scripts/run_queue.py retry "$JOB"
```

### 2.2 A job seems stuck

**See:** `running=1` for hours. Most designs take under an hour; exp01 takes 10 to 14 hours; every job is killed at 48
hours. The heartbeat only shows that the runner lives. **Check [VM]:** is it using the processor?

```bash
ps -u so_runner -o pid,stat,etime,pcpu,comm --sort=-pcpu | head -6
```

**Fix:** processor busy: wait. Processor at zero on two checks an hour apart: restart the runner. The job then resumes;
the third interruption files it as failed.

```bash
sudo systemctl restart so-queue-runner.service
```

### 2.3 A deploy stopped halfway

**See:** `so_deploy.py` ended with STOP, CANCELLED or INTERRUPTED. STOP is still set, so nothing can start wrongly.
**Fix [VM]:** check that the commit printed here is the one you merged, then run the deploy again. It is safe to repeat.

```bash
cd ~/workspace && git switch main && git pull --ff-only && git rev-parse HEAD
```
```bash
cd ~/workspace && python3 -I vm/so_deploy.py --expect-commit "$(git rev-parse HEAD)"
```

| Message | Meaning |
|---|---|
| `a job is running` / `runner.lock is locked` | Wait for the job, or 90 seconds, and repeat |
| `origin/main is ..., you expected ...` | Something else was merged. Look before deploying it |
| `the runner clone has changes to tracked files` | Should never happen. Stop and ask: do not reset it |
| `the watch did not log` | Go to 2.14 |
| A question for 8 characters | The **judge hash** changes. Type its first 8 characters, not the commit's. Anything else cancels |

### 2.4 Jobs wait and nothing runs

**See:** `pending` above 0, `running=0`. **Cause:** usually STOP, which every deploy leaves set. If STOP is not set:
2.12 or 2.14. **Fix [VM]:** when no deploy and no setup is under way:

```bash
rm /srv/so/data/control/STOP
```

**"jobs wait (the count of designs tried fell)" by e-mail:** the trial log holds fewer designs than an earlier run
counted, or the run index cannot be read. Set STOP and bring it to a chat. Never edit the trial log or the run index by
hand. A job that failed for the same reason says so in its failure e-mail.

### 2.5 The clock is wrong

**See:** odd times; jobs refused as "host status" ahead or stale. so-vm pauses while nicodesktop sleeps. The clock
corrects itself within minutes. **Check and fix [VM]:**

```bash
timedatectl | grep synchronized
```
```bash
touch /srv/so/data/control/STOP && sudo chronyc makestep && timedatectl | grep synchronized
```

### 2.6 so-vm does not answer

**Check [D]**, in a normal window (an administrator window does not see the VM):

```powershell
& "C:\Program Files\Oracle\VirtualBox\VBoxManage.exe" list runningvms
& "C:\Program Files\Oracle\VirtualBox\VBoxManage.exe" showvminfo so-vm --machinereadable | Select-String '^VMState=|^memory='
```

| You see | Fix |
|---|---|
| Not in the list, `poweroff` or `aborted` | `Start-ScheduledTask -TaskName "SO VM start"`, wait 2 minutes |
| `livesnapshotting` | A live snapshot hung. Press Ctrl+C in its window. Take snapshots only with the VM off |
| Running, SSH times out | VirtualBox Manager, `so-vm`, Show; log in as nico. `tailscale status`. If Tailscale's rules are gone: `sudo systemctl reload nftables && sudo systemctl restart tailscaled` |
| Running, `Permission denied (publickey)` | The network is fine: wrong key or account |
| `ssh so-vm` refused from inside so-vm | You are already there: run the command without `ssh` (gotcha #144) |
| `memory=` is not 49152 | A snapshot was restored. VM off, then `& "C:\Program Files\Oracle\VirtualBox\VBoxManage.exe" modifyvm so-vm --memory 49152` |

**To stop it on purpose:** STOP set, no job running, then
`powershell -NoProfile -ExecutionPolicy Bypass -File C:\Scripts\so-vm-stop.ps1`. It never forces the power off.

### 2.7 The raw share does not mount

**Check [VM]:** `sudo /usr/local/lib/so/so-raw status`

| Cause | Fix |
|---|---|
| nicodesktop asleep or off Tailscale | Wake it, mount again |
| "credentials" missing or refused | `sudo /usr/local/lib/so/so-raw set-credentials` (password manager) |
| "not an empty folder" | Files were left in the mount point. Look before moving anything |
| `check` fails on an ingest lock or journal | An ingest is running or was cut on nicodesktop. Finish it there first |
| The setup or a permission script stops because it is mounted | `sudo /usr/local/lib/so/so-raw umount` |

### 2.8 "Package differs from the lock", or "another queue runner holds"

**The package lock. Check [VM]:**

```bash
cd ~/workspace && /opt/so/venvs/main/bin/python -I scripts/check_environment.py
```

**Fix:** rerun the setup (4.3); it reinstalls from the lock. Never `pip install` by hand: every package change is a
pull request and a judge change.

**"another queue runner holds runner.lock":** a second runner is really running (since 2026-12-09 the lock is
released when its process dies, so the file itself is harmless and stays). Find it and ask before stopping it:

```bash
ps -u so_runner -o pid,etime,args | grep '[r]un_queue' | cut -c1-120
```

### 2.9 CI is red

Three checks are required: `tests`, `linux-setup`, `protected-paths`. Nothing merges past a red one; do not bypass it.
The deployed judge is untouched until a deploy, so a red `main` is not urgent. **Check [D]**, from the clone:

```powershell
gh run list --limit 5
gh run view "$((gh run list --status failure --limit 1 --json databaseId | ConvertFrom-Json).databaseId)" --log-failed | Select-Object -Last 60
```

| Cause | Fix |
|---|---|
| `test_frozen_helpers` | A helper that designs already use was changed. Undo it and write a new module (gotcha #153) |
| `CODEOWNERS misses` | A line added to `protected_paths.txt` is missing in `.github/CODEOWNERS` |
| `--closure` names a file | Protected code now reaches an unprotected file: protect it, or do not import it |
| A download failed in `linux-setup` | Re-run the job on GitHub |
| A required check never starts | A CI job was renamed or removed: change GitHub's required checks in the same step (gotcha #132) |
| Broken after a merge | A pull request that fixes or reverts it |

### 2.10 The backup failed

**Check [VM]:**

```bash
sudo cat /var/lib/so_backup/last_result.txt
sudo /usr/local/lib/so/so-backup snapshots | tail -4
```

| You see | Fix |
|---|---|
| `source not found` | A listed folder is gone. If on purpose, remove its line from `/etc/so/backup/sources.txt` **and** `vm/backup/sources.txt` |
| `snapshots` fails too | The NAS is off or unreachable. Wake it |
| `unable to create lock` / `already locked` | An interrupted run left a lock. With no backup running: the restic window of 3.2, then `r unlock` |
| `restic check failed` | The copy may be damaged. Stop, do not prune, ask |
| Nothing for over 36 hours | so-vm was off at 03:40, or `systemctl is-enabled so-backup.timer` says no |

Then run it again (it returns when the backup ends): `sudo systemctl start so-backup.service`

### 2.11 A file or the records are lost

Section 3.

### 2.12 The host status is stale

**See:** `the host status is stale`; no job starts. nicodesktop sends its Windows Update facts every 5 minutes; after
15 minutes without them the judge refuses to start anything. **Check [A]:**

```powershell
Get-Content C:\ProgramData\so_vm_status\last_result.txt
```

| You see | Fix |
|---|---|
| `exit 0` and a recent time | The feed works: check the clock (2.5) |
| An old time | The task `SO VM status` does not run: Task Scheduler |
| `Connection timed out` | so-vm is off: 2.6 |
| `UNPROTECTED PRIVATE KEY FILE` | The folder was opened in Explorer, which adds you to it. `icacls C:\ProgramData\so_vm_status /remove:g "NICODESKTOP\nico"`. Read such folders only from this window |
| `Permission denied (publickey)` | The key is not installed on so-vm: `setup_vm.sh --status-key` |
| `refused:` | so-vm rejected the content: `sudo journalctl -t so-host-status` on so-vm |

### 2.13 An agent is stuck, refused or cut off

Nothing is lost when a session ends: the work is files in the agent's folder.

| Case | Do |
|---|---|
| A path, host or tool is refused | That is the wall, working. Never open it to unblock a session. Bring the question to a chat |
| Usage limit reached | Wait for the reset (claude.ai, Settings, Usage). Then resume, below |
| It loops or hangs | Esc. If that does not help, Ctrl+C twice. Resume or start fresh |
| It must stop now | Set STOP: every agent checks it before each step |
| It asks about the plan | If the answer changes a rule or a candidate, it is a new plan, approved again with `vm/so_plan.py`. **Never answer with a result** |
| The planner lacks a file | Refresh its brief (`vm/README.md`). It must not get the repository |

Resume **[L]**: `ssh so-vm-agent`, then `cd ~/agent_workspace && git status --short && claude --continue`.
The planner: `ssh -t so-vm "sudo -iu so_planner"`, then `cd ~/planner && claude --continue`.
If the session is confused, type `claude` alone and name the approved plan.

### 2.14 The runner is down

**Check [VM]:**

```bash
systemctl show so-queue-runner.service -p ActiveState -p SubState -p NRestarts -p Result -p ExecMainStatus
```

**Fix:** `sudo systemctl start so-queue-runner.service`. An alert during a setup rerun is expected (the setup stops the
runner) and clears by itself. If it restarts every 30 seconds, set STOP and read the reason yourself:
`sudo journalctl -u so-queue-runner.service -n 20 --no-pager`. The usual suspects: the last deploy (undo it with a
revert pull request and a deploy), a second runner (2.8), a full disk (2.16).

### 2.15 E-mail or a proxy is down

**Check [VM]:**

```bash
systemctl is-active postfix so-proxy@planner so-proxy@git so-proxy@agent
sudo postqueue -p | tail -1
ls /srv/so/data/store04_experiments/queue/outbox | wc -l
```

Restart what is not active, for example `sudo systemctl restart postfix`. Mail waiting: `sudo postqueue -f`. If Gmail
refuses the login, its app password changed: make a new one, put it in `/etc/postfix/sasl_passwd` with `sudo nano`,
then `sudo postmap /etc/postfix/sasl_passwd && sudo systemctl restart postfix`. A file in the outbox is a result mail
that was never sent: read it there.

### 2.16 Memory or disk is nearly full

Memory: a heavy job is the likely cause; let it finish, see 2.1. Disk **[VM]**:
`sudo du -xh --max-depth=2 /srv /var /home | sort -h | tail -12`. Leftovers safe to remove are old `/var/tmp/so_restore*`
folders. Do not free space inside `/srv/so/data`.

## 3. Backup and restore

What is saved: every night at 03:40 to the NAS, the whole of `/srv/so/data` (the research records and the development
view), the run history, the holdout folder, `/etc/so` without the secrets, the planner's folder and the approved
plans (`vm/backup/sources.txt`). Kept: 14 daily, 8 weekly, 24 monthly, 10 yearly. nicodesktop saves the raw data
itself. Both copies are on one NAS in one place.

### 3.1 Prove that the records can be restored (every quarter)

**[VM]** Needs `0 not restored`:

```bash
sudo /usr/local/lib/so/so-backup restore-test --records
```

### 3.2 Get a file back

*Written 2026-12-10 from the backup script; not yet tried.* Set STOP first. Nothing here overwrites a live file.
**[VM]** Open a root window and paste:

```bash
sudo -i
```
```bash
B=/etc/so/backup
export RESTIC_REPOSITORY="$(tr -d '\r\n' < $B/repository.txt)" RESTIC_PASSWORD_FILE=$B/password RESTIC_CACHE_DIR=/var/cache/so-backup
T="$(sed -E 's|^sftp:([^:]+):.*|\1|' $B/repository.txt)"
C="ssh -i $B/id_ed25519 -o UserKnownHostsFile=$B/known_hosts -o StrictHostKeyChecking=yes -o IdentitiesOnly=yes -o BatchMode=yes $T -s sftp"
r() { /opt/so/restic/current/restic -o "sftp.command=$C" "$@"; }
r snapshots
```

Choose a snapshot from **before** the damage (the latest may already hold it), then:

```bash
umask 077; D="$(mktemp -d /var/tmp/so_restore.XXXXXX)"; read -r -p "snapshot id: " S && read -r -p "full path of the file or folder: " P && r restore "$S" --target "$D" --include "$P" && echo "restored under $D"
```

Compare it with the live file before copying anything back, one file at a time. **Never put an older trial log over a
newer one:** its rows are the count of designs tried, and losing rows would make the judge too lenient. Type `exit`
when done, and delete the folder.

### 3.3 so-vm is lost

*Never rehearsed. Do it with Claude in a chat, one step at a time. Nicolas's estimate: about a day.*

**The secrets. All are in Nicolas's password manager unless marked:**

| Secret | Goes to |
|---|---|
| Backup repository password | `/etc/so/backup/password` |
| Backup SSH key | made new; its public half is added on the NAS, which needs the NAS admin login |
| The NAS's own login | the NAS web page |
| Agent's GitHub token | `/etc/so/git/agent_token` (`root:so_git`, 640); or make a new one (4.2) |
| Raw share password | `sudo /usr/local/lib/so/so-raw set-credentials` |
| Mail app password | the setup asks for it (`--relay-user`) |
| SSH keys of the laptop and nicodesktop | stay on those machines; the public halves go to so-vm |
| Host-status key | made new by its installer in `stock_overflow_infra/vm_status/` |
| Claude sign-ins (planner, coder) | sign in again |

**The order:**

1. **First, protect the backup:** it is now the only copy. Nothing may write to it until step 7 is done.
2. VirtualBox: a VM `so-vm` with the settings in lab document 42, section 2 (12 processors, 48 GB, 512 GB, NAT, no
   forwards). Ubuntu Server 26.04 minimized, account `nico`, host name `so-vm`.
3. Tailscale: remove the old `so-vm`, add the new one, key expiry off. **Its address changes:** correct it in the
   Tailscale policy and in nicodesktop's status task.
4. By hand, because the setup does not do them: the incoming firewall and the automatic updates (lab document 42,
   sections 3.2 and 4.2).
5. Clone this repository to `~/workspace` and run `vm/setup_vm.sh` (its header lists the arguments), then the token.
6. `vm/backup/install_backup.sh` with the old repository's address. **Replace the password it made with the saved one,
   authorise the new key on the NAS, and never run `so-backup init`.** Do not enable the timer. `so-backup snapshots`
   must list the old snapshots.
7. Restore into an empty folder (3.2), then put each tree in place. Account numbers may differ from the old machine, so
   owners must be set again: `vm/set_data_permissions.sh` for the data.
8. STOP set. The access check with 0 FAIL, a deploy, `vm/check_hashes.py` with the judge hash from section 5, then
   one known design run again and compared with `scripts/check_equivalence.py`.
9. Enable the backup timer, run `restore-test --records`, remove STOP.

**If nicodesktop is lost too:** its own backup on the NAS holds the raw data, and `stock_overflow_infra` the ingest.
**If the NAS is lost:** everything is still live; a new repository (`so-backup init`) is the one case for that command.

## 4. Routine jobs

### 4.1 Renew the Windows Update pause (about once a month)

nicodesktop: Settings, Windows Update, Pause updates, the latest date offered. The watcher warns 7 days before the end;
at 3 days the judge refuses jobs. If a restart is pending: STOP set, no job running, stop the VM (2.6), restart
Windows, pause again.

### 4.2 Renew the agent's GitHub token (every 90 days)

1. GitHub, signed in as the agent's account: a new **classic** token, scope `public_repo` only, 90 days.
2. **[VM]** Paste it at the prompt; it is not shown:
   ```bash
   read -r -s -p "token: " TOK && printf '%s' "$TOK" | sudo tee /etc/so/git/agent_token > /dev/null; unset TOK; sudo chown root:so_git /etc/so/git/agent_token; sudo chmod 640 /etc/so/git/agent_token
   ```
3. Change `AGENT_TOKEN_EXPIRY_DATE_STR` in `vm/so_status.py` by pull request, deploy, rerun the setup (4.3). Its access
   check tests the token's scope. Then delete the old token on GitHub.

### 4.3 Rerun the setup

When: a deploy prints `SETUP_RERUN_NEEDED=yes`. A deploy alone does not refresh the root-owned copies (the agents'
rules and formats, the watcher, firewall, units); only the setup does. STOP set, no job running, raw share not
mounted. **[VM]**

```bash
sudo systemctl stop so-queue-runner.service
sudo bash ~/workspace/vm/setup_vm.sh --agent-key ~/nicosls_sovm_agent.pub --mail-to "$(sudo grep '^SO_EMAIL_TO=' /etc/so/runner.env | cut -d= -f2)" < /dev/null > ~/setup_output.txt 2>&1
tail -3 ~/setup_output.txt
sudo systemctl start so-queue-runner.service
```

The last lines must say `0 FAIL`. Never pipe it through `tee` or `tail`: that once stopped it halfway (gotcha #151).

### 4.4 The rest

Refresh the data: `pipeline/README.md`. Approve a plan, refresh the brief, the raw share: `vm/README.md`.
VM snapshot: STOP set, no job, VM off (2.6), then take it; it is a rollback point on the same disk, not a backup.

## 5. Judge history

Which judge scored what. Add a row **when the judge hash changes**; the last row is the current judge. "Equivalent":
reruns of known designs gave the same numbers.

| Date | Deployed `main` | Judge hash, files | What changed | Check |
|---|---|---|---|---|
| 2026-11-24 | `a73cdb1` (#66) | `4e289c38`, 68 | Linux lock and update guard, for the move to so-vm | 11 designs equivalent to Windows |
| 2026-11-29 | `a73cdb1` | same | **so-vm becomes the judge** | exp15 equivalent |
| 2026-12-01 | `37e07693` (#73), `6a7bcb87` (#74) | `b0493690`, 67 | The equivalence tool enforces its rules; design seals ignore line endings | exp04, exp05 equivalent |
| 2026-12-02 | `a8ddcb5a` (#76) | `d2ea2bf5`, 67 | Reported-only additions to the reports | exp04, exp05 equivalent, declared change |
| 2026-12-09 | `26dd045f` (#98, #99) | `1ecaaeb9`, 67 | Fixes that change no score; Windows code removed | exp04, exp05 equivalent |
| 2026-12-09 | `aa1bd5f5` (#100) | `089b3b90`, 76 | Protect everything the judge reaches | exp04, exp05 equivalent |
| 2026-12-09 | `af8db904` (#103, #104) | `b9197a9b`, 76 | The lower tier computed; random-timing draws corrected; holdout rules; data checks | exp04, exp05 equivalent, declared change |
| 2026-12-10 | `a03a9bdb` (#105) | `bd329243`, 77 | The data pipeline as protected code | exp04, exp05 equivalent |
| 2026-12-10 | `89f1daa8` (#113) | `a7e4df41`, 77 | The count of designs tried may only grow; the plan checked before a first run | exp04, exp05 equivalent |
| 2026-12-13 | `bde5f725` (#122) | `0d179691`, 77 | The 10-year Treasury yield registered as `TREASURY_10Y` | exp04, exp05 equivalent |
| 2026-12-14 | `bde5f725` | same | **Data refresh**: steps 01-05 rebuilt in full with the current code, DGS10 in the view (manifest `80454d5b`) | exp04, exp05 equivalent but for the view manifest (note 1) |

Notes:
1. The refresh of 2026-12-14 (rule documents in the claude.ai project: `RULE_2026-12-13_refresh_full_rebuild.md`,
   `RULE_2026-12-14_refresh_c6_corrected.md`). The first exp04/exp05 check (runs `exp04_trend_exit_20261214140031903163`,
   `exp05_vol_scaled_exposure_20261214141830853633`) was **not accepted because of an error in the rule**, not in the data or
   the code: the rule expected a `DIFFERENT` line for `view_stamp_dict.built_ts`, which `scripts/check_equivalence.py`
   skips by design (keys ending in `_ts`). Those two runs are not baselines. The rule was corrected before any further check
   and the whole check run again; it passed. **Baselines for the next judge change:**
   `exp04_trend_exit_20261214164032721789`, `exp05_vol_scaled_exposure_20261214165727724597`.
2. exp01 is the only design that reads `TSIND`, `TSSEG`, `TSCTX` and `TSBAR`. It was **not rerun** after the rebuild
   (decided by Nicolas, 2026-12-13): a closed experiment, a long run, nothing builds on it. Its runs used the caches as they
   were before the rebuild, including the `TSSEG` files whose `prev_seg_delta_pct` an older builder did not round.
