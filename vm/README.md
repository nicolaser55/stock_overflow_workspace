# vm/: setting up so-vm (the Linux VM on nicodesktop)

Step 3 of `claude/DESIGN_2026-11-18_linux_vm.md` (project docs), with the decisions of 2026-11-19. Every file here is
protected (`protected_paths.txt`: `vm/**`) and kept with LF line endings (`vm/.gitattributes`). Nothing here is part of
the judge hash (`so/runner/judge_identity.py` hashes protected `.py` files under `so/` and `scripts/`,
`records/legacy/*.csv`, and the three lock files only).

| File | Installed as | Purpose |
|---|---|---|
| `setup_vm.sh` | (run from a clone) | Idempotent setup: accounts, folders and ACLs, sshd, Python, proxies, mail relay, egress rules, git, Claude Code, runner service. Ends with the check |
| `check_vm_access.sh` | (run from a clone) | Every account tries every path, port and host; exits 1 on any FAIL |
| `data_acl.conf`, `data_acl.sh` | (sourced) | Owners, modes and ACLs of the data folders and of everything below them; one table for the setup, the permission step and its check |
| `set_data_permissions.sh` | (run from a clone) | After a data copy (step 4, and the store04 copy at the switch): applies `data_acl.conf` to every item, checks it, tries the accounts' access |
| `check_data_permissions.py` | (run from a clone) | Owner, group, mode bits and ACL of every item under the data folders against `data_acl.conf` (metadata only) |
| `data_manifest.py` | (run from a clone, Windows and VM) | SHA-256 manifests of the data trees (`scan`, `make`, `compare`), standard library only |
| `check_hashes.py` | (run from a clone, Windows and VM) | Step 5: judge hash (`--expect-judge` is required: the first 8 characters the deploy printed; M3-02, 2026-12-09), design folder and helper hashes against the trial log and `registered_versions.csv`, reset marker; same output on both systems |
| `versions.env` | | Pinned versions and hashes: uv, CPython 3.12.0, Claude Code (2.1.331 since 2026-12-02), the agent's git identity |
| `nftables/so_egress.nft` | `/etc/nftables.d/so_egress.nft` | Outbound rules per account (table `inet so_egress`); reload, never restart |
| `ssh/00-so-hardening.conf`, `ssh/99-so-agent.conf` | `/etc/ssh/sshd_config.d/` | Key-only sshd for nico, so_agent and so_host; so_agent may only forward to the VM's loopback (Cursor Remote-SSH) |
| `ssh/98-so-host.conf`, `host_status_receive.py` | `/etc/ssh/sshd_config.d/`, `/usr/local/lib/so/so-host-status` | The host status feed (2026-11-23): so_host's key (`/etc/so/ssh/so_host_authorized_keys`, root-owned, `from=` nicodesktop, `restrict`) may only run the receiver, which checks one JSON object and writes `/srv/so/data/control/host_status/host_status.json` for the update guard |
| `proxy/*.conf`, `proxy/*.allow`, `systemd/so-proxy@.service` | `/etc/so/proxy/`, `/etc/systemd/system/` | tinyproxy allow-lists: planner (four Anthropic hosts, 3129), git (GitHub, 3130), agent (3131; 2026-12-02: `api.anthropic.com` and `platform.claude.com` only; the sign-in hosts `claude.ai` and `claude.com` are added back by hand only for a new sign-in) |
| `apparmor/tinyproxy.local` | `/etc/apparmor.d/local/tinyproxy` | Lets Ubuntu's AppArmor profile for tinyproxy read the two proxies' config and allow-list files |
| `postfix/main.cf` | `/etc/postfix/main.cf` | Local mail relay: loopback only, one recipient, relays to Gmail with the mailbot login |
| `so_git_helper.py`, `sudoers/so-git-helper` | `/usr/local/lib/so/so-git-helper`, `/etc/sudoers.d/` | The agent's only way to GitHub: `so-git fetch-main`, `so-git push agent/<name>`, `so-git pr agent/<name> "<title>"` |
| `claude/managed-settings.json` | `/etc/claude-code/managed-settings.json` | What both agents' Claude Code share (one file per machine): no web tools and no web-capable helpers (`web-fetch`, `claude-code-guide`), no connectors or MCP servers, no bypass mode, the allowed models, no updates, no auto memory, `claudeMdExcludes` for `**/CLAUDE.local.md`, `/home/so_agent/CLAUDE.md`, and `/home/so_agent/agent_workspace/.claude/CLAUDE.md` (M10-05, 2026-12-09) |
| `claude/managed-CLAUDE.md` | `/etc/claude-code/CLAUDE.md` | The rules both agents read first (2026-12-02): kill switch, a refusal is a boundary (no workaround, no suggested command), no broker or money, no result numbers, no private notes |
| `claude/planner-CLAUDE.md`, `claude/agent-CLAUDE.md` (and `docs/agents/FILE_FORMATS.md`) | `/home/so_planner/.claude/CLAUDE.md` with `FILE_FORMATS.md` next to it, `/home/so_agent/.claude/CLAUDE.md` (root-owned) | The planner's rules (it cannot read the repository) and the file formats it imports; the coder's is a placeholder (its rules are in its clone: `CLAUDE.md`, `AGENTS.md`). The folders `rules`, `agents`, `skills`, `commands`, `output-styles` in both `.claude` folders are root-owned and empty, so no instructions are added outside review |
| `claude/planner-settings.json`, `claude/agent-settings.json` | `/home/so_planner/.claude/settings.json`, `/home/so_agent/.claude/settings.json` (root-owned) | Each agent's own rules (2026-12-02, roadmap R5): the planner reads the brief, plans, grades, `state.json` and `control/`, writes only `plans/`, has no shell, Opus 5.5, proxy 3129; the coder runs commands and edits without asking (the VM's accounts and egress rules are its limits), Sonnet 5.5, proxy 3131 |
| `dbus/so-no-resolve.conf`, `systemd/dropins/*` | `/etc/dbus-1/system.d/`, unit drop-ins | No name lookups and no tailscaled socket for the service accounts |
| `systemd/so-queue-runner.service` | `/etc/systemd/system/` | The judge on the VM: **enabled since the switch of 2026-11-29**; `setup_vm.sh` keeps its enabled state |
| `so_deploy.py` | (run from nico's clone) | Deploy main to the judge (port of `scripts/deploy_runner.ps1`): STOP set and no job running required, mirror and runner clone to the expected commit, judge hash before and after with changed, added and removed judge files (typed confirmation when the hash changes), `refs/deployed`, service restart, `install state:` block (whether `setup_vm.sh` or `install_backup.sh` must rerun), and safe `KeyboardInterrupt` handling (before step 4 nothing changed; before `update-ref` HEAD moves back; after `update-ref` rerun the same command); STOP stays set |
| `so_queue.py` | (run from nico's clone) | Queue one run at the deployed commit (port of `scripts/nico_queue.ps1`): HEAD = origin/main = `refs/deployed` = the runner clone's HEAD, the approved plan verified as nico against `/srv/so/plans/approved/` and `APPROVALS.csv` (hash and bytes passed on stdin with `--plan-stdin`; M11-01), the readiness check with the trial log **run as so_runner in the runner clone with a clean environment** (sudo asks for nico's password; audit M10-03, 2026-12-08), typed experiment name, `run_queue.py add` |
| `so_brief.py` | (run from nico's clone) | The planner's numbers-free brief (2026-12-02, roadmap R5): builds `IDEAS.md` (the idea list without its nicolas-only blocks, in the idea-entry format), `FAMILIES.md` and `FAMILY_LEDGER.csv`, `RUNS.md` (every graded run in words), the research briefs and a README into `~/brief_stage`, with a diff, a scan for result-like text and a hash; `--apply --expect-hash` installs that build in `/home/so_planner/planner/brief/`. `PLANNER_LESSONS.md` there is Nicolas's (created once, never rewritten; scanned for result numbers since 2026-12-10, M11-05). No STOP needed; the judge is not touched |
| `so_plan.py` | (run from nico's clone) | Check and approve a planner plan for the coder (2026-12-10, audit M11-06 and M10-01): reads `/home/so_planner/planner/plans/<name>` (or `--edited <path>`) safely, checks the header, sections, idea status, family ledger and designing models, strips section 1, scans the approved text for grades, run ids and result-like text, stages it in `~/plan_stage/` with `PLAN_HASH=`; `--approve --expect-hash` installs that exact hash into `/srv/so/plans/approved/` (mode 0640, no overwrite) and appends one row to `/srv/so/plans/approved/APPROVALS.csv`. No STOP needed |
| `check_imports.py` | (run from a clone) | Every third-party module of `so/`, `experiments/` and `scripts/` imports as so_runner (found from the import statements; run by `check_vm_access.sh`) |
| `backup/so-backup.sh`, `backup/install_backup.sh`, `backup/sources.txt`, `backup/excludes.txt`, `backup/records.txt`, `systemd/so-backup.service`, `systemd/so-backup.timer` | `/usr/local/lib/so/so-backup`, `/etc/so/backup/`, `/etc/systemd/system/` | The VM's nightly NAS backup (2026-11-29): restic over SFTP to its own repository, as root, at 03:40; `/srv/so/data` whole since 2026-12-09 (store01-03, the development view, store04, control; M9-01), the runner clone's `.git`, `/etc/so` (not the agent token), and since 2026-12-02 the planner's folder (brief, lessons, plans) and the plan inbox `/srv/so/plans` (`_evidence` until 2026-12-01). `restore-test --records` verifies every path in `records.txt` and appends to `/var/lib/so_backup/restore_tests.log` (M12-04). Installed by `install_backup.sh` (no judge stop); a failed night emails |
| `so_raw.sh` | `/usr/local/lib/so/so-raw`, settings in `/etc/so/smb/` | The raw share (2026-11-30; replaces the nightly quarantine push): nicodesktop's raw zone mounted read-only on demand at `/srv/so/quarantine/store01_rawzone` for the view refresh and holdout evaluation (`set-credentials`, `mount`, `check`, `umount`, `status`); the Windows side is `stock_overflow_infra/vm_share/` |
| `so_status.py`, `systemd/so-watch.service`, `systemd/so-watch.timer`, `profile/so-status.sh` | `/usr/local/lib/so/so-status`, `/etc/systemd/system/`, `/etc/profile.d/so-status.sh` | One-screen status command for nico (`python3 -I vm/so_status.py`) and 15-minute root health watcher (`--watch`, state in `/var/lib/so_watch`, email alerts and interactive login notice for nico; R-5, 2026-12-10). Reads metadata, counts, times and exit codes only; never opens results or `state.json` |
| `needrestart/so.conf`, `apt/no-snapd.pref` | `/etc/needrestart/conf.d/`, `/etc/apt/preferences.d/` | Never auto-restart the runner; snapd and hwctl stay removed |

Accounts: `so_runner` (the judge; design code runs as its child), `so_agent` (the coder: Claude Code since 2026-12-02,
Cursor on nicosls as the fallback; SSH key only),
`so_planner` (Claude Code, `sudo -iu so_planner`), `so_git` (push helper, no login), `so_host` (system; receives the
host's Windows Update facts from nicodesktop's task "SO VM status", `stock_overflow_infra/vm_status/`; no network, no
data access except writing `control/host_status/`). Python packages:
`requirements/venv_main_lock_linux.txt` (what must be installed) and `requirements/venv_main_hashes_linux.txt` (the
same versions with hashes, used for the install). The venv has no editable install of the workspace (three clones
share it): code imports `so` from the clone it runs in. `setup_vm.sh` registers the Jupyter kernel `venv-main` inside
the venv (`/opt/so/venvs/main/share/jupyter/kernels/venv-main`, 2026-12-06), so every account finds it.

The install and test steps are in the project runbooks `claude/RUNBOOK_2026-11-19_step3_setup_vm.md` (setup) and
`claude/RUNBOOK_2026-11-21_step4_5_data_copy.md` (data copy, manifests, hash checks).

## Notes

- **so-vm is the judge (since 2026-11-29 15:15:58).** The Windows runner is disabled (task "SO queue runner" disabled,
  `D:\stock_overflow\data\control\STOP` set). On the VM: deploy with `python3 -I ~/workspace/vm/so_deploy.py
  --expect-commit <merge commit>` and queue with `python3 -I ~/workspace/vm/so_queue.py --experiment expNN_name --note
  "why"`, both as nico. Merging stays on Windows (`scripts/nico_merge.ps1`).
- **The VM backup** (since 2026-11-29; nicodesktop's "SO Backup" keeps the raw zone; since 2026-11-30 the VM's own
  part of the quarantine is saved too, without store02/store03 and the raw zone; since 2026-12-09 `/srv/so/data` is
  saved whole, M9-01): `sudo bash vm/backup/install_backup.sh --repository sftp:USER@NAS:/PATH --apply`, the printed
  key onto the NAS account, `sudo /usr/local/lib/so/so-backup init`, `sudo systemctl start so-backup.service`,
  `sudo /usr/local/lib/so/so-backup restore-test --records` (and `restore-test [n]` for a random sample; every restore
  test appends to `/var/lib/so_backup/restore_tests.log` without overwriting `last_result.txt`, M12-04), then
  `sudo systemctl enable --now so-backup.timer`. Rerunning the installer reads the repository from its own file:
  `sudo bash ~/workspace/vm/backup/install_backup.sh --repository "$(sudo cat /etc/so/backup/repository.txt)" --apply`.
  The password in `/etc/so/backup/password` belongs in the password manager.
- **Running `setup_vm.sh` again on so-vm** needs the judge stopped: STOP set, no job running, then
  `sudo systemctl stop so-queue-runner.service`; then run:
  `sudo bash ~/workspace/vm/setup_vm.sh --agent-key ~/nicosls_sovm_agent.pub --mail-to "$(grep '^SO_EMAIL_TO=' /etc/so/runner.env | cut -d= -f2)" < /dev/null > ~/file.txt 2>&1`
  (the setup keeps the service enabled, writes `SO_QUEUE_JOB_TIMEOUT_HOURS=48`, and writes `/etc/so/setup_commit.txt`
  when the access check passes); start the service again afterwards, then remove STOP.
- **The clock (2026-12-03).** so-vm pauses while nicodesktop sleeps. On 2026-12-03 it came back 5 h 48 min slow, and
  chrony, which Ubuntu allows to step the clock only in its first 3 updates (`makestep 1 3`), was slewing it (about 3
  days, the clock 8 % fast meanwhile); fixed by hand with `sudo chronyc makestep` (STOP set). Since then
  `/etc/chrony/conf.d/so-vm-makestep.conf` (`vm/chrony/`, installed by `setup_vm.sh`) steps it whenever it is more than
  1 second off. Check after a sleep: `timedatectl | grep synchronized` (yes); `check_vm_access.sh` checks the rule, its
  order in `chrony.conf` and the sync. Timestamps written while the clock was slow (run ids, `started_ts`, mail) are
  labels and stay as written. No result depends on the VM's clock (designs see market timestamps); the checks that do
  read it fail safe: a slow clock makes the host status look ahead of it, so the update guard refuses jobs.
- **Approving a plan (2026-12-02, roadmap R5 decision 6; scripted 2026-12-10, audit M11-06 and M10-01).** The planner
  writes `/home/so_planner/planner/plans/P-YYYYMMDD-NN_<idea>.md` (format: `docs/agents/FILE_FORMATS.md`). Section 1
  (grades of earlier runs) is for Nicolas only and never reaches the coder. Run `vm/so_plan.py` as nico from a clean
  clone at `origin/main`:
  1. Check: `python3 -I vm/so_plan.py P-YYYYMMDD-NN_<idea>.md` (add `--edited <path>` for an edited copy, which must
     have the same base name and an `Edited by Nicolas:` header line when its approved text differs from the planner's).
     It reads the file safely (no symlink, regular file, size limit, strict UTF-8, no control characters), checks the
     header, sections 1-10, research brief path, idea status, family ledger and `records/designing_models.csv`, strips
     section 1, scans the approved text (per line and per wrapped paragraph) for grades, grade sentences, run ids and
     result-like text, and writes the approved text to `~/plan_stage/<name>` with `PLAN_HASH=`.
  2. Merge and pull the selection pull request first (idea status `selected` for this plan, ledger row present, research
     brief in the clone), then approve the exact hash read:
     `python3 -I vm/so_plan.py P-YYYYMMDD-NN_<idea>.md --approve --expect-hash <first 12 characters>` (with `--edited
     <path>` if used). It re-runs all checks in approve mode, installs the file into `/srv/so/plans/approved/` (mode
     0640, never overwriting a different file), appends one row to `/srv/so/plans/approved/APPROVALS.csv`, and prints the
     `Plan: <file> sha256 <64 hex>` line for `PROTOCOL.md` (checked as nico by `vm/so_queue.py` against `approved/` and
     `APPROVALS.csv`, and against `CANDIDATE_LIST` as so_runner via `--plan-stdin`). Only nico
     writes `/srv/so/plans/approved/` (nico:so_agent 2750, under root-owned `/srv/so/plans`); so_agent only reads it.
- **Never run code an agent wrote as nico (audit M10-03, 2026-12-08).** nico reads the quarantine and the holdout and
  has sudo. The queue's readiness check already runs as so_runner. To run an agent pull request's tests yourself, run
  them as so_agent in the coder's clone, at the pull request's branch: `sudo -iu so_agent`, then
  `cd ~/agent_workspace && git status --short && git log -1 --oneline`, then
  `python -I tests/run_all_tests.py --experiment expNN_name` (and `--fast` for the rest), then `exit`. CI's `tests` job
  is the other run.
- **Refreshing the planner's brief (2026-12-02, roadmap R5).** After each records pull request and each graded run, as
  nico: `cd ~/workspace && git pull --ff-only`, then `python3 -I vm/so_brief.py` (a dry run: the build in
  `~/brief_stage`, the diff in `~/brief_stage.diff`, `BRIEF_HASH=`). Read the diff, then
  `python3 -I vm/so_brief.py --apply --expect-hash <first 12 characters>`. A PROBLEM line stops the build (for example
  our run numbers outside a nicolas-only block of `docs/IDEA_LIST.md`); a NOTE line is for reading. Accepted planner
  lessons go into `/home/so_planner/planner/brief/PLANNER_LESSONS.md` by hand (`nano` as nico); the script never
  rewrites that file, and since 2026-12-10 (audit M11-05) scans it on both dry run and `--apply` for result-like text,
  percentages, decimals, counts and metric numbers (reporting the line number and reasons only, never the line's text).
  `--apply` checks, before and after writing, that the brief folder and `research/` carry setgid and everything in them
  has the folder's group (so_planner); it no longer chmods a new folder (a chmod by nico, who is not in so_planner,
  dropped setgid and the planner could not read `research/`, 2026-12-07). A failed check prints the `sudo` repair line.
- **Host status feed.** The writer is nicodesktop's scheduled task "SO VM status" (SYSTEM, every 5 minutes; in the
  infra repository, `vm_status/`). The file `control/host_status/host_status.json` exists only on the VM:
  `data_manifest.py compare` lists what the VM holds there as INFO and does not compare it. The update guard on Linux (`scripts/run_queue.py`, judge PR
  2026-11-23) reads it and fails closed when it is missing, malformed, from another host than nicodesktop (any case),
  lists a host read error, or was received more than 15 minutes ago or more than 1 minute ahead by the VM's own clock
  (`received_utc`). The receiver's checks and the guard's are compared on shared samples (`tests/test_tools.py`).
- **Postfix warning (accepted, 2026-11-23).** At a start, Postfix copies `/etc/resolv.conf` into its chroot and then
  warns "not owned by root: /var/spool/postfix/etc/resolv.conf" (the copy keeps the owner of systemd-resolved's stub).
  Harmless: the file is only read, the relay works (test mail of 2026-11-21). Left as it is.
- **The raw share (2026-11-30, decided 2026-11-29).** The Windows ingest stays the only writer of the raw zone
  (`D:\stock_overflow\quarantine\store01_rawzone`); nicodesktop shares only that folder (share `so_raw`, local account
  `so_vmraw`, read access only, encryption required; installer `stock_overflow_infra/vm_share/`). On the VM, as nico:
  `sudo /usr/local/lib/so/so-raw mount` (it ends with `check`: read-only, encrypted, no ingest lock or journal, the
  research folders present), then the refresh or the holdout evaluation, then `sudo /usr/local/lib/so/so-raw umount`.
  Everything else in `/srv/so/quarantine` (store02/03, `pipeline_runs/`, `refresh_logs/`) is local and written by the
  refresh. Never mounted at boot (no fstab line). While it is mounted, `data_acl.sh`, `set_data_permissions.sh` and
  `check_data_permissions.py` stop: unmount before `setup_vm.sh`. The password is set once with `so-raw
  set-credentials` (hidden input; root-only file, not in the VM backup; the copy is in the password manager). The local
  copy of 2026-11-22 was moved aside to `/srv/so/quarantine/_raw_copy_20261122/` before the first mount and compared
  with the share (`data_manifest.py`), then deleted. The link runs at about 5-8 MB/s (gotcha #112): `so-raw check
  --time-read` measures it.
- **What the watcher watches (2026-12-10, R-5).** `so-watch.timer` runs `/usr/local/lib/so/so-status --watch` as root
  every 15 minutes (starting 10 minutes after boot), writing `/var/lib/so_watch/status.json` and `alerts.txt`
  (readable by `nico` via `/etc/profile.d/so-status.sh` on interactive logins, and by `python3 -I vm/so_status.py`).
  Checks: `runner` (enabled runner not active), `runner_restarts` (`NRestarts` jumped by 3+ since last run),
  `heartbeat` (`state.json` mtime >30 min old or >5 min ahead, unless STOP is set and nothing is running), `waiting`
  (STOP and oldest pending job both >2 h old), `services` (`postfix`, `chrony`, `nftables`, and the three `so-proxy@`
  units active), `mail_queue` (Postfix message queued >1 h), `outbox` (`.txt` file in `queue/outbox` <7 days old),
  `backup` (`so-backup.timer` enabled and `last_result.txt` exit 0 within 36 h), `restore_test` (`exit 0 records` in
  `restore_tests.log` within 100 days), `host_status` (`host_status.json` valid and received within 60 min),
  `update_pause` (all three Windows Update pause ends present and >=7 days away, no restart pending, no host errors),
  `token` (agent token expiry date at least 14 days away — when renewing the agent token, also update
  `AGENT_TOKEN_EXPIRY_DATE_STR` in `vm/so_status.py`), `clock` (NTP synchronized), `memory` (`MemAvailable` >=5%), and
  `disk` (`/` and `/srv` <=90% used). Checks that can look stale right after host sleep require confirmation across two
  runs at most 60 minutes apart before alerting; once confirmed, a key stays confirmed across longer gaps until it
  returns to ok. `unknown` collector failures also require confirming. Status mode and the login notice
  warn if `status.json` is missing or over 60 minutes old. **Known limit:** a watcher on so-vm cannot report that so-vm
  itself is off. Check its logs with `journalctl -u so-watch.service`.
