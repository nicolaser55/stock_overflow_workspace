# Records

Versioned CSV records (the root `.gitignore` excludes `*.csv` except in this folder). All files here are protected
(`protected_paths.txt`): only the scripts named below write them, and only Nicolas runs those scripts.

| File | Content | Written by |
|---|---|---|
| `holdout_windows.csv` | The registered holdout windows (start, end, status) | `scripts/holdout_window.py` (append; a retired row is filled once) |
| `bad_tick_corrections.csv` | The 62 raw cells corrected on 2026-10-04 by the bad-tick rule | `scripts/fix_raw_bad_ticks.py --apply` (append) |
| `bad_tick_invalidated_dates.csv` | The per-day pipeline files rebuilt after that correction | final, never edited |
| `legacy/pilot_designs.csv` | The tried-designs ledger: every design tried before the judge v1 freeze (the pilot phase), as source, experiment, stage and settings only (no results, no window dates, no notes). Made on 2026-11-03 from the two pre-reset records (the trial log of 2026-10-05 -> 2026-10-22 and the 2026-10-05 bad-tick audit trials; 9,296 rows, 260 designs, same design keys); those files and their numbers were removed from the repository (they stay in git history) | `scripts/reset_records.py` (append only) |
| `legacy/registered_versions.csv` | Every experiment version the pre-registration guard has seen: source, experiment, protocol version, design-folder hash and helper hash (no results, no dates). Seeded on 2026-11-09 from the trial log the first reset moved (`reset_20261109_193443`); without it a reset made every logged version look new and the guard refused all nine baseline reruns. The guard reads it together with the trial log, so the folder-hash lock, the helper-hash lock and the three-version limit hold across resets | `scripts/reset_records.py` (append only; `--register-from` for a backed-up log) |
| `family_ledger.csv` | The family budget (B9 part 2a, 2026-12-01): one row per experiment version, `family, idea, experiment, protocol_version, variant` (a variant is a protocol version; `docs/STAGE1_RESEARCH_PLAN.md` section 4). Seeded with the eleven versions run so far (the nine older experiments use their short name as the idea id). The runner refuses a first run unless its row exists and equals the protocol's Family line, the idea's variants are unique, at most 5 and this one is the next, and the family holds at most 3 ideas. Read from the deployed commit; not part of the judge hash (it decides a refusal, never a score) | Nicolas, by hand, in the selection pull request before the agent starts (append only) |
| `designing_models.csv` | The models that may design an experiment, with the last month of their training data (roadmap R5 decision 5, 2026-12-02): `model_id, trained_to, source, checked`. `scripts/check_experiment_ready.py` checks a protocol's "Designed by:" line against it; data from the month after the latest cutoff of a design's models is data no designing model saw (design section 11). Not part of the judge hash | Nicolas, by hand, when a new model is used (append only) |
| `agent_phase.txt` | The phase switch: `development` until roadmap R6, `agents` since 2026-12-06 (no more resets; agent-era runs get no results-log row, decided 2026-12-06) | Nicolas, by a one-line merge |

Since 2026-11-10 (decided by Nicolas) the verdict's multiple-testing N counts the trial log and this ledger together:
the distinct designs over both (`so/core/multiple_testing.py`, `get_tried_design_count_dict`). The pilot's results
were discarded, but its designs still count. The trial-log count alone is reported as information. (From 2026-11-03
to 2026-11-10 the ledger did not enter the verdict.) From R6 nothing is reset and everything counts.

The holdout evaluation ledger (`holdout_evaluations.csv`, one row per evaluation with its results) is not here: it lives
under `SO_HOLDOUT_PATH`, which agents cannot read, so holdout outcomes never reach design work.

The trial log (the multiple-testing record) is `store04_experiments/trial_log.csv` in the data folder; it is only
appended to, through `so.core.trial_log`.
