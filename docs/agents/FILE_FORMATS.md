# File formats of the agents' hand-offs

The files that pass between Nicolas, the planner and the coder (design section 12, roadmap R5, decided 2026-12-02).
Protected: Nicolas changes it. The planner reads a root-owned copy installed by `vm/setup_vm.sh`
(`/home/so_planner/.claude/FILE_FORMATS.md`), so a change here reaches it at the next setup run.

Common rules: Markdown, UTF-8, LF. One "Key: value" line per header field, alone on its line. **No number about the
result of any of our runs** (returns, Sharpe ratios, counts of random draws, ranks): grades and failed parts are named
in words with their run id. Numbers that define a design (a window length, a threshold, a decision time) are fine.

## 1. Idea entry (Nicolas's idea list; the planner's copy comes with the brief, roadmap R5)

```
### <id>. <title> · key `<family letter>:<mechanism>` · Promise: high | medium | low
- Status: eligible | selected | used (<expNN> v<version>[, <grade>: hand-designed runs only; agent-era runs carry no grade]) | deferred | parked | drop candidate | needs data
- Mechanism: why the effect should exist, in two or three sentences
- Rule sketch: when out of the market, when back in; the variants worth testing
- Time out of the market: roughly how much of the time
- Data: registered sources it needs (docs/DATA_SOURCES.md), or what Nicolas must supply first
- Evidence: the sources (authors, year, venue) and whether the effect was replicated out of sample (where, when)
- Caveats: what could make it fail here
- Research brief: path of the brief, once written (Nicolas with Claude in a chat, before selection)
```

The key (family + mechanism) marks an idea as explored: an idea with the same key is not explored again under another
name. Statuses change only in Nicolas's pull requests (selection before the agent starts, records after the run).

## 2. Plan file (planner -> Nicolas -> coder)

Written by the planner as `~/planner/plans/P-YYYYMMDD-NN_<idea id>.md`. Nicolas approves it by copying it, unchanged or
edited, to `/srv/so/plans/approved/` (`vm/README.md`); the coder builds only from that folder.

```
# Plan P-YYYYMMDD-NN: <short title>
Plan: P-YYYYMMDD-NN
Date: YYYY-MM-DD
Idea: <id> (key <family>:<mechanism>)
Family: <letter>, idea <id>, variant <k> of 5
Purpose: research | pipeline learning
Derived from: none | <experiment and candidate>[; chosen after its results were seen]
Designed by: planner <model id> (trained to YYYY-MM)[, chat <model id> (trained to YYYY-MM)][, Nicolas]
Coder model: sonnet | opus (shared module)
Edited by Nicolas: <only when he changed the plan before approving it: what and why>

## 1. Why this idea now
Its status and promise, the family budget left, and the earlier runs of the family by run id and grade (words only).
This section is for Nicolas only: he removes it from the copy he approves, so the coder never reads a grade (audit
M10-01, 2026-12-08). Grades appear nowhere else in the plan.

## 2. Research brief
The brief's path; the coder copies it unchanged into the experiment folder as RESEARCH_BRIEF.md.

## 3. Rules
Exactly what the design does: decision time, signals and their sources, when out, when back in, engine, initial weight.

## 4. Candidates
3-5 rows: candidate name and what differs. Nothing else is tried.

## 5. Data sources
Registered names only (docs/DATA_SOURCES.md), with the clock each value is known at.

## 6. Prediction
The expected direction and the part of the verdict most likely to fail (it becomes the protocol's prediction line).

## 7. Components
What to reuse (names from docs/agents/COMPONENT_CATALOG.md) and what is new (a shared module means "Coder model: opus").

## 8. Tests
What the coder's tests must show on synthetic data (rule mechanics, no look-ahead of new features, a short runner loop).

## 9. Budget
Variant k of 5 for the idea, versions left for the experiment (at most 3), ideas left in the family (at most 3).

## 10. Stop and ask when
Anything the coder must not decide alone for this plan.
```

The protocol (`PROTOCOL.md`) copies the plan's "Family:", "Purpose:", "Derived from:" and "Designed by:" lines
("Derived from:" names the experiment and candidate only, never a grade or a failed part); the coder adds its
own entry to "Designed by:" (`coder <model id> (trained to YYYY-MM)`).

## 3. The "Designed by:" line (PROTOCOL.md)

`Designed by: planner claude-opus-5-5 (trained to 2026-06), coder claude-sonnet-5-5 (trained to 2026-06)`

Every model that shaped the version's rules, each as `<role> <model id> (trained to YYYY-MM)` with role `planner`,
`coder` or `chat`, plus `Nicolas` when he chose rules himself; comma-separated, alone on its line. Models and cutoffs come
from `records/designing_models.csv` (Nicolas adds a new model there). `scripts/check_experiment_ready.py` checks it;
the data no designing model saw starts the month after the latest cutoff (design section 11).

## 4. Knowledge entries (design section 8, decided 2026-12-02)

Agents propose; Nicolas merges. Each entry is dated, names its evidence and says when to revisit it. An entry that is
wrong or out of date is corrected or removed in a pull request, never left. Each file stays under about 300 lines:
merge related entries rather than adding near-duplicates.

**Component entry** (`docs/agents/COMPONENT_CATALOG.md`, the coder):
```
### <name> (`from <module> import <name>`)
- Purpose: one sentence
- Contract: inputs, outputs, and what it may see (clocks)
- Use when / not when:
- Protected: yes | no; if no and a design has run with it: frozen (registered helper hash <first 8>…), extend with a
  new module, never change the file
- Tests: tests/<suite>.py::<function>
- Used by: <expNN>, ...
- Added: YYYY-MM-DD, pull request #<n>
```

**Coder lesson** (`docs/agents/CODER_LESSONS.md`, the coder; technical only, never a grade or a result):
```
### L-YYYYMMDD-NN: <the rule, in one line>
- Situation: what was being done
- Evidence: commit, job id with its status file, CI run or review comment
- Cause and fix:
- Applies to: files or components; Revisit when: the judge, a helper or the data change
```

**Planner lesson** (the planner's file in `brief/`, from roadmap PR4; proposed by the planner in `plans/`):
```
### PL-YYYYMMDD-NN: <the lesson, in one line>
- Evidence: run ids and their grades and failed parts, in words
- Confidence: low | medium | high
- Applies to: family or idea
- Revisit when: the judge, the data or the costs change
```

## 5. Formats that already exist

| File | Written by | Defined in |
|---|---|---|
| Job file (`queue/pending/<job id>.json`) | Nicolas (`vm/so_queue.py`) | `scripts/run_queue.py` (module docstring) |
| Technical status (`visible/status/<job id>.json`) | the runner | `AGENTS.md`, `docs/AGENTIC_DESIGN.md` section 6.4 |
| Grade (`visible/grades/<run id>.json`) | the runner | `docs/AGENTIC_DESIGN.md` section 6.5 |
| Queue state (`visible/state.json`) | the runner | `scripts/run_queue.py` (module docstring) |
