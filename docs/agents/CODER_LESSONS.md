# Coder lessons

Mistakes already made and how they were fixed, so they are not made twice (design section 8, decided 2026-12-02). The
coder adds an entry for each refusal, crash, failed test or CI run, or review correction worth remembering, in its pull
request's "Lessons" section; Nicolas merges. Technical only: never a grade, a result or a number about performance.
Format: `docs/agents/FILE_FORMATS.md` section 4. Not protected.

Status: started 2026-12-02, empty.

## Entries

### L-20261206-01: `test_execute_notebook.py` fails as so_agent with "No module named 'so'"; report it, do not work around it
- Situation: `python tests/run_all_tests.py --fast --jobs 4` and `--experiment exp91` on so-vm, as so_agent, on a branch
  that touches only `experiments/exp91_bakeoff_trend_reentry/` and `tests/test_experiments.py`.
- Evidence: both runs end with "failed suites: test_execute_notebook.py"; the traceback is an import error at
  `tests/test_execute_notebook.py` line 19 (`assert_temporary_data_root`), in 0 s, before any test; every other suite
  and the exp91 tests pass.
- Cause and fix: not found; the failure does not involve the changed files (inference). Not fixed: the suite is a
  guard test and running it by hand with another path or data root would be a workaround. Proposal for Nicolas: check
  how the runner starts this suite on so-vm (its import path) and whether it fails on `main` too.
- Applies to: tests/test_execute_notebook.py, tests/temporary_data_root.py; Revisit when: the environment changes

