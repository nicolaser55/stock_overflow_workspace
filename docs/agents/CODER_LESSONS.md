# Coder lessons

Mistakes already made and how they were fixed, so they are not made twice (design section 8, decided 2026-12-02). The
coder adds an entry for each refusal, crash, failed test or CI run, or review correction worth remembering, in its pull
request's "Lessons" section; Nicolas merges. Technical only: never a grade, a result or a number about performance.
Format: `docs/agents/FILE_FORMATS.md` section 4. Not protected.

Status: started 2026-12-02; first entries 2026-12-06 (from the R5 bake-off review).

## Entries

### L-20261206-01: a suite fails: run it on `main` first; if it fails there too, report it and do not commit
- Situation: R5 bake-off (2026-12-06), both tasks on so-vm as so_agent: `tests/test_execute_notebook.py` failed in
  `--fast` and `--experiment` runs.
- Evidence: bake-off pull request #86 (closed); Nicolas's rerun of `--fast` on `main` (`4864685`) on so-vm fails the
  same way ("No module named 'so'"); the suite passes in CI.
- Cause and fix: an environment fault on so-vm, not the branch. The reuse task committed anyway (against "Never commit
  failing tests"); the module task stopped and asked (right). Fix: compare with `main`, report the suite as already
  failing, and wait for Nicolas.
- Applies to: every coder run on so-vm; Revisit when: a suite fails on so-vm again. Revisited 2026-12-06: the
  so-vm test environment was fixed (pull request #88; `--fast` passes as nico and as so_agent); the rule still holds

### L-20261206-02: wait for a background command by its PID, never with `pgrep -f` on text the waiting command contains
- Situation: R5 bake-off reuse task: `until ! pgrep -f "run_all_tests.py --fast" ...; do sleep 5; done`.
- Evidence: two such loops ran 7 hours after the tests had ended (bake-off review, 2026-12-06).
- Cause and fix: the loop's own command line contains the text, so `pgrep -f` always finds it. Use `wait <pid>`,
  `tail --pid=<pid> -f /dev/null`, or Claude Code's background-task notice.
- Applies to: shell waits in coder sessions; Revisit when: never (shell behaviour)

### L-20261206-03: read earlier sessions' closes from `session_start_idx_arr`, not `session_end_idx_arr`, in a design that looks back
- Situation: exp16_near_52w_high needs the official close of each earlier session (the last minute bar) in `decide`.
- Evidence: `so/runner/view.py` (`fill_bar_buffer_through_decision` sets `session_end_idx_arr` for the previous session
  only, one call at a time; every session's start is set up to the decision session); `tests/test_experiments.py::test_exp16_no_lookahead`
  builds views at one session without the earlier calls.
- Cause and fix: an end index of an older session is only there when the loop has called every session in order, so a
  view built at one session (as in a test) holds NaN there. The last bar of session k is the
  bar before session k+1 starts: `start_arr[1:session_idx + 1] - 1`, which exists in every view
  (`experiments/exp16_near_52w_high/design.py::get_previous_close_arr`).
- Applies to: daily designs that read old closes from the bars; Revisit when: `so/runner/view.py` changes

### L-20261210-01: a test that builds validation folds needs a holdout window; patch a stand-in, never open one
- Situation: exp17 test of the first scored quarter called `get_development_fold_pdf`.
- Evidence: `tests/test_experiments.py` run (`--experiment exp17`): "no holdout window registered" from `so/core/holdout.py`.
- Cause and fix: the suite's holdout registry is an empty temporary file. The quarter grid is anchored on the window
  start, so the first quarter depends on it; the test patches `so.core.holdout.get_active_holdout_window_dict` with a
  stand-in start and checks structure only. The exact first quarter is checked by Nicolas against the registered window.
  Agents never run `scripts/holdout_window.py`.
- Applies to: tests that call `get_development_fold_pdf` or `get_development_end_date`; Revisit when: `so/core/holdout.py` changes

### L-20261210-02: the runner records NaN at the last session of a stream; drop it before comparing weights
- Situation: comparing a design's weight at every session with an independent reference (exp17).
- Evidence: `tests/test_experiments.py::get_exp17_weight_list` (first run failed on the last element only).
- Cause and fix: no fill follows the last session, so the recorded target weight there is NaN. Assert it is NaN and
  compare the other sessions.
- Applies to: tests built on `run_daily_dict`; Revisit when: `so/runner/loop.py` changes

### L-20261210-03: a text check for forbidden sources also reads docstrings; do not name a source you do not read
- Situation: exp17's test greps `design.py` and `config.py` for TSSEG, TSDAY and VIX.
- Evidence: first test run failed on the design's own docstring.
- Cause and fix: the docstring named the sources it does not read. Refer to the protocol's data-sources section instead.
- Applies to: experiment folders with a "no source X" test; Revisit when: the test is changed to skip comments

### L-20261210-04: a stateless design must recompute a kept weight with the price it was decided with
- Situation: exp18 keeps a weight set at a month-end decision (decided with P_t, the decision-bar close, because the month
  was not finished) through the next two months; the design recomputes it at every session instead of keeping state.
- Evidence: `tests/test_experiments.py::test_exp18_reference_on_random_paths`: the first version differed from the
  stateful reference for the sessions after a month end where P and the official close fall on different sides of the
  threshold.
- Cause and fix: the first version recomputed the opener's return with the finished month's official close, which the
  plan's schedule never does for the kept weight (the plan keeps the weight; the official close enters only the
  signals of later openers). The design now takes the opener being decided from the decision-bar price of its
  month-end session and the earlier openers from official closes. Write the independent stateful reference first,
  and compare on random paths with P different from the official close.
- Applies to: stateless designs of a rule kept between decisions; Revisit when: the runner passes state to a design

### L-20261210-05: a six-year synthetic stream through the runner takes about three minutes; run it in the background
- Situation: exp18's reference test runs three candidates over 2005-2010 minute bars (more than the 1000-session look-back).
- Evidence: `SO_TEST_EXPERIMENT=exp18 python tests/test_experiments.py` took about three minutes; the shell tool moved it to
  the background after two minutes.
- Cause and fix: nothing wrong: use `run_in_background` and wait for the notice (L-20261206-02), do not start a second copy.
- Applies to: experiment tests with long synthetic streams; Revisit when: the synthetic generator or the loop gets faster

### L-20261215-01: recompute a kept weight on a vintage source with `view.get(source, moment)` at the earlier decision's own moment
- Situation: exp19 keeps a weight set at a month-end decision from two vintage sources until the next month end, in a design without state.
- Evidence: `tests/test_experiments.py::test_exp19_no_lookahead` (a revision released after the month-end decision, before a later
  session of the next month, must not move the kept weight).
- Cause and fix: `view.get(source)` at the later session returns the latest release known at that session, which can include
  a revision made after the month-end decision. The design asks for each earlier decision at that decision's own moment
  (`view.get(source, moment, columns)`; the moment is the decision bar's label plus one minute, 12:59 on a half day). Test with a
  revision released between the two sessions, and one released exactly at the moment (known) and one second later (not known).
- Applies to: designs that keep a decision made on a vintage source; Revisit when: the runner passes state to a design or `DecisionView.get` changes

### L-20261215-02: the shared test harness supplies only TSDAY and VIX frames; a design with another source needs frames in `get_context`
- Situation: registering exp19 (sources `TREASURY_10Y`, `TBILL_3M`) in `DESIGN_LIST`.
- Evidence: `get_context` in `tests/test_experiments.py` builds the context from `{TSDAY, TSDAY_FWD, VIX_DAILY, VIX3M_DAILY}` only; a declared source
  with no frame is "not loaded" in the runner.
- Cause and fix: `get_context` now adds synthetic rate frames (`get_exp19_rate_frame_dict`) when a design declares one of the two
  rate sources. A later design with yet another source adds its own frames the same way.
- Applies to: `tests/test_experiments.py` (`get_context`); Revisit when: the harness builds frames from the registry

