# Stock Overflow: roadmap of the agentic system

*The living plan for `docs/AGENTIC_DESIGN.md` (revised 2026-10-28). Read `docs/START_HERE.md` first; then here, find the
first step that is not done, read its "done when", and continue. Update the status in the same pull request that
finishes a step. Status: `[x]` done, `[~]` in progress, `[ ]` not started. Labels as in the design: decided /
proposed / open.*

## Closed (2026-12-16)

Stage 1 ended on 2026-12-16 (`docs/STAGE1_RESEARCH_PLAN.md` section 9). R6 stopped after cycle 4 (exp19); R7, R8 and R9
are not continued in this repository. The work continues in a new repository (v2), which reuses the ideas of the
point-in-time reads, the look-ahead check, the cost model and the trial log, and the VM so-vm with its accounts. The
holdout window stays sealed for v2.

Loose ends left as they are (recorded, not fixed):
- exp19's change-log row in `PROTOCOL.md` still says "Draft until the `preregister` commit": cosmetic, inside a sealed
  experiment folder, so it is not edited.
- The shared calendar module (audit M11-07) was never built; exp16, exp18 and exp19 each carry their own copy.
- Planner lesson PL-20261215-02 was never accepted; `PLANNER_LESSONS.md` on so-vm stays as it is (it is in the VM's
  nightly backup).
- Audit AUD-20261207: the R-5 specification pages and the R-7 updates (this repository's `README.md` setup and commands,
  the queue part of `docs/RUNNER_DESIGN.md`) were not done; R-6 (the sandbox before stage 2) was not built.
- `so_plan.py`'s blinding scan still misses a grade written in free wording (found in cycle 3).
- Infrastructure, not this repository: the last `alert_test` run of `stock_overflow_infra` ended with exit 7.

---

**Rule for every step** (design 10.1): whenever a run uses real market data, every "protect the results" restriction
is on. A result produced without one is discarded and rerun.

---

## Done before 2026-10-28

- [x] **A0** cleanup (PR #9).
- [x] **A1** judge identity: judge hash in every report, manifest and run-index row (PR #8).
- [x] **A2 / A2b** queue hardening: judge outside `experiments/` from main, validated jobs, claim and resume,
  heartbeat, secrets stripped, run commits kept, Windows fix (PRs #10, #11).
- [x] Audit of the design and of A1-A2b (`claude/AUDIT_2026-10-28_agentic_design.md`, claude.ai project).
- [x] Decisions on the audit (design revision 2026-10-28).
- [x] exp02's removed `import pandas as pd` line restored (`b39bd9b`); its folder fingerprint again equals the one it
  last ran with (`02cbcfe3…`).
- [x] Stage-1 research plan: idea list, family budget ledger, data to collect (`docs/STAGE1_RESEARCH_PLAN.md`,
  2026-10-29). Nicolas edits it before R5.

---

## R1. Apply A3 (notifier and kill switch) and this design revision

- [x] Merge the package (A3 code, tests, documents, this roadmap); `tests\run_all_tests.py --fast` passes (PR #12).
- [x] Create `D:\stock_overflow\data\control` with an ACL where only Nicolas may write (every other account reads).
  Add this to `setup_so_runner.ps1` / `setup_so_agent.ps1` when they are next updated (R7).
- [x] Deploy (`deploy_runner.ps1` as so_runner): runner clone at `cc094bd`.
- [x] `run_queue.py test-email` as so_runner: the email arrived (2026-10-28 17:21; first end-to-end check).
- [x] Create `control\STOP`: `run_queue.py status` shows `"stopped": true`; remove it: `false`.

**Done when** the test email arrived and the STOP file stops and releases the queue. **Done 2026-10-28** (the ACL
was checked: so_agent's write was refused).

## R1b. Pre-check for phase C (read-only, on nicodesktop)

- [x] For each of the nine experiments: the protocol versions and design-folder hashes in `trial_log.csv` against the
  current folder hash. Expected: every one matches a logged 1.0 hash (exp02 matches since `b39bd9b`).
- [x] exp13: do **not** edit its PROTOCOL.md (decided); its origin goes into a results-log note row (from the git
  history; `docs/STAGE1_RESEARCH_PLAN.md` section 7).

**Done when** all nine are confirmed as 1.0 reruns, or a mismatch is reported to Nicolas. **Done 2026-10-28**: all nine
"OK rerun" (Windows hashes; they differ from Linux checkouts because of line endings, as expected).

## C. Rerun the nine existing experiments (first valid baseline)

- [x] Copy `trial_log.csv` aside (`D:\stock_overflow\backup_records\before_phaseC_20261028_173636`; `run_index.csv`
  did not exist yet).
- [x] Queue the eight daily experiments; then exp01 (exp13 re-queued last with a corrected note).
- [x] Read each email and the exp02 report; add the results-log rows and the exp13 origin note.

**Done when** nine runs are in the run index under the current judge hash. **Done 2026-10-29**: judge hash
`ad4a601ec218bc09`, every return identical to the withdrawn rows of 2026-10-23..25; all nine fail the verdict
(exp13 beats buy-and-hold on return, +273.85% vs +199.04%, but fails consistency and multiple testing; it is an
after-the-fact selection). Timing: the eight daily runs took about 3 hours (exp02 54 minutes), exp01 about 11.5 hours.

**Next full rerun:** after R2, R3, R4 and R4b, all nine (exp01 included, since R4b changes every return): about
3 hours plus 11-14 hours. **Done 2026-11-09/10** as the judge v1 baseline (see the judge v1 freeze below): the eight
daily runs took about 3 hours 45 minutes (exp02 55 minutes), exp01 about 11.5 hours.

## R2. The referee is the deployed commit (decided)

- [x] `deploy_runner.ps1` records the deployed commit: ref `refs/deployed` in the runner clone, with a reflog entry
  (time and account).
- [x] `run_queue.py` takes the judge commit from that ref, not from `origin/main`; `status` shows `deployed_commit`;
  without a deployed commit new jobs wait in `pending/`.
- [x] Found while building it: the queue validated a pending job's commit before any fetch, so a commit pushed from
  another clone was rejected as missing on the first pass. Each pass now fetches origin first.
- [x] Tests (a merge to `main` without a deploy changes no judge; no deployed judge: jobs wait; fetch before
  validation); `docs/RUNNER_DESIGN.md`, `AGENTS.md`, design 4.2 updated.
- [x] On nicodesktop: merge, deploy, `status` shows `deployed_commit` equal to `queue_commit` (2026-10-29: both
  `ce4062d`; the first deploy ran the old script, a second deploy set the ref).

**Done when** a merge to `main` without a deploy changes no judge commit.

## R3. Core fixes from the audit (agreed 2026-10-29)

- [x] Judge hash includes `records/legacy/*.csv` and the package lock; the queue hashes the fresh worktree before the
  run process starts and after it ends, and fails a run whose judge changed or whose report shows another hash
  (audit S9).
- [x] Helper hash of the unprotected `so/` files a design imports, recorded in trial rows; a logged version reruns
  only with its own helper hash (audit S2). Decided when built: bookkeeping, not part of the design key (design 4.3).
- [ ] ~~Trial rows and manifests record the model(s) that designed the experiment~~ moved to R5 (decided 2026-10-29:
  every experiment so far was written by Nicolas and Claude).
- [x] Queue on Windows: `os.replace` retried for about 5 seconds on `PermissionError`; a failed watch loop is logged
  and retried (audit S8).
- [x] `scripts/check_random_timing_tail.py` built: reproduces a run's 100 registered random-timing draws, extends them to
  10,000, compares the tail with the normal fit (audit S4).
- [x] On nicodesktop: merged and deployed (2026-11-02, judge `4a43f0e`).
- [x] Fix (2026-11-02): the tail check read `strategy_daily_equity.csv`, which development runs never write (only holdout
  runs do; the audit of 2026-10-28 had said otherwise, corrected in design 6.4). It now rebuilds the prior-only path from
  the run folder (periods, decisions, scores) with the referee's own selection and engine, and checks its return
  against the report. Works for the fractional engine (exp05) too.
- [x] exp04, 10,000 draws (2026-11-02): skewness 0.84, excess kurtosis 1.36; **35 draws above the normal-fit critical
  value where 1.9 were expected**. The normal approximation is too lenient (about 18 times at alpha / N) for this path.
- [x] Fix: the rebuilt return is compared with a 1e-7 tolerance (the engine rounds total_return to 8 decimals; exp02
  differed by 3.5e-9 and was refused). The script also reports the same test on log(1 + return).
- [x] Rerun with the log-scale section (2026-11-02): 6 (exp04) and 5 (exp02) above the critical value, 1.9 expected;
  the log scale removes most of the excess but still lets about 3 times too many through.
- [x] Decided by Nicolas (2026-11-02): the random-timing part of the multiple-testing test counts draws instead of
  fitting a curve: p = (k + 1) / (M + 1); budget M + 1 = ceil(2 N / alpha) (10,400 at N = 260); extra draws in batches
  with early stop as soon as too many draws are at or above the path (`so.runner.baselines.get_random_timing_tail_dict`,
  `so.core.multiple_testing`; tests prove the extra draws equal the one-by-one draws, the stop point, the worker count
  independence and the strict fallbacks). The 95%-of-100-draws baseline part is unchanged. No past verdict changes:
  all nine experiments fail other parts.
- [x] On nicodesktop: merge and deploy (the judge changes): PR #18, `134f716`, deployed as the referee (stated in the
  R4 handoff of 2026-11-03).
- [ ] Moved into the judge v1 freeze (below; decided 2026-11-03): a counted check of the deflated Sharpe ratio, which also rests on a normal-type
  approximation (it corrects for skew and kurtosis, so it is less exposed). Keep the normal approximation only if it is fair or conservative; otherwise a core change follows.

**Done when** the tail check has been read and its consequence decided. **Decided 2026-11-02**; done once deployed.

## R4. Results visible only as grades (decided; before any agent works with real data)

Built 2026-11-03 (branch `core/r4-grades-only`); decisions of Nicolas on 2026-11-03 in design 6.4, 6.5, 6.7 and 4.4.

- [x] Run folders, trial log, run index, queue records, logs, checks and market data readable only by so_runner and
  Nicolas: `scripts/setup_so_agent.ps1` removes so_agent's read of the whole data root and grants only
  `queue\pending`, `visible\` (two reader groups: `so_grade_readers`, `so_status_readers`; so_agent in both for stage
  1) and `control`; it saves the ACLs first and reads them back. The folders next to the data root (`archive`,
  `backup_records`, `move_logs`, `runner_workspace`) were checked on 2026-11-03: closed to so_agent already.
- [x] The runner writes a **graded summary** per run (`visible/grades/<run_id>.json`: grade, reason, audit state,
  identifiers; no numbers) and a **technical status** per job (`visible/status/<job_id>.json`: ran / crashed / timeout
  / rejected, look-ahead status, scrubbed error, retry fields). `state.json` moved into `visible/`, trimmed to
  identifiers; the old one is removed. `retry` reads the status file. The console prints no results row.
- [x] Grade mapping (design 6.5): technical (no verdict, look-ahead) -> not better than buy-and-hold (fails even at
  zero slippage) -> gain disappears after costs -> inconsistent -> could be luck (baselines, multiple testing) -> pass
  (audit pending). The cost-sensitivity rows re-apply the full return check. Rejected jobs: status only.
- [x] `scripts/append_results_log.py` writes grades and identifiers only once the switch `records/agent_phase.txt` says
  `agents` (a protected record, not hashed into the judge); it says `development` until R6.
- [x] Pilot scope (design 6.7): the verdict's N is the trial log; the pre-reset records slimmed into the tried-designs
  ledger `records/legacy/pilot_designs.csv` (family and settings only, 260 designs, same keys; their numbers removed
  from `main`); every report shows the pilot-included view; `scripts/reset_records.py` for development resets.
  **Superseded 2026-11-10:** the verdict's N is the pilot-included count (judge v1 freeze section).
- [x] Tests: `tests/test_grades.py` (every combination of verdict parts, vocabulary without digits, scrubber, trimmed
  state, grade and status files end to end on an allow-list, retry from the status, the switch both ways, the reset);
  additions to `tests/test_runner_protocol.py`, `tests/test_runner_verdict.py`, `tests/test_tools.py`.
- [x] On nicodesktop (2026-11-04): merged (PR #19, then #20 with a deploy-script fix), deployed as so_runner (runner
  clone and `refs/deployed` at `6d71c1c`; `visible\state.json` written, the old zone-root `state.json` gone),
  `setup_so_agent.ps1` run as administrator, `check_agent_access.py` passed as so_agent (53 checks, every denial on
  real files: a report, a manifest, the run index, the trial log, a finished job, a run log, one file per market-data
  zone, the view files) and as so_runner (37 checks). A job so_agent queued with a design outside `experiments/` was
  rejected; so_agent read its status (reason, no digits) and `state.json`, and was refused `queue\rejected`.
- Fixes found while applying it (all merged 2026-11-04): `deploy_runner.ps1` read the running job from the old
  `state.json` (PR #20); a local group description may hold at most 48 characters (PR #21); a plain `(OI)` grant on
  `visible\` reached the files inside `grades\` and `status\`, now `(OI)(NP)` (PR #22, caught by the script's
  read-back); **a deny of icacls `W` holds SYNCHRONIZE and READ_CONTROL**, so so_agent could not open any file in
  Nicolas's workspace or start Python there; this was already true of the earlier script, whose access check only
  listed folders. Denies now name the write rights one by one (PR #23).
- [x] The scrubber on a real crash: `queue\failed` and `queue\rejected` were empty on 2026-11-04, so it has only been
  tested on synthetic tracebacks; read the first real crash's status file. **Real crashes exist now (2026-11-09):** the
  nine status files of the first baseline attempt (a `ValueError` from the pre-registration guard) are in
  `D:\stock_overflow\backup_records\reset_20261109_221644\visible\status`; one still has to be read.
  **Done 2026-11-10** on exp02's status from the first attempt: error type, message and four code locations kept;
  source lines and values dropped. The message carries the runner's absolute worktree path (machine layout, no data);
  left as is.
- [x] The first real grade file read by so_agent (comes with the freeze rerun). **Grade files exist now
  (2026-11-10).** Before the check: the first reset of 2026-11-09 moved `visible\grades` and `visible\status`
  themselves, and the runner recreated them with inherited permissions only, so the `so_grade_readers` and
  `so_status_readers` grants are probably gone; rerun `scripts/setup_so_agent.ps1` once (resets keep the folders since
  PR #34), then read a grade as so_agent.
  **Done 2026-11-10:** `setup_so_agent.ps1` rerun as administrator (every read-back passed, the reader grants on
  `visible\grades` and `visible\status` restored); so_agent read a real grade file (grade, reason code and reason, no
  digit in any); `check_agent_access.py` passed as so_agent (52 checks) and so_runner (36). On 2026-11-04 the counts
  were 53 and 37, probably one sample kind missing this time (a rejected job: `queue\rejected` empty after the
  resets), not confirmed.

**Done when** an agent account can read the grade of a run and nothing else about it.

## Judge v1 freeze (decided 2026-11-03; design 4.4)

- [x] R4 (judge hash changes; no number changes).
- [x] Pilot ledger and pilot scope (judge hash changes; the verdict's N falls from 260 to the trial log's count).
- [x] R4b total returns (every number changes; PR #31, 2026-11-09).
- [x] Counted check of the deflated Sharpe ratio: a diagnostic script first (like `check_random_timing_tail.py`, on
  exp04 and exp02); a core change only if the approximation lets too many designs through; or dropped with a reason.
  **The diagnostic is built (2026-11-09):** `scripts/check_deflated_sharpe_tail.py <run id> --draws 10000` rebuilds the
  run and its registered draws on the report's return basis, recomputes its DSR, and counts no-skill random-timing
  draws (raw and centered per quarter) whose DSR is at least 0.95, against draws x alpha / N.
  **Done 2026-11-09:** on exp04 and exp02 (price-only reports, 10,000 draws) every centered count is at most
  0.24 times the expected count at N = 30, 100 and 260: the approximation is conservative here. Kept as is, no
  core change; the cost is lower power.
  **Confirmed on total returns (2026-11-10)** on the judge v1 baseline runs of exp04 and exp02 (10,000 draws): every
  centered count is below the 3x rule, at most 1.20 times expected (exp02 at N = 100; 1.04 at N = 260; exp04 at most
  0.59). Kept; but on total returns the DSR is about fair, no longer conservative (small counts: 6 against 5
  expected, 2 against 1.9). Reports in `store04_experiments\checks`.
- [x] Reset the development records (`scripts/reset_records.py --confirm`, task stopped), then the full rerun of the
  nine: the baseline. **Done 2026-11-09/10**, judge hash `3b51ca4a3578852a`, judge commit `1b6bd11`; all nine fail
  the verdict (`docs/STAGE1_RESEARCH_PLAN.md` section 2; results-log rows PR #36). What it took:
  - first reset (PR #33) and rerun: all nine crashed in the pre-registration guard, because the reset had moved the
    trial log the guard reads to tell a rerun of a logged version from a new one;
  - fix (PR #34): `records/legacy/registered_versions.csv` (experiment, version, folder hash, helper hash; no
    results), seeded from the moved log; the guard reads it with the trial log, `reset_records.py` fills it before
    each reset and keeps the grade and status folders; a Windows-only order flake in `tests/test_grades.py` fixed;
  - second reset (PR #35) and rerun: nine runs, no crash. The second reset ran with the scheduled task still running
    (`Stop-ScheduledTask` was refused in a non-elevated window and the block's check failed open); no harm (the
    runner was idle with nothing pending, the dry run and the reset moved the same items), but see the next item.
  Baseline run ids for the equivalence check: exp02 `exp02_stop_reentry_20261109221716650764`, exp04
  `exp04_trend_exit_20261109234625241939`.
- [x] **Decided 2026-11-10 (Nicolas):** `reset_records.py` refuses unless the kill switch `control\STOP` is
  confirmed to exist (missing or unreadable refuses; so does `SO_STOP_FLAG_PATH` set in the window), as well as with the
  runner lock or pending jobs; a refused command prints the plan, then the reason, and exits 1. Blocks that stop the
  task also check that the window is elevated and fail closed when the task cannot be read. Limit: with STOP set, the
  runner's idle loop still rewrites `visible\state.json` and recreates empty queue folders about every 60 s (no lock),
  so resets also stop the task. **Done:** PR #38; first used for the reset of 2026-11-10 (PR #39): without STOP the
  dry run refused (exit 1), with STOP it ran (30 items moved, N 260 before and after).
- [x] **Decided 2026-11-10 (Nicolas): the verdict judges at the pilot-included N** (trial log and ledger, 260 at the
  baseline), revisiting the 2026-11-03 rule after the baseline, in the stricter direction, with no verdict depending on
  it (all nine fail at both counts). Why: the pilot designs were tried on the same data and shaped later choices
  (exp13), and a trial-log N restarted after every reset (exp02 was judged at N = 18, exp04 at 42). Reports keep the
  trial log's count as information; the pilot-included side verdict is gone (one N), and so is the runner's second
  draw budget. The random-timing budget was already sized for the pilot N, so runs take no longer. Known limits: N
  still grows as designs are logged; it counts close variants separately (overstates independent tries; a
  correlation-based effective N only if a promising design later fails narrowly on multiple testing); the spread V
  stays from the trial log only (the ledger holds no numbers). Both changes in one PR (a scoring change), then: reset
  (kill switch set, task stopped), one deploy, and a **full rerun of the nine**, which becomes the baseline.
  **Done 2026-11-11:** PR #38 (code) and #39 (reset: 0 ledger rows, 9 registered-version rows, the baseline's first
  helper hashes), deployed at `c0924b9`, judge hash `b7ec40bc1d31be1f`. All nine fail the verdict, at N = 260; every
  total return is identical to the 2026-11-09/10 baseline (`docs/STAGE1_RESEARCH_PLAN.md` section 2). The trial log's
  own count followed the baseline's queue order (18, 33, 42, 46, 58, 61, 67, 68, 80).
  **First real equivalence check** (`scripts/check_equivalence.py`, baseline = the backup copy's full path, since the
  reset moved the old runs): exp02 and exp04 EQUIVALENT, every scoring number and candidate file identical;
  differences only in the multiple-testing part (N 18 -> 260 and 42 -> 260). The spread V was identical for exp02 and
  differed only in the last digit for exp04 (0.00958141648339678 vs ...782, floating-point rounding), so the reset did
  reproduce V. New baseline run ids for the equivalence check: exp02 `exp02_stop_reentry_20261111000527008138`, exp04
  `exp04_trend_exit_20261111013503898732`.
- [x] **Decided 2026-11-11 (Nicolas):** Windows 11 Home pause, renewed by hand (Pick a date, at most 35 days), plus a
  guard in `scripts/run_queue.py` (R4c PR) so no job starts or resumes with less than 3 days of pause left or a restart
  pending; updates installed by hand with STOP set when the queue is empty; active hours as a minor layer; the resume
  limit stays the last net. nicodesktop is on 26H2 (build 26300); the 02:17 restart was TrustedInstaller's version
  upgrade. Original note: **Windows Update restarted nicodesktop twice during the rerun**
  (02:14 and 02:17, "Service pack" and "Upgrade", both planned by the system). exp06 was interrupted twice and resumed
  the same run (attempt 3, the last one before `MAX_RESUME_COUNT_INT` = 2 gives up); its result equals the baseline,
  so the resume worked. A longer run (exp01, about 11.5 h) or a third restart would have failed. Options: Windows
  Update set to download and notify (install by hand when the queue is empty), or paused during long queues.
- [x] `scripts/check_equivalence.py` takes run ids under the live `runs` folder only; after a reset the baseline is in
  `backup_records\reset_<time>\runs\`. A full path works (os.path.join keeps it); say so in its help text. **Done in the R4c PR (2026-11-11).**
- [ ] Open (2026-11-10, not changed): **the trial-Sharpe spread V also follows queue order, and a rerun of an
  unchanged design appends its validation quarters again**, so they count twice in that design's Sharpe ratio. A reset
  before the rerun above avoids it; from R6 (no resets) it needs a fix (count each design and quarter once). The
  equivalence check files any V difference under "explained by N" (it treats the whole multiple-testing part as
  N-dependent); worth narrowing with that fix.
- [ ] From then on: a judge-hash change that touches no scoring code is accepted by an equivalence check (one or two
  fast daily experiments reproduce every number exactly); a scoring change means a full rerun. **The check is built
  (2026-11-05)**: `scripts/check_equivalence.py --baseline <run id> --new <run id>` (Nicolas or so_runner; it prints
  numbers) compares every report value except identities (run ids, commits, hashes, judge, paths, time stamps, trial
  ids, timings) and every candidate's `decisions.pkl` and `scores.pkl`, exactly; differences only in the
  multiple-testing view are reported as explained by N when the count of designs changed. Exit 0 equivalent, 1 not.
- [x] Decided 2026-11-05: **the judge hash stays broad** (every protected `.py` under `so/` and `scripts/`, plus the
  pilot ledger). Narrowing it to scoring code would need a judgement, file by file, of what can change a score; a
  mistake there would let a scoring change through unseen. The equivalence check makes the broad hash cheap instead.
- [x] **R4c, intraday decision times (decided by Nicolas on 2026-11-11; closed 2026-11-14: merged and deployed, and its
  equivalence checks, NOT EQUIVALENT only through V, were resolved by R4d below):** a daily fractional design may also decide
  at declared times during the session (fill at the next bar's open), for the stage-1 intraday ideas (I1, I2), which
  the runner could not express. Records, replay, pattern-based random timing, bar-weighted constant exposure and
  intraday look-ahead cuts (`docs/RUNNER_DESIGN.md`, "Intraday decision times"). Designs without intraday times take
  the old code path. Same PR: the Windows Update guard in `scripts/run_queue.py` (add refuses and the runner waits
  while the pause ends within 3 days, a restart is pending, or either cannot be read) and the `check_equivalence.py`
  help text. **Done when** the suite passes on nicodesktop, the PR is merged and deployed, and equivalence checks on
  exp02, exp04 and exp05 are EQUIVALENT. Then the audit of both repositories, before the hand-designed experiments.
- [x] **R4d, a frozen V and small fixes (done 2026-11-14: merged as PR #42, deployed as 12142ab, reference frozen, records reset, nine rerun; both pre-stated checks pass) (decided by Nicolas on 2026-11-12, before any research run):** the
  equivalence checks on exp02/04/05 after R4c were NOT EQUIVALENT only through V (the live variance followed queue
  order and counted reruns twice); rule (a) had not listed V's inputs, and was not amended. Fix: V from each design's
  latest run, and a frozen reference file built by Nicolas (`scripts/freeze_v_reference.py`, protected) that the
  verdict reads on the real view and refuses without (`docs/RUNNER_DESIGN.md`, "The frozen V"). Same PR: the idle loop
  writes nothing under STOP; `check_equivalence.py` reports V inputs and the values that follow from them separately;
  `tests/run_all_tests.py --suite NAME`; the template shows `INTRADAY_DECISION_TIME_LIST`; done/ran documented.
  **Done when** the suite passes on nicodesktop, the PR is merged and deployed, the reference is frozen under STOP,
  the records are reset and all nine experiments are rerun in baseline order (the final baseline), compared under a
  rule Nicolas states before the rerun.
- [x] **R4e, pre-research fixes (decided by Nicolas on 2026-11-14, after the independent review
  `claude/REVIEW_2026-11-14_research_readiness.md`; design `claude/DESIGN_2026-11-14_pre_research_fixes.md`):**
  - F1: a new version must be a new design in N: refused when a candidate name is already logged for the family, when
    the folder under `experiments/` is not named `EXPERIMENT_NAME`, or when the family already has three versions over
    all its names; the template no longer says "new experiment name";
  - F2: the return part passes only strictly above buy-and-hold; the 90% band with a better Sharpe ratio or drawdown is
    reported (`comparable_with_secondary_bool`), never a pass; new grade reason `return_comparable_with_secondary`;
  - F3: the reset marker (`judge/reset_marker.json`); a development run stops while the deployed records differ from it;
  - F4: the linted `Family:` line (a variant is a protocol version, at most 5 per idea) and the amendment labels
    `bug-fix` / `data-dependent`;
  - reported only: calendar years ahead of buy-and-hold and the cash-rate row (T-bill minus 0.5%);
  - the verdict label `pass` / `fail` (was "email-worthy" / "not email-worthy");
  - documentation: total returns in `README.md` and `AGENTS.md`, the README status, the order of the experiment workflow
    (tests first, then a `preregister` commit inside `experiments/`), the trial-budget section of the template.
  **Done when** the full suite passes on nicodesktop, the PR is merged (merge commit) and deployed, and exp04 and exp05
  rerun EQUIVALENT to their R4d final baseline runs under `scripts/check_equivalence.py --declared-change
  pre-research-2026-11-14` (rule stated before the reruns in the design doc). No reset, no V rebuild.
  **Result (2026-11-15):** PR #46 merged (`7ae7f2f`) and deployed. exp04 and exp05 reran with every decision, return,
  verdict part, N and the V the verdict uses identical, and exactly the six declared lines, but the check printed NOT
  EQUIVALENT on two more lines: `multiple_testing_dict.live_trial_sharpe_variance` and `live_trial_sharpe_design_count`.
  They are the live V, reported only since R4d (the verdict uses the frozen reference); the R4d baseline ran them with
  42 and 46 designs in the trial log, the reruns with 80. `check_equivalence.py` grouped them with the V the verdict
  uses, excused only when a V input changes, a gap the R4e rule did not account for. The rule is not amended after
  the result (decided by Nicolas on 2026-11-15): R4e is proved the way the rule prescribes, by a full rerun of the nine.
- [x] **R4f, close R4e (decided by Nicolas on 2026-11-15):** `check_equivalence.py` reports the live V as information
  only (with a test); the deploy command with `-ExecutionPolicy Bypass` in `deploy_runner.ps1` and the docs; the
  results-log rows of the two R4e reruns. Then, deployed, a full rerun of the nine in the R4d order (exp02, exp03, exp04,
  exp05, exp06, exp07, exp12, exp13, exp01), no reset (N stays 260, V frozen), as the new baseline. **Done when** all nine
  have run; each is also compared with its R4d final baseline run (`--declared-change pre-research-2026-11-14`, for the
  record: expected EQUIVALENT); R4e and R4f are then ticked and research starts.
  **Result (2026-11-16):** PR #47 merged (`e4da312`) and deployed; the nine reran 2026-11-15 in the R4d order; all nine
  EQUIVALENT to their R4d final baseline runs (every scoring number and candidate file identical; only the declared
  lines, and the live V as information only). N 260, V frozen, all nine FAIL with their failed parts unchanged. These
  nine runs are the reference baseline from now on (`docs/STAGE1_RESEARCH_PLAN.md` section 2). PR #45 (docs) closed as
  superseded; its R4d record and open items are carried here and into section 2.
- [x] Then, before any agent (decided 2026-11-04): **a few hand-designed experiments** from the stage-1 idea list,
  pre-registered and queued by Nicolas and Claude under the same rules, counted in N and in the family budgets. They
  check in practice that the queue, the grades, the technical status and the reports work before agents rely on them;
  then the agents carry on the work.
  **First experiment (decided by Nicolas on 2026-11-16):** I1, the last-half-hour exit on weak days (exp14, family I,
  idea I1, variant 1 of 5; `docs/IDEA_LIST.md`). A Cursor agent on nicodesktop prepares the brief, the protocol, the
  design and the tests under `AGENTS.md`; Claude reviews; Nicolas commits the `preregister` commit and queues it. The
  independent audit of any pass is done by an LLM in a fresh claude.ai conversation that has not seen the work.
  **Result (2026-11-16):** exp14 v1.0 ran on judge 2e9cfb0 (PRs #50, #51): **fail** (return, consistency, baselines,
  multiple testing; look-ahead pass; N 266). Two earlier jobs crashed in the preregistration check before any trial
  row (the `## ... data sources` heading was missing); fixed as a pre-run fix of the same version 1.0 (PR #51). The
  queue, the grade, the technical status, the report and the emails all worked. Lesson: run
  `get_protocol_missing_list` on the protocol before the `preregister` commit.
  **Second experiment, result (2026-11-18):** exp15 v1.0 (C2 pre-turn-of-month exit, family C, variant 1 of 5, 4
  candidates) ran on judge edaa1c6 (PRs #57-#59): **fail** (return, consistency, baselines, multiple testing;
  look-ahead pass; N 270); behind buy-and-hold even at zero slippage, random timing at the median. First experiment
  prepared end to end by the agent under its own GitHub identity, approved and merged through `nico_merge.ps1`,
  checked by `check_experiment_ready.py`, deployed by `deploy_runner.ps1 -ExpectCommit` and queued by
  `nico_queue.ps1`; one clean run, no crash.
  **Decision (Nicolas, 2026-11-18): the hand-designed phase ends here** (two experiments, no amendment). Reasons: the
  pipeline is proven end to end; the 2026-11-18 idea screen found no remaining idea that clearly passes the criteria,
  so a third hand-designed run would most likely be another expected fail spending N. Next: the judge pull request
  before the agents (B9, below), then R5.
  **Scope and stopping rule (decided by Nicolas on 2026-11-14, before any of them ran):** two or three experiments from
  the open slots of section 4 (`docs/STAGE1_RESEARCH_PLAN.md`; recommended C1-C3, I1-I2), each at most one amendment
  (protocol 1.0 plus one version); then the agents start, whatever the results. A design that shows only the 90% flag
  (comparable return with a better Sharpe ratio or drawdown) is recorded and gets no holdout evaluation or live test
  unless a test pre-registered for that claim passes. A pass leads to: an independent audit, the freeze, one holdout
  evaluation (Nicolas), then the live test.
  **Decisions of 2026-11-17** (after the independent codebase and pipeline review; `docs/STAGE1_RESEARCH_PLAN.md`
  section 1.1): the multiple-testing bar stays and what it means is written down (a fail on multiple testing alone is
  expected for a modest edge); a lower tier "candidate for a small live test" is agreed in principle; the holdout
  rule; other indices only confirm a frozen design; stage 1 ends after 15 experiments counted from exp14 or when the
  family budget is spent; forward data are collected without refreshing the development view; research practice
  (rare trading, 3-5 candidates per version, a prediction line, two reviews per experiment).
  **Amended 2026-12-08** (audit AUD-20261207, R-1; `claude/DECISIONS_2026-12-08_r1_method.md`): the full verdict is a
  falsification screen; the lower tier is to be computed by the code and replaces consistency by a best-window-removed
  check; it is confirmed on clean data before any dissection; stage 1 now ends after 25 experiments (review after exp20)
  with a `Purpose:` line per plan; rule designs are scored from about 2006; the text-data stage rules. The current
  rules: `docs/STAGE1_RESEARCH_PLAN.md` section 1.1.
- [x] **Before the second hand-designed experiment** (review 2026-11-17; none of these changes the judge hash). Done:
  PR #54, merge `c6050d0`, deployed 2026-11-17, judge hash unchanged (`5b2eb368`):
  - a readiness check (`scripts/check_experiment_ready.py`) that the agent runs before asking for a review and
    Nicolas runs before queueing: preflight, the protocol lint (`get_protocol_missing_list`), folder name, candidate
    names, versions, the `preregister` subject, only `experiments/` changed since `main`; plus a CI job that lints the
    `PROTOCOL.md` of every version not registered yet;
  - a merge script for nico with an explicit pull-request number: required checks, merge commit, pull, and HEAD equal
    to the merge commit;
  - `scripts/deploy_runner.ps1`: refuse another account, take the expected commit, handle git's stderr (the D6 item
    below), print the judge hash before and after and the protected files changed since the last deploy;
  - a queue wrapper that refuses unless the job commit is the deployed commit and `origin/main`;
  - the agent's checklist before each review (the readiness output, the candidate table against `CANDIDATE_LIST`, the
    "Family:" line against section 4, no DRAFT, tests); two Claude reviews per experiment.
- [x] **The lower-tier rule** ("candidate for a small live test") written and decided before the next experiment runs
  (`docs/STAGE1_RESEARCH_PLAN.md` section 1.1, point 4; decided 2026-11-17).
- [x] **The agent's own GitHub identity** (2026-11-18, before exp15): the Cursor agent (Windows account so_agent,
  clone `D:\stock_overflow\agent_workspace`) pushes and opens pull requests as `nicolaser55-agent` (write access;
  classic token with `repo` and `read:org`, no `workflow`); nicolaser55's Git Credential Manager login removed from
  so_agent. `main` requires 1 approval (dismiss stale approvals; approval of the most recent push), with the repository
  admin as bypass; `scripts/nico_merge.ps1` approves agent PRs as nicolaser55 after a typed confirmation and merges
  Nicolas's own PRs with `--admin` after the required checks. Also `tests/run_all_tests.py --jobs N --experiment expNN`
  (review B8) and the selection pull request before the agent starts. **Done when** the ruleset is set and the first
  agent PR of exp15 is approved and merged through the script.
  **Done (2026-11-18):** agent PRs #58 and #59 (exp15) approved as nicolaser55 and merged through `nico_merge.ps1`;
  every agent commit authored and committed by `nicolaser55-agent`; ruleset checked before this tick (required
  approvals 1, stale approvals dismissed, approval of the most recent push, repository admin bypass).
- [x] **B9 part 1, judge pull request for the VM's loose ends** (split from B9 by Nicolas on 2026-12-01; rule
  `claude/RULE_2026-12-01_b9_part1_check.md`, decided before any code): `scripts/check_equivalence.py` enforces the
  readings of 2026-11-24 (decisions 6-7): no outcome (grade, failed parts, label, verdict, the multiple-testing passes)
  and no input of V is ever "explained by N"; under `--tolerance` a float the tolerance absorbs is printed once, as
  "within tolerance", never as `DIFFERENT`; `--expect-n`; V strict (a changed V input makes the runs not equivalent).
  The design-folder seal ignores line endings (design section 6), and a seal logged before then is still accepted (no
  record rewritten, N unchanged). Judge-file texts no longer name the removed Windows scripts;
  `scripts/check_agent_access.py` removed (judge 68 -> 67 files). `vm/check_data_permissions.py` accepts what the
  runner's own writes give (the 2 FAIL on `visible/state.json`). Found at check C (2026-12-01, before any run) and fixed
  in a follow-up PR (not a judge file): `scripts/check_experiment_ready.py` treats a rerun of a registered version as
  the runner does (protocol lint and preregister commit INFO, not FAIL, when the seal matches), so `vm/so_queue.py` can
  queue the reruns of the pre-lint protocols. **Done when** the rule's checks A-C pass (the tool
  reproduces the 11 saved rerun outputs and the smoke output byte for byte; after the deploy `11 designs, 0 FAIL`;
  exp04 and exp05 rerun exactly equivalent to their VM reruns with `--expect-n 270`); then `/srv/so/_evidence` may go.
  **Done (2026-12-01):** checks A-C passed (`claude/RESULT_2026-12-01_b9_part1.md`): PR #73 (merge `37e07693`, judge
  `b0493690…`, 67 files) and PR #74 (merge `6a7bcb87`, deployed); exp04 and exp05 EQUIVALENT with `--expect-n 270`.
  `/srv/so/_evidence` deleted the same day (and removed from the VM backup's sources in B9 part 2a).
- [x] **B9 part 2, the judge pull requests before the agents** (review 2026-11-17, proposal B9; split by Nicolas on
  2026-12-01 into 2a and 2b, each with its own pre-stated rule and its own equivalence check on exp04 and exp05):
  - [x] **2a, refusals and guards** (rule `claude/RULE_2026-12-01_b9_part2a_check.md`; no report field changes, no
    declared change):
    - the runner rejects a stale job: its experiments/ must equal the deployed judge's outside its own folder, and a
      job commit older than the judge must also have the judge's copy of its own folder (until then such a job was
      accepted and ran the old copy); `add --commit` checks `design.py` in that commit. ("`run_queue.py add` runs the
      pre-registration check" is dropped: `vm/so_queue.py` runs the readiness check with the trial log before `add`);
    - the protocol lint accepts a section heading at any level (`### 3.1 Data sources` crashed exp14 twice);
    - the family budget enforced from `records/family_ledger.csv` (seeded with the eleven versions run so far);
    - imports from another experiment folder refused for new versions (registered versions still rerun);
    - the V reference hash pinned in `so/config.py` (D7); `assert` replaced by `raise` in `so/core/external_data.py`
      and the holdout checks of `so/features/vix_features.py` (D8); frame and traceback attributes added to the
      preflight's banned names (review 2026-11-14, R1);
    - a job's claim removed before the run-index append, so an index failure cannot file a finished run twice.

    **Done (2026-12-01):** checks A-C passed (`claude/RESULT_2026-12-01_b9_part2a.md`): PR #75 (merge `9cf0439a`, judge
    `d2dbc82d…`, 67 files, deployed); exp04 and exp05 EQUIVALENT with `--expect-n 270`. Nicolas's full suite run on
    main (2026-12-02) passed after a stray worktree folder `~` in the Windows clone (a VM line run on Windows) was
    removed: `test_holdout.py`'s flag scan had found its copies.
  - [x] **2b, report lines** (rule `claude/RULE_2026-12-02_b9_part2b_check.md`, declared change
    `b9-part2b-2026-12-02`; no score, decision, verdict part or grade changes):
    - an early-stopped random-timing p-value printed as a bound ("at least ..., stopped early"), with the plain count
      of the registered draws at or above the path (report.md only);
    - intraday designs: the path's non-base sessions and spells, and the draw entries that could not be placed,
      instead of daily switches (`baseline_dict.random_timing_non_base_session_count`, `random_timing_spell_count`,
      `random_timing_intraday_skip_count`, intraday reports only);
    - the distance to the bar (section 1.1, point 3): `multiple_testing_dict.bar_quarter_excess_sharpe` in every
      report, the smallest quarterly excess Sharpe ratio at or above SR0 at which the deflated Sharpe probability
      reaches 0.95 with the path's T, skew and kurtosis and the verdict's V and N (`null` when undefined or
      unreachable); report.md shows it to 3 decimals next to the path's Sharpe ratio and the plain count;
    - the holdout label under the holdout rule (section 1.1, point 5): `holdout_label_dict` in holdout reports only
      (confirmed / not confirmed / invalid), a line under the verdict in report.md and in the print of
      `scripts/holdout_evaluate.py`; no ledger column.

    **Done (2026-12-02):** checks A-C passed (`claude/RESULT_2026-12-02_b9_part2b.md`): PR #76 (merge `a8ddcb5a`, judge
    `d2ea2bf5…`, 67 files, deployed); exp04 and exp05 EQUIVALENT with `--expect-n 270`, the only explained line being
    the declared change (`multiple_testing_dict.bar_quarter_excess_sharpe`: only in the new run). B9 is complete.

## R4b. Total returns: dividends and T-bill interest (decided 2026-10-29; before any agent runs)

- [x] Nicolas supplies SPY dividends (ex-date, pay date, amount) and the daily 3-month T-bill rate from 2005
  (`docs/STAGE1_RESEARCH_PLAN.md` 5.1); both registered in `docs/DATA_SOURCES.md` with their availability clocks.
  Done 2026-11-09: ingested by `stock_overflow_infra` (State Street, cross-checked against Yahoo; FRED/ALFRED DTB3 with
  vintages) and registered as `SPY_DIVIDENDS` and `TBILL_3M` (PR #30).
- [x] Engine and baselines: dividends credited to shares held at the previous close, at the ex-date open; cash earns
  the T-bill rate (first release, 91-day investment yield); buy-and-hold reinvests at the ex-date fill; buy-and-hold,
  constant-exposure and random-timing baselines on the same basis; the report states the basis (PR #31, 2026-11-09).
- [x] Tests on synthetic data (`tests/test_total_return.py`, a minute-mode replay test); `docs/RUNNER_DESIGN.md`
  updated. Sanity check on the development view, 2005-2024: buy-and-hold 8.19% a year price only, 10.24% total return;
  all cash 1.64% a year.
- [x] Then the full rerun of the nine (see C), after the counted check of the deflated Sharpe ratio (judge v1 freeze).
  **Done 2026-11-09/10** (judge v1 baseline).

**Done when** every verdict compares total returns on both sides.

## Linux VM: the judge on so-vm (decided 2026-11-18; `claude/DESIGN_2026-11-18_linux_vm.md`)

- [x] **The judge runs on so-vm since 2026-11-29 15:15:58 Doha** (VirtualBox on VT-x, Ubuntu Server 26.04.1, SSH over
  Tailscale): the 11 equivalence reruns came out equivalent (`claude/RESULT_2026-11-29_vm_equivalence_reruns.md`), the
  data were copied with a whole-tree manifest compare, and the first VM job (an exp15 smoke rerun at `a73cdb1`, judge
  `4e289c38`) was exactly equivalent to its Windows reference. The Windows runner is disabled (STOP set), not removed.
- [x] The `vm/` tools after the switch (design section 11, step 9): `libgomp1` and the 48-hour job timeout in
  `vm/setup_vm.sh`, which keeps the runner's enabled state; an import check as so_runner (`vm/check_imports.py`, in
  `vm/check_vm_access.sh` and so in CI `linux-setup`); deploy and queue ported to Python (`vm/so_deploy.py`,
  `vm/so_queue.py`). Merging stays on Windows (`scripts/nico_merge.ps1`). Judge hash unchanged.
- [x] **The VM's nightly NAS backup** (2026-11-29, PR #68/#69): restic as root on so-vm, its own repository on the
  NAS (`vm/backup/`); first snapshot and restore test clean on 2026-11-29. nicodesktop's "SO Backup" keeps the quarantine.
- [x] **Step 11, retirement of the Windows runner** (decided 2026-11-29: now, not after a week; done 2026-11-29): the
  Windows runner and agent scripts and the `windows-setup` CI job removed; `linux-setup` a required check; on
  nicodesktop the task "SO queue runner", the accounts so_runner and so_agent with their profiles, the groups
  so_grade_readers and so_status_readers and their permission entries, `runner_workspace` and `agent_workspace`
  removed; Windows store04 renamed `store04_experiments_retired_20261129`; the Windows backup's sources updated.
  `windows-tests` stays (Nicolas runs the suites on Windows). `/srv/so/_evidence` stayed until B9 part 1 (deleted
  2026-12-01).
- [x] **The raw data on the VM: a read-only, on-demand mount instead of the nightly push** (decided 2026-11-29,
  replaces design section 8's push): the Windows ingest stays the only writer of the raw zone; nicodesktop shares that
  one folder (`stock_overflow_infra/vm_share/`: share `so_raw`, account `so_vmraw`, read-only, encrypted) and so-vm
  mounts it at `/srv/so/quarantine/store01_rawzone` only for a view refresh or a holdout evaluation (`vm/so_raw.sh`,
  CI against Samba). The refresh and its pipeline run on the VM and write the rest of the VM's quarantine. The old
  laptop share and its account were removed. No more bad-tick corrections (decided 2026-11-29): raw has one writer.
- Moved to B9 (decided 2026-11-29; B9 part 1 since 2026-12-01): `scripts/check_equivalence.py` enforcing the
  "explained by N" reading and the RULE wording of 2026-11-24 (decisions 6-7), tested first on the saved outputs of the
  11 reruns and the smoke run. The migration does not need numbers to match beyond what was checked (Nicolas,
  2026-11-29).

## R5. Stage 1 build: planner and blind coder (decided; restated for so-vm on 2026-12-02)

*Restated by Nicolas and Claude at the start of R5 (2026-12-02). The Linux VM migration already built what the earlier
text described for Windows (the planner's own account, the coder out of the grades group, per-account egress rules), so
those items are ticked here with where they live. The Windows-era wording is in the git history.*

**Decisions (Nicolas, 2026-12-02):**
1. **Runtime: both agents run in Claude Code on so-vm, signed in to Nicolas's Claude Pro plan** (no separate key and no
   extra spending for now; the plan's extra usage stays off, so the plan is the hard spend limit). Planner: so_planner,
   Claude Opus 5.5, interactive, as built on 2026-11-19. Coder: so_agent, **Claude Sonnet 5.5 pinned** (Opus 5.5 by
   escalation for a shared module), interactive over SSH. This replaces the 2026-11-18 choice of Cursor for the coder:
   Cursor's own web search, web fetch and browser run outside the VM (on Cursor's side or on nicosls), and only a
   setting that the agent's user can change turns them off, while Claude Code's web tools are removed by the root-owned
   managed settings. Cursor (legacy Pro plan) stays as the fallback coder. Planner, coder and Nicolas's own chats share the
   plan's usage limits; extra spending is considered only if they prove too small (measured by the bake-off below).
2. **Fallback, kept as an option (not built):** the system's own API key in a Claude Console organization used for
   nothing else, with web search and web fetch switched off for the organization (refused on Anthropic's side) and a
   provider-side monthly spend limit of USD 25 (design 10.2).
3. **Accepted limit for stage 1:** the coder runs Python (its tests), so code it writes on purpose could use the plan's
   sign-in to ask the provider's servers for a web search. The managed settings block it for accidental use; deliberate
   use needs a script that Nicolas sees in the pull request; only the fallback (2) closes it.
4. **Grades unchanged (no judge change):** the planner's brief lists every failed part of each run in words, no numbers,
   generated on Nicolas's side from the reports, so a run graded "not better than buy-and-hold" whose random timing also
   failed shows both. A reordered or richer grade waits for a later judge pull request (review 2026-11-17).
5. **The designing model** is recorded as a "Designed by:" line in `PROTOCOL.md` (dated model ids and their training
   cutoffs), sealed by the design-folder hash that every trial row carries, and linted by
   `scripts/check_experiment_ready.py`. A manifest field waits for a later judge pull request.
6. **A plan reaches the coder** only when Nicolas copies it into a folder that only he writes and so_agent reads; the
   copy is his approval of the plan.
7. **Isolation:** the so-vm accounts, groups, nftables egress rules, allow-list proxies and the push helper
   (`vm/README.md`). The container option is dropped; the design-code sandbox stays in R7.
8. **Agents' rules and hand-offs (Nicolas, 2026-12-02, third R5 pull request):** the planner's rules are a root-owned
   `CLAUDE.md` in its home (it cannot read the repository); both agents read a managed `/etc/claude-code/CLAUDE.md`
   (kill switch, a refusal is a boundary and no command is suggested to get around it, no broker or money, no result
   numbers); the coder reads `CLAUDE.md` -> `AGENTS.md` and `docs/agents/MAP.md`. The plan inbox is
   `/srv/so/plans/approved` (nico writes, so_agent reads; outside so_agent's home). Auto memory is off and the helpers
   that can reach the web (`web-fetch`, `claude-code-guide`) are denied (the planner's helper listed web tools that the
   deny rules blocked, checked by hand 2026-12-02). The coder's proxy no longer allows `claude.ai` and `claude.com`
   (sign-in pages; tested by hand: the signed-in coder works without them). The Opus escalation is automatic but
   triggered by the approved plan ("Coder model: opus (shared module)" -> the `module-builder` helper). Nicolas may edit
   a plan before approving it ("Edited by Nicolas:"), and keeps queueing every run until R6. The research brief is
   written by Nicolas with Claude in a chat (web), before selection, in the selection pull request.
9. **Reviewed memory (Nicolas, 2026-12-02):** the agents become more efficient by proposing knowledge that Nicolas
   merges (design section 8): the map, the coder's component catalog and lessons, the planner's lessons. Stage 1, not
   R9.
10. **The planner's brief and the coder's data dictionary (Nicolas, 2026-12-02, fourth R5 pull request; recorded in
   `claude/DECISIONS_2026-12-02_r5_pr4.md`, project docs):** the brief is generated on so-vm by Nicolas
   (`vm/so_brief.py`, a dry run with a diff and a hash, then `--apply --expect-hash`) from the repository and the
   runner's records, and is not kept in git. Our numbers stay out of the planner's copy of the idea list through
   nicolas-only blocks in `docs/IDEA_LIST.md`, an allow-list of the idea-entry fields and a scan that stops the build;
   Nicolas reads the diff before installing. `RUNS.md` lists every graded run (no rejected jobs), one block per
   experiment and protocol version with the latest run as the record and the reruns under it; failed parts use the
   fixed sentences of `so/runner/grade.py`. **Published effect sizes may reach the planner** with their citation, sample
   period and out-of-sample status (the overlap with our span is flagged), except figures from samples that run past
   2024; never a number we computed. The planner's lessons live only in the brief (`PLANNER_LESSONS.md`, edited by
   Nicolas). Refresh: by hand after each records pull request and each graded run. The data dictionary
   (`docs/agents/DATA_DICTIONARY.md`, a separate pull request) is written by hand from the code, prints coverage and
   development-span dates, lists ordinary columns one by one and families of columns as a pattern.

**Items:**
- [x] **Code-running agents have no general internet** (only GitHub through the push helper; a "protect the results"
  restriction, decided 2026-11-04, design 10.1): done on so-vm for every process the agent accounts run (checked
  2026-11-21: so_agent has no network and no name lookups; so_planner reaches only its proxy to four Anthropic hosts,
  with WebSearch and WebFetch denied). The coder's Claude Code runs under managed settings without web tools or
  web-capable helpers, with its own proxy to `api.anthropic.com` and `platform.claude.com` only (PR #78 and the third
  R5 pull request, decision 8). What stays open is the accepted limit (decision 3).
- [x] **The planner has its own account and the coder is out of the grades group** (decided 2026-11-03): done by the
  migration (`vm/setup_vm.sh`, 2026-11-19): so_planner is in `so_grade_readers` only, so_agent in `so_status_readers`
  only, and so_agent cannot reach `queue/pending`.
- [x] **How agents are isolated** (decided 2026-11-04): decision 7.
- [x] **Agent runtime and model** (design section 12; `claude/PROPOSAL_2026-10-29_models_and_setups.md`): decision 1,
  fallback decision 2.
- [x] **The `vm/` pull request for the coder** (PR #78, 2026-12-02; the planner and the coder checked by hand the same
  day): Claude Code for so_agent (the managed settings file is one per machine,
  so it holds what both accounts share and the planner's stricter rules go in a root-owned user settings file); its own
  proxy to `api.anthropic.com`; Claude Code updated from 2.1.311 (recorded in `vm/versions.env`); the planner may read
  `control/STOP`; `vm/check_vm_access.sh` checks for all of it.
- [x] **Training-cutoff evaluation** (design 11, decided 2026-11-04): Claude Opus 5.5 and Sonnet 5.5 were trained on
  data up to June 2026 (Anthropic's model pages, checked 2026-12-02 and 2026-12-06), so data from 2026-07-01 is clean
  for their designs. Each design's window comes from its "Designed by:" line. Procedure written 2026-12-06 (design
  11): a second line of the design's one holdout look, from the same run, reported to Nicolas only; applied per pass.
- [~] **Trial rows and manifests record the model(s) that designed the experiment** (moved from R3; design section 1):
  decision 5 done in the third R5 pull request (the "Designed by:" line in the template, `records/designing_models.csv`,
  the check in `scripts/check_experiment_ready.py` with its test; not in CI's lint, which cannot read the trial log);
  the manifest field later (a judge pull request). Not blocking R6 (readiness review 2026-12-06): the sealed
  `PROTOCOL.md` line already traces it; the field goes into the next judge pull request made for another reason.
- [x] **A numbers-free brief for the planner** (review 2026-11-04, point C): the idea list without numbers, the family
  ledger (`records/family_ledger.csv`) and the failed parts of every graded run (decision 4), built on so-vm into
  `/home/so_planner/planner/brief` by `vm/so_brief.py` (decision 10; fourth R5 pull request, with the nicolas-only
  blocks in `docs/IDEA_LIST.md` and a test in `tests/test_tools.py`). First built and installed by Nicolas on
  2026-12-03 (from `6322a176`; 20 idea entries, 31 graded runs, no problems; files read by Nicolas); refreshed
  2026-12-06 from `d3a3c4a6` (only the README's commit line changed; `BRIEF_HASH=371aad21000b`): files `nico:so_planner`
  640 in a setgid 2750 folder, readable and not writable by so_planner (checked). Refreshed by hand after each records
  pull request and each graded run (`vm/README.md`).
  `docs/STAGE1_RESEARCH_PLAN.md`, this roadmap and the results-log rows stay Nicolas's records.
- [x] **A data dictionary for the blind coder:** the columns, types and availability clocks of every registered source,
  without values (the coder cannot read the data folder): `docs/agents/DATA_DICTIONARY.md` (decision 10; fifth R5 pull
  request, 2026-12-03), written from the code and checked against the file headers on so-vm; protected, in the map.
- [x] **Ready-made components and short documentation** (Nicolas, 2026-12-02): shared helpers and a catalog of them, so
  an experiment is mostly assembly and costs the coder fewer turns. A shared helper is extended, never changed after a
  design has run with it (a change gives every design that imports it a new helper hash and so a new protocol version).
  Done 2026-12-03 (sixth R5 pull request): `docs/agents/COMPONENT_CATALOG.md` has an entry for every helper a design
  imports today, the runner interfaces and the test helpers. The helper hash covers whole files, so a file in a
  registered helper hash (`rule_design.py`, `view_history.py`, `barrier_labels.py`) is frozen byte for byte and
  "extend" means a new module (`module-builder.md`, `FILE_FORMATS.md` say so); `tests/test_tools.py`
  (`test_frozen_helpers`) fails in CI when a frozen file changes. No helper needed extending; no judge file changed.
- [x] Idea list: drafted with sources, family ledger and data needs (`docs/STAGE1_RESEARCH_PLAN.md`, 2026-10-29);
  existing experiments count against their family (decided 2026-10-29). A living list (2026-12-06): Nicolas edits it
  in his pull requests; the brief carries it to the planner.
- [x] File formats: idea entry and plan file (design section 12; the job, the technical status and the graded summary
  exist since R4): `docs/agents/FILE_FORMATS.md` (third R5 pull request), with the knowledge entries.
- [~] Planner prompt and rules: most promising first; budget 5 variants per idea, 3 ideas per family; grades and failed
  parts only; checks STOP before each step. Rules written (`vm/claude/planner-CLAUDE.md`, `vm/claude/managed-CLAUDE.md`,
  third R5 pull request); proved in the first supervised cycle.
- [~] Coder prompt and rules: follow the plan exactly; tests; pull request on `agent/**` through `so-git`; technical
  status only; checks STOP before each step. Claude Code reads them from the clone; the Cursor rules stay for the
  fallback. Rules written (`CLAUDE.md`, `AGENTS.md`, `.claude/agents/module-builder.md`, third R5 pull request); tested
  by the bake-off of 2026-12-06 (followed in both tasks except one: the reuse task committed while a suite failed;
  lesson L-20261206-01); proved in the first supervised cycle.
- [x] `AGENTS.md` updated for the two roles and for so-vm (paths, Python, `so-git`, no `queue/pending`; third R5 pull
  request).
- [x] **Reviewed memory** (decision 9; design section 8; moved here from R9 "Lessons and failure log"): the map
  `docs/agents/MAP.md`, the skeletons of `docs/agents/COMPONENT_CATALOG.md` and `docs/agents/CODER_LESSONS.md`, and
  the rules that every pull request ends with a "Lessons" section (third R5 pull request); the catalog's entries for
  the existing helpers (sixth R5 pull request, 2026-12-03). Usage baseline recorded by the bake-off (2026-12-06,
  `claude/RESULT_2026-12-06_r5_bakeoff.md`, project docs; rerun later with the same plans and prompt). The
  planner's lessons file `PLANNER_LESSONS.md` (decision 10) was created empty by the first brief build (2026-12-03);
  Nicolas adds the lessons he accepts by hand.
- [x] The VM backup also saves the plans and the brief (`/home/so_planner/planner`, `/srv/so/plans`):
  `vm/backup/sources.txt` (fourth R5 pull request), installed on so-vm; nightly backup with the new sources checked
  2026-12-06 (`exit 0 backup and check done`).
- [x] **Bake-off on synthetic data** (done 2026-12-06: scored, closed, never merged; usage baseline, scores and
  findings in `claude/RESULT_2026-12-06_r5_bakeoff.md`, project docs) (proposal 2026-10-29 section 6, reduced): one
  reuse task and one new-module task with Claude Code as so_agent, on a scratch branch that is never queued; it
  measures the work against the plan's usage limits and the fidelity to the plan before the first supervised cycle.
- [ ] Optional: a GitHub ruleset that lets non-admins create and update only `agent/**` branches (design 10.3), so the
  rule holds on GitHub's side too.
- [x] Revisit the size of `scripts/run_queue.py`: closed 2026-12-02. R5 adds no container or account runner, so there is
  no reason to split it now (it stays an option for a later judge pull request).

## R6. Stage 1 supervised cycles

*Readiness review 2026-12-06 (`claude/DECISIONS_2026-12-06_r5_readiness.md`, project docs): nothing left open in R5
blocks the first cycle; no reset before the flip.*

- [ ] Nicolas reviews and approves every pull request before its job is queued (this replaces the sandbox in stage 1).
- [~] Nicolas reads every result email and acts as auditor (veto only); a veto is recorded against the graded pass.
  Format and criteria decided 2026-12-06 (design 6.5): a file on so-vm only Nicolas reads and writes, never in git;
  `vm/so_brief.py` shows the decision in `RUNS.md`. The code is written when the first pass arrives.
- [x] Flip `records/agent_phase.txt` to `agents` (2026-12-06, before the first supervised cycle): no more resets. From
  then on no number of an agent-era run goes into the repository, and **agent-era runs get no row in
  `docs/RESULTS_LOG.md`** (decided 2026-12-06: the coder reads the log and is blind to grades; the planner cannot read
  the repository); their record is the run index, the grade files and the brief on so-vm.
- [x] A short runbook for the first cycle (planner plan, selection pull request, copy to `approved/`, coder, tests pull
  request, merge and deploy, preregister commit, queue, email, brief refresh): `claude/RUNBOOK_2026-12-06_cycle1.md`
  (project docs), used for cycle 1 (exp16, idea X1, run 2026-12-07).
- [ ] A pass is frozen (commit + tag), a forward protocol is written for it (design 11), and paper trading starts;
  the rest keeps running. Its duration is set per strategy (about 2-3 months intended): a mechanical and behavioural
  check, not proof of an edge (decided 2026-11-04).

- [x] **Audit AUD-20261207** (2026-12-07/08, project document `claude/AUDIT_AUD-20261207_IMPROVEMENT_REPORT.md`): all
  seven strategic recommendations R-1 to R-7 adopted by Nicolas on 2026-12-08. R-1's rules are in the stage-1 plan
  (section 1.1); the readiness check runs as so_runner (M10-03); plans reach the coder without grades (M10-01).
- [~] The rest of the audit's work (2026-12-10): done are the non-scoring judge pull requests (PR-J1, with R-2), the
  scoring one (PR-J2), the data pipeline (R-3), R-4, and the start page, runbooks and watcher (R-5).
  Left: the specification pages of R-5, R-7's corrections to the README and
  `docs/RUNNER_DESIGN.md`, and R-6 with R7.

**Done when** several cycles ran with no integrity problem.

## R7. Before stage 2 (unattended); all required

*Rewritten 2026-12-10 for so-vm (audit AUD-20261207, R-7 and M2-04). The Windows items (NTFS quotas, the Windows CI and
setup scripts, base Python in Nicolas's profile) are gone with the Windows judge; their text is in the git history.
"Done" means built and deployed; the next audit checks it in code.*

**Open:**

- [ ] **The A4 sandbox under so_design** (design 3.2; audit R-6, with M4-03): design code in its own account, with no
  network, data root, records or secrets; rows fed point in time by the runner, decisions back. Also closes two
  channels: design code running as so_runner could copy numbers into `visible/` (2026-11-03) and can write
  `store04_experiments/judge/`. One judge change with a full equivalence rerun that includes a minute design.
- [x] **The plan bound to what is built** (M11-01): the approved plan's hash in the protocol, checked by the readiness
  check; with it, N may only grow (M6-02). Built 2026-12-10 (PR #113).
- [ ] **The queued path tested end to end** (M8-02): one slow-set test on synthetic data, from a queued job to the
  ledger row, in a real child process.
- [ ] **An alert when so-vm itself is off.** The watcher runs on so-vm and cannot report that. It needs a second
  place, and a channel other than so-vm's own mail relay (M12-01).
- [ ] **A rebuild rehearsal** (M9-06): `docs/RUNBOOKS.md` section 3.3 done once on a scratch machine, timed, and the
  file restore of section 3.2 tried.
- [ ] **Memory headroom** for the heaviest planned design: exp01 comes close to the VM's 48 GB; a heavier minute design
  would be killed, resumed twice and filed as failed.
- [ ] **A copy of the records in a second place** (M2-03): today every copy is on one NAS at one site. Nicolas chooses.
- [ ] **What STOP means when nobody is watching** (M13-01): today it is the kill switch, the deploy lock and the sign
  that no agent works. Stage 2 needs at least the last one separate.
- [ ] **The coder's model endpoint** (M10-04): accepted for stage 1 (R5 decision 3). For stage 2, either the system's
  own API key with the web tools switched off for the organization (R5 decision 2), or an explicit acceptance.

**Done:**

- [x] The audit's S2 findings: code the coder writes never runs as nico (M10-03, PR #97); the scrubber (M10-02) and the
  results-log refusal (M6-04, PR #98); everything the judge reaches is protected, tests included (M5-01, M8-01,
  PR #100); grades never reach the coder through a plan (M10-01, PR #110).
- [x] GitHub: the required checks are pinned to GitHub Actions and code-owner review is required (M6-08, M6-09); the
  agent has its own GitHub account. (The optional `agent/**` ruleset is in R5.)
- [x] The nightly backup on the NAS, with the development view since 2026-12-09 (M9-01), and a logged restore test of
  the records (M12-04).
- [x] The watcher and the status command, with the token's expiry on the alert list (M12-01, M13-02, PR #111).
- [x] Setup reproduces the machine (`vm/setup_vm.sh`, run twice by every CI run), and no extra instruction files reach
  the coder (M10-05).
- [x] A start page and failure runbooks, the agents' failure modes included (M3-04, M11-03): `docs/START_HERE.md`,
  `docs/RUNBOOKS.md`.

**Later, with the target roles (R9), not needed for stage 2:** so_agent renamed so_code, so_web created, and their own
network rules.

## R8. Stage 2 and 3

- [ ] Stage 2: unattended with low budgets. Stage 3: budgets raised. Each only after the previous ran cleanly.

## R9. Towards the target system (when needed)

- [ ] Research agents (≤3, web read/search only, no shell) and research orchestrator; idea list becomes the strategy
  registry.
- [ ] Auditor agent (veto only, sees everything).
- [ ] Codifier orchestrator and code reviewer split from the coder.
- [ ] Screening as a flag of the full run (proposed) and daily digest.
- [ ] Source registration with availability clocks and truncation test; then the data agent (postponed).
- [ ] Failure log (the lessons moved to R5 as "Reviewed memory", 2026-12-02).

## Small items carried over

- [ ] Inspect `D:\stock_overflow\archive` (keep, merge into quarantine, or delete).
- [ ] About 10 in-window minute rows in public git history (`7c024ba`).
- [x] (fixed 2026-11-17, PR #54: native calls checked by exit code) `scripts/deploy_runner.ps1` sets `$ErrorActionPreference = "Stop"`: in Windows PowerShell 5 git's message on
  stderr at checkout ends the script before `refs/deployed` is set (2026-11-13; a second run finished the deploy).
  Handle git's stderr instead (check `$LASTEXITCODE` only).
- [x] (moot 2026-12-01: the script is removed, B9 part 1) `scripts/check_agent_access.py` leaves an empty
  `access_probe_*.tmp` in `queue/pending` where `so_agent` may not delete (found 2026-11-13). The runner and the reset
  count `*.json` only.
- [ ] `so_runner` (and so design code, until R7 A4) can write under `store04_experiments/judge/`: the content hash
  catches a careless edit of `v_reference.json`, not a deliberate rebuild, which shows only as a changed reference hash
  in the reports and the equivalence check. Options: pin the expected hash in a protected record (review D7), or a
  read-only grant for `so_runner` on `judge/` in `scripts/setup_so_runner.ps1` (Nicolas to decide).
- [ ] The preflight walks only `experiments/` imports (closed by R7's sandbox).
- [ ] Next judge pull request made for another reason: `scripts/append_results_log.py` says it writes grade rows in the
  `agents` phase; since 2026-12-06 it is not run then (no agent-era rows in git). Correct its text, or make it refuse
  in that phase; add the manifest "Designed by" field (R5).
- [x] (2026-12-06) `test_execute_notebook.py` needs the `venv-main` kernel registered where it runs: on so-vm
  `vm/setup_vm.sh` step 7 registers it inside the shared venv (`--sys-prefix`, seen by every account) and
  `vm/check_vm_access.sh` checks it; the suite also puts the workspace root on `sys.path` (so-vm has no editable install).
