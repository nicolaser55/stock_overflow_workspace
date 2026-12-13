# Pipeline (shared data, steps 00-07)

The pipeline turns the raw IBKR minute bars into per-day features and targets that every experiment can use. Its outputs
are **kept across experiments**: re-running an experiment never requires re-running the pipeline.

| Step | Notebook | Output | Used by |
|---|---|---|---|
| 00 | `step00_data_quality_check.ipynb` | `store02_workzone/step00_data_quality_report/` | everyone (run first, and whenever raw data changes) |
| 01 | `step01_PA_ohlcv_data_collection.ipynb` | `store02_workzone/step01_PA_ohlcv_data/` (per-minute snapshots, cache) | steps 02-03 |
| 02 | `step02_TSIND_data_collection.ipynb` | `store02_workzone/step02_TSIND_data/` (43 indicator fields per minute) | exp01 |
| 03 | `step03_TSSEG_data_collection.ipynb` | `store02_workzone/step03_TSSEG_data/` (segments, `cum_max`) | exp01 |
| 04 | `step04_TSCTX_data_collection.ipynb` | `store02_workzone/step04_TSCTX_data/` (context features, tested for look-ahead) | exp01 |
| 05 | `step05_TSBAR_data_collection.ipynb` | `store03_goldzone/step05_TSBAR_data/` (barrier targets, 32 SL/TP distances) | exp01 |
| 06 | `step06_TSDAY_data_collection.ipynb` | `store02_workzone/step06_TSDAY_data/TSDAY_data.csv` (one row per session) | the daily experiments (TSDAY source) |
| 07 | `step07_VIX_data_check.ipynb` | `store04_experiments/vix_data_layer/step07_VIX_data_check/` (coverage, daily vs 1-minute agreement, feature distribution; development view only, holdout guard on) | exp12, exp13 (the VIX features are rebuilt in memory by `so.features.vix_features`) |

`scripts/build_pipeline_data.py` builds the data (steps 01-06); the notebooks only show it for inspection and plotting.
Steps 00-05 are the notebooks of the previous workspace with only their imports changed (logic unchanged); their caches
(steps 01-05) were built and corrected on 2026-10-04/05 and are kept as they are. Step 06 is the former step 09 (TSDAY)
without its result tables (base rates by year belong to the experiments, which control which period they look at).

The code lives in `so/features/` (snapshots, indicators, context, barrier labels, daily features) and `so/core/`
(raw data, data quality, bad ticks, execution rules). Constants are in `so/config.py`. **Changing a pipeline constant
changes the meaning of the cached files**: regenerate the affected steps and start new experiment versions.

## When new raw data arrives

**Refresh of the development view (so-vm, as nico).** A refresh adds downloaded data; it does not move the holdout
window. Queue empty and no cycle running.

1. `touch /srv/so/data/control/STOP`, then `ls -A /srv/so/data/store04_experiments/queue/pending /srv/so/data/store04_experiments/queue/running` (both empty).
2. `cd ~/workspace && git switch main && git pull --ff-only`; `git rev-parse HEAD` is the deployed commit.
3. `df -h /srv/so`: at least 60 GB free.
4. `sudo /usr/local/lib/so/so-raw mount` must end `check passed`.
5. Plan (writes nothing): `SO_DATA_PATH=/srv/so/data SO_QUARANTINE_PATH=/srv/so/quarantine /opt/so/venvs/main/bin/python -I -B scripts/refresh_development_view.py --plan --keep-window`
6. Refresh: the same command with `--run-pipeline --keep-window` instead of `--plan --keep-window`. The first one on so-vm may copy every file again (the stored time stamps come from Windows): about 53 GB.
7. `sudo /usr/local/lib/so/so-raw check` again (an ingest during the refresh shows here), then `sudo /usr/local/lib/so/so-raw umount`.
8. `sudo -u so_runner find /srv/so/data/store01_rawzone /srv/so/data/store02_workzone /srv/so/data/store03_goldzone -type f ! -readable | wc -l` prints 0 (the judge can read every view file). Then `rm /srv/so/data/control/STOP`. The next run checks the view against its manifest before it starts.

**The refresh stops on a data-quality issue:** nothing was changed. (The check does not see a session that merely starts late or ends early.) Nicolas looks at the dates printed. If he accepts them, a pull request adds rows to `records/bar_quality_allow.csv`; he never corrects bars here.
**It stops after "deleted VIEW.json":** every run is refused until a refresh finishes; fix the cause and run step 6 again, or restore `/srv/so/data` from the backup.

**Slide (moves the holdout window).** Not before the first design reaches the lower tier (`docs/STAGE1_RESEARCH_PLAN.md` 1.1 point 5). Decide and write down before it: how the window covers the confirming data (a slide, or a forward-only evaluation); whether the frozen V reference stays; that rows before and after the slide are not comparable; what the family and holdout ledgers say. Then step 6 with `--slide` and the window id that step 5 printed. The refresh commits `records/holdout_windows.csv` locally: that commit goes through a pull request and a deploy, and until then the runner refuses every job.

## Known limitations (kept as they are)

- The bad tick rule (3%) leaves smaller wicks of the same kind (1.5-3%), including some in 2015-2026
  (audit of 2026-10-05, F1). Rules that trigger on minute lows can be affected.
- 2007-07-02 is missing (not available from IBKR); 2009-07-27 and 2013-12-23 are partial sessions.
- Prices are not adjusted for dividends: ex-dividend dates show as small overnight drops.
- `TSSEG` 2020-01-02 to 2025-03-25 (1,314 files, 2021-08-24 among them) differ from a regeneration in `prev_seg_delta_pct` only:
  an older builder did not round it to 6 decimals (found 2026-12-13 on so-vm, counts only). Fixed by the full rebuild of
  steps 01-05 at the next refresh; this line goes when the rebuild check shows 12 of 12 again.
- The `ms_*` text columns lose `""` to NaN on a CSV round trip.
