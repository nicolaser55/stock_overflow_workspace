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
