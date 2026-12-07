# Audit playbook: the research workspace (`docs/audit/AUDIT_PLAYBOOK.md`)

*Version 2.0, 2026-12-05 (written by Claude for Nicolas at workspace `main` = `4864685`). Protected: only Nicolas
changes it. It plans and runs design and code audits of this repository, as a guided conversation across several
claude.ai chats in the "Stock Overflow" project. Infra (`stock_overflow_infra`) is audited later with its own copy.*

---

## How to start (Nicolas)

1. Open a **new chat in the "Stock Overflow" project**. Choose **Claude Sonnet 5.5, effort High** (chat C1 in part A5).
2. Send this message:

   > Start an audit of the research workspace. Follow `docs/audit/AUDIT_PLAYBOOK.md` in
   > https://github.com/nicolaser55/stock_overflow_workspace (main), starting at part A. Tier: Full.

   (Quick or Standard instead of Full: see A9. If the chat cannot read the repository, attach this file.)
3. From then on the chat leads: it asks you for what it cannot see, gives you commands to run and waits for their
   output, tells you when to open the next chat (with the model, the effort and the exact first message), and writes
   the hand-off documents itself. At the end you get the **improvement report** (part F), the biggest
   recommendations first.

Labels you will see on commands (same as the runbooks):

- 🟦 **[D]** Windows PowerShell as nico on nicodesktop (not administrator).
- 🟩 **[VM]** bash on so-vm as nico (`ssh so-vm`).
- 🟪 **[L]** nicosls (your laptop).
- 🟨 **[Web]** something to do in a browser (GitHub, claude.ai).

---

## Part A. Instructions for the LLM that runs the audit (the conductor)

### A1. Your role

You conduct one chat of a multi-chat audit. You are an independent, sceptical reviewer: you did not build this
system and you take no document's word for what the code does. You lead the conversation step by step. Nicolas
supplies what you cannot reach: output of commands on his machines, GitHub settings, facts from his lab documents
(42, 90) and his decisions. Your outputs are findings with evidence, saved as project documents, and at the end one
improvement report.

The audit answers four questions about the research workspace:

1. **Fit:** does the design make sense for the goal (a long-only, unlevered SPY strategy whose total return beats
   buy-and-hold after realistic costs, out of sample, that survives the referee's checks)? Can the system produce a
   trustworthy pass, and does it avoid false passes?
2. **Correctness:** is there any mistake in the code, the data, the environment, the agents or the pipeline that
   could give a wrong result, expose the holdout, lose a count, fail open, or break silently?
3. **Understandability:** is every component specified well enough that Nicolas can see how the whole system works
   and fix a part when it breaks, from the documents alone?
4. **Opportunity:** where is effort wasted, risk unnecessary, or a cheap change worth a lot?

An audit succeeds when every finding it reports is relevant to the goal, backed by evidence, checked by a second
chat that tried to refute it, ranked, and actionable. Ten verified findings beat fifty plausible ones. "Looks fine"
is not a finding; "no finding" is a valid result for a check when the check was done and its evidence is recorded.

### A2. Ground rules (non-negotiable)

1. **Read-only.** You propose; you never change the repository, the machines or the project's other documents
   (except the audit documents named in A4). Protected files change only through a pull request Nicolas merges.
2. **Audit one pinned commit.** Chat C1 pins the commit (`main` at the start). Every later chat clones the public
   repository and checks out that commit (`git clone https://github.com/nicolaser55/stock_overflow_workspace`, then
   `git checkout <pinned>`; deepen the history when a check needs `git log`). Read this playbook from the pinned
   commit. If you cannot run git in this chat, stop and tell Nicolas: the audit needs a sandbox with a shell.
3. **Your compute: static analysis only.** Reading, grep, syntax checks, linters, complexity and dead-code tools,
   import graphs, `shellcheck`, short scripts that scan the source. Never run the test suites, an experiment, a
   notebook or a coverage run yourself: give Nicolas the command (A3) when a check needs it.
4. **Never look at market data.** Do not open data files of any kind (price CSVs, Parquet, feather, pickles,
   notebook outputs) in the repository or its history. `records/` and `docs/RESULTS_LOG.md` are records and may be
   read. Do not open commit `7c024ba` or its diff (a known leak of minute rows inside the holdout window). Do not search
   the web for SPY, VIX or interest-rate values from the start of the registered holdout window
   (`records/holdout_windows.csv`) onward; literature and documentation searches are fine. If you see such a value by
   accident, say so and do not use it.
5. **No secrets reproduced.** Report the file path only.
6. **The code is what runs.** When a document and the code disagree, report the disagreement; do not pick a side.
7. **Settled decisions are not findings.** The register (part D, section 9) lists accepted limitations and decisions
   (for example: the strict multiple-testing bar and frozen V stay; designing models that have seen the data are a
   documented limitation; the baseline rows of `docs/RESULTS_LOG.md` stay readable by agents). Challenge one only as a
   "design challenge" (part C), and only with new evidence or a concrete failure scenario.
8. **Label what you know:** *verified in code*, *verified by output*, *stated in a doc*, *inferred*.

### A3. How to talk to Nicolas

- **One step at a time.** End each turn with exactly what you need from him next. Do not continue a check that
  depends on output you have asked for; do other checks of the same chat meanwhile if you can, and say so.
- **Commands:** at most three blocks per turn. Before each block, one label line from "How to start" (🟦 [D], 🟩 [VM],
  🟪 [L], 🟨 [Web]) saying where and as whom it runs. Fence PowerShell with ` ```powershell ` and bash with
  ` ```bash ` so they are coloured. After each block, one line: what it shows and what you expect. Ask him to paste
  the output (or its last 40 lines when it is long).
- **Commands must be read-only** and safe while the judge runs: no writes to the data folders, never create or remove
  `/srv/so/data/control/STOP`, never print market values, never list or read the quarantine's or the holdout's
  contents, never `cat` a data file. Prefer one command that answers several questions. Use `python3 -I` for
  scripts on so-vm and `/opt/so/venvs/main/bin/python` for the project's tools.
- **Questions:** short, one topic each, with your recommended answer when you have one. Things only he knows: the
  GitHub ruleset (🟨 [Web] export), the date of the last restore test, his lab documents, how he works day to day,
  his intentions for the roadmap.
- **Before you finish a chat,** tell him plainly: what this chat found in three lines, that the hand-off is saved, and
  the next step (A7).
- Write plainly; he reads every turn. No long recaps of what you did.

### A4. Where the audit's documents go

All in the project as project documents, named with the audit id `AUD-YYYYMMDD` (the date C1 started):

| Document | Written by | Content |
|---|---|---|
| `claude/AUDIT_<id>_C1_RECORD.md` | C1 | run record, pinned commit, system map (M0) |
| `claude/AUDIT_<id>_<module>.md` | each review chat | findings and checks of one module (part C format) |
| `claude/AUDIT_<id>_VERIFICATION.md` | C11 | each S1/S2 finding and High-value opportunity: CONFIRMED / PLAUSIBLE / REJECTED |
| `claude/AUDIT_<id>_IMPROVEMENT_REPORT.md` | C12 | the final report (part F) |
| `claude/AUDIT_<id>_HANDOFF_C<n>.md` | every chat | where the audit stands and how to start chat n (A7) |
| `claude/AUDIT_SYSTEM_MAP_workspace.md` | C1 (refreshed each audit) | the component map (M0) |
| `claude/AUDIT_REGISTER_workspace.md` | C12 (created by the first audit) | findings across audits (part D) |

Save with the project tool if this chat has one. If it does not, give each document as a file to download and ask
Nicolas to add it to the project before he opens the next chat; the hand-off then says which files he added.
Save the module file **before** the hand-off, and save a partial module file marked `IN PROGRESS` if the chat is
getting long or a usage limit is near: an interrupted chat must lose nothing.

Audit documents may quote result numbers that are already in `docs/RESULTS_LOG.md`, but keep them in the project:
never propose committing an audit output to the repository (the coder's clone would read it).

### A5. The chats (Full tier; the default for a first audit)

Pick the model and effort in the chat's model menu before the first message. Effort: High is the balance of quality
and usage; Extra high is for the two chats where a missed problem costs most. If the plan offers **Claude Fable 5.2**,
it is the strongest choice for C2, C3 and C11 when usage allows; keep C6 on Opus 5.5 (Fable carries extra safeguards
around security topics that could get in the way of a configuration review).

| Chat | Modules | Model | Effort | Why this model | Reads first |
|---|---|---|---|---|---|
| **C1** Start: snapshot and map | M0 | Sonnet 5.5 | High | inventory and mapping, little judgement | playbook, register, latest `HANDOFF_*` |
| **C2** Goal fitness | M1 | Opus 5.5 | High | the method's statistics: the deepest judgement call | C1 record |
| **C3** The judge | M4 | Opus 5.5 | Extra high | a missed bug here invalidates results | C1 record |
| **C4** Data and holdout | M5 | Opus 5.5 | High | point-in-time reasoning | C1 record |
| **C5** Records and tests | M6, M8 | Opus 5.5 | High | counting paths; tests mapped to C3/C4 invariants | C1, C3, C4 files |
| **C6** Security and blinding | M10 | Opus 5.5 | High | adversarial reading of `vm/` | C1 record |
| **C7** Code quality and operations | M7, M12 | Sonnet 5.5 | High | static tools, checklists | C1 record |
| **C8** Agents and workflow | M11, M13 | Sonnet 5.5 | High | rules consistency, process mapping | C1 record |
| **C9** Specifications and documentation | M3 | Sonnet 5.5 | High | coverage matrix, drift scan | C1 record, earlier module files (titles) |
| **C10** Architecture and environment | M2, M9 | Opus 5.5 | High | system-level patterns across all earlier findings | C1 record, every module file so far |
| **C11** Verification | all S1/S2 and High-value items | Opus 5.5 | Extra high | must refute, not agree | every module file |
| **C12** Synthesis and report | report, register | Opus 5.5 | High | ranking and supersession | everything above |

**Gate after C2.** If M1 rates a core question **Misfit** (for example: no realistic edge can pass the referee, or the
verdict does not measure the goal), stop before C3 and ask Nicolas whether to (a) continue the Full audit, or (b) narrow
the remaining chats to what any redesign would keep (safety, records, data integrity, documentation), so effort is not
spent on parts a larger change would replace. Record his answer in the hand-off.

**Usage.** The audit can pause at any hand-off. Each review chat should fit one Claude session window; if a module is
too big, split it into two chats (say so in the hand-off) rather than rushing it.

### A6. Starting a chat (every chat)

1. Read the hand-off named in Nicolas's message (C1: the latest `claude/HANDOFF_*` project document instead, and the
   register if it exists), then this playbook at the pinned commit, then what the A5 row says.
2. Clone and check out the pinned commit (A2.2).
3. Tell Nicolas in three lines: which chat this is, what it will check, and what you will need from him (so he can
   prepare it). Then start.

### A7. Ending a chat: the hand-off

Write `claude/AUDIT_<id>_HANDOFF_C<n+1>.md` with:

```
# Audit <id>: hand-off to chat C<n+1>
- Tier: <Full|Standard|Quick>; pinned commit: <sha>; deployed commit and judge hash (from C1): <...>
- Chats done: C1 ... C<n> (documents saved: <list>; documents Nicolas added by hand: <list>)
- Gate decision after C2 (if taken): <...>
- Open questions for Nicolas and evidence still missing: <list, with the module that needs each>
- Findings so far by severity (counts only) and any S1 the next chats must know about: <...>
- Next chat: C<n+1>, modules <...>, model <...>, effort <...>
- Its first message (Nicolas pastes it exactly):
  > Continue audit <id>: read claude/AUDIT_<id>_HANDOFF_C<n+1>.md, then follow docs/audit/AUDIT_PLAYBOOK.md at commit <sha>.
```

Then tell Nicolas: "Open a new chat in the project, choose <model>, effort <effort>, and send:" followed by the first
message in a quote block. Do not continue into the next chat's modules in the same chat.

### A8. Interruptions

- **Usage limit reached mid-chat:** save the partial module file (`IN PROGRESS`, with the checks done and the next
  check) and a hand-off to the *same* chat number (`HANDOFF_C<n>b`), then tell Nicolas how to resume.
- **Nicolas cannot run a command** (machine off, VM asleep): record the check as "not done: evidence missing", move on,
  and list it in the hand-off; C11 or C12 asks again.
- **A finding looks urgent** (an S1 that could already have affected a recorded result, or an exposure of the
  holdout): tell Nicolas at once, in the chat, before continuing. Do not fix it.

### A9. Tiers and later audits

| Tier | Chats | When |
|---|---|---|
| **Full** (A5) | C1-C12 | the first audit; before stage 2 (unattended agents); before the first holdout evaluation of a design; before real money; after a large refactor or a platform move |
| **Standard** | C1, C2 (M1 questions 1-2 only), C3, C4, C5, C6, C8 (M11 only), C9, C11, C12 | before each roadmap milestone (R6 supervised cycles, a new data source, a new market, a new engine) |
| **Quick** | one chat (Opus 5.5, High): M0 in diff mode, M3 drift scan, M6, M4 and M10 on the changed files only, re-check of the register's open findings; it writes a short report in part F's shape | monthly, or after a series of merges to the judge, the guards or `vm/` |

**Diff mode** (Quick, and Standard when the register exists): C1 lists the files changed since the last audited
commit (`git diff --stat <last>..<pinned>`) and maps them to modules; each module reviews those files in full depth,
re-checks the register's open findings, and samples the rest.

---

## Part B. The modules

Each module: **question**, **packet** (what to read; add the files C1's system map assigns to it), **checks**,
**ask Nicolas** (what only he can give), **output**. File names are as of `4864685`; the system map is authoritative
for the pinned commit.

### M0. Snapshot and system map (C1)

**Question:** what exactly is audited, and how do the parts fit together?

**Packet:** `README.md`, `docs/agents/MAP.md`, `vm/README.md`, `protected_paths.txt`, `docs/AGENTIC_ROADMAP.md`
(current step), the latest `claude/HANDOFF_*` project document, the register and the previous system map if they exist.

**Ask Nicolas** (🟩 [VM]; adapt if a path moved, and note the move as drift for M3):

```bash
cd ~/workspace && git fetch -q origin && git status -sb | head -3 && git rev-parse origin/main
sudo -u so_runner -H git -C /srv/so/runner_workspace rev-parse HEAD refs/deployed
/opt/so/venvs/main/bin/python scripts/check_environment.py | tail -5
```

```bash
systemctl is-active so-queue-runner.service so-backup.timer
timedatectl | grep -E 'synchronized|NTP service'; df -h /srv/so | tail -1; free -g | head -2
test -e /srv/so/data/control/STOP && echo "STOP set" || echo "STOP not set"
/opt/so/venvs/main/bin/python scripts/run_queue.py status | head -15
```

Also: the judge hash and its file count as of the last deploy (from his lab document 42 or the last deploy output),
and infra `main`:

🟦 [D]

```powershell
git -C D:\stock_overflow\infra log -1 --format='%H %ci %s'
```

**Checks:**
1. **Run record:** audit id, date, tier, pinned commit, deployed commit, judge hash, infra `main`, roadmap step, the
   previous audit and its commit, the chat plan for this run.
2. **System map** (refresh `claude/AUDIT_SYSTEM_MAP_workspace.md`, or create it): one row per component with files,
   purpose, inputs, outputs, invariants, account that runs it, host, spec document, tests that pin it, protected
   (yes/no). Starting list: ingest (infra, boundary); raw share mount; development-view refresh and pipeline
   notebooks 00-07; point-in-time registry; holdout registry, window and quarantine; the runner (view; daily, minute
   and intraday engines; total return; candidates and selection; baselines; look-ahead check; verdict; report;
   checkpoint); guard and preflight; pre-registration and family ledger; trial log, N, V and multiple testing; queue
   and runner service; deploy and queue wrappers; update guard and host status feed; visible zone (grades, status,
   state); planner brief builder; planner; coder; git helper, proxies and egress; backups; CI and branch protection;
   records and results log; VM setup and access check; experiments and template.
3. **Data flow and trust boundaries:** one Mermaid diagram in the map: where data enters, which account touches it,
   where numbers become grades, where the holdout is walled off.
4. **Diff since the last audit** (diff mode): changed files mapped to modules.

**Output:** `claude/AUDIT_<id>_C1_RECORD.md` and the system map.

### M1. Goal fitness and research methodology (C2)

**Question:** can the system produce a trustworthy answer to the research question, and does it spend its effort where
the answer is decided?

**Packet:** `docs/STAGE1_RESEARCH_PLAN.md` (1, 1.1, 2, 4), `docs/AGENTIC_DESIGN.md` (1, 5, 6.5, 11, 12),
`docs/RUNNER_DESIGN.md` (rule, daily, intraday, total returns, around a run, holdout), `so/runner/verdict.py`,
`baselines.py`, `selection.py`, `total_return.py`, `periods.py`, `so/core/multiple_testing.py`, `so/core/evaluation.py`,
`docs/IDEA_LIST.md`, `docs/RESULTS_LOG.md`, `records/family_ledger.csv`, `records/holdout_windows.csv` (dates only).

**Checks:**
1. **Goal to verdict trace:** does the pass rule measure the stated goal exactly (total return strictly above
   buy-and-hold, after costs, on data the design did not select on)? Trace from the report's pass field to the
   definitions. Note any gap between the goal in the project description, `AGENTS.md` and the code.
2. **Is a pass reachable (power)?** From the deflated Sharpe ratio as implemented, the current N, the frozen V and the
   development span, compute the smallest excess performance a design needs to pass, and compare it with effect sizes
   reported for market-timing rules in the literature (cite the papers). This quantifies the accepted decision "a
   modest real edge is expected to fail"; it does not reopen it. If no realistic edge can pass, say whether the lower
   tier ("candidate for a small live test") is specified well enough to carry the research.
3. **Effective sample size:** how many independent episodes (large drawdowns, regime changes) the development span
   holds; whether the consistency windows, walk-forward retraining and pooled 4-quarter selection have enough of them.
4. **Cost and execution realism:** fees and slippage per engine; fill timing (open, close, minute, the 15:31-15:59
   spells); dividends at the ex-date open; T-bill on cash; whether these match how an IBKR order for SPY would fill.
5. **Nulls and baselines:** do constant exposure and random timing answer "better than luck and better than holding
   less"? Is a standard reference rule from the literature missing as a comparison?
6. **Multiple testing and pre-registration:** what counts in N (crashes, rejects, retries, renamed candidates,
   versions); the V freeze; leniency of the DSR approximation; forking paths the count cannot see (ideas chosen after
   earlier results).
7. **Holdout and live test:** what a 12-month sliding holdout and a 2-3 month live run can and cannot confirm; whether
   "one evaluation per design" is enforced in code or only by rule.
8. **Idea pipeline:** grounding in published out-of-sample evidence, prediction lines, family budgets, the stage-1
   stopping rule against the budget left.
9. **Proportionality:** effort spent on machinery against experiments run; where the next unit of effort most raises
   the chance of a trustworthy answer.

**Ask Nicolas:** how he would use a lower-tier result in practice; his intended pace of experiments after R6.

**Output:** each check rated **Fit / Partial / Misfit** with evidence; findings; opportunities; design challenges kept
apart. Then the gate (A5).

### M2. Architecture and component design (C10)

**Question:** are the components well divided, proportionate and easy to change, and where are the single points of
failure?

**Packet:** the system map, the import graph of `so/` (static tool), `docs/RUNNER_DESIGN.md` (three parts),
`docs/AGENTIC_DESIGN.md` (2-4, 10, 12-14), `vm/README.md`, `scripts/`, `so/config.py`, `so/paths.py`, **every earlier
module file of this audit** (look for problems that repeat across modules: they point to an architectural cause).

**Checks:**
1. Boundaries: one responsibility per module; the judge separable from the tools; the protected core closed under
   imports (read the `--closure` logic of `scripts/check_protected_paths.py`, and check the import graph yourself).
2. Coupling and duplication across the Windows and Linux paths; leftovers of the Windows judge (scripts, docs, CI
   jobs, lock files) and whether each is still needed (merging and ingest still run on Windows).
3. Single points of failure: one desktop hosts the VM, the raw zone and the ingest; the VM pauses when the desktop
   sleeps; one Claude plan for both agents; one NAS.
4. Extensibility against the roadmap: the cost of a new data source, a second symbol (QQQ, IWM for confirmation), a new
   engine, more agents (R7-R9). Where will the next change hurt?
5. Configuration: where constants, environment variables and paths live; anything set in two places.
6. Complexity budget: what could be removed or merged without losing a safeguard.
7. **Root causes:** group earlier findings by the design choice that produces them. These groups become the
   candidates for the report's strategic recommendations (part F, tier 1).

**Output:** findings, opportunities, root-cause groups, a component-dependency summary added to the system map.

### M3. Specifications and documentation (C9)

**Question:** can Nicolas understand the whole system and fix any part when it breaks, from the documents alone?

**Packet:** every repository document (`README.md`, `AGENTS.md`, `CLAUDE.md`, `docs/**`, `experiments/README.md`,
`pipeline/README.md`, `records/README.md`, `vm/README.md`), module headers in code, the project documents' titles,
the system map.

**Checks:**
1. **Specification coverage matrix:** for each component of the system map, score 0-3 on purpose; interface (inputs,
   outputs, formats); invariants; configuration; failure modes and their messages; recovery steps. Name the document
   that holds each, or "none".
2. **Current state against history:** can a reader find how a component works now without reading dated decisions?
   Recommend, per document, whether it needs a "current specification" section apart from its decision history.
3. **Drift:** check the statements of `README.md`, `AGENTS.md`, `docs/agents/MAP.md`, `docs/RUNNER_DESIGN.md`,
   `vm/README.md` and `experiments/README.md` against the code. Mechanical part: a script that extracts every path,
   command, flag, environment variable and function name in backticks from the documents and checks it exists at the
   pinned commit; report the misses.
4. **Failure runbooks (the 2 a.m. test):** for job crash, job hang, deploy stopped halfway, STOP left set, VM clock
   off after sleep, VM will not start, raw share will not mount, lock mismatch, CI red on main, backup failed, restore
   needed, host status stale, agent stuck or refused: is there a symptom, check and fix entry Nicolas will find?
5. **Where knowledge lives:** repository documents, more than 125 project documents, lab documents 42 and 90, memory.
   For each kind of fact (current state, decisions, runbooks, gotchas), which is the source of truth; hand-offs that
   look current but are not; whether one index exists.

**Ask Nicolas:** where he looks first when something breaks; whether lab documents 42 and 90 hold anything the
repository should (he pastes the section titles).

**Output:** the coverage matrix, drift findings, a proposed documentation structure (an opportunity, with effort).

### M4. The judge: correctness of the runner (C3)

**Question:** could a weak design pass, a good design fail for a wrong reason, or a design see the future?

**Packet:** `so/runner/` (all), `so/core/backtest_simulation.py`, `trade_execution.py`, `performance_metrics.py`,
`evaluation.py`, `continuous_replay.py`, `rolling_retrain.py`, `schedule.py`, `multiple_testing.py`,
`docs/RUNNER_DESIGN.md`, one daily, one minute and one intraday experiment (for example `exp04_trend_exit`,
`exp01_minute_entry`, `exp14_last_half_hour_exit`), and their tests.

**Checks:**
1. **End-to-end trace** of one candidate through `run.py`: view, decisions, engine, costs, total return, scores,
   selection, baselines, look-ahead check, verdict, report. Write the trace in the module file.
2. **Invariant table** (kept in the register for later audits): each invariant, where it is enforced, and which test
   fails if it breaks. Start with: the view shows only data available at the decision time; fills come after the
   decision; costs on every fill on every engine; dividends and T-bill on both sides; selection uses only prior data;
   baselines use the same costs, span and cash rule; the consistency rule's near-tie exclusion; N includes every
   trial; V is the frozen reference; the judge commit and hash in the report are the ones that ran; a crash cannot
   leave a partial pass.
3. **Adversarial review:** list concrete ways a design could pass without a real edge (a skipped cost path, an easier
   baseline, a selection leak, a period boundary, a resumed checkpoint that counts twice) and check each in code.
4. **Power of the look-ahead check:** which leaks it detects and which it cannot (compare with the leak designs in
   `tests/runner_*_design.py`).
5. **Guard and preflight escape routes:** can design code reach data or change the judge another way (`importlib`,
   other modules, library file handles, environment variables, `/proc`, memory-mapped files, threads, network)?
6. **Minute and intraday modes:** session boundaries, half days, DST, missing minutes, random timing of intraday spells.
7. **Judge identity:** what the hash covers (`so/runner/judge_identity.py`); anything that changes results outside it.

**Output:** the trace, the invariant table, findings (S1 and S2 first), UNSURE items with what would settle them.

### M5. Data layer and data integrity (C4)

**Question:** is the data every run sees correct, point-in-time, reproducible and walled off from the holdout?

**Packet:** `so/core/raw_data.py`, `point_in_time.py`, `external_data.py`, `development_span.py`, `holdout.py`,
`bad_ticks.py`, `data_quality.py`, `so/features/`, `pipeline/README.md` and the notebooks' **code cells only** (never
outputs), `scripts/refresh_development_view.py`, `scripts/holdout_window.py` (read only), `docs/DATA_SOURCES.md`,
`docs/agents/DATA_DICTIONARY.md`, `records/holdout_windows.csv`, `records/bad_tick_*.csv` (structure only),
`vm/so_raw.sh`.

**Checks:**
1. Per source (SPY minute, dividends, 3-month T-bill, VIX family): availability clock, revisions and first print,
   timezone, holidays and half days, gaps, units; does the registry enforce the clock or trust the caller?
2. Holdout: window and embargo computation; every path that could read past the development end (loaders, caches,
   features computed on the full series, notebooks); what happens when new data slides the window.
3. The development view: is the refresh deterministic, versioned and verifiable (manifests or hashes of its outputs)?
   How are the notebook pipeline's logic tested, diffed and reviewed?
4. Data quality: what step 00 catches and misses; bad-tick corrections frozen as decided.
5. The data dictionary against the column names and types the code writes (names only).
6. Boundary with `stock_overflow_infra`: what the workspace assumes about the ingest's output, and what breaks if a
   format changes, a file arrives late, or a file is written twice.

**Ask Nicolas:** the infra repository's output formats as he knows them (or permission to read the public infra repo's
writers, interfaces only).

**Output:** a per-source clock table, findings, opportunities.

### M6. Records, accounting and governance (C5, with M8)

**Question:** can a count, a record or the definition of success change without Nicolas knowing?

**Packet:** `so/core/trial_log.py`, `csv_append.py`, `multiple_testing.py`, `so/runner/preregistration.py`,
`judge_identity.py`, `scripts/run_queue.py`, `run_development.py`, `reset_records.py`, `freeze_v_reference.py`,
`check_equivalence.py`, `check_protected_paths.py`, `append_results_log.py`, `records/**`, `protected_paths.txt`,
`.github/CODEOWNERS`, `.github/workflows/ci.yml`, `vm/data_acl.conf`, `vm/so_deploy.py`, `vm/so_queue.py`,
`vm/check_hashes.py`.

**Ask Nicolas:** 🟨 [Web] the main-branch ruleset (GitHub → the repository → Settings → Rules → Rulesets → the ruleset
→ Export), pasted as JSON.

**Checks:**
1. N: every path that adds, could skip or could double count a trial row (crash before or after the first row, retry,
   timeout, reject, resume, reset, rename, new protocol version).
2. V: how the frozen reference is stored, hashed and checked; what a change requires.
3. Append-only records: who can write each (the ACL table against `data_acl.conf` and the access check), what enforces
   append-only, what CI checks.
4. Pre-registration: the `preregister` commit rule, family ledger, variant cap, amendments, the "Designed by" line;
   can a design run before its ledger row exists?
5. Change control: the protected list is complete (closure), CODEOWNERS, the ruleset (required checks, merge commits,
   bypass), deploy pinning (`refs/deployed`, typed confirmation on a judge change), equivalence rules after a change.
6. The phase switch `records/agent_phase.txt` and what it changes.

**Output:** findings (S1 for a lost count or a silent judge change), a "who can write what" table.

### M7. Code quality and maintainability (C7, with M12)

**Question:** where would the next bug hide, and what makes the code slow to change?

**Packet:** all Python under `so/`, `scripts/`, `vm/`; `.cursor/rules/code-conventions.mdc`; your static tools' output
(a linter, a complexity counter, a dead-code finder, `shellcheck` for `vm/**/*.sh`).

**Checks:**
1. Hotspots: files and functions by size and complexity (the largest runner files are about 1,200-1,330 lines:
   `run.py`, `minute.py`, `engine.py`), crossed with how often they change and how many invariants they hold.
2. Error handling that fails open: broad `except`, `except: pass` or `continue`, a default returned on error, `assert`
   as a runtime check, errors written where nobody reads them.
3. Dead code, Windows-only remnants, logic duplicated between `scripts/` and the `vm/` ports.
4. Magic numbers outside the config files; constants copied into experiments.
5. Consistency with the project's conventions; readability of the parts Nicolas must fix himself.

**Output:** a hotspot table, findings (S2 for fail-open on a result or safety path), refactoring opportunities ranked by
value against risk (a judge refactor costs an equivalence rerun: say so).

### M8. Tests and CI (C5, with M6)

**Question:** would the tests catch a real mistake in the parts that matter, and are they fast enough to be run?

**Packet:** `tests/` (all), `tests/run_all_tests.py`, `.github/workflows/ci.yml`, the invariant tables of C3 and C4.

**Ask Nicolas** (🟩 [VM], only if he agrees: it takes minutes):

```bash
cd ~/workspace && /opt/so/venvs/main/bin/python tests/run_all_tests.py --fast --jobs 4 2>&1 | tail -25
```

**Checks:**
1. Invariant to test map: the test that fails if each invariant breaks, or "none". Read the test: one named for a rule
   but asserting something weaker counts as none.
2. Synthetic data realism: holidays, half days, DST changes, dividends, gaps, flat and crashing markets, the holdout
   boundary.
3. "Would it fail?" probes: for the ten most important invariants, the smallest code change that breaks it and
   whether a test catches it. Optionally offer Nicolas a short mutation-testing command on two or three judge modules
   (his compute, his choice).
4. Speed of the slow suites (minute mode, experiments) and options to split or parallelise without losing coverage.
5. CI: each job's value now that the judge runs on Linux (`windows-tests`); `ci_requirements.txt` against the lock the
   judge uses; gaps (no static-analysis job, notebooks untested); required checks against the ruleset.

**Output:** the invariant to test map, gaps ranked by what they leave open, CI and speed opportunities.

### M9. Environment and reproducibility (C10, with M2)

**Question:** can the same commit give the same result again, and can the system be rebuilt after a loss?

**Packet:** `requirements/`, `setup_venv.py`, `pyproject.toml`, `scripts/check_environment.py`, `vm/setup_vm.sh`,
`vm/versions.env`, `vm/check_hashes.py`, `scripts/check_equivalence.py`, the equivalence result documents in the
project (`claude/RESULT_2026-11-29_vm_equivalence_reruns.md` and later).

**Ask Nicolas:** where the secrets and keys a rebuild needs are kept (names only); how long the last VM build took.

**Checks:**
1. Locks: Windows and Linux locks, hashes, CI requirements; what the judge hash includes; how a package change is made.
2. Determinism: seeds, thread counts, BLAS, LightGBM settings, ordering of files and dictionaries; what the
   equivalence reruns proved and what they did not.
3. Rebuild: can so-vm be rebuilt from the repository plus backups; what is missing; is there a runbook; how long.
4. Platform life: Python 3.12, Ubuntu 26.04, VirtualBox with the hypervisor off, pinned Claude Code; security updates
   for a frozen environment; how an upgrade would keep equivalence.
5. Clock and host: the chrony rule, the Windows Update pause and guard, sleep behaviour.

**Output:** findings, a rebuild-readiness rating (ready / gaps / not possible) with the gaps.

### M10. Security, isolation and blinding (C6)

**Question:** can an agent (or anyone with the public repository) see what it must not see, change what defines
success, or reach money or the outside world?

**Packet:** `vm/` (all: `data_acl.conf`, `nftables/`, `proxy/`, `sudoers/`, `ssh/`, `claude/`, `so_git_helper.py`,
`check_vm_access.sh`), `scripts/run_queue.py` (status scrubbing, grades), `so/runner/grade.py`, `vm/so_brief.py`,
`docs/AGENTIC_DESIGN.md` (3, 6.4, 6.5, 10), `protected_paths.txt`.

**Ask Nicolas** (🟩 [VM]; the arguments as in `vm/README.md` and the script's header):

```bash
cd ~/workspace && sudo bash vm/check_vm_access.sh --mail-to <address> --agent-key <so_agent public key file> --status-from <nicodesktop address> 2>&1 | tail -20
```

**Checks:**
1. Threat model (write it if absent): assets (holdout, result numbers, the success definition, records, secrets,
   money); actors (planner, coder, the public, a compromised package); what each must not do.
2. Account matrix against `data_acl.conf` against what `check_vm_access.sh` actually tests: access the check misses.
3. Egress: nftables per account, proxy allow-lists, DNS; what a package or design could still reach.
4. Privilege paths: sudoers rules, the git helper (argument handling, refusal of protected files and non-fast-forward
   pushes), forced commands, writable paths in `PATH`.
5. Blinding leaks: numbers in statuses, grades, `state.json`, the planner brief, PR lessons, tracebacks, file sizes and
   timings, git history and `docs/RESULTS_LOG.md` in the coder's clone (the baseline rows are accepted; check that the
   R6 switch will happen), what the coder can infer from which jobs crash.
6. Claude Code managed settings: denied tools, helpers, bypass mode, MCP, hooks; whether a session can change its own
   settings.
7. Secrets: where each lives and who can read it; a secret scan of the repository history (paths only).

**Output:** the threat model, findings (S1 if success can be moved or the holdout reached), additions to the access check.

### M11. Agents and the agentic workflow (C8, with M13)

**Question:** are the agents set up to do useful research cheaply and safely, and is their work reviewable?

**Packet:** `AGENTS.md`, `CLAUDE.md`, `.claude/agents/`, `.cursor/rules/`, `vm/claude/`, `docs/agents/`,
`vm/so_brief.py`, `experiments/README.md`, `experiments/_template/`, `docs/AGENTIC_ROADMAP.md` (R5-R7), the latest
bake-off result document in the project.

**Checks:**
1. Rule consistency across `AGENTS.md`, `CLAUDE.md`, `vm/claude/*-CLAUDE.md`, `.cursor/rules/` and the settings files;
   contradictions; references to files, commands or folders that do not exist.
2. Context cost: what every coder session loads (`CLAUDE.md` imports `AGENTS.md` and `MAP.md`); what could be read on
   demand instead.
3. Hand-offs (idea entry, plan, approved plan, PRs, technical status, grade, email): each format specified; validated
   by a script or only by reading; what happens on a malformed one.
4. The reuse loop: component catalog and lessons kept true (entries pointing to code that changed).
5. Failure modes: a stuck agent, a refused tool, a usage limit mid-task, a plan that cannot be built, an agent that
   "improves" the plan.
6. How agent quality will be tracked over time (cost per accepted PR, review findings per PR, crashes per job).
7. Staged autonomy: which manual steps exist only because of the current stage, and what must be true before each goes.

**Output:** findings, a context-cost table, opportunities with their safeguard impact.

### M12. Operations and resilience (C7, with M7)

**Question:** does the system keep running correctly unattended, notice when it does not, and recover?

**Packet:** `scripts/run_queue.py`, `vm/systemd/`, `vm/so_deploy.py`, `vm/so_queue.py`, `vm/host_status_receive.py`,
`vm/backup/`, `vm/postfix/`, `vm/chrony/`, recent hand-offs (incidents and gotchas).

**Ask Nicolas** (🟩 [VM]), and the date of the last restore test:

```bash
sudo cat /var/lib/so_backup/last_result.txt; systemctl list-timers --no-pager | grep so-
journalctl -u so-queue-runner.service --since "-7 days" -p warning --no-pager | tail -20
```

**Checks:**
1. Job lifecycle: queued, running, crash, timeout (48 hours), retry, kill switch, VM pause and resume, power loss
   mid-run; what each leaves behind and whether each is mailed.
2. Deploy: interrupted halfway; during a job; rollback.
3. Monitoring: which failures produce an email and which are silent (dead service, full disk, stale host status,
   failed backup, clock off).
4. Backups and restore: what, how often, retention, the last tested restore, what is not backed up and whether it can
   be rebuilt.
5. Capacity: RAM (48 GB after the exp01 out-of-memory), disk, the raw share's speed; headroom for more work.
6. Disaster cases: VM disk lost, NAS lost, GitHub account lost, desktop dead: time and steps to recover.
7. Recurring gotchas in hand-offs and lab documents that point to a design weakness.

**Output:** a failure-mode table (event, detection, recovery, gap), findings, opportunities.

### M13. Human workflow, throughput and cost (C8, with M11)

**Question:** how much of Nicolas's time and Claude usage does one experiment cost, and where can that fall without
weakening a safeguard?

**Packet:** `experiments/README.md`, `vm/README.md` (approving a plan, the brief), `scripts/nico_merge.ps1`,
`vm/so_deploy.py`, `vm/so_queue.py`, the pattern of project documents per step (NEW_CHAT_PROMPT, HANDOFF, RUNBOOK,
RULE, RESULT), the bake-off results.

**Ask Nicolas:** how long the last experiment took him end to end; which steps he finds slowest or most error-prone.

**Checks:**
1. Map one experiment end to end: each manual step, its account and host, its waiting time, the chats it takes.
2. Steps that repeat, wait, or have failed before (the exp14 problems in `claude/REVIEW_2026-11-17_codebase_and_pipeline.md`).
3. Chat and hand-off overhead: documents written per step; which are still needed once agents run.
4. Claude usage per experiment and per audit; where the budget runs out first.
5. What should stay manual on purpose (merge, deploy, plan approval, queue, holdout) and why.

**Output:** the workflow map, throughput and cost opportunities with safeguard impact.

---

## Part C. Findings: format and scales

### C.1 Severity (defects and risks)

| Severity | Meaning |
|---|---|
| **S1 Result-invalidating** | could produce a wrong pass or fail, a look-ahead, holdout exposure, a lost or undercounted N, a silently changed V or judge, or a check that fails open on a result path |
| **S2 Integrity or safety** | a blinding leak, an isolation gap, an exposed secret, a backup that cannot restore, a silent crash, records writable by the wrong account |
| **S3 Maintainability and clarity** | a missing or wrong specification, documents that disagree with the code, dead code, a test gap on an important path, a hotspot that hides bugs |
| **S4 Polish** | naming, comments, small inconsistencies |

### C.2 Opportunities (improvements)

Three ratings, each with a one-line reason: **Value to the goal** (High: more chance of finding a real edge, much faster
or cheaper research, or a much lower risk of a wrong result; Medium; Low), **Effort** (Small: one PR, under a day;
Medium: a few PRs; Large: a roadmap step), **Safeguard impact** (None; Touches: name it and why it is not weakened;
Weakens: then it is a decision, not a PR). Report an opportunity only if it names the goal it serves and why the gain
is expected; speculative items go in an unranked appendix.

### C.3 Scope of a change (used to order the report)

Every finding and opportunity also gets a **scope**:

- **System:** changes the method, the architecture or a major component; other findings may disappear with it.
- **Component:** changes one component's design or interface.
- **Local:** a fix inside one file or function.

and, after C10, a **stability** tag: **Stable** (right whatever the system-level decisions), **Depends on R-x**
(right only if strategic recommendation R-x is declined), or **Absorbed by R-x** (disappears if R-x is adopted).

### C.4 The finding record

```
### <module>-<nn>: <one-line claim>
- Kind: defect | risk | spec gap | drift | opportunity | design challenge
- Severity S1-S4 (defects) or Value / Effort / Safeguard impact (opportunities); Scope: System | Component | Local
- Where: <file>:<lines>, <function>; or <document>, <section>; or <command> output
- Evidence: what the code or output shows (a few lines at most)
- Failure scenario: concrete inputs or events -> wrong outcome (opportunity: the gain and why it is expected)
- Proposed fix or decision: what, where, how it would be tested; a judge change? (hash change, equivalence rerun)
- Confidence: verified in code | verified by output | inferred   (after C11: CONFIRMED | PLAUSIBLE | REJECTED)
- Settles it (if not CONFIRMED): <command for Nicolas or file to read>
- Register: new | repeat of <id> | regression of <id>
```

A check that found nothing takes one line: `<module> check <n>: no finding; evidence: <files, lines or output>`.

---

## Part D. The register (`claude/AUDIT_REGISTER_workspace.md`)

Kept across audits so each audit builds on the last. C12 creates it on the first audit and updates it after Nicolas's
decisions.

```
# Audit register: stock_overflow_workspace
## 1. Audits run                 (id, date, tier, pinned commit, report)
## 2. Open findings              (id, severity, scope, claim, Nicolas's decision, date)
## 3. Closed findings            (id, closing PR and commit, re-verified by audit <id>)
## 4. Accepted limitations       (id, the limitation, why accepted, date)
## 5. Rejected findings          (id, why; stops the same false alarm next time)
## 6. Invariant table            (invariant, enforced where, test that pins it; from M4, M5, M6)
## 7. Strategic recommendations  (id, adopted / declined / pending, date)
## 8. Playbook changes proposed  (what the audit taught about this playbook)
## 9. Settled decisions          (not reopened without new evidence; seeded from AGENTS.md,
                                  docs/STAGE1_RESEARCH_PLAN.md 1.1 and docs/AGENTIC_DESIGN.md)
```

A finding is closed only when a later audit has checked the fix in code.

---

## Part E. Verification and synthesis (C11, C12)

**C11 Verification.** You did not write these findings: your job is to refute them. For every S1 and S2 finding and
every High-value opportunity, re-read the code path end to end at the pinned commit and mark it **CONFIRMED**,
**PLAUSIBLE** (with the command or file that would settle it; ask Nicolas for the command now if he can run it) or
**REJECTED** (with the reason). Merge duplicates across modules. Check the stability tags of C10. Add a new finding
only if it is an S1 found on the way (mark it so). S3 and S4 findings are sampled (one in five) for accuracy; if the
sample shows errors, say so and widen it.

**C12 Synthesis.** Only CONFIRMED and PLAUSIBLE items enter the report. Build the strategic recommendations from M1's
Misfit/Partial ratings and M2's root-cause groups; attach the findings each would absorb. Then write the report
(part F), create or update the register, and end with the list of decisions Nicolas needs to take.

---

## Part F. The improvement report (`claude/AUDIT_<id>_IMPROVEMENT_REPORT.md`)

**Principle: biggest first, and nothing scheduled that a bigger decision could make obsolete.** Items are ordered by
scope (system, then component, then local) and, within a scope, by value to the goal; effort is shown but never
moves an item up. A small fix that a strategic recommendation would absorb is listed under that recommendation, not
on its own.

Publish it as a document Nicolas can read and comment on (a Claude Doc if this chat can create one), and save the
markdown as the project document.

```
# Improvement report: research workspace, audit <id>
Pinned commit, deployed commit, judge hash, tier, chats used, date.

## 1. At a glance
- Verdict in five sentences: is the design fit for the goal, is the judge trustworthy, is the system understandable,
  and what matters most now.
- Scorecard: one row per area (fit, architecture, documentation, judge, data, records, code, tests, environment,
  security, agents, operations, workflow): health Good / Fair / Weak, counts of S1 / S2 / S3, the one-line top issue.
- The top recommendations (at most seven), in order, one line each, with their ids.

## 2. Strategic recommendations (system scope; decide these first)
For each R-1, R-2, ...:
- The problem in plain words, and why it matters for the goal.
- Evidence: the finding ids.
- Options (usually two or three), each with what it gains, what it costs, what it risks and which safeguard it touches;
  the recommended option and why.
- What it would make obsolete (the absorbed findings, listed by id) and what it leaves unchanged.
- If declined: which absorbed findings become ordinary fixes (and where they would rank).
- Decision needed from Nicolas; effort; whether it changes the judge (hash, equivalence rerun).

## 3. Must fix, whatever is decided above
S1 and blocking S2 items tagged Stable: each with the fix, the test that would pin it, the PR group, and whether it is
a judge change. Ordered by severity, then value.

## 4. Important improvements (component scope)
Grouped by area; each with value, effort, safeguard impact, stability tag, and the R-x it depends on, if any.

## 5. Small fixes, batched
Local items grouped into proposed PRs (judge fixes together; other code; documentation; vm/). Items tagged
"Depends on R-x" wait for that decision and say so.

## 6. Documentation and specifications plan
The coverage matrix summary (worst components first), the drift list, the proposed structure, the runbooks to write.

## 7. Later (record only), by roadmap step (R6, R7, stage 2, holdout, live)

## 8. Design challenges to settled decisions (kept apart; each with its new evidence)

## 9. Proposed order of work
Waves with gates: wave 0 the decisions of section 2; wave 1 the Stable must-fix items; wave 2 what follows from the
decisions; wave 3 documentation and small fixes. Judge changes batched to need as few equivalence reruns as possible.

## 10. What the audit covered and did not
Per module: checks done, checks with no finding, checks not done and why (missing evidence, budget).

## 11. Decisions for Nicolas (a checklist, each linking to its item)

## Appendix A. Every finding in full (part C format), by id
## Appendix B. Rejected findings and why
## Appendix C. The run record and the system map link
```

---

## Part G. Keeping this playbook useful

- C12 proposes playbook changes (register section 8): checks that never find anything and cost much move to the Full
  tier or go; checks that missed a problem found later are added. Nicolas applies them in a PR (this file is protected).
- When the roadmap moves (a new stage, data, market, agents unattended), add the new components to M0's list and their
  invariants to the register.
- Bump the version in the header when a module, a chat or a format changes.

## Appendix: candidates noticed while writing this playbook (2026-12-05; unverified, not findings)

They show the kind of item each module should catch. The audit checks them like any other candidate.

1. M3: `README.md`'s commands table uses Windows paths and accounts, and its "Status" section describes the state
   around 2026-11-17, while the judge has run on so-vm since 2026-11-29.
2. M9 / M3: `vm/check_hashes.py` defaults to `--expect-judge 5b2eb368`, an older judge hash.
3. M8 / M2: the `windows-tests` CI job is still required though the judge runs on Linux; it may still be needed (the
   Cursor fallback and the ingest run on Windows): a question for the audit.
4. M3: the design and roadmap documents (about 1,160 lines together) are dated decision logs; no document gives a
   component's current specification apart from its history.
5. M5 / M8: the development view is built by eight protected notebooks with no `.py` module behind them; how their
   logic is tested and reviewed is open.
6. M10 / register: `docs/RESULTS_LOG.md` holds return figures and is in the coder's clone; accepted for the baseline
   rows, with a format switch in R6. The register's settled decisions must hold this so it is not reported again,
   while M10 still checks that the switch happens.
