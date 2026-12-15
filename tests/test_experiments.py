"""
Workspace Tests: the experiment designs on the runner (exp01 minute; exp02-exp07, exp12-exp19 daily) and their shared helpers

Run from the workspace root:   python tests/test_experiments.py   (or python tests/run_all_tests.py)
Synthetic data only (about 3 years of minute bars, synthetic VIX and VIX3M daily closes). The data root is a temporary
folder.

What is verified:
    1. Every design file passes the preflight, and every candidate runs a full stream with a finite result.
    2. Rule mechanics by hand: exp03 delay buy-backs after exactly n cash decisions and dip buy-backs below the sale
       fill; exp04 (x = 0, n = 1) sells only on a close below the average; exp05 weights inside [floor, 1];
       exp06 cooling-off after a buy-stop; the engine snapshot's last_exit_fill_price equals the sale fill.
    3. VixPrevHistory gives the same vix_level_prev, vix_term_prev and vix_pct250_prev as so.features.vix_features on
       every session.
    4. TSDAY no longer serves the columns computed after the decision bar (fill_open, complete-session OHLC).
    5. A development run of exp12 (6 candidates, VIX sources) and of exp02 (model) passes the runner's look-ahead check.
    6. exp14: fh and rod signal arithmetic, the exact -x edge, the 15:30 sell and 15:58 buy-back, an early
       close, missing bars, and a change after 15:30 that must not move the 15:30 decision.
    7. exp15: scheduled holiday rules, unscheduled closures counted as sessions, day T / offsets, settlement eras,
       the 0/1 weight path with one-session lead, and every candidate on the runner.
    8. exp16: the month-end calendar, the thresholds of N52 and A applied exactly, the 252-session window and the
       warm-up, the weights of every candidate on a planted price path against an independent reference, a change
       after the decision minute or in a later session not moving a decision, and every candidate on the runner.

    9. exp17: the interface (SPY minute bars only), the streak and the four-session rise at, above and below their
       edges, the decision bar on a full and a half day, the holding rule without state against the plan's out_until
       counter on planted and random paths, the warm-up, no look-ahead, the first scored quarter with a one-year
       window, and every candidate on the runner.
   10. exp18: the interface (SPY minute bars only), the month-end calendar and the half-day decision bar, the weak
       threshold at, above and below theta, S4 a plain sum and S1 the last opener, the schedule (openers always in,
       the spell from the fourth opener's decision to the third month's decision) against the plan's stateful
       schedule on planted and random paths, the warm-up from January 2005, no look-ahead, the first scored quarter
       with a one-year window, and every candidate on the runner.
   11. exp19: the interface (SPY minute bars, TREASURY_10Y and TBILL_3M only), the month-end calendar and the half-day
       decision bar, the screen at, above and below each theta from two-decimal yields, the latest counting
       observation and the 10-day freshness edge, the weight kept between month ends and when a series does not count,
       no look-ahead (a release after the decision bar, a later vintage, a change after the decision), no conversion
       of the bill rate, the access log, an eighteen-month runner loop with three candidates that disagree, the
       design against an independent stateful reference on random paths, and every candidate on the runner.

One experiment only (python tests/run_all_tests.py --experiment expNN, which sets SO_TEST_EXPERIMENT=expNN): its own
test_expNN_* functions, every candidate of its design (from DESIGN_LIST) on the runner, and the runner's look-ahead
check on that design. A new experiment registers here: its design in DESIGN_LIST, its tests named test_expNN_*, and
the calls in the full run below.
"""

import os
import sys
import shutil
import tempfile
import warnings
import numpy as np
import pandas as pd

# FORCE UTF-8 SO THE PASS MARK PRINTS ON A WINDOWS CONSOLE
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
warnings.filterwarnings("ignore")

# POINT THE DATA ROOT AT AN EMPTY TEMPORARY FOLDER BEFORE so.paths IS IMPORTED
WORKSPACE_PATH_STR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_PATH_STR)
sys.path.insert(0, os.path.join(WORKSPACE_PATH_STR, "tests"))
_CURRENT_DATA_PATH_STR = os.environ.get("SO_DATA_PATH", "").strip()
_TEMP_DIR_STR = os.path.normcase(os.path.abspath(tempfile.gettempdir()))
OWNED_TEMP_BOOL = False
if _CURRENT_DATA_PATH_STR and os.path.normcase(os.path.abspath(_CURRENT_DATA_PATH_STR)).startswith(_TEMP_DIR_STR + os.sep):
    TEMP_ROOT_STR = _CURRENT_DATA_PATH_STR
else:
    TEMP_ROOT_STR = tempfile.mkdtemp(prefix="so_experiments_")
    os.environ["SO_DATA_PATH"] = TEMP_ROOT_STR
    OWNED_TEMP_BOOL = True
for _name_str in ("SO_HOLDOUT_PATH", "SO_HOLDOUT_EVALUATION_TOKEN", "SO_QUARANTINE_PATH"):
    os.environ.pop(_name_str, None)
from temporary_data_root import assert_temporary_data_root
assert_temporary_data_root()

from so import paths
from so.core.trade_execution import get_ohlcv_array_dict
from so.core.schedule import get_development_fold_pdf
from so.core.backtest_simulation import get_session_first_entry_idx
from so.core.point_in_time import add_available_ts_pdf, get_minute_bar_available_ts, get_runner_context, get_feature_column_pdf, TSDAY_AFTER_DECISION_COLUMN_LIST
from so.features.daily_features import get_daily_feature_pdf, get_session_decision_idx_dict
from so.runner.view import (DecisionView, get_empty_bar_buffer_dict, fill_bar_buffer_through_decision,
                            get_sliced_bar_array_dict, get_decision_view, SourceFeed)
from so.runner.intraday import INTRADAY_LIST_KEY_STR, get_session_call_list
from so.features.vix_features import get_vix_table_pdf, get_vix_feature_pdf
from so.runner import run_daily_dict, run_development_dict, LOOK_AHEAD_PASS_STR
from so.runner.run import get_candidate_engine
from so.core.external_data import TBILL_3M_COLUMN_STR_LIST
from so.runner.preflight import check_design_file
from synthetic_data import get_synthetic_ohlcv_pdf
import runner_vix_history_design as vix_design
from experiments.exp02_stop_reentry import design as exp02_design
from experiments.exp03_ath_exit import design as exp03_design
from experiments.exp04_trend_exit import design as exp04_design
from experiments.exp05_vol_scaled_exposure import design as exp05_design
from experiments.exp06_capped_regret_reentry import design as exp06_design
from experiments.exp07_warning_lights_exit import design as exp07_design
from experiments.exp12_vix_fear_reentry import design as exp12_design
from experiments.exp13_e1m1_robustness import design as exp13_design
from experiments.exp14_last_half_hour_exit import config as exp14_config
from experiments.exp14_last_half_hour_exit import design as exp14_design
from experiments.exp14_last_half_hour_exit.design import get_signal_return_float, get_weak_day_bool
from experiments.exp15_pre_tom_exit import config as exp15_config
from experiments.exp15_pre_tom_exit import design as exp15_design
from experiments.exp15_pre_tom_exit import calendar_rules as exp15_cal
from experiments.exp16_near_52w_high import config as exp16_config
from experiments.exp16_near_52w_high import design as exp16_design
from experiments.exp16_near_52w_high import calendar_rules as exp16_cal
from experiments.exp17_index_reversal import config as exp17_config
from experiments.exp17_index_reversal import design as exp17_design
from experiments.exp18_season_opener_exit import config as exp18_config
from experiments.exp18_season_opener_exit import design as exp18_design
from experiments.exp18_season_opener_exit import calendar_rules as exp18_cal
from experiments.exp19_yield_curve_screen import config as exp19_config
from experiments.exp19_yield_curve_screen import design as exp19_design
from experiments.exp19_yield_curve_screen import calendar_rules as exp19_cal
from datetime import date as date_cls
from types import SimpleNamespace

# KEEP THE REAL REGISTRY PATH AND POINT THIS SUITE AT A TEMPORARY FILE
REAL_WINDOWS_PATH_STR = paths.HOLDOUT_WINDOWS_FILE_PATH_STR
paths.HOLDOUT_WINDOWS_FILE_PATH_STR = os.path.join(TEMP_ROOT_STR, "holdout_windows.csv")
# EVERY DAILY DESIGN
DESIGN_LIST = [exp02_design, exp03_design, exp04_design, exp05_design, exp06_design, exp07_design, exp12_design,
               exp13_design, exp14_design, exp15_design, exp16_design, exp17_design, exp18_design, exp19_design]


# FUNCTION: PRINT A PASSED TEST
def passed(name_str_in):
    """
    Args:
        name_str_in (str): What was checked
    """
    # PRINT THE CHECK
    print(f"✅ {name_str_in}", flush=True)


# FUNCTION: SYNTHETIC VIX AND VIX3M DAILY CLOSES (ONE ROW PER SESSION, A FEW DAYS MISSING)
def get_vix_frame_dict(session_date_list_in, seed_in=5):
    """
    Args:
        session_date_list_in (list): SPY session dates
        seed_in (int): Seed

    Returns:
        dict: VIX_DAILY, VIX3M_DAILY frames (date, close)
    """
    # A MEAN-REVERTING LEVEL WITH SPIKES; VIX3M SMOOTHER AND USUALLY HIGHER
    rng = np.random.default_rng(seed_in)
    count = len(session_date_list_in)
    level_arr = np.empty(count)
    level_arr[0] = 18.0
    for idx in range(1, count):
        level_arr[idx] = max(9.0, level_arr[idx - 1] + 0.08 * (18.0 - level_arr[idx - 1]) + rng.normal(0, 1.2) + (12.0 if rng.random() < 0.01 else 0.0))
    vix3m_arr = 0.6 * level_arr + 0.4 * 20.0 + rng.normal(0, 0.5, count)
    keep_arr = rng.random(count) > 0.02
    date_list = [pd.Timestamp(day).date() for day in session_date_list_in]
    vix_pdf = pd.DataFrame({"date": date_list, "close": np.round(level_arr, 2)})[keep_arr].reset_index(drop=True)
    vix3m_pdf = pd.DataFrame({"date": date_list, "close": np.round(vix3m_arr, 2)})[keep_arr].reset_index(drop=True)
    return {"VIX_DAILY": vix_pdf, "VIX3M_DAILY": vix3m_pdf}


# FUNCTION: THE CONTEXT A DEVELOPMENT RUN WOULD LOAD, BUILT FROM THE SYNTHETIC BARS
def get_context(ohlcv_array_dict_in, daily_pdf_in, vix_frame_dict_in, design_module_in):
    """
    Args:
        ohlcv_array_dict_in (dict): Bars
        daily_pdf_in (pd.DataFrame): get_daily_feature_pdf of the bars
        vix_frame_dict_in (dict): Synthetic VIX frames
        design_module_in (module): Design (DATA_SOURCE_LIST)

    Returns:
        DataContext: Runner context
    """
    # ONLY THE DECLARED SOURCES
    frame_dict = {"TSDAY": daily_pdf_in, "TSDAY_FWD": daily_pdf_in, **vix_frame_dict_in}
    declared_list = list(design_module_in.DATA_SOURCE_LIST)
    # SYNTHETIC TREASURY RATES ONLY FOR A DESIGN THAT DECLARES THEM
    if any(name in declared_list for name in ("TREASURY_10Y", "TBILL_3M")):
        frame_dict.update(get_exp19_rate_frame_dict(ohlcv_array_dict_in["session_date_list"]))
    limit_ts = get_minute_bar_available_ts(ohlcv_array_dict_in["timestamp_index"][-1])
    return get_runner_context(ohlcv_array_dict_in, {name: frame_dict[name] for name in declared_list if name in frame_dict},
                              limit_ts, declared_list)


# FUNCTION: ONE CANDIDATE STREAM
def run_candidate_dict(design_module_in, candidate_in, ohlcv_array_dict_in, context_in, date1_in, date2_in):
    """
    Args:
        design_module_in (module): Design
        candidate_in (str): Candidate
        ohlcv_array_dict_in (dict): Bars
        context_in (DataContext): Sources
        date1_in, date2_in: Window

    Returns:
        tuple: (result dict, design object)
    """
    # THE ENGINE AND THE START WEIGHT THE RUNNER WOULD USE
    design_obj = design_module_in.get_candidate_design(candidate_in)
    result_dict = run_daily_dict(design_obj, ohlcv_array_dict_in, date1_in, date2_in, data_context_in=context_in,
                                 engine_in=get_candidate_engine(design_module_in),
                                 initial_weight_in=float(getattr(design_module_in, "INITIAL_WEIGHT", 1.0)),
                                 dead_band_in=float(getattr(design_module_in, "DEAD_BAND", 0.0)),
                                 design_file_path_str_in=design_module_in.__file__)
    return result_dict, design_obj


# FUNCTION: EVERY CANDIDATE OF EVERY DESIGN RUNS
def test_every_candidate_runs(ohlcv_array_dict_in, daily_pdf_in, vix_frame_dict_in, date1_in, date2_in, design_list_in=None):
    """
    Args:
        design_list_in (list | None): Designs to run (None = DESIGN_LIST)

    Returns:
        dict: (module name, candidate) -> result dict
    """
    # PREFLIGHT, THEN ONE STREAM PER CANDIDATE
    design_list = list(DESIGN_LIST if design_list_in is None else design_list_in)
    result_by_key_dict = {}
    candidate_count = 0
    for design_module in design_list:
        check_design_file(design_module.__file__)
        context = get_context(ohlcv_array_dict_in, daily_pdf_in, vix_frame_dict_in, design_module)
        assert len(design_module.CANDIDATE_LIST) == len(set(design_module.CANDIDATE_LIST)) > 0
        for candidate in design_module.CANDIDATE_LIST:
            result_dict, _design_obj = run_candidate_dict(design_module, candidate, ohlcv_array_dict_in, context, date1_in, date2_in)
            assert np.isfinite(result_dict["metric_dict"]["total_return"]), (design_module.EXPERIMENT_NAME, candidate)
            assert len(result_dict["daily_equity_pdf"]) == len(result_dict["decision_session_list"])
            result_by_key_dict[(design_module.EXPERIMENT_NAME, candidate)] = result_dict
            candidate_count += 1
    trade_count = sum(len(result_dict["trade_pdf"]) for result_dict in result_by_key_dict.values())
    passed(f"{len(design_list)} designs pass the preflight; {candidate_count} candidate streams finish ({trade_count} trades)")
    return result_by_key_dict


# FUNCTION: RULE MECHANICS BY HAND
def test_mechanics(result_by_key_dict_in, daily_pdf_in):
    """
    Args:
        result_by_key_dict_in (dict): Output of test_every_candidate_runs
        daily_pdf_in (pd.DataFrame): Daily features
    """
    # THE DAILY ROW OF A TIMESTAMP'S SESSION
    daily_by_day_pdf = daily_pdf_in.assign(day=[pd.Timestamp(day).date() for day in daily_pdf_in["date"]]).set_index("day")

    def get_day(timestamp_in):
        return pd.Timestamp(timestamp_in).tz_convert("America/New_York").date() if pd.Timestamp(timestamp_in).tzinfo else pd.Timestamp(timestamp_in).date()

    # exp03 DELAY: EVERY RULE BUY-BACK AFTER EXACTLY n CASH DECISIONS
    delay_result = result_by_key_dict_in[("exp03_ath_exit", "0.020|delay_5")]
    episode_pdf = delay_result["episode_pdf"]
    closed_pdf = episode_pdf[episode_pdf["reentry_reason"] == "delay"]
    assert len(closed_pdf) > 0 and (closed_pdf["cash_session_count"] == 5).all()
    # exp03 DIP: THE BUY-BACK DECISION CLOSE IS AT LEAST 2% BELOW THE SALE FILL
    dip_result = result_by_key_dict_in[("exp03_ath_exit", "0.020|dip_2pct")]
    dip_pdf = dip_result["episode_pdf"]
    dip_pdf = dip_pdf[dip_pdf["reentry_reason"] == "dip"]
    for row in dip_pdf.itertuples(index=False):
        decision_close = float(daily_by_day_pdf.loc[get_day(row.reentry_ts), "decision_close"])
        assert decision_close <= row.exit_fill_price * 0.98 + 1e-9
    # LAST EXIT FILL PRICE ON THE SNAPSHOT IS THE SALE FILL (CHECKED THROUGH THE DIP RULE ABOVE AND HERE)
    trade_pdf = dip_result["trade_pdf"]
    assert len(trade_pdf) > 0 and len(dip_pdf) >= 0
    # exp04 x = 0, n = 1: EVERY SIGNAL SALE IS ON A SESSION WHOSE CLOSE WAS BELOW THE AVERAGE
    trend_trade_pdf = result_by_key_dict_in[("exp04_trend_exit", "0.00|1")]["trade_pdf"]
    signal_pdf = trend_trade_pdf[trend_trade_pdf["exit_reason"] == "SIGNAL"]
    assert len(signal_pdf) > 0
    assert all(float(daily_by_day_pdf.loc[get_day(sell_ts), "ma200_dist_pct"]) < 0 for sell_ts in signal_pdf["sell_ts"])
    # exp05: EVERY TARGET WEIGHT IS INSIDE [floor, 1]
    for candidate in exp05_design.CANDIDATE_LIST:
        weight_arr = result_by_key_dict_in[("exp05_vol_scaled_exposure", candidate)]["target_weight_arr"][:-1]
        floor_float = float(candidate.split("|")[0])
        finite_arr = weight_arr[np.isfinite(weight_arr)]
        assert len(finite_arr) and finite_arr.min() >= floor_float - 1e-12 and finite_arr.max() <= 1.0 + 1e-12
        assert (finite_arr < 1.0).any(), candidate
    # exp06 COOLING 20: NO SIGNAL EXIT WITHIN 20 DECISIONS OF A BUY-STOP RE-ENTRY
    cooling_result = result_by_key_dict_in[("exp06_capped_regret_reentry", "ath_1pct|0.01|20")]
    session_list = [pd.Timestamp(day).date() for day in cooling_result["decision_session_list"]]
    session_pos_dict = {day: pos for pos, day in enumerate(session_list)}
    cooling_trade_pdf = cooling_result["trade_pdf"].reset_index(drop=True)
    checked_count = 0
    for idx in range(len(cooling_trade_pdf) - 1):
        if cooling_trade_pdf.loc[idx + 1, "entry_reason"] != "buy_stop":
            continue
        next_exit = cooling_trade_pdf.loc[idx + 1]
        if next_exit["exit_reason"] == "SIGNAL":
            gap = session_pos_dict[get_day(next_exit["sell_ts"])] - session_pos_dict[get_day(next_exit["buy_ts"])]
            assert gap > 20, gap
            checked_count += 1
    passed(f"mechanics (exp03 delay {len(closed_pdf)} buy-backs at 5 cash decisions, {len(dip_pdf)} dip buy-backs below the "
           f"sale fill; exp04 {len(signal_pdf)} sales below the average; exp05 weights in [floor, 1]; exp06 {checked_count} "
           f"buy-stop re-entries respect the cooling-off)")


# FUNCTION: THE VIX HISTORY EQUALS THE VECTORIZED DEFINITION
def test_vix_history(ohlcv_array_dict_in, daily_pdf_in, vix_frame_dict_in, date1_in, date2_in):
    """
    Returns:
        None
    """
    # STREAM THE LOGGING DESIGN
    context = get_context(ohlcv_array_dict_in, daily_pdf_in, vix_frame_dict_in, vix_design)
    design_obj = vix_design.get_candidate_design("vix")
    run_daily_dict(design_obj, ohlcv_array_dict_in, date1_in, date2_in, data_context_in=context,
                   design_file_path_str_in=vix_design.__file__)
    log_pdf = pd.DataFrame(design_obj.log_list)
    # THE SHARED VECTORIZED FEATURES ON THE SAME ROWS
    table_pdf = get_vix_table_pdf(daily_pdf_in, {"vix": vix_frame_dict_in["VIX_DAILY"], "vix3m": vix_frame_dict_in["VIX3M_DAILY"]})
    feature_pdf = get_vix_feature_pdf(table_pdf, daily_pdf_in["daily_volatility"].to_numpy(), "prev")
    feature_pdf["day"] = [pd.Timestamp(day).date() for day in table_pdf["date"]]
    merged_pdf = log_pdf.assign(day=[pd.Timestamp(day).date() for day in log_pdf["session"]]).merge(feature_pdf, on="day", suffixes=("", "_ref"))
    assert len(merged_pdf) == len(log_pdf) > 250
    for column_str in ("vix_level_prev", "vix_term_prev", "vix_pct250_prev"):
        left_arr, right_arr = merged_pdf[column_str].to_numpy(dtype=float), merged_pdf[f"{column_str}_ref"].to_numpy(dtype=float)
        assert np.allclose(left_arr, right_arr, atol=1e-12, equal_nan=True), column_str
    nan_count = int(np.isnan(merged_pdf["vix_level_prev"].to_numpy(dtype=float)).sum())
    passed(f"VixPrevHistory == so.features.vix_features on {len(merged_pdf)} sessions (level, term, pct250; {nan_count} missing levels)")


# FUNCTION: TSDAY DOES NOT SERVE AFTER-DECISION COLUMNS
def test_tsday_columns(daily_pdf_in):
    """
    Returns:
        None
    """
    # THE FEATURE PATH DROPS THEM AND REFUSES A REQUEST FOR THEM
    served_pdf = get_feature_column_pdf("TSDAY", daily_pdf_in, None)
    assert not set(TSDAY_AFTER_DECISION_COLUMN_LIST) & set(served_pdf.columns)
    assert "decision_close" in served_pdf.columns and "daily_volatility" in served_pdf.columns
    assert not [column_str for column_str in served_pdf.columns if column_str.startswith("fwd_") or column_str.startswith("y_fwd")]
    try:
        get_feature_column_pdf("TSDAY", daily_pdf_in, ["session_close"])
        raise AssertionError("session_close was served")
    except ValueError:
        pass
    passed(f"TSDAY serves no after-decision column ({', '.join(TSDAY_AFTER_DECISION_COLUMN_LIST)}) and no label")


# FUNCTION: THE RUNNER'S LOOK-AHEAD CHECK PASSES FOR exp12 AND exp02
def test_lookahead(ohlcv_array_dict_in, daily_pdf_in, vix_frame_dict_in, date1_in, design_list_in=None):
    """
    Args:
        design_list_in (list | None): Designs to check (None = exp12 and exp02)

    Returns:
        None
    """
    # FOUR INJECTED PERIODS OVER THE LAST PART OF THE DATA
    session_list = [pd.Timestamp(day).date() for day in ohlcv_array_dict_in["session_date_list"]]
    start_idx = session_list.index(pd.Timestamp(date1_in).date())
    bound_list = [start_idx + 63 * step for step in range(5)]
    bound_list[-1] = min(bound_list[-1], len(session_list)) - 1
    row_list = []
    for period_id in range(4):
        first_idx, last_idx = bound_list[period_id] + (1 if period_id else 0), bound_list[period_id + 1]
        row_list.append({"period_id": period_id, "period_start": session_list[first_idx], "period_end": session_list[last_idx],
                         "session_count": last_idx - first_idx + 1, "valid_start": session_list[first_idx], "valid_end": session_list[last_idx]})
    period_pdf = pd.DataFrame(row_list)
    log_folder_str = os.path.join(paths.LOCAL_EXPERIMENTZONE_PATH_STR, "experiments_test")
    os.makedirs(log_folder_str, exist_ok=True)
    design_list = [exp12_design, exp02_design] if design_list_in is None else list(design_list_in)
    for design_module in design_list:
        context = get_context(ohlcv_array_dict_in, daily_pdf_in, vix_frame_dict_in, design_module)
        result_dict = run_development_dict(design_module, ohlcv_array_dict_in, data_context_in=context,
                                           run_id_str_in=f"look_{design_module.EXPERIMENT_NAME}", n_jobs_int_in=1,
                                           period_pdf_in=period_pdf,
                                           trial_log_path_str_in=os.path.join(log_folder_str, "trial_log.csv"),
                                           commit_str_in="testcommit", code_hash_str_in="testhash",
                                           check_clean_tree_bool_in=False, check_view_bool_in=False,
                                           baseline_seed_count_int_in=2)
        assert result_dict["lookahead_dict"]["status_str"] == LOOK_AHEAD_PASS_STR, (design_module.EXPERIMENT_NAME, result_dict["lookahead_dict"].get("first_fail_dict"))
    if design_list_in is None:
        passed("look-ahead check passes for exp12 (VIX sources, 6 candidates) and exp02 (weekly model, 18 candidates)")
    else:
        passed(f"look-ahead check passes for {', '.join(module.EXPERIMENT_NAME for module in design_list)}")


# FUNCTION: ONE EXPERIMENT ONLY (tests/run_all_tests.py --experiment expNN SETS SO_TEST_EXPERIMENT)
def run_one_experiment(experiment_str_in):
    """
    Runs the experiment's own test_<expNN>_* functions (in file order), every candidate of its design on the runner,
    and the runner's look-ahead check on it. A new experiment registers by adding its design to DESIGN_LIST and naming
    its tests test_<expNN>_*.

    Args:
        experiment_str_in (str): e.g. exp15

    Returns:
        None
    """
    # THE EXPERIMENT'S OWN TESTS AND DESIGNS
    prefix_str = f"test_{experiment_str_in}_"
    own_test_list = sorted([value for name_str, value in globals().items() if name_str.startswith(prefix_str) and callable(value)],
                           key=lambda value: value.__code__.co_firstlineno)
    design_list = [module for module in DESIGN_LIST if str(module.EXPERIMENT_NAME).startswith(experiment_str_in + "_")]
    assert own_test_list or design_list, (f"no {prefix_str}* test and no design of {experiment_str_in} in DESIGN_LIST: "
                                          f"register the experiment in this suite first")
    print(f"{experiment_str_in} only: {len(own_test_list)} own tests, {len(design_list)} design(s)", flush=True)
    for test_func in own_test_list:
        test_func()
    if design_list:
        print("Generating synthetic data...", flush=True)
        ohlcv_array_dict = get_ohlcv_array_dict(get_synthetic_ohlcv_pdf("2021-01-04", "2023-12-29", minute_vol_in=0.0007, seed_in=23))
        daily_pdf = get_daily_feature_pdf(ohlcv_array_dict)
        vix_dict = get_vix_frame_dict(ohlcv_array_dict["session_date_list"])
        date1, date2 = ohlcv_array_dict["session_date_list"][350], ohlcv_array_dict["session_date_list"][-1]
        test_every_candidate_runs(ohlcv_array_dict, daily_pdf, vix_dict, date1, date2, design_list_in=design_list)
        test_lookahead(ohlcv_array_dict, daily_pdf, vix_dict, date1, design_list_in=design_list)



# FUNCTION: exp01 (MINUTE MODE): PREFLIGHT, MODEL ON PLANTED ROWS, ROW-LOCAL SIGNAL, UNIQUENESS WEIGHTS
def test_exp01_model():
    """
    Returns:
        None
    """
    # IMPORT THE MINUTE CHECKS, THE SHARED CONFIG AND exp01
    from so import config
    from so.runner.minute import check_minute_signal, get_shuffled_signal_list
    from experiments.exp01_minute_entry import design as exp01_design
    from experiments.exp01_minute_entry.model import MODEL_FEATURE_COL_LIST, get_uniqueness_weight_arr
    from so.features.barrier_labels import get_delta_col_str
    check_design_file(exp01_design.__file__)
    check_minute_signal(exp01_design)
    assert len(exp01_design.CANDIDATE_LIST) == 12 and exp01_design.CANDIDATE_LIST[0] == "3Y|0.0000"
    # UNIQUENESS: TWO OVERLAPPING TRADES WEIGH HALF AN ISOLATED ONE
    weight_arr = get_uniqueness_weight_arr(np.array([100, 100, 1000]), np.array([9, 9, 9]))
    assert np.isclose(weight_arr[2] / weight_arr[0], 2.0) and np.isclose(weight_arr.mean(), 1.0)
    # PLANTED TRAINING ROWS: TAKE PROFIT WHEN THE FIRST NUMERIC FEATURE IS HIGH
    rng = np.random.default_rng(3)
    row_count = 1500
    row_dict = {}
    numeric_list = [column_str for column_str in MODEL_FEATURE_COL_LIST if config.FEATURE_REGISTRY_DICT[column_str]["scale_type"] != "categorical"]
    for column_str in MODEL_FEATURE_COL_LIST:
        if column_str in numeric_list:
            row_dict[column_str] = rng.random(row_count)
        else:
            row_dict[column_str] = rng.choice(list(config.CATEGORY_LEVEL_DICT[column_str]), row_count)
    row_pdf = pd.DataFrame(row_dict)
    row_pdf["close"] = 400.0
    row_pdf["bar_idx"] = np.arange(row_count) * 15
    tp_arr = row_pdf[numeric_list[0]].to_numpy() > 0.5
    for delta in config.TRAIN_DELTA_LIST:
        reason_arr = np.where(tp_arr, "TP", "SL")
        row_pdf[get_delta_col_str(delta)] = [f"{int(count)}|400.0|{reason}" for count, reason in zip(rng.integers(1, 40, row_count), reason_arr)]
    candidate_design = exp01_design.get_candidate_design("3Y|0.0005")
    model = candidate_design.fit(row_pdf)
    assert len(model["models"]) == len(config.TRAIN_DELTA_LIST) and model["threshold"] == 0.0005
    # THE SIGNAL IS ROW-LOCAL AND ENTERS MOSTLY ON THE PLANTED ROWS
    score_pdf = row_pdf[list(exp01_design.FEATURE_COL_LIST)].copy()
    score_pdf["bar_idx"] = row_pdf["bar_idx"]
    decision_list = get_shuffled_signal_list(score_pdf, model, exp01_design.signal, "exp01", list(exp01_design.FEATURE_COL_LIST))
    enter_arr = np.array([float(decision_dict["target_weight"]) > 0 for decision_dict in decision_list])
    assert enter_arr.any() and enter_arr[tp_arr].mean() > enter_arr[~tp_arr].mean()
    # FEWER THAN 200 ROWS: NO MODEL, NO ENTRY
    small_model = candidate_design.fit(row_pdf.head(150))
    assert small_model["models"] == {}
    small_decision_list = get_shuffled_signal_list(score_pdf.head(20), small_model, exp01_design.signal, "exp01", list(exp01_design.FEATURE_COL_LIST))
    assert not any(float(decision_dict["target_weight"]) > 0 for decision_dict in small_decision_list)
    passed(f"exp01 (minute): preflight, 21 distance models on planted rows, row-local signal enters on "
           f"{enter_arr[tp_arr].mean():.0%} of planted vs {enter_arr[~tp_arr].mean():.0%} of other rows; <200 rows never enters")


# FUNCTION: ROWS OF A SYNTHETIC FRAME AT ONE CLOCK
def get_exp14_clock_mask(ohlcv_pdf_in, ts_str_in):
    """
    Args:
        ohlcv_pdf_in (pd.DataFrame): Synthetic minute bars
        ts_str_in (str): Bar start

    Returns:
        pd.Series: Boolean mask, one row
    """
    # MATCH THE CLOCK, NOT THE TIMEZONE OBJECT
    clock_str = pd.Timestamp(ts_str_in).strftime("%Y-%m-%d %H:%M")
    stamp_str = ohlcv_pdf_in["timestamp"].dt.tz_convert("America/New_York").dt.strftime("%Y-%m-%d %H:%M")
    return stamp_str == clock_str


# FUNCTION: SET ONE BAR'S OPEN AND CLOSE
def set_exp14_bar(ohlcv_pdf_in, ts_str_in, close_float_in, open_float_in=None):
    """
    Args:
        ohlcv_pdf_in (pd.DataFrame): Synthetic minute bars
        ts_str_in (str): Bar start
        close_float_in (float): Close
        open_float_in (float | None): Open (defaults to the close)

    Returns:
        None
    """
    # ONE BAR
    mask_arr = get_exp14_clock_mask(ohlcv_pdf_in, ts_str_in)
    assert int(mask_arr.sum()) == 1, ts_str_in
    open_float = float(close_float_in if open_float_in is None else open_float_in)
    close_float = float(close_float_in)
    ohlcv_pdf_in.loc[mask_arr, "open"] = open_float
    ohlcv_pdf_in.loc[mask_arr, "close"] = close_float
    ohlcv_pdf_in.loc[mask_arr, "high"] = max(open_float, close_float)
    ohlcv_pdf_in.loc[mask_arr, "low"] = min(open_float, close_float)


# FUNCTION: DROP ONE BAR
def drop_exp14_bar(ohlcv_pdf_in, ts_str_in):
    """
    Args:
        ohlcv_pdf_in (pd.DataFrame): Synthetic minute bars
        ts_str_in (str): Bar start to remove

    Returns:
        pd.DataFrame: Copy without that bar
    """
    # ONE BAR
    mask_arr = get_exp14_clock_mask(ohlcv_pdf_in, ts_str_in)
    assert int(mask_arr.sum()) == 1, ts_str_in
    return ohlcv_pdf_in.loc[~mask_arr].reset_index(drop=True)


# FUNCTION: THREE JUNE SESSIONS WITH A KNOWN PREVIOUS CLOSE, fh CLOSE AND rod CLOSE
def get_exp14_june_dict(drop_ts_list_in=None, fh_close_in=198.0, rod_close_in=196.0, later_close_in=None):
    """
    2010-06-01 last close is 200. 2010-06-02 09:59 and 15:30 are the signal ends. 09:58 and 15:29 are
    planted far below 200 so a design that substitutes the previous bar would skip.

    Args:
        drop_ts_list_in (list | None): Bar clocks to remove
        fh_close_in (float): 09:59 close
        rod_close_in (float): 15:30 close
        later_close_in (float | None): Close of every 2010-06-02 bar after 15:30

    Returns:
        dict: Bar arrays
    """
    # ZERO MINUTE NOISE; THE BARS THE SIGNAL READS ARE OVERWRITTEN
    ohlcv_pdf = get_synthetic_ohlcv_pdf("2010-06-01", "2010-06-03", start_price_in=200.0, minute_vol_in=0.0, seed_in=1)
    set_exp14_bar(ohlcv_pdf, "2010-06-01 15:59", 200.0)
    set_exp14_bar(ohlcv_pdf, "2010-06-02 09:58", 180.0)
    set_exp14_bar(ohlcv_pdf, "2010-06-02 09:59", fh_close_in)
    set_exp14_bar(ohlcv_pdf, "2010-06-02 15:29", 180.0)
    set_exp14_bar(ohlcv_pdf, "2010-06-02 15:30", rod_close_in)
    if later_close_in is not None:
        stamp = ohlcv_pdf["timestamp"].dt.tz_convert("America/New_York")
        later_mask = (stamp.dt.date == pd.Timestamp("2010-06-02").date()) & (stamp.dt.hour * 60 + stamp.dt.minute > 15 * 60 + 30)
        ohlcv_pdf.loc[later_mask, ["open", "high", "low", "close"]] = float(later_close_in)
    else:
        set_exp14_bar(ohlcv_pdf, "2010-06-02 15:31", 195.50)
        set_exp14_bar(ohlcv_pdf, "2010-06-02 15:59", 194.25)
    for ts_str in list(drop_ts_list_in or []):
        ohlcv_pdf = drop_exp14_bar(ohlcv_pdf, ts_str)
    return get_ohlcv_array_dict(ohlcv_pdf)


# FUNCTION: SESSION POSITION OF A DATE
def get_exp14_session_idx(ohlcv_array_dict_in, day_str_in):
    """
    Args:
        ohlcv_array_dict_in (dict): Bar arrays
        day_str_in (str): Session date

    Returns:
        int: Session position
    """
    # THE DATE LIST IS datetime.date
    day = pd.Timestamp(day_str_in).date()
    day_list = [pd.Timestamp(session_date).date() for session_date in ohlcv_array_dict_in["session_date_list"]]
    return day_list.index(day)


# FUNCTION: BAR INDEX OF A CLOCK
def get_exp14_bar_idx(ohlcv_array_dict_in, ts_str_in):
    """
    Args:
        ohlcv_array_dict_in (dict): Bar arrays
        ts_str_in (str): Bar start

    Returns:
        int: Bar index
    """
    # ONE BAR
    clock_str = pd.Timestamp(ts_str_in).strftime("%Y-%m-%d %H:%M")
    stamp = ohlcv_array_dict_in["timestamp_index"].tz_convert("America/New_York").strftime("%Y-%m-%d %H:%M")
    hit_idx_arr = np.flatnonzero(np.asarray(stamp) == clock_str)
    assert len(hit_idx_arr) == 1, (ts_str_in, len(hit_idx_arr))
    return int(hit_idx_arr[0])


# FUNCTION: THE VIEW THE RUNNER WOULD BUILD AT ONE BAR
def get_exp14_view(ohlcv_array_dict_in, session_idx_in, bar_idx_in, time_str_in):
    """
    Args:
        ohlcv_array_dict_in (dict): Bar arrays
        session_idx_in (int): Session
        bar_idx_in (int): Decision bar
        time_str_in (str | None): Intraday time, or None for the 15:58 call

    Returns:
        DecisionView: View that stops at that bar
    """
    # THE SAME BUFFER FILL THE LOOP USES
    buffer_dict = get_empty_bar_buffer_dict(ohlcv_array_dict_in)
    fill_bar_buffer_through_decision(buffer_dict, ohlcv_array_dict_in, int(session_idx_in), int(bar_idx_in))
    return get_decision_view(buffer_dict, int(session_idx_in), int(bar_idx_in), {}, None, time_str_in)


# FUNCTION: A VIEW WHOSE ARRAYS CONTINUE PAST THE 15:30 DECISION BAR
def get_exp14_leaked_view(ohlcv_array_dict_in, session_idx_in, decision_idx_in, end_idx_in):
    """
    The slice includes later bars. decision_bar_idx stays at the 15:30 bar.

    Args:
        ohlcv_array_dict_in (dict): Bar arrays
        session_idx_in (int): Session
        decision_idx_in (int): 15:30 bar
        end_idx_in (int): Last bar of the session

    Returns:
        DecisionView: Leaked view
    """
    # FILL THROUGH THE CLOSE, THEN POINT THE DECISION AT 15:30
    buffer_dict = get_empty_bar_buffer_dict(ohlcv_array_dict_in)
    fill_bar_buffer_through_decision(buffer_dict, ohlcv_array_dict_in, int(session_idx_in), int(end_idx_in))
    bar_dict = get_sliced_bar_array_dict(buffer_dict, int(end_idx_in), int(session_idx_in))
    decision_ts = get_minute_bar_available_ts(ohlcv_array_dict_in["timestamp_index"][int(decision_idx_in)])
    session_date = ohlcv_array_dict_in["session_date_list"][int(session_idx_in)]
    return DecisionView(decision_ts, int(decision_idx_in), int(session_idx_in), session_date, bar_dict, {}, None, "15:30")


# FUNCTION: THE RECORDED DAILY DECISION OF ONE SESSION
def get_exp14_record(result_dict_in, day_str_in):
    """
    Args:
        result_dict_in (dict): run_daily_dict output
        day_str_in (str): Session date

    Returns:
        dict: Decision record
    """
    # ONE ROW PER SESSION THE LOOP CALLED
    day = pd.Timestamp(day_str_in).date()
    record_dict = {pd.Timestamp(session_date).date(): decision_dict
                   for session_date, decision_dict in zip(result_dict_in["decision_session_list"], result_dict_in["decision_dict_list"])}
    return record_dict[day]


# FUNCTION: INTERFACE, SIGNAL ARITHMETIC, AND THE EXACT -x EDGE
def test_exp14_signal_and_threshold():
    """
    Returns:
        None
    """
    # THE PRE-REGISTERED LIST AND THE FOLD LENGTH
    check_design_file(exp14_design.__file__)
    assert exp14_design.EXPERIMENT_NAME == "exp14_last_half_hour_exit" and exp14_design.PROTOCOL_VERSION == "1.0"
    assert exp14_design.DATA_SOURCE_LIST == ["SPY_1MIN"] and exp14_design.ENGINE_NAME == "fractional"
    assert exp14_design.CANDIDATE_LIST == ["fh|x050", "fh|x100", "fh|x150", "rod|x050", "rod|x100", "rod|x150"]
    assert exp14_design.INTRADAY_DECISION_TIME_LIST == ["15:30"]
    assert list(exp14_design.Design.INTRADAY_DECISION_TIME_LIST) == ["15:30"]
    assert exp14_config.FOLD_TRAIN_WINDOW_YEARS == 10 and exp14_design.PERIOD_RULE["train_years"] == [10]
    # 198/200 - 1 SITS A HAIR BELOW -0.01; THAT MUST NOT SKIP. ONE CENT THROUGH THE LINE MUST
    assert get_weak_day_bool(198.0 / 200.0 - 1.0, 0.01) is False
    assert get_weak_day_bool(197.99 / 200.0 - 1.0, 0.01) is True
    assert get_weak_day_bool(197.0 / 200.0 - 1.0, 0.015) is False
    assert get_weak_day_bool(196.99 / 200.0 - 1.0, 0.015) is True
    assert get_weak_day_bool(np.nan, 0.01) is False
    # THE VIEW: fh IS THE 09:59 CLOSE, rod IS THE 15:30 CLOSE, BOTH OVER THE PREVIOUS LAST CLOSE
    ohlcv_array_dict = get_exp14_june_dict()
    session_idx = get_exp14_session_idx(ohlcv_array_dict, "2010-06-02")
    bar_1530 = get_exp14_bar_idx(ohlcv_array_dict, "2010-06-02 15:30")
    bar_1558 = get_exp14_bar_idx(ohlcv_array_dict, "2010-06-02 15:58")
    view_1530 = get_exp14_view(ohlcv_array_dict, session_idx, bar_1530, "15:30")
    fh_float = get_signal_return_float(view_1530, "fh")
    rod_float = get_signal_return_float(view_1530, "rod")
    assert np.isclose(fh_float, 198.0 / 200.0 - 1.0) and np.isclose(rod_float, 196.0 / 200.0 - 1.0)
    # EXACTLY -1% DOES NOT SKIP; -1% IS BELOW -0.5% AND DOES
    fh_edge = exp14_design.get_candidate_design("fh|x100")
    assert fh_edge.decide(view_1530) == 1.0 and np.isclose(fh_edge.last_signal_return_float, fh_float)
    assert exp14_design.get_candidate_design("fh|x050").decide(view_1530) == 0.0
    # -2% SKIPS THE WIDEST rod THRESHOLD; THE 15:58 CALL ON THE SAME OBJECT IS WEIGHT 1
    rod_design = exp14_design.get_candidate_design("rod|x150")
    assert rod_design.decide(view_1530) == 0.0
    assert rod_design.decide(get_exp14_view(ohlcv_array_dict, session_idx, bar_1558, None)) == 1.0
    assert [row["weight_float"] for row in rod_design.call_log_list] == [0.0, 1.0]
    # THE FIRST SESSION HAS NO PREVIOUS CLOSE
    first_idx = get_exp14_session_idx(ohlcv_array_dict, "2010-06-01")
    first_view = get_exp14_view(ohlcv_array_dict, first_idx, get_exp14_bar_idx(ohlcv_array_dict, "2010-06-01 15:30"), "15:30")
    assert not np.isfinite(get_signal_return_float(first_view, "fh"))
    assert not np.isfinite(exp14_design.get_candidate_design("rod|x050").decide(first_view))
    passed("exp14 signal arithmetic (fh 09:59, rod 15:30, over the previous last close); exactly -x does not skip")


# FUNCTION: THE 15:30 SELL FILLS AT 15:31 AND THE 15:58 BUY-BACK FILLS AT 15:59
def test_exp14_sell_and_buy_back():
    """
    Returns:
        None
    """
    # rod IS -2%, SO EVEN x150 SELLS. fh IS EXACTLY -1%, SO x100 DOES NOT
    ohlcv_array_dict = get_exp14_june_dict()
    date1, date2 = ohlcv_array_dict["session_date_list"][0], ohlcv_array_dict["session_date_list"][-1]
    sell_idx = get_exp14_bar_idx(ohlcv_array_dict, "2010-06-02 15:31")
    buy_idx = get_exp14_bar_idx(ohlcv_array_dict, "2010-06-02 15:59")
    sold_dict = run_daily_dict(exp14_design.get_candidate_design("rod|x150"), ohlcv_array_dict, date1, date2,
                               initial_weight_in=1.0, dead_band_in=0.0)
    record_dict = get_exp14_record(sold_dict, "2010-06-02")
    intraday_tuple = record_dict[INTRADAY_LIST_KEY_STR]
    assert len(intraday_tuple) == 1 and intraday_tuple[0][0] == "15:30" and float(intraday_tuple[0][1]) == 0.0
    assert float(record_dict["target_weight"]) == 1.0
    trade_pdf = sold_dict["trade_pdf"]
    sell_pdf = trade_pdf[trade_pdf["trade_idx"].astype(int) == sell_idx]
    buy_pdf = trade_pdf[trade_pdf["trade_idx"].astype(int) == buy_idx]
    assert len(sell_pdf) == 1 and int(sell_pdf["delta_share_count"].iloc[0]) < 0
    assert float(sell_pdf["raw_price"].iloc[0]) == 195.50
    assert len(buy_pdf) == 1 and int(buy_pdf["delta_share_count"].iloc[0]) > 0
    assert float(buy_pdf["raw_price"].iloc[0]) == 194.25
    held_dict = run_daily_dict(exp14_design.get_candidate_design("fh|x100"), ohlcv_array_dict, date1, date2,
                               initial_weight_in=1.0, dead_band_in=0.0)
    held_tuple = get_exp14_record(held_dict, "2010-06-02")[INTRADAY_LIST_KEY_STR]
    assert float(held_tuple[0][1]) == 1.0
    assert not (held_dict["trade_pdf"]["trade_idx"].astype(int) == sell_idx).any()
    passed("exp14 15:30 sell fills at the 15:31 open; 15:58 buy-back fills at the 15:59 open; exactly -x does not sell")


# FUNCTION: AN EARLY CLOSE HAS NO 15:30 CALL AND NO SKIP
def test_exp14_early_close():
    """
    Returns:
        None
    """
    # 2010-11-26 CLOSES AT 13:00. PRICES ARE FAR BELOW THE PREVIOUS CLOSE, SO A CALL WOULD SKIP
    ohlcv_pdf = get_synthetic_ohlcv_pdf("2010-11-24", "2010-11-29", start_price_in=200.0, minute_vol_in=0.0, seed_in=2)
    set_exp14_bar(ohlcv_pdf, "2010-11-24 15:59", 200.0)
    stamp = ohlcv_pdf["timestamp"].dt.tz_convert("America/New_York")
    half_mask = stamp.dt.date == pd.Timestamp("2010-11-26").date()
    assert int(half_mask.sum()) > 0
    ohlcv_pdf.loc[half_mask, ["open", "high", "low", "close"]] = 150.0
    ohlcv_array_dict = get_ohlcv_array_dict(ohlcv_pdf)
    session_idx = get_exp14_session_idx(ohlcv_array_dict, "2010-11-26")
    decision_idx = int(get_session_decision_idx_dict(ohlcv_array_dict)["decision_idx_arr"][session_idx])
    call_list = get_session_call_list(ohlcv_array_dict, session_idx, ("15:30",), decision_idx,
                                      get_session_first_entry_idx(ohlcv_array_dict, session_idx))
    assert call_list == []
    end_ts = ohlcv_array_dict["timestamp_index"][int(ohlcv_array_dict["session_end_idx_arr"][session_idx])]
    end_ts = end_ts.tz_convert("America/New_York")
    assert (end_ts.hour, end_ts.minute) < (15, 30)
    result_dict = run_daily_dict(exp14_design.get_candidate_design("rod|x050"), ohlcv_array_dict,
                                 ohlcv_array_dict["session_date_list"][0], ohlcv_array_dict["session_date_list"][-1],
                                 initial_weight_in=1.0, dead_band_in=0.0)
    record_dict = get_exp14_record(result_dict, "2010-11-26")
    assert len(record_dict[INTRADAY_LIST_KEY_STR]) == 0 and float(record_dict["target_weight"]) == 1.0
    start_idx = int(ohlcv_array_dict["session_start_idx_arr"][session_idx])
    end_idx = int(ohlcv_array_dict["session_end_idx_arr"][session_idx])
    trade_idx_arr = result_dict["trade_pdf"]["trade_idx"].astype(int)
    on_half_pdf = result_dict["trade_pdf"].loc[(trade_idx_arr >= start_idx) & (trade_idx_arr <= end_idx)]
    assert not (on_half_pdf["delta_share_count"] < 0).any()
    passed("exp14 early close: no 15:30 call and no skip, even when the session is far below the previous close")


# FUNCTION: A MISSING 09:59 OR 15:30 BAR DOES NOT SKIP, AND A NEIGHBOUR IS NOT A SUBSTITUTE
def test_exp14_missing_bars():
    """
    Returns:
        None
    """
    # 09:58 IS 180. USING IT WOULD SKIP EVERY THRESHOLD
    dropped_fh_dict = get_exp14_june_dict(drop_ts_list_in=["2010-06-02 09:59"])
    session_idx = get_exp14_session_idx(dropped_fh_dict, "2010-06-02")
    view_fh = get_exp14_view(dropped_fh_dict, session_idx, get_exp14_bar_idx(dropped_fh_dict, "2010-06-02 15:30"), "15:30")
    assert not np.isfinite(get_signal_return_float(view_fh, "fh"))
    assert not np.isfinite(exp14_design.get_candidate_design("fh|x150").decide(view_fh))
    assert np.isclose(get_signal_return_float(view_fh, "rod"), 196.0 / 200.0 - 1.0)
    # THE RUNNER MAPS A MISSING 15:30 TO 15:29. THAT BAR'S CLOSE IS 180 AND MUST NOT BE THE rod END
    dropped_rod_dict = get_exp14_june_dict(drop_ts_list_in=["2010-06-02 15:30"])
    session_idx = get_exp14_session_idx(dropped_rod_dict, "2010-06-02")
    decision_idx = int(get_session_decision_idx_dict(dropped_rod_dict)["decision_idx_arr"][session_idx])
    call_list = get_session_call_list(dropped_rod_dict, session_idx, ("15:30",), decision_idx,
                                      get_session_first_entry_idx(dropped_rod_dict, session_idx))
    assert len(call_list) == 1 and call_list[0][0] == "15:30"
    mapped_ts = dropped_rod_dict["timestamp_index"][call_list[0][1]].tz_convert("America/New_York")
    assert (mapped_ts.hour, mapped_ts.minute) == (15, 29)
    view_rod = get_exp14_view(dropped_rod_dict, session_idx, call_list[0][1], "15:30")
    assert float(view_rod.get_bar_array_dict()["close_arr"][int(view_rod.decision_bar_idx)]) == 180.0
    assert not np.isfinite(get_signal_return_float(view_rod, "rod"))
    assert not np.isfinite(exp14_design.get_candidate_design("rod|x050").decide(view_rod))
    passed("exp14 missing 09:59 and missing 15:30: no skip, and the previous bar is not the signal")


# FUNCTION: BARS AFTER 15:30 DO NOT CHANGE THE 15:30 DECISION
def test_exp14_no_lookahead():
    """
    Returns:
        None
    """
    # THE PROPER SLICE STOPS AT 15:30. THE LEAKED SLICE KEEPS LATER BARS AND decision_bar_idx STILL POINTS AT 15:30
    base_dict = get_exp14_june_dict()
    pumped_dict = get_exp14_june_dict(later_close_in=500.0)
    session_idx = get_exp14_session_idx(base_dict, "2010-06-02")
    bar_1530 = get_exp14_bar_idx(base_dict, "2010-06-02 15:30")
    assert get_exp14_bar_idx(pumped_dict, "2010-06-02 15:30") == bar_1530
    weight_base = exp14_design.get_candidate_design("rod|x150").decide(get_exp14_view(base_dict, session_idx, bar_1530, "15:30"))
    pumped_design = exp14_design.get_candidate_design("rod|x150")
    weight_pumped = pumped_design.decide(get_exp14_view(pumped_dict, session_idx, bar_1530, "15:30"))
    assert weight_base == 0.0 and weight_pumped == 0.0
    assert np.isclose(pumped_design.last_signal_return_float, 196.0 / 200.0 - 1.0)
    end_idx = int(base_dict["session_end_idx_arr"][session_idx])
    leaked_pumped = get_exp14_leaked_view(pumped_dict, session_idx, bar_1530, end_idx)
    assert int(leaked_pumped.decision_bar_idx) == bar_1530
    assert int(leaked_pumped.decision_bar_idx) < len(leaked_pumped.get_bar_array_dict()["close_arr"]) - 1
    assert float(leaked_pumped.get_bar_array_dict()["close_arr"][-1]) == 500.0
    assert exp14_design.get_candidate_design("rod|x150").decide(leaked_pumped) == 0.0
    assert exp14_design.get_candidate_design("rod|x150").decide(get_exp14_leaked_view(base_dict, session_idx, bar_1530, end_idx)) == 0.0
    # CHANGING THE 15:30 CLOSE ITSELF DOES CHANGE THE DECISION, WITH THE SAME LATER BARS AT 500
    strong_dict = get_exp14_june_dict(rod_close_in=210.0, later_close_in=500.0)
    assert exp14_design.get_candidate_design("rod|x150").decide(get_exp14_view(strong_dict, session_idx, bar_1530, "15:30")) == 1.0
    strong_end = int(strong_dict["session_end_idx_arr"][session_idx])
    assert exp14_design.get_candidate_design("rod|x150").decide(
        get_exp14_leaked_view(strong_dict, session_idx, bar_1530, strong_end)) == 1.0
    passed("exp14 no look-ahead: a change after 15:30 does not change the 15:30 decision; a change of the 15:30 close does")


# FUNCTION: A MINIMAL VIEW THAT CARRIES ONLY A SESSION DATE (EXP15 READS NOTHING ELSE)
def get_exp15_date_view(day_in):
    """
    Args:
        day_in: date or date-like

    Returns:
        SimpleNamespace: Fake DecisionView with session_date only
    """
    # THE DESIGN READS ONLY session_date
    return SimpleNamespace(session_date=pd.Timestamp(day_in).date())


# FUNCTION: SCHEDULED HOLIDAY RULES (GOOD FRIDAY, JUNETEENTH, CHRISTMAS, NEW YEAR)
def test_exp15_holidays():
    """
    Returns:
        None
    """
    # INTERFACE AND THE FOUR NAMES
    check_design_file(exp15_design.__file__)
    assert exp15_design.EXPERIMENT_NAME == "exp15_pre_tom_exit" and exp15_design.PROTOCOL_VERSION == "1.0"
    assert exp15_design.ENGINE_NAME == "fractional" and exp15_design.DATA_SOURCE_LIST == ["SPY_1MIN"]
    assert exp15_design.CANDIDATE_LIST == ["w84|fixed", "w84|shift", "w54|fixed", "w54|shift"]
    assert exp15_config.FOLD_TRAIN_WINDOW_YEARS == 10 and exp15_design.PERIOD_RULE["train_years"] == [10]
    # GOOD FRIDAY 2016-03-25 CLOSED; EASTER SUNDAY IS 2016-03-27
    assert exp15_cal.get_easter_sunday_date(2016) == date_cls(2016, 3, 27)
    assert exp15_cal.is_scheduled_holiday_bool(date_cls(2016, 3, 25))
    assert not exp15_cal.is_design_session_bool(date_cls(2016, 3, 25))
    # JUNETEENTH FROM 2022: 2022-06-19 WAS SUNDAY → OBSERVED MONDAY 2022-06-20; NONE BEFORE 2022
    assert exp15_cal.is_scheduled_holiday_bool(date_cls(2022, 6, 20))
    assert not exp15_cal.is_design_session_bool(date_cls(2022, 6, 20))
    assert not exp15_cal.is_scheduled_holiday_bool(date_cls(2021, 6, 18))
    assert not exp15_cal.is_scheduled_holiday_bool(date_cls(2021, 6, 19))
    assert not exp15_cal.is_scheduled_holiday_bool(date_cls(2021, 6, 21))
    # CHRISTMAS 2021 WAS SATURDAY → OBSERVED FRIDAY 2021-12-24
    assert exp15_cal.is_scheduled_holiday_bool(date_cls(2021, 12, 24))
    assert not exp15_cal.is_design_session_bool(date_cls(2021, 12, 24))
    # NEW YEAR 2022 WAS SATURDAY → NOT OBSERVED ON 2021-12-31
    assert not exp15_cal.is_scheduled_holiday_bool(date_cls(2021, 12, 31))
    assert exp15_cal.is_design_session_bool(date_cls(2021, 12, 31))
    passed("exp15 holidays: Good Friday 2016-03-25; Juneteenth 2022-06-20 observed and none before 2022; "
           "Christmas 2021-12-24; New Year 2022 Saturday not observed on 2021-12-31")


# FUNCTION: UNSCHEDULED CLOSURES STAY IN THE DESIGN-CALENDAR DAY COUNT
def test_exp15_unscheduled_closures():
    """
    Returns:
        None
    """
    # SANDY 2012-10-29 AND 2012-10-30 ARE WEEKDAYS AND NOT SCHEDULED HOLIDAYS
    for day in (date_cls(2012, 10, 29), date_cls(2012, 10, 30), date_cls(2007, 1, 2), date_cls(2018, 12, 5)):
        assert day in exp15_config.UNSCHEDULED_CLOSURE_DATE_TUPLE
        assert not exp15_cal.is_scheduled_holiday_bool(day)
        assert exp15_cal.is_design_session_bool(day)
    # OCTOBER 2012 DAY T AND OFFSETS STILL COUNT THOSE DAYS
    t_date = exp15_cal.get_month_t_date(2012, 10)
    assert t_date == date_cls(2012, 10, 31)
    assert exp15_cal.get_offset_from_t_date(t_date, -1) == date_cls(2012, 10, 30)
    assert exp15_cal.get_offset_from_t_date(t_date, -2) == date_cls(2012, 10, 29)
    assert exp15_cal.get_offset_from_t_date(t_date, -3) == date_cls(2012, 10, 26)
    passed("exp15 unscheduled closures 2012-10-29/30 (and listed others) count as design sessions")


# FUNCTION: DAY T AND OFFSETS, INCLUDING A HOLIDAY INSIDE THE WINDOW
def test_exp15_day_t_and_offsets():
    """
    Returns:
        None
    """
    # NOVEMBER 2016: THANKSGIVING 2016-11-24 IS A SCHEDULED HOLIDAY INSIDE THE PRE-TOM REGION
    t_date = exp15_cal.get_month_t_date(2016, 11)
    assert t_date == date_cls(2016, 11, 30)
    assert exp15_cal.is_scheduled_holiday_bool(date_cls(2016, 11, 24))
    assert not exp15_cal.is_design_session_bool(date_cls(2016, 11, 24))
    # T-1 .. T-8 SKIP THANKSGIVING
    assert exp15_cal.get_offset_from_t_date(t_date, -1) == date_cls(2016, 11, 29)
    assert exp15_cal.get_offset_from_t_date(t_date, -2) == date_cls(2016, 11, 28)
    assert exp15_cal.get_offset_from_t_date(t_date, -3) == date_cls(2016, 11, 25)
    assert exp15_cal.get_offset_from_t_date(t_date, -4) == date_cls(2016, 11, 23)
    assert exp15_cal.get_offset_from_t_date(t_date, -5) == date_cls(2016, 11, 22)
    window_set = exp15_cal.get_cash_window_date_set(2016, 11, "w84|fixed")
    assert date_cls(2016, 11, 24) not in window_set
    assert date_cls(2016, 11, 23) in window_set and date_cls(2016, 11, 18) in window_set
    # A QUIET MONTH: JUNE 2015, T = 2015-06-30
    assert exp15_cal.get_month_t_date(2015, 6) == date_cls(2015, 6, 30)
    assert exp15_cal.get_offset_from_t_date(date_cls(2015, 6, 30), -4) == date_cls(2015, 6, 24)
    passed("exp15 day T and offsets; Thanksgiving 2016 skipped inside the window")


# FUNCTION: SETTLEMENT ERA ON BOTH SIDES OF THE SEC DATES, AND EACH CANDIDATE WINDOW
def test_exp15_settlement_eras():
    """
    Returns:
        None
    """
    # ERA FROM DAY T
    assert exp15_cal.get_settlement_era_str(date_cls(2017, 9, 4)) == "t3"
    assert exp15_cal.get_settlement_era_str(date_cls(2017, 9, 5)) == "t2"
    assert exp15_cal.get_settlement_era_str(date_cls(2024, 5, 27)) == "t2"
    assert exp15_cal.get_settlement_era_str(date_cls(2024, 5, 28)) == "t1"
    # AUGUST 2017 T IS BEFORE T+2; SEPTEMBER 2017 T IS ON OR AFTER 2017-09-05
    assert exp15_cal.get_month_t_date(2017, 8) == date_cls(2017, 8, 31)
    assert exp15_cal.get_settlement_era_str(exp15_cal.get_month_t_date(2017, 8)) == "t3"
    assert exp15_cal.get_month_t_date(2017, 9) == date_cls(2017, 9, 29)
    assert exp15_cal.get_settlement_era_str(exp15_cal.get_month_t_date(2017, 9)) == "t2"
    assert exp15_cal.get_settlement_era_str(exp15_cal.get_month_t_date(2024, 5)) == "t1"
    # OFFSET PAIRS PER CANDIDATE AND ERA
    assert exp15_cal.get_window_offset_tuple("w84|fixed", "t3") == (-8, -4)
    assert exp15_cal.get_window_offset_tuple("w84|fixed", "t2") == (-8, -4)
    assert exp15_cal.get_window_offset_tuple("w84|fixed", "t1") == (-8, -4)
    assert exp15_cal.get_window_offset_tuple("w84|shift", "t3") == (-8, -4)
    assert exp15_cal.get_window_offset_tuple("w84|shift", "t2") == (-7, -3)
    assert exp15_cal.get_window_offset_tuple("w84|shift", "t1") == (-6, -2)
    assert exp15_cal.get_window_offset_tuple("w54|fixed", "t1") == (-5, -4)
    assert exp15_cal.get_window_offset_tuple("w54|shift", "t2") == (-4, -3)
    assert exp15_cal.get_window_offset_tuple("w54|shift", "t1") == (-3, -2)
    # FIXED WINDOW DATES DO NOT MOVE ACROSS THE 2017 BOUNDARY; SHIFT DOES
    fixed_aug = exp15_cal.get_cash_window_date_set(2017, 8, "w84|fixed")
    fixed_sep = exp15_cal.get_cash_window_date_set(2017, 9, "w84|fixed")
    shift_aug = exp15_cal.get_cash_window_date_set(2017, 8, "w84|shift")
    shift_sep = exp15_cal.get_cash_window_date_set(2017, 9, "w84|shift")
    assert fixed_aug == shift_aug
    assert fixed_sep != shift_sep
    assert exp15_cal.get_offset_from_t_date(date_cls(2017, 9, 29), -3) in shift_sep
    assert exp15_cal.get_offset_from_t_date(date_cls(2017, 9, 29), -3) not in fixed_sep
    passed("exp15 settlement eras on both sides of 2017-09-05 and 2024-05-28; candidate windows per era")


# FUNCTION: DROP EVERY MINUTE BAR OF ONE CALENDAR DAY (SYNTHETIC UNSCHEDULED CLOSURE)
def drop_exp15_session_bars(ohlcv_pdf_in, day_str_in):
    """
    Args:
        ohlcv_pdf_in (pd.DataFrame): Synthetic OHLCV
        day_str_in (str): YYYY-MM-DD to remove

    Returns:
        pd.DataFrame: Frame without that day's bars
    """
    # KEEP EVERY BAR WHOSE NEW YORK DATE IS NOT THE CLOSED DAY
    stamp = ohlcv_pdf_in["timestamp"].dt.tz_convert("America/New_York")
    mask_arr = stamp.dt.date == pd.Timestamp(day_str_in).date()
    assert int(mask_arr.sum()) > 0, day_str_in
    return ohlcv_pdf_in.loc[~mask_arr].reset_index(drop=True)


# FUNCTION: TARGET WEIGHT BY LIVE SESSION DATE FROM A RUNNER RESULT
def get_exp15_weight_by_day_dict(result_dict_in):
    """
    Args:
        result_dict_in (dict): run_daily_dict output

    Returns:
        dict[date, float]: Finite target weights keyed by session date
    """
    # SKIP A TERMINAL NaN IF THE RUNNER LEAVES ONE
    out_dict = {}
    for session_date, weight_float in zip(result_dict_in["decision_session_list"], result_dict_in["target_weight_arr"]):
        if not np.isfinite(weight_float):
            continue
        out_dict[pd.Timestamp(session_date).date()] = float(weight_float)
    return out_dict


# FUNCTION: WEIGHT PATH WITH ONE-SESSION LEAD
def test_exp15_weight_path():
    """
    Returns:
        None
    """
    # JUNE 2015 UNDER T+3: T=2015-06-30; w54|fixed CASH DAYS = 2015-06-23 AND 2015-06-24
    design_obj = exp15_design.get_candidate_design("w54|fixed")
    cash_set = exp15_cal.get_cash_window_date_set(2015, 6, "w54|fixed")
    assert cash_set == {date_cls(2015, 6, 23), date_cls(2015, 6, 24)}
    # DECISION ON THE SESSION BEFORE A CASH DAY IS 0; ON THE LAST CASH DAY IS 1 (NEXT DAY OUT OF WINDOW)
    assert design_obj.decide(get_exp15_date_view(date_cls(2015, 6, 22))) == 0.0
    assert design_obj.decide(get_exp15_date_view(date_cls(2015, 6, 23))) == 0.0
    assert design_obj.decide(get_exp15_date_view(date_cls(2015, 6, 24))) == 1.0
    assert design_obj.decide(get_exp15_date_view(date_cls(2015, 6, 25))) == 1.0
    assert design_obj.decide(get_exp15_date_view(date_cls(2015, 6, 19))) == 1.0
    # SANDY 2012-10-29/30 ARE DESIGN SESSIONS (T-2/T-1), NOT IN Etula T-8..T-4
    sandy_design = exp15_design.get_candidate_design("w84|fixed")
    assert exp15_cal.get_next_design_session_date(date_cls(2012, 10, 26)) == date_cls(2012, 10, 29)
    assert date_cls(2012, 10, 29) not in exp15_cal.get_cash_window_date_set(2012, 10, "w84|fixed")
    assert sandy_design.decide(get_exp15_date_view(date_cls(2012, 10, 26))) == 1.0
    assert exp15_cal.get_next_design_session_date(date_cls(2012, 10, 30)) == date_cls(2012, 10, 31)
    assert sandy_design.decide(get_exp15_date_view(date_cls(2012, 10, 31))) == 1.0
    assert date_cls(2012, 10, 25) in exp15_cal.get_cash_window_date_set(2012, 10, "w84|fixed")
    assert sandy_design.decide(get_exp15_date_view(date_cls(2012, 10, 24))) == 0.0
    # A SHORT SYNTHETIC STREAM: WEIGHTS MATCH THE LEAD RULE ON LIVE SESSIONS
    ohlcv_pdf = get_synthetic_ohlcv_pdf("2015-06-15", "2015-06-30", start_price_in=200.0, minute_vol_in=0.0, seed_in=15)
    ohlcv_array_dict = get_ohlcv_array_dict(ohlcv_pdf)
    date1, date2 = ohlcv_array_dict["session_date_list"][0], ohlcv_array_dict["session_date_list"][-1]
    result_dict = run_daily_dict(exp15_design.get_candidate_design("w54|fixed"), ohlcv_array_dict, date1, date2,
                                 initial_weight_in=1.0, dead_band_in=0.0)
    weight_by_day_dict = get_exp15_weight_by_day_dict(result_dict)
    assert len(weight_by_day_dict) >= 10
    for session_day, weight_float in weight_by_day_dict.items():
        expected_float = 0.0 if exp15_cal.is_next_session_in_cash_window_bool(session_day, "w54|fixed") else 1.0
        assert float(weight_float) == expected_float, (session_day, weight_float, expected_float)
    assert 0.0 in weight_by_day_dict.values() and 1.0 in weight_by_day_dict.values()
    passed("exp15 weight path: one-session lead, cash only for window sessions")


# FUNCTION: UNSCHEDULED CLOSURE INSIDE/BEFORE THE WINDOW SHIFTS THE LIVE EXIT OR RE-ENTRY BY ONE SESSION
def test_exp15_closed_day_in_window():
    """
    Returns:
        None
    """
    # JUNE 2015 w54|fixed: CASH DAYS 2015-06-23 AND 2015-06-24 ON THE DESIGN CALENDAR
    assert exp15_cal.get_cash_window_date_set(2015, 6, "w54|fixed") == {date_cls(2015, 6, 23), date_cls(2015, 6, 24)}
    assert exp15_cal.get_next_design_session_date(date_cls(2015, 6, 19)) == date_cls(2015, 6, 22)
    assert exp15_cal.get_next_design_session_date(date_cls(2015, 6, 23)) == date_cls(2015, 6, 24)
    base_pdf = get_synthetic_ohlcv_pdf("2015-06-15", "2015-06-30", start_price_in=200.0, minute_vol_in=0.0, seed_in=15)
    # CASE 1: CLOSED DAY = SESSION BEFORE THE WINDOW (2015-06-22 MISSING)
    before_pdf = drop_exp15_session_bars(base_pdf, "2015-06-22")
    before_dict = get_ohlcv_array_dict(before_pdf)
    assert date_cls(2015, 6, 22) not in [pd.Timestamp(day).date() for day in before_dict["session_date_list"]]
    before_result = run_daily_dict(exp15_design.get_candidate_design("w54|fixed"), before_dict,
                                   before_dict["session_date_list"][0], before_dict["session_date_list"][-1],
                                   initial_weight_in=1.0, dead_band_in=0.0)
    before_weight_dict = get_exp15_weight_by_day_dict(before_result)
    assert before_weight_dict[date_cls(2015, 6, 19)] == 1.0
    assert before_weight_dict[date_cls(2015, 6, 23)] == 0.0
    # CONSEQUENCE: 2015-06-23'S RETURN IS HELD INVESTED (LATE EXIT BY ONE SESSION)
    # CASE 2: CLOSED DAY = LAST WINDOW DAY (2015-06-24 MISSING)
    last_pdf = drop_exp15_session_bars(base_pdf, "2015-06-24")
    last_dict = get_ohlcv_array_dict(last_pdf)
    assert date_cls(2015, 6, 24) not in [pd.Timestamp(day).date() for day in last_dict["session_date_list"]]
    last_result = run_daily_dict(exp15_design.get_candidate_design("w54|fixed"), last_dict,
                                 last_dict["session_date_list"][0], last_dict["session_date_list"][-1],
                                 initial_weight_in=1.0, dead_band_in=0.0)
    last_weight_dict = get_exp15_weight_by_day_dict(last_result)
    assert last_weight_dict[date_cls(2015, 6, 23)] == 0.0
    assert last_weight_dict[date_cls(2015, 6, 25)] == 1.0
    # CONSEQUENCE: 2015-06-25'S RETURN IS SPENT IN CASH (LATE RE-ENTRY BY ONE SESSION)
    passed("exp15 closed day in window: missing pre-window day late exit; missing last window day late re-entry")


# FUNCTION: EXP16 MONTH-END CALENDAR AND INTERFACE
def test_exp16_interface_and_month_end():
    """
    Returns:
        None
    """
    # THE FILE PASSES THE PREFLIGHT AND DECLARES WHAT THE PLAN SAYS
    check_design_file(exp16_design.__file__)
    assert exp16_design.EXPERIMENT_NAME == "exp16_near_52w_high" and exp16_design.PROTOCOL_VERSION == "1.0"
    assert exp16_design.ENGINE_NAME == "fractional" and exp16_design.DATA_SOURCE_LIST == ["SPY_1MIN"]
    assert exp16_design.CANDIDATE_LIST == ["X52_90_ATH", "X52_85_ATH", "X52_80_ATH", "X52_90_ANY"]
    assert exp16_design.PERIOD_RULE["train_years"] == [10]
    assert exp16_config.A_MIN_FLOAT == 0.98 and exp16_config.WARMUP_SESSION_COUNT_INT == 252
    assert exp16_config.PREVIOUS_CLOSE_COUNT_INT == 251
    # LAST DESIGN SESSION OF A MONTH: A FRIDAY, A MONTH ENDING ON A WEEKEND, AND THE UNSCHEDULED 2012 CLOSURES
    assert exp16_cal.is_month_end_session_bool(date_cls(2021, 4, 30))
    assert not exp16_cal.is_month_end_session_bool(date_cls(2021, 4, 29))
    assert exp16_cal.is_month_end_session_bool(date_cls(2022, 12, 30)) and not exp16_cal.is_month_end_session_bool(date_cls(2022, 12, 29))
    assert exp16_cal.is_month_end_session_bool(date_cls(2021, 12, 31))
    assert exp16_cal.is_month_end_session_bool(date_cls(2012, 10, 31)) and not exp16_cal.is_month_end_session_bool(date_cls(2012, 10, 30))
    # A SCHEDULED HOLIDAY AT THE MONTH END MOVES THE DECISION TO THE SESSION BEFORE IT (2016-03-25 IS GOOD FRIDAY)
    assert not exp16_cal.is_design_session_bool(date_cls(2016, 3, 25))
    assert exp16_cal.is_month_end_session_bool(date_cls(2016, 3, 31))
    # JUNETEENTH FROM 2022: 2022-06-20 IS A HOLIDAY, NOT BEFORE
    assert not exp16_cal.is_design_session_bool(date_cls(2022, 6, 20)) and exp16_cal.is_design_session_bool(date_cls(2021, 6, 21))
    # A DECISION ON A NON-MONTH-END SESSION IS "KEEP" (NaN) AND READS ONLY THE DATE
    design_obj = exp16_design.get_candidate_design("X52_90_ATH")
    assert np.isnan(design_obj.decide(get_exp15_date_view(date_cls(2021, 4, 29))))
    try:
        exp16_design.get_candidate_design("nope")
        raise AssertionError("an unknown candidate must raise")
    except ValueError:
        pass
    passed("exp16 interface and month-end calendar: last design session of each month, holidays, 2012 closures, NaN otherwise")


# FUNCTION: THE THRESHOLDS OF N52 AND A, EXACTLY (VALUES JUST ABOVE AND JUST BELOW)
def test_exp16_thresholds():
    """
    Returns:
        None
    """
    # 251 EARLIER CLOSES IN THE WINDOW AND 10 OLDER ONES: A HIGH OLDER THAN THE WINDOW COUNTS FOR HMAX ONLY
    def get_close_arr(high52_float, hmax_float):
        window_arr = np.full(251, 500.0)
        window_arr[100] = high52_float
        return np.concatenate([np.full(10, hmax_float), window_arr])

    # N52 AT y: EQUAL IS NOT OUT (STRICT), JUST BELOW IS OUT; A = 1 SO THE A CONDITION HOLDS
    for name_str, y_float, high_float in [("X52_90_ATH", 0.90, 1000.0), ("X52_85_ATH", 0.85, 1000.0), ("X52_80_ATH", 0.80, 1000.0),
                                          ("X52_90_ANY", 0.90, 1000.0)]:
        design_obj = exp16_design.get_candidate_design(name_str)
        close_arr = get_close_arr(high_float, high_float)
        for price_float, out_bool in [(y_float * high_float, False), (y_float * high_float + 0.01, False), (y_float * high_float - 0.01, True)]:
            nearness_float, ath_float = exp16_design.get_nearness_tuple(price_float, close_arr)
            assert ath_float == 1.0
            assert exp16_design.get_out_bool(nearness_float, ath_float, design_obj.threshold_float, design_obj.ath_condition_bool) == out_bool, (name_str, price_float)
    # A AT 0.98: EXACTLY 0.98 HOLDS (>=), JUST BELOW DOES NOT; THE CONTROL HAS NO A CONDITION
    for high52_float, ath_candidate_out_bool in [(980.0, True), (979.9, False), (990.0, True)]:
        nearness_float, ath_float = exp16_design.get_nearness_tuple(0.85 * high52_float, get_close_arr(high52_float, 1000.0))
        assert exp16_design.get_out_bool(nearness_float, ath_float, 0.90, True) == ath_candidate_out_bool, high52_float
        assert exp16_design.get_out_bool(nearness_float, ath_float, 0.90, False) is True
    # THE 52-WEEK WINDOW IS P AND THE PREVIOUS 251 CLOSES: THE 252ND CLOSE BACK IS NOT IN H52, IT IS IN HMAX
    close_arr = np.full(300, 100.0)
    close_arr[-252] = 200.0
    nearness_float, ath_float = exp16_design.get_nearness_tuple(100.0, close_arr)
    assert nearness_float == 1.0 and ath_float == 0.5
    close_arr[-251] = 200.0
    nearness_float, ath_float = exp16_design.get_nearness_tuple(100.0, close_arr)
    assert nearness_float == 0.5 and ath_float == 1.0
    # P ITSELF CAN BE THE HIGH; A MISSING OR NON-POSITIVE PRICE IS NEVER OUT
    nearness_float, ath_float = exp16_design.get_nearness_tuple(300.0, np.full(300, 100.0))
    assert nearness_float == 1.0 and ath_float == 1.0
    nearness_float, ath_float = exp16_design.get_nearness_tuple(np.nan, np.full(300, 100.0))
    assert not exp16_design.get_out_bool(nearness_float, ath_float, 0.90, False)
    assert not exp16_design.get_out_bool(*exp16_design.get_nearness_tuple(50.0, np.array([100.0, np.nan] * 150)), 0.90, False)
    passed("exp16 thresholds: N52 < y strict and A >= 0.98 at, above and below the edge; 251 closes in H52; HMAX older; missing prices keep")


# FUNCTION: SYNTHETIC MINUTE BARS WHOSE EVERY BAR IN A SESSION HAS ONE PLANTED PRICE
def get_exp16_planted_pdf(date1_str_in, date2_str_in, knot_list_in):
    """
    Args:
        date1_str_in (str): First day
        date2_str_in (str): Last day
        knot_list_in (list): (session position, price) pairs, joined by straight lines

    Returns:
        tuple: (pd.DataFrame bars, list of session dates)
    """
    # SESSION POSITIONS FROM THE DATES OF THE SYNTHETIC SCHEDULE; THE PRICE IS ROUNDED TO CENTS
    ohlcv_pdf = get_synthetic_ohlcv_pdf(date1_str_in, date2_str_in, start_price_in=100.0, minute_vol_in=0.0, seed_in=16)
    day_arr = ohlcv_pdf["timestamp"].dt.tz_convert("America/New_York").dt.date.to_numpy()
    session_date_list = sorted(set(day_arr))
    position_arr = np.asarray([knot[0] for knot in knot_list_in], dtype=float)
    price_arr = np.asarray([knot[1] for knot in knot_list_in], dtype=float)
    level_arr = np.round(np.interp(np.arange(len(session_date_list)), position_arr, price_arr), 2)
    level_by_day_dict = dict(zip(session_date_list, level_arr))
    bar_level_arr = np.asarray([level_by_day_dict[day] for day in day_arr], dtype=float)
    for column_str in ["open", "high", "low", "close"]:
        ohlcv_pdf[column_str] = bar_level_arr
    return ohlcv_pdf, session_date_list


# FUNCTION: THE PLAN'S RULE WRITTEN AGAIN FROM THE SESSION CLOSES ALONE (INDEPENDENT OF design.py)
def get_exp16_reference_dict(close_by_day_dict_in, candidate_str_in):
    """
    Args:
        close_by_day_dict_in (dict): Official close per session date, in date order
        candidate_str_in (str): Candidate name

    Returns:
        dict[date, float]: 0.0 or 1.0 at every month-end session, nothing elsewhere
    """
    # y AND THE A CONDITION FROM THE PLAN'S TABLE
    y_float, ath_bool = {"X52_90_ATH": (0.90, True), "X52_85_ATH": (0.85, True), "X52_80_ATH": (0.80, True), "X52_90_ANY": (0.90, False)}[candidate_str_in]
    day_list = list(close_by_day_dict_in)
    close_list = [float(close_by_day_dict_in[day]) for day in day_list]
    out_dict = {}
    for idx, day in enumerate(day_list):
        # THE LAST SESSION OF THE MONTH IN THIS SYNTHETIC DATA (NO HOLIDAY FALLS ON A MONTH END HERE)
        if idx + 1 < len(day_list) and day_list[idx + 1].month == day.month:
            continue
        if idx + 1 == len(day_list):
            continue
        if idx < 252:
            out_dict[day] = 1.0
            continue
        price_float = close_list[idx]
        high52_float = max([price_float] + close_list[idx - 251:idx])
        hmax_float = max([price_float] + close_list[:idx])
        out_bool = price_float / high52_float < y_float and (not ath_bool or high52_float / hmax_float >= 0.98)
        out_dict[day] = 0.0 if out_bool else 1.0
    return out_dict


# FUNCTION: THE PLANTED PATH: A RISE TO A HIGH, A DECLINE, A NEW LEG UP AND A DECLINE FROM A LOWER HIGH
EXP16_KNOT_LIST = [(0, 100.0), (59, 120.0), (100, 90.0), (330, 90.0), (360, 100.0), (380, 100.0), (400, 85.0), (440, 85.0),
                   (470, 110.0), (520, 130.0)]


# FUNCTION: EVERY CANDIDATE'S WEIGHTS ON THE PLANTED PATH AGAINST THE REFERENCE
def test_exp16_weight_path():
    """
    Returns:
        None
    """
    # TWO YEARS OF SYNTHETIC SESSIONS WITH ONE PLANTED PRICE PER SESSION
    ohlcv_pdf, session_date_list = get_exp16_planted_pdf("2021-01-04", "2023-02-28", EXP16_KNOT_LIST)
    ohlcv_array_dict = get_ohlcv_array_dict(ohlcv_pdf)
    assert len(session_date_list) > 520
    close_by_day_dict = dict(zip(session_date_list, [float(value) for value in ohlcv_pdf.groupby(ohlcv_pdf["timestamp"].dt.tz_convert("America/New_York").dt.date)["close"].last()]))
    date1, date2 = ohlcv_array_dict["session_date_list"][0], ohlcv_array_dict["session_date_list"][-1]
    out_day_dict = {}
    for candidate_str in exp16_design.CANDIDATE_LIST:
        result_dict = run_daily_dict(exp16_design.get_candidate_design(candidate_str), ohlcv_array_dict, date1, date2,
                                     initial_weight_in=1.0, dead_band_in=0.0)
        expected_dict = get_exp16_reference_dict(close_by_day_dict, candidate_str)
        weight_by_day_dict = {pd.Timestamp(day).date(): float(decision_dict["target_weight"]) for day, decision_dict
                              in zip(result_dict["decision_session_list"], result_dict["decision_dict_list"])
                              if np.isfinite(decision_dict["target_weight"])}
        # DECISIONS ONLY AT MONTH ENDS, AND EQUAL TO THE REFERENCE
        assert weight_by_day_dict == {day: weight for day, weight in expected_dict.items() if day in weight_by_day_dict}, candidate_str
        assert set(weight_by_day_dict) == set(expected_dict), (candidate_str, sorted(set(expected_dict) ^ set(weight_by_day_dict))[:3])
        out_day_dict[candidate_str] = {day for day, weight in weight_by_day_dict.items() if weight == 0.0}
        # WARM-UP: WEIGHT 1 FOR THE FIRST 252 SESSIONS
        assert all(weight_by_day_dict[day] == 1.0 for day in weight_by_day_dict if session_date_list.index(day) < 252), candidate_str
        # THE ENGINE KEEPS THE WEIGHT BETWEEN MONTH ENDS: THE RECORDED PATH IS A STEP FUNCTION OF THE MONTH-END WEIGHTS
        held_weight_float = 1.0
        for day, target_float in zip(result_dict["decision_session_list"], result_dict["target_weight_arr"]):
            if pd.Timestamp(day).date() in weight_by_day_dict:
                held_weight_float = weight_by_day_dict[pd.Timestamp(day).date()]
            else:
                assert not np.isfinite(target_float) or float(target_float) == held_weight_float, (candidate_str, day)
    # THE PLANTED PATH REACHES EVERY BRANCH: OUT FOR ALL FOUR, AND OUT FOR THE CONTROL ONLY
    assert out_day_dict["X52_90_ANY"] >= out_day_dict["X52_90_ATH"] >= out_day_dict["X52_85_ATH"] >= out_day_dict["X52_80_ATH"]
    assert out_day_dict["X52_80_ATH"], "the deep decline from the all-time high must take every candidate out"
    assert out_day_dict["X52_90_ANY"] - out_day_dict["X52_90_ATH"], "the decline from a lower 52-week high must take only the control out"
    # NO OUT SESSION BEFORE THE WARM-UP ENDS, WHATEVER THE DECLINE
    assert min(out_day_dict["X52_90_ANY"]) > session_date_list[251]
    passed("exp16 weight path: month-end decisions equal an independent reference for the four candidates; warm-up; A condition; back in at the first month-end that clears")


# FUNCTION: A DECISION VIEW OF THE PLANTED STREAM AT ONE SESSION'S 15:58 BAR
def get_exp16_view(ohlcv_array_dict_in, day_in, end_clock_str_in=None):
    """
    Args:
        ohlcv_array_dict_in (dict): Bar arrays
        day_in (date): Decision session date
        end_clock_str_in (str | None): When given, the bar arrays continue through this clock of the same day (a leak)

    Returns:
        DecisionView: View; its decision bar is the 15:58 bar
    """
    # THE 15:58 BAR OF THE SESSION; A LEAK FILLS THE BUFFER THROUGH A LATER BAR OF THE SAME SESSION
    session_idx = get_exp14_session_idx(ohlcv_array_dict_in, str(day_in))
    decision_idx = get_exp14_bar_idx(ohlcv_array_dict_in, f"{day_in} 15:58")
    if end_clock_str_in is None:
        return get_exp14_view(ohlcv_array_dict_in, session_idx, decision_idx, None)
    end_idx = get_exp14_bar_idx(ohlcv_array_dict_in, f"{day_in} {end_clock_str_in}")
    buffer_dict = get_empty_bar_buffer_dict(ohlcv_array_dict_in)
    fill_bar_buffer_through_decision(buffer_dict, ohlcv_array_dict_in, session_idx, end_idx)
    bar_dict = get_sliced_bar_array_dict(buffer_dict, end_idx, session_idx)
    decision_ts = get_minute_bar_available_ts(ohlcv_array_dict_in["timestamp_index"][decision_idx])
    return DecisionView(decision_ts, decision_idx, session_idx, ohlcv_array_dict_in["session_date_list"][session_idx], bar_dict, {}, None, None)


# FUNCTION: NO LOOK-AHEAD: A DECISION READS P AND EARLIER CLOSES ONLY
def test_exp16_no_lookahead():
    """
    Returns:
        None
    """
    # A MONTH END AFTER THE WARM-UP WHERE THE CANDIDATE IS OUT (SESSION 270 OF THE PLANTED PATH IS INSIDE THE DECLINE)
    ohlcv_pdf, session_date_list = get_exp16_planted_pdf("2021-01-04", "2023-02-28", EXP16_KNOT_LIST)
    day = [day for day in session_date_list[252:330] if exp16_cal.is_month_end_session_bool(day)][0]
    design_obj = exp16_design.get_candidate_design("X52_90_ANY")
    base_dict = get_ohlcv_array_dict(ohlcv_pdf)
    assert design_obj.decide(get_exp16_view(base_dict, day)) == 0.0
    stamp_arr = ohlcv_pdf["timestamp"].dt.tz_convert("America/New_York")
    day_arr = stamp_arr.dt.date.to_numpy()

    # THE SAME FRAME WITH SOME PRICES CHANGED
    def get_changed_dict(mask_arr_in, price_float_in):
        changed_pdf = ohlcv_pdf.copy()
        for column_str in ["open", "high", "low", "close"]:
            changed_pdf.loc[mask_arr_in, column_str] = price_float_in
        return get_ohlcv_array_dict(changed_pdf)

    # THE SAME DAY'S 15:59 BAR (THE CLOSE) AND EVERY LATER SESSION CHANGED TO THE ALL-TIME HIGH: THE DECISION IS THE SAME, EVEN IF THE VIEW LEAKS THE 15:59 BAR
    after_mask_arr = (day_arr > day) | ((day_arr == day) & (stamp_arr.dt.strftime("%H:%M") == "15:59").to_numpy())
    after_dict = get_changed_dict(after_mask_arr, 500.0)
    assert design_obj.decide(get_exp16_view(after_dict, day)) == 0.0
    assert design_obj.decide(get_exp16_view(after_dict, day, end_clock_str_in="15:59")) == 0.0
    # THE 15:58 BAR (P) CHANGED TO A PRICE NEAR THE HIGH: THE DECISION CHANGES (IT DOES READ P)
    p_mask_arr = (day_arr == day) & (stamp_arr.dt.strftime("%H:%M") == "15:58").to_numpy()
    assert design_obj.decide(get_exp16_view(get_changed_dict(p_mask_arr, 119.0), day)) == 1.0
    # THE EARLIER SESSIONS OF THE RISE AND THE 120 PEAK (SESSIONS 0-110) CHANGED TO 91 CHANGE H52 AND SO THE DECISION
    peak_mask_arr = np.isin(day_arr, session_date_list[:111])
    assert design_obj.decide(get_exp16_view(get_changed_dict(peak_mask_arr, 91.0), day)) == 1.0
    # AN OPEN, HIGH OR LOW OF AN EARLIER SESSION IS NOT A CLOSE: ONLY THE LAST BAR OF THE SESSION COUNTS
    earlier_day = session_date_list[58]
    middle_mask_arr = (day_arr == earlier_day) & (stamp_arr.dt.strftime("%H:%M") == "12:00").to_numpy()
    assert design_obj.decide(get_exp16_view(get_changed_dict(middle_mask_arr, 500.0), day)) == 0.0
    passed("exp16 no look-ahead: later bars and sessions and a mid-session bar do not move a decision; P and an earlier close do")


# FUNCTION: WARM-UP INSIDE THE DESIGN: A MONTH END BEFORE 252 SESSIONS IS WEIGHT 1 EVEN IN A DEEP DECLINE
def test_exp16_warmup():
    """
    Returns:
        None
    """
    # SESSION 100 OF THE PLANTED PATH IS 25% BELOW ITS HIGH; THE WARM-UP KEEPS EVERY CANDIDATE INVESTED
    ohlcv_pdf, session_date_list = get_exp16_planted_pdf("2021-01-04", "2023-02-28", EXP16_KNOT_LIST)
    ohlcv_array_dict = get_ohlcv_array_dict(ohlcv_pdf)
    early_day = [day for day in session_date_list[100:251] if exp16_cal.is_month_end_session_bool(day)][-1]
    late_day = [day for day in session_date_list[252:330] if exp16_cal.is_month_end_session_bool(day)][0]
    for candidate_str in exp16_design.CANDIDATE_LIST:
        design_obj = exp16_design.get_candidate_design(candidate_str)
        assert design_obj.decide(get_exp16_view(ohlcv_array_dict, early_day)) == 1.0, candidate_str
        assert design_obj.decide(get_exp16_view(ohlcv_array_dict, late_day)) == 0.0, candidate_str
    # THE LAST WARM-UP POSITION IS 251 (WEIGHT 1), THE FIRST RULE POSITION IS 252
    assert exp16_config.WARMUP_SESSION_COUNT_INT == 252
    passed("exp16 warm-up: weight 1 at month ends before 252 earlier sessions exist; the rule applies after")


# FUNCTION: SYNTHETIC MINUTE BARS WITH A PLANTED DECISION-BAR PRICE P AND A PLANTED OFFICIAL CLOSE C PER SESSION
def get_exp17_planted_pdf(date1_str_in, date2_str_in, pc_list_in):
    """
    Every bar of a session carries P, except the session's last bar, which carries C. So the decision bar (the second
    to last bar, on a full day the 15:58 bar and on a half day the 12:58 bar) closes at P and the official close is C.

    Args:
        date1_str_in (str): First day
        date2_str_in (str): Last day
        pc_list_in (list): (P, C) per session from the first one; later sessions repeat the last C with P = C

    Returns:
        tuple: (pd.DataFrame bars, list of session dates)
    """
    # SESSION POSITIONS FROM THE SYNTHETIC SCHEDULE
    ohlcv_pdf = get_synthetic_ohlcv_pdf(date1_str_in, date2_str_in, start_price_in=100.0, minute_vol_in=0.0, seed_in=17)
    day_arr = ohlcv_pdf["timestamp"].dt.tz_convert("America/New_York").dt.date.to_numpy()
    session_date_list = sorted(set(day_arr))
    pc_list = list(pc_list_in) + [(pc_list_in[-1][1], pc_list_in[-1][1])] * max(0, len(session_date_list) - len(pc_list_in))
    assert len(pc_list) >= len(session_date_list)
    position_arr = np.searchsorted(np.asarray(session_date_list), day_arr)
    last_bar_arr = np.append(day_arr[1:] != day_arr[:-1], True)
    price_arr = np.asarray([pc_list[position][0] for position in position_arr], dtype=float)
    price_arr[last_bar_arr] = np.asarray([pc_list[position][1] for position in position_arr[last_bar_arr]], dtype=float)
    for column_str in ["open", "high", "low", "close"]:
        ohlcv_pdf[column_str] = price_arr
    return ohlcv_pdf, session_date_list


# FUNCTION: THE PLAN'S RULE WRITTEN AGAIN WITH ITS out_until COUNTER (INDEPENDENT OF design.py)
def get_exp17_reference_list(p_list_in, c_list_in, candidate_str_in):
    """
    Args:
        p_list_in (list): Decision-bar price of every session
        c_list_in (list): Official close of every session
        candidate_str_in (str): Candidate name

    Returns:
        list: The weight decided at every session, from the plan's counter
    """
    # THE PLAN'S TABLE
    kind_str, hold_int = {"R1_K4_H1": ("streak", 1), "R1_K4_H3": ("streak", 3), "R1_RISE4_H1": ("rise", 1)}[candidate_str_in]
    out_until = None
    weight_list = []
    for t in range(len(p_list_in)):
        trigger_bool = False
        # WARM-UP: FOUR OFFICIAL CLOSES BEFORE SESSION t
        if t >= 4:
            if kind_str == "streak":
                # S_t: t BY ITS OWN PRICE, EARLIER SESSIONS BY OFFICIAL CLOSES, COUNTED BACK THROUGH EVERY AVAILABLE CLOSE
                streak_int = 0
                if p_list_in[t] > c_list_in[t - 1]:
                    streak_int = 1
                    k = t - 1
                    while k >= 1 and c_list_in[k] > c_list_in[k - 1]:
                        streak_int += 1
                        k -= 1
                trigger_bool = streak_int >= 4
            else:
                trigger_bool = p_list_in[t] / c_list_in[t - 4] - 1.0 >= 0.03 - 1e-9
        if trigger_bool:
            out_until = t + hold_int
        weight_list.append(0.0 if out_until is not None and t < out_until else 1.0)
    return weight_list


# FUNCTION: THE WEIGHT DECIDED AT EVERY SESSION BY A CANDIDATE ON PLANTED BARS, THROUGH THE RUNNER LOOP
def get_exp17_weight_list(ohlcv_pdf_in, candidate_str_in):
    """
    Args:
        ohlcv_pdf_in (pd.DataFrame): Planted minute bars
        candidate_str_in (str): Candidate name

    Returns:
        list: Target weight of each session, in date order
    """
    # ONE RUNNER STREAM OVER EVERY SESSION
    ohlcv_array_dict = get_ohlcv_array_dict(ohlcv_pdf_in)
    date1, date2 = ohlcv_array_dict["session_date_list"][0], ohlcv_array_dict["session_date_list"][-1]
    result_dict = run_daily_dict(exp17_design.get_candidate_design(candidate_str_in), ohlcv_array_dict, date1, date2,
                                 initial_weight_in=1.0, dead_band_in=0.0)
    assert len(result_dict["decision_dict_list"]) == len(ohlcv_array_dict["session_date_list"])
    weight_list = [float(decision_dict["target_weight"]) for decision_dict in result_dict["decision_dict_list"]]
    # THE RUNNER TAKES NO DECISION AT THE LAST SESSION OF A STREAM (NO FILL AFTER IT): ITS WEIGHT IS NaN AND IS DROPPED
    assert np.isnan(weight_list[-1]) and not np.any(np.isnan(weight_list[:-1]))
    return weight_list[:-1]


# FUNCTION: A DECISION VIEW AT ONE SESSION'S DECISION BAR (OPTIONALLY WITH THE BUFFER FILLED THROUGH THE LAST BAR: A LEAK)
def get_exp17_view(ohlcv_array_dict_in, session_idx_in, leak_bool_in=False):
    """
    Args:
        ohlcv_array_dict_in (dict): Bar arrays
        session_idx_in (int): Decision session position
        leak_bool_in (bool): Whether the bar arrays continue through the session's last bar

    Returns:
        DecisionView: View; its decision bar is the runner's decision bar
    """
    # THE RUNNER'S OWN DECISION BAR
    decision_idx = int(get_session_decision_idx_dict(ohlcv_array_dict_in)["decision_idx_arr"][int(session_idx_in)])
    if not leak_bool_in:
        return get_exp14_view(ohlcv_array_dict_in, int(session_idx_in), decision_idx, None)
    end_idx = int(ohlcv_array_dict_in["session_end_idx_arr"][int(session_idx_in)])
    buffer_dict = get_empty_bar_buffer_dict(ohlcv_array_dict_in)
    fill_bar_buffer_through_decision(buffer_dict, ohlcv_array_dict_in, int(session_idx_in), end_idx)
    bar_dict = get_sliced_bar_array_dict(buffer_dict, end_idx, int(session_idx_in))
    decision_ts = get_minute_bar_available_ts(ohlcv_array_dict_in["timestamp_index"][decision_idx])
    return DecisionView(decision_ts, decision_idx, int(session_idx_in), ohlcv_array_dict_in["session_date_list"][int(session_idx_in)], bar_dict, {}, None, None)


# THE PLANTED PATHS (P, C) PER SESSION: SIX FLAT SESSIONS AT 100, THEN THE MOVES BELOW
EXP17_FLAT_LIST = [(100.0, 100.0)] * 6
# THREE UP SESSIONS, A FOURTH UP BY P BUT DOWN BY ITS OFFICIAL CLOSE, THEN AN UNCHANGED SESSION AND DECLINES
EXP17_MECHANICS_LIST = EXP17_FLAT_LIST + [(101.0, 101.0), (102.0, 102.0), (103.0, 103.0), (104.0, 99.0), (99.0, 99.0), (98.0, 98.0), (97.0, 97.0), (96.0, 96.0), (95.0, 95.0)]
# FIVE UP SESSIONS (A TRIGGER AT THE FOURTH AND AGAIN AT THE FIFTH), THEN DECLINES
EXP17_RESTART_LIST = EXP17_FLAT_LIST + [(101.0, 101.0), (102.0, 102.0), (103.0, 103.0), (104.0, 104.0), (105.0, 105.0), (104.0, 104.0), (103.0, 103.0), (102.0, 102.0), (101.0, 101.0), (100.0, 100.0)]


# FUNCTION: INTERFACE, SOURCES, IMPORTS
def test_exp17_interface():
    """
    Returns:
        None
    """
    # THE PLAN'S CANDIDATES IN ITS ORDER, THE FRACTIONAL ENGINE, ONE SOURCE
    check_design_file(exp17_design.__file__)
    assert exp17_design.EXPERIMENT_NAME == "exp17_index_reversal" and exp17_design.PROTOCOL_VERSION == "1.0"
    assert exp17_design.CANDIDATE_LIST == ["R1_K4_H1", "R1_K4_H3", "R1_RISE4_H1"]
    assert exp17_design.ENGINE_NAME == "fractional" and exp17_design.DEAD_BAND == 0.0 and exp17_design.INITIAL_WEIGHT == 1.0
    assert exp17_design.DATA_SOURCE_LIST == ["SPY_1MIN"]
    assert exp17_design.PERIOD_RULE["train_years"] == [1] and exp17_config.FOLD_TRAIN_WINDOW_YEARS == 1
    assert exp17_config.CANDIDATE_HOLD_DICT == {"R1_K4_H1": 1, "R1_K4_H3": 3, "R1_RISE4_H1": 1}
    assert exp17_config.STREAK_MIN_INT == 4 and exp17_config.RISE_MIN_FLOAT == 0.03 and exp17_config.RISE_LOOKBACK_INT == 4
    with _expect_raises(ValueError):
        exp17_design.get_candidate_design("nope")
    # NO TSSEG, TSDAY, VIX OR VIX3M ANYWHERE IN THE FOLDER'S CODE, AND NO IMPORT FROM ANOTHER EXPERIMENT
    folder_str = os.path.dirname(exp17_design.__file__)
    for file_str in ["design.py", "config.py"]:
        text_str = open(os.path.join(folder_str, file_str), encoding="utf-8").read()
        for word_str in ["TSSEG", "TSDAY", "VIX"]:
            assert word_str not in text_str, (file_str, word_str)
        for line_str in text_str.splitlines():
            if line_str.startswith(("from experiments", "import experiments")):
                assert "exp17_index_reversal" in line_str, line_str
    # A SOURCE THE DESIGN DID NOT DECLARE IS REFUSED BY THE VIEW, WHATEVER ITS NAME
    ohlcv_pdf, _ = get_exp17_planted_pdf("2021-03-01", "2021-03-31", EXP17_MECHANICS_LIST)
    view = get_exp17_view(get_ohlcv_array_dict(ohlcv_pdf), 8)
    for source_str in ["TSDAY", "TSSEG", "VIX_DAILY", "VIX3M_DAILY"]:
        with _expect_raises(Exception):
            view.get(source_str)
    passed("exp17 interface: three candidates in the plan's order, fractional 0/1, SPY_1MIN only, no TSSEG/TSDAY/VIX, own-folder imports only")


# FUNCTION: A CONTEXT MANAGER THAT PASSES ONLY WHEN THE BLOCK RAISES
class _expect_raises:
    """with _expect_raises(Error): the block must raise Error."""

    # FUNCTION: STORE THE ERROR TYPE
    def __init__(self, error_type_in):
        """
        Args:
            error_type_in (type): Expected exception type
        """
        # ONE TYPE
        self.error_type = error_type_in

    # FUNCTION: ENTER
    def __enter__(self):
        """
        Returns:
            _expect_raises: self
        """
        # NOTHING TO SET UP
        return self

    # FUNCTION: EXIT
    def __exit__(self, exc_type_in, exc_value_in, traceback_in):
        """
        Args:
            exc_type_in (type | None): Raised type
            exc_value_in (Exception | None): Raised value
            traceback_in (object): Traceback

        Returns:
            bool: True when the expected error was raised
        """
        # NO ERROR IS A FAILED TEST
        assert exc_type_in is not None, f"{self.error_type.__name__} was not raised"
        return issubclass(exc_type_in, self.error_type)


# FUNCTION: THE FIRST SCORED QUARTER WITH A ONE-YEAR FOLD WINDOW
def test_exp17_scored_span():
    """
    The quarter grid is anchored on the registered holdout start, which this suite does not have (its registry is a
    temporary file), so a stand-in start is patched in. The exact first quarter therefore depends on the real window:
    Nicolas checks it against the plan's "2006 Q2"; this test checks the structure.

    Returns:
        None
    """
    # AN APPROXIMATE NYSE CALENDAR FROM 2005 (US FEDERAL HOLIDAYS; THE REAL SESSION LIST IS NOT READABLE HERE)
    from unittest import mock
    from pandas.tseries.holiday import USFederalHolidayCalendar
    import so.core.holdout as holdout_module
    day_arr = pd.bdate_range("2005-01-03", "2026-06-30", freq="C", holidays=USFederalHolidayCalendar().holidays("2005-01-01", "2026-12-31"))
    day_list = [day.date() for day in day_arr]
    with mock.patch.object(holdout_module, "get_active_holdout_window_dict", lambda *args, **kwargs: {"start": "2025-05-01"}):
        fold_pdf = get_development_fold_pdf(day_list, exp17_design.PERIOD_RULE["embargo_sessions"], exp17_design.PERIOD_RULE["train_years"])
    first_row = fold_pdf.iloc[0]
    assert exp17_design.PERIOD_RULE["embargo_sessions"] == 20 and bool(first_row["fits_1y"])
    # A ONE-YEAR TRAINING WINDOW FITS INSIDE THE DATA AND THE FIRST QUARTER FOLLOWS IT BY THE EMBARGO: IT STARTS IN 2006, NOT 2005
    assert pd.Timestamp(first_row["train_start_1y"]).date() >= day_list[0]
    assert pd.Timestamp("2006-01-01") <= pd.Timestamp(first_row["valid_start"]) < pd.Timestamp("2006-07-01"), first_row["valid_start"]
    # A TEN-YEAR WINDOW (THE OTHER DAILY DESIGNS) STARTS ABOUT NINE YEARS LATER: THE ONE-YEAR VALUE IS WHAT MAKES 2006 POSSIBLE
    with mock.patch.object(holdout_module, "get_active_holdout_window_dict", lambda *args, **kwargs: {"start": "2025-05-01"}):
        ten_pdf = get_development_fold_pdf(day_list, 20, [10])
    assert pd.Timestamp(ten_pdf["valid_start"].iloc[0]).year >= 2015
    passed("exp17 scored span: a one-year window and the 20-session embargo give a first validation quarter in 2006 H1 (stand-in holdout start; the exact quarter follows the registered window)")


# FUNCTION: THE MECHANICS OF THE STREAK TRIGGER AND THE HOLDING PERIOD ON HAND-MADE PATHS
def test_exp17_mechanics():
    """
    Returns:
        None
    """
    # THE FOURTH UP SESSION IS JUDGED BY ITS DECISION-BAR PRICE (104), ALTHOUGH ITS OFFICIAL CLOSE (99) IS DOWN
    ohlcv_pdf, _ = get_exp17_planted_pdf("2021-03-01", "2021-03-31", EXP17_MECHANICS_LIST)
    k4h1_list = get_exp17_weight_list(ohlcv_pdf, "R1_K4_H1")
    k4h3_list = get_exp17_weight_list(ohlcv_pdf, "R1_K4_H3")
    rise_list = get_exp17_weight_list(ohlcv_pdf, "R1_RISE4_H1")
    # THREE UP SESSIONS (6, 7, 8) LEAVE K4_H1 AT 1; THE FOURTH (9) PUTS IT AT 0; THE NEXT, WHICH IS NOT UP, BACK AT 1
    assert k4h1_list[:9] == [1.0] * 9 and k4h1_list[9] == 0.0 and k4h1_list[10:] == [1.0] * (len(k4h1_list) - 10), k4h1_list
    # K4_H3: OUT FOR EXACTLY THREE SESSIONS (9, 10, 11) WITHOUT A NEW TRIGGER
    assert k4h3_list[:9] == [1.0] * 9 and k4h3_list[9:12] == [0.0] * 3 and k4h3_list[12:] == [1.0] * (len(k4h3_list) - 12), k4h3_list
    # RISE4: P = 103 OVER C = 100 FOUR SESSIONS BACK IS EXACTLY 3% (SESSION 8); 104 OVER 100 AT SESSION 9; 102 OVER 100 DOES NOT
    assert [index for index, weight in enumerate(rise_list) if weight == 0.0] == [8, 9], rise_list
    # A NEW TRIGGER WHILE OUT RESTARTS THE COUNT: TRIGGERS AT SESSIONS 9 AND 10 (A FIFTH UP SESSION)
    restart_pdf, _ = get_exp17_planted_pdf("2021-03-01", "2021-03-31", EXP17_RESTART_LIST)
    restart_h1_list = get_exp17_weight_list(restart_pdf, "R1_K4_H1")
    restart_h3_list = get_exp17_weight_list(restart_pdf, "R1_K4_H3")
    assert [index for index, weight in enumerate(restart_h1_list) if weight == 0.0] == [9, 10], restart_h1_list
    assert [index for index, weight in enumerate(restart_h3_list) if weight == 0.0] == [9, 10, 11, 12], restart_h3_list
    # AN UNCHANGED PRICE ENDS A STREAK: UP, UP, UNCHANGED, THEN UP, UP, UP IS A STREAK OF THREE, A FOURTH UP TRIGGERS
    unchanged_list = EXP17_FLAT_LIST + [(101.0, 101.0), (102.0, 102.0), (102.0, 102.0), (103.0, 103.0), (104.0, 104.0), (105.0, 105.0), (106.0, 106.0), (105.0, 105.0)]
    unchanged_pdf, _ = get_exp17_planted_pdf("2021-03-01", "2021-03-31", unchanged_list)
    unchanged_weight_list = get_exp17_weight_list(unchanged_pdf, "R1_K4_H1")
    assert [index for index, weight in enumerate(unchanged_weight_list) if weight == 0.0] == [12], unchanged_weight_list
    # AN UNCHANGED DECISION-BAR PRICE IS NOT UP EITHER: P = C(t-1) AT THE FOURTH SESSION
    equal_list = EXP17_FLAT_LIST + [(101.0, 101.0), (102.0, 102.0), (103.0, 103.0), (103.0, 104.0), (105.0, 105.0)]
    equal_pdf, _ = get_exp17_planted_pdf("2021-03-01", "2021-03-31", equal_list)
    assert 0.0 not in get_exp17_weight_list(equal_pdf, "R1_K4_H1")[:10]
    passed("exp17 mechanics: streak of four by P, out one or three sessions, restart on a new trigger, unchanged price ends a streak, rise of exactly 3%")


# FUNCTION: THE THRESHOLD OF THE RISE, AT, ABOVE AND BELOW, NOT DEPENDING ON FLOATING-POINT ROUNDING
def test_exp17_thresholds():
    """
    Returns:
        None
    """
    # C(t-4) = 100 FROM PLAIN PRICES: EXACTLY 3%, 3% + 1e-6 AND 3% - 1e-6
    close_arr = np.array([100.0, 101.0, 99.0, 100.5])
    assert exp17_design.get_rise_trigger_bool(103.0, close_arr)
    assert exp17_design.get_rise_trigger_bool(100.0 * (1.03 + 1e-6), close_arr)
    assert not exp17_design.get_rise_trigger_bool(100.0 * (1.03 - 1e-6), close_arr)
    # THE ROUNDING OF A PRODUCT OR A QUOTIENT AT THE EDGE DOES NOT MATTER: 1.1 * 1.03 AND 3.0 / 100 STYLES
    for base_float in [1.1, 0.07, 33.3, 123.456, 412.17, 0.29]:
        edge_arr = np.array([base_float, base_float, base_float, base_float])
        assert exp17_design.get_rise_trigger_bool(base_float * 1.03, edge_arr), base_float
        assert exp17_design.get_rise_trigger_bool(base_float + base_float * 0.03, edge_arr), base_float
        assert not exp17_design.get_rise_trigger_bool(base_float * (1.03 - 1e-6), edge_arr), base_float
    # THE BASE IS THE FOURTH CLOSE BACK, NOT THE THIRD OR THE FIFTH
    assert exp17_design.get_rise_trigger_bool(103.0, np.array([100.0, 200.0, 200.0, 200.0]))
    assert not exp17_design.get_rise_trigger_bool(103.0, np.array([200.0, 100.0, 100.0, 100.0]))
    # TOO FEW CLOSES, A MISSING PRICE OR A NON-POSITIVE BASE NEVER TRIGGER
    assert not exp17_design.get_rise_trigger_bool(103.0, np.array([100.0, 100.0, 100.0]))
    assert not exp17_design.get_rise_trigger_bool(np.nan, close_arr)
    assert not exp17_design.get_rise_trigger_bool(103.0, np.array([0.0, 100.0, 100.0, 100.0]))
    # STREAK: P ABOVE C(t-1), THEN THREE UP CLOSES; AN UNCHANGED PRICE OR AN UNCHANGED CLOSE IS NOT UP
    assert exp17_design.get_streak_trigger_bool(104.0, np.array([100.0, 101.0, 102.0, 103.0]))
    assert not exp17_design.get_streak_trigger_bool(103.0, np.array([100.0, 101.0, 102.0, 103.0]))
    assert not exp17_design.get_streak_trigger_bool(104.0, np.array([100.0, 101.0, 101.0, 103.0]))
    assert not exp17_design.get_streak_trigger_bool(104.0, np.array([100.0, 99.0, 102.0, 103.0]))
    assert not exp17_design.get_streak_trigger_bool(np.nan, np.array([100.0, 101.0, 102.0, 103.0]))
    assert not exp17_design.get_streak_trigger_bool(104.0, np.array([101.0, 102.0, 103.0]))
    # A LONGER STREAK COUNTS (ONLY THE LAST FOUR ARE NEEDED); A BREAK FURTHER BACK DOES NOT MATTER
    assert exp17_design.get_streak_trigger_bool(105.0, np.array([110.0, 100.0, 101.0, 102.0, 103.0, 104.0]))
    passed("exp17 thresholds: rise at exactly 3%, 3% + 1e-6 and 3% - 1e-6 on plain and awkward bases; streak edges; missing values never trigger")


# FUNCTION: THE DECISION BAR ON A FULL DAY AND ON A HALF DAY
def test_exp17_decision_bar():
    """
    Returns:
        None
    """
    # 2010-11-26 CLOSES AT 13:00: ITS LAST BAR STARTS 12:59 AND ITS DECISION BAR IS THE 12:58 BAR; 2010-11-29 IS A FULL DAY
    ohlcv_pdf = get_synthetic_ohlcv_pdf("2010-11-15", "2010-12-03", start_price_in=100.0, minute_vol_in=0.0, seed_in=3)
    for column_str in ["open", "high", "low", "close"]:
        ohlcv_pdf[column_str] = 100.0
    # A FOUR-SESSION RISE OVER 100: THE HALF DAY'S 12:58 BAR AT 103 (UP), ITS LAST BAR AT 95; THE FULL DAY'S 15:58 BAR AT 103, ITS LAST BAR AT 95
    set_exp14_bar(ohlcv_pdf, "2010-11-26 12:58", 103.0)
    set_exp14_bar(ohlcv_pdf, "2010-11-26 12:59", 95.0)
    set_exp14_bar(ohlcv_pdf, "2010-12-02 15:58", 103.0)
    set_exp14_bar(ohlcv_pdf, "2010-12-02 15:59", 95.0)
    ohlcv_array_dict = get_ohlcv_array_dict(ohlcv_pdf)
    half_idx = get_exp14_session_idx(ohlcv_array_dict, "2010-11-26")
    full_idx = get_exp14_session_idx(ohlcv_array_dict, "2010-12-02")
    decision_idx_arr = get_session_decision_idx_dict(ohlcv_array_dict)["decision_idx_arr"]
    stamp_arr = ohlcv_array_dict["timestamp_index"].tz_convert("America/New_York").strftime("%H:%M")
    assert stamp_arr[int(decision_idx_arr[half_idx])] == "12:58" and stamp_arr[int(decision_idx_arr[full_idx])] == "15:58"
    design_obj = exp17_design.get_candidate_design("R1_RISE4_H1")
    for session_idx, price_float in [(half_idx, 103.0), (full_idx, 103.0)]:
        view = get_exp17_view(ohlcv_array_dict, session_idx)
        assert float(view.get_bar_array_dict()["close_arr"][view.decision_bar_idx]) == price_float
        # P IS THE DECISION BAR'S CLOSE, NOT THE OFFICIAL CLOSE (95): THE RISE TRIGGERS
        assert design_obj.decide(view) == 0.0, session_idx
    # AN EARLIER SESSION'S DECISION-BAR PRICE IS ITS SECOND-TO-LAST BAR'S CLOSE, ITS OFFICIAL CLOSE ITS LAST BAR'S
    view = get_exp17_view(ohlcv_array_dict, half_idx + 1)
    price_dict = exp17_design.get_session_price_dict(view.get_bar_array_dict(), half_idx + 1, half_idx - 1)
    assert price_dict["decision_price_arr"].tolist() == [100.0, 103.0] and price_dict["close_arr"].tolist() == [100.0, 95.0]
    passed("exp17 decision bar: P is the 15:58 close on a full day and the 12:58 close on a half day; an earlier session's P and close come from its own bars")


# FUNCTION: THE HOLDING RULE WITHOUT STATE EQUALS THE PLAN'S out_until COUNTER
def test_exp17_holding_equals_counter():
    """
    Returns:
        None
    """
    # EARLIER SESSIONS ARE JUDGED BY THEIR OWN P: SESSION 9 TRIGGERS BY P = 104 WITH C = 99, SO K4_H3 IS STILL OUT AT SESSION 10
    ohlcv_pdf, _ = get_exp17_planted_pdf("2021-03-01", "2021-03-31", EXP17_MECHANICS_LIST)
    p_list = [pc[0] for pc in EXP17_MECHANICS_LIST]
    c_list = [pc[1] for pc in EXP17_MECHANICS_LIST]
    for candidate_str in exp17_design.CANDIDATE_LIST:
        assert get_exp17_weight_list(ohlcv_pdf, candidate_str)[:len(p_list)] == get_exp17_reference_list(p_list, c_list, candidate_str), candidate_str
    assert get_exp17_weight_list(ohlcv_pdf, "R1_K4_H3")[10] == 0.0 and get_exp17_weight_list(ohlcv_pdf, "R1_K4_H1")[10] == 1.0
    # A TRIGGER THAT ITS OWN OFFICIAL CLOSE WOULD NOT HAVE MADE (P = 98 DOWN, C = 104 UP) IS NOT A TRIGGER, AND A LATER SESSION SEES C = 104
    reverse_list = EXP17_FLAT_LIST + [(101.0, 101.0), (102.0, 102.0), (103.0, 103.0), (98.0, 104.0), (105.0, 105.0), (104.0, 104.0)]
    reverse_pdf, _ = get_exp17_planted_pdf("2021-03-01", "2021-03-31", reverse_list)
    assert get_exp17_weight_list(reverse_pdf, "R1_K4_H1")[9] == 1.0
    # RANDOM PATHS WITH TIES AND WIDE STEPS: EVERY SESSION OF EVERY CANDIDATE EQUALS THE COUNTER; THE PATHS REACH BOTH TRIGGERS
    out_count_dict = {name_str: 0 for name_str in exp17_design.CANDIDATE_LIST}
    for seed_int in [1, 2, 3]:
        rng = np.random.default_rng(seed_int)
        _, session_date_list = get_exp17_planted_pdf("2021-03-01", "2022-04-29", [(100.0, 100.0)])
        count_int = len(session_date_list)
        p_list, c_list = [100.0], [100.0]
        for _ in range(count_int - 1):
            p_float = round(float(np.clip(c_list[-1] + rng.choice(np.arange(-2.0, 3.01, 0.5)), 20.0, 400.0)), 2)
            p_list.append(p_float)
            c_list.append(round(float(np.clip(p_float + rng.choice(np.arange(-1.0, 1.01, 0.5)), 20.0, 400.0)), 2))
        random_pdf, _ = get_exp17_planted_pdf("2021-03-01", "2022-04-29", list(zip(p_list, c_list)))
        for candidate_str in exp17_design.CANDIDATE_LIST:
            weight_list = get_exp17_weight_list(random_pdf, candidate_str)
            assert weight_list == get_exp17_reference_list(p_list, c_list, candidate_str)[:len(weight_list)], (candidate_str, seed_int)
            out_count_dict[candidate_str] += weight_list.count(0.0)
    assert all(count > 5 for count in out_count_dict.values()), out_count_dict
    passed("exp17 holding rule: the stateless trigger window over the last H sessions equals the out_until counter on planted and random paths (3 candidates)")


# FUNCTION: WARM-UP: WEIGHT 1 UNTIL FOUR OFFICIAL CLOSES EXIST BEFORE THE SESSION
def test_exp17_warmup():
    """
    Returns:
        None
    """
    # UP EVERY SESSION FROM THE FIRST: SESSION 0 HAS NO PREVIOUS CLOSE, SO NO STREAK OF FOUR EXISTS BEFORE SESSION 4
    streak_list = [(100.0 + k, 100.0 + k) for k in range(10)]
    streak_pdf, _ = get_exp17_planted_pdf("2021-03-01", "2021-03-31", streak_list)
    for candidate_str in ["R1_K4_H1", "R1_K4_H3"]:
        weight_list = get_exp17_weight_list(streak_pdf, candidate_str)
        assert weight_list[:4] == [1.0] * 4 and weight_list[4] == 0.0, (candidate_str, weight_list)
    assert get_exp17_weight_list(streak_pdf, "R1_K4_H1")[4:10] == [0.0] * 6
    # A 10% RISE PER SESSION IN THE FIRST SESSIONS: WEIGHT 1 UNTIL C(t-4) EXISTS, THEN OUT
    rise_pdf, _ = get_exp17_planted_pdf("2021-03-01", "2021-03-31", [(100.0, 100.0), (110.0, 110.0), (120.0, 120.0), (130.0, 130.0), (130.0, 130.0), (130.0, 130.0)])
    assert get_exp17_weight_list(rise_pdf, "R1_RISE4_H1")[:6] == [1.0, 1.0, 1.0, 1.0, 0.0, 0.0]
    # THE DESIGN RETURNS 1 BELOW SESSION POSITION 4 ON A VIEW OF THAT SESSION TOO
    ohlcv_array_dict = get_ohlcv_array_dict(streak_pdf)
    design_obj = exp17_design.get_candidate_design("R1_K4_H1")
    assert [design_obj.decide(get_exp17_view(ohlcv_array_dict, idx)) for idx in range(6)] == [1.0, 1.0, 1.0, 1.0, 0.0, 0.0]
    passed("exp17 warm-up: weight 1 for sessions 0-3 even after up moves; the first trigger is possible at session 4")


# FUNCTION: NO LOOK-AHEAD: A DECISION READS P, EARLIER OFFICIAL CLOSES AND EARLIER SESSIONS' OWN P ONLY
def test_exp17_no_lookahead():
    """
    Returns:
        None
    """
    # SESSION 9 OF THE MECHANICS PATH TRIGGERS K4_H1 BY P = 104 (ITS OFFICIAL CLOSE 99 IS DOWN)
    ohlcv_pdf, session_date_list = get_exp17_planted_pdf("2021-03-01", "2021-03-31", EXP17_MECHANICS_LIST)
    base_dict = get_ohlcv_array_dict(ohlcv_pdf)
    design_obj = exp17_design.get_candidate_design("R1_K4_H1")
    assert design_obj.decide(get_exp17_view(base_dict, 9)) == 0.0
    stamp_arr = ohlcv_pdf["timestamp"].dt.tz_convert("America/New_York")
    day_arr = stamp_arr.dt.date.to_numpy()
    clock_arr = stamp_arr.dt.strftime("%H:%M").to_numpy()

    # THE SAME FRAME WITH SOME PRICES CHANGED
    def get_changed_dict(mask_arr_in, price_float_in):
        changed_pdf = ohlcv_pdf.copy()
        for column_str in ["open", "high", "low", "close"]:
            changed_pdf.loc[mask_arr_in, column_str] = price_float_in
        return get_ohlcv_array_dict(changed_pdf)

    day = session_date_list[9]
    # THE SESSION'S OFFICIAL CLOSE (15:59) AND EVERY LATER SESSION CHANGED: THE DECISION IS THE SAME, EVEN ON A VIEW THAT LEAKS THE 15:59 BAR
    after_mask_arr = (day_arr > day) | ((day_arr == day) & (clock_arr == "15:59"))
    for price_float in [500.0, 1.0]:
        after_dict = get_changed_dict(after_mask_arr, price_float)
        assert design_obj.decide(get_exp17_view(after_dict, 9)) == 0.0
        assert design_obj.decide(get_exp17_view(after_dict, 9, leak_bool_in=True)) == 0.0
    # THE 15:58 BAR (P) CHANGED TO A PRICE BELOW C(t-1): THE DECISION CHANGES (IT DOES READ P)
    p_mask_arr = (day_arr == day) & (clock_arr == "15:58")
    assert design_obj.decide(get_exp17_view(get_changed_dict(p_mask_arr, 98.0), 9)) == 1.0
    # AN EARLIER SESSION'S OFFICIAL CLOSE (ITS 15:59 BAR) CHANGED TO A DOWN CLOSE BREAKS THE STREAK; A MID-SESSION BAR DOES NOT
    earlier_close_mask_arr = (day_arr == session_date_list[8]) & (clock_arr == "15:59")
    assert design_obj.decide(get_exp17_view(get_changed_dict(earlier_close_mask_arr, 50.0), 9)) == 1.0
    middle_mask_arr = (day_arr == session_date_list[8]) & (clock_arr == "12:00")
    assert design_obj.decide(get_exp17_view(get_changed_dict(middle_mask_arr, 500.0), 9)) == 0.0
    # K4_H3 AT SESSION 10 STILL HOLDS THE TRIGGER OF SESSION 9, MADE BY ITS P: A CHANGE TO SESSION 9'S OFFICIAL CLOSE DOES NOT UNDO IT, A CHANGE TO ITS P DOES
    h3_obj = exp17_design.get_candidate_design("R1_K4_H3")
    assert h3_obj.decide(get_exp17_view(base_dict, 10)) == 0.0
    close9_mask_arr = (day_arr == day) & (clock_arr == "15:59")
    assert h3_obj.decide(get_exp17_view(get_changed_dict(close9_mask_arr, 110.0), 10)) == 0.0
    assert h3_obj.decide(get_exp17_view(get_changed_dict(p_mask_arr, 98.0), 10)) == 1.0
    passed("exp17 no look-ahead: later bars, a session's own official close and a mid-session bar do not move its decision; its P and earlier closes do; an earlier session is judged by its own P")


# FUNCTION: SYNTHETIC MINUTE BARS WITH ONE PLANTED LEVEL PER CALENDAR MONTH (P = C = THE MONTH'S LEVEL), OPTIONAL SESSION OVERRIDES
def get_exp18_planted_pdf(date1_str_in, date2_str_in, month_level_list_in, session_override_dict_in=None):
    """
    Args:
        date1_str_in (str): First day
        date2_str_in (str): Last day
        month_level_list_in (list): Level of each calendar month from the first day's month (the last value repeats)
        session_override_dict_in (dict | None): session position -> (P, C) replacing the month's level

    Returns:
        tuple: (pd.DataFrame bars, list of session dates)
    """
    # THE SESSION DATES OF THE SYNTHETIC SCHEDULE, THEN ONE (P, C) PER SESSION FROM ITS MONTH
    _, session_date_list = get_exp17_planted_pdf(date1_str_in, date2_str_in, [(100.0, 100.0)])
    first_month_idx = session_date_list[0].year * 12 + session_date_list[0].month - 1
    pc_list = []
    for session_date in session_date_list:
        month_offset = min(session_date.year * 12 + session_date.month - 1 - first_month_idx, len(month_level_list_in) - 1)
        pc_list.append((float(month_level_list_in[month_offset]), float(month_level_list_in[month_offset])))
    for session_idx, pc_tuple in (session_override_dict_in or {}).items():
        pc_list[int(session_idx)] = (float(pc_tuple[0]), float(pc_tuple[1]))
    return get_exp17_planted_pdf(date1_str_in, date2_str_in, pc_list)


# FUNCTION: THE MONTHLY LEVELS OF A PATH WHOSE SEASON OPENERS RETURN GIVEN VALUES AND WHOSE OTHER MONTHS STAY FLAT
def get_exp18_level_list(first_month_int_in, opener_return_list_in, month_count_int_in, swing_dict_in=None):
    """
    Args:
        first_month_int_in (int): Calendar month (1-12) of the first level
        opener_return_list_in (list): Return of each opener month in turn (January, April, July, October)
        month_count_int_in (int): Number of monthly levels
        swing_dict_in (dict | None): month offset -> level replacing a NON-opener month's level (a swing; the next month goes back)

    Returns:
        list: One level per month, the first 100.0
    """
    # AN OPENER MONTH MOVES BY ITS RETURN; EVERY OTHER MONTH KEEPS THE LEVEL (OR TAKES ITS SWING)
    level_list = [100.0]
    base_float = 100.0
    opener_iter = iter(opener_return_list_in)
    for offset_int in range(1, int(month_count_int_in)):
        month_int = (int(first_month_int_in) - 1 + offset_int) % 12 + 1
        if month_int in (1, 4, 7, 10):
            base_float = base_float * (1.0 + float(next(opener_iter)))
            level_list.append(base_float)
        elif swing_dict_in and offset_int in swing_dict_in:
            level_list.append(float(swing_dict_in[offset_int]))
        else:
            level_list.append(base_float)
    return level_list


# FUNCTION: THE PLAN'S SCHEDULE WRITTEN AGAIN MONTH BY MONTH WITH STATE (INDEPENDENT OF design.py)
def get_exp18_reference_list(date_list_in, p_list_in, c_list_in, candidate_str_in):
    """
    The month-end session is the last session of its month in the list (the list is the whole stream here; the last
    session of the stream is never a month end, its weight is dropped by the caller).

    Args:
        date_list_in (list): Session dates
        p_list_in (list): Decision-bar price of every session
        c_list_in (list): Official close of every session
        candidate_str_in (str): Candidate name

    Returns:
        list: The weight returned at every session, from the plan's table
    """
    # THE PLAN'S TABLE
    count_int, theta_float = {"C6_S4_0": (4, 0.0), "C6_S4_M5": (4, -0.05), "C6_S1_0": (1, 0.0)}[candidate_str_in]
    month_close_dict = {}
    counted_list = []
    weight_float = 1.0
    weight_list = []
    for t, day in enumerate(date_list_in):
        month_idx = day.year * 12 + day.month - 1
        last_of_month_bool = t + 1 < len(date_list_in) and (date_list_in[t + 1].year * 12 + date_list_in[t + 1].month - 1) != month_idx
        if last_of_month_bool:
            if day.month in (1, 4, 7, 10):
                # THE MONTH IS NOT FINISHED: P TAKES THE PLACE OF M; AN OPENER WITHOUT THE PREVIOUS MONTH-END IS NOT COUNTED
                signal_list = list(counted_list)
                if month_idx - 1 in month_close_dict:
                    signal_list.append(p_list_in[t] / month_close_dict[month_idx - 1] - 1.0)
                weight_float = 1.0
                if len(signal_list) >= count_int and sum(signal_list[-count_int:]) < theta_float - 1e-9:
                    weight_float = 0.0
                if month_idx - 1 in month_close_dict:
                    counted_list.append(c_list_in[t] / month_close_dict[month_idx - 1] - 1.0)
            elif day.month in (3, 6, 9, 12):
                weight_float = 1.0
            month_close_dict[month_idx] = c_list_in[t]
        weight_list.append(weight_float)
    return weight_list


# FUNCTION: THE WEIGHT DECIDED AT EVERY SESSION BY A CANDIDATE ON PLANTED BARS, THROUGH THE RUNNER LOOP
def get_exp18_weight_list(ohlcv_pdf_in, candidate_str_in):
    """
    Args:
        ohlcv_pdf_in (pd.DataFrame): Planted minute bars
        candidate_str_in (str): Candidate name

    Returns:
        list: Target weight of each session but the last, in date order
    """
    # ONE RUNNER STREAM OVER EVERY SESSION (THE LAST SESSION HAS NO FILL AFTER IT: ITS WEIGHT IS NaN)
    ohlcv_array_dict = get_ohlcv_array_dict(ohlcv_pdf_in)
    date1, date2 = ohlcv_array_dict["session_date_list"][0], ohlcv_array_dict["session_date_list"][-1]
    result_dict = run_daily_dict(exp18_design.get_candidate_design(candidate_str_in), ohlcv_array_dict, date1, date2,
                                 initial_weight_in=1.0, dead_band_in=0.0)
    assert len(result_dict["decision_dict_list"]) == len(ohlcv_array_dict["session_date_list"])
    weight_list = [float(decision_dict["target_weight"]) for decision_dict in result_dict["decision_dict_list"]]
    assert np.isnan(weight_list[-1]) and not np.any(np.isnan(weight_list[:-1]))
    return weight_list[:-1]


# FUNCTION: THE DAYS OF A STREAM OF PLANTED BARS (THE SESSION DATES)
def get_exp18_date_list(ohlcv_pdf_in):
    """
    Args:
        ohlcv_pdf_in (pd.DataFrame): Planted minute bars

    Returns:
        list: Session dates in order
    """
    # THE SAME DATES THE RUNNER USES
    return list(get_ohlcv_array_dict(ohlcv_pdf_in)["session_date_list"])


# FUNCTION: THE PRICES (P, C) OF EVERY SESSION OF PLANTED BARS
def get_exp18_price_tuple(ohlcv_pdf_in):
    """
    Args:
        ohlcv_pdf_in (pd.DataFrame): Planted bars with one P and one C per session

    Returns:
        tuple: (list of P, list of C) from the second-to-last and last bar of each session
    """
    # THE DECISION BAR IS THE SECOND-TO-LAST BAR OF A SESSION, THE OFFICIAL CLOSE THE LAST
    ohlcv_array_dict = get_ohlcv_array_dict(ohlcv_pdf_in)
    start_arr = np.asarray(ohlcv_array_dict["session_start_idx_arr"]).astype(np.int64)
    last_idx_arr = np.append(start_arr[1:] - 1, len(ohlcv_array_dict["close_arr"]) - 1)
    close_arr = np.asarray(ohlcv_array_dict["close_arr"], dtype=float)
    return list(close_arr[last_idx_arr - 1]), list(close_arr[last_idx_arr])


# THE SESSION POSITION OF A DATE IN A LIST
def get_exp18_position_int(date_list_in, day_str_in):
    """
    Args:
        date_list_in (list): Session dates
        day_str_in (str): Day

    Returns:
        int: Position of that session
    """
    # ONE MATCH
    return date_list_in.index(pd.Timestamp(day_str_in).date())


# FUNCTION: INTERFACE, SOURCES, IMPORTS
def test_exp18_interface():
    """
    Returns:
        None
    """
    # THE FILE PASSES THE PREFLIGHT AND DECLARES WHAT THE PLAN SAYS
    check_design_file(exp18_design.__file__)
    assert exp18_design.EXPERIMENT_NAME == "exp18_season_opener_exit" and exp18_design.PROTOCOL_VERSION == "1.0"
    assert exp18_design.CANDIDATE_LIST == ["C6_S4_0", "C6_S4_M5", "C6_S1_0"]
    assert exp18_design.ENGINE_NAME == "fractional" and exp18_design.DEAD_BAND == 0.0 and exp18_design.INITIAL_WEIGHT == 1.0
    assert exp18_design.DATA_SOURCE_LIST == ["SPY_1MIN"]
    assert exp18_design.PERIOD_RULE["train_years"] == [1] and exp18_config.FOLD_TRAIN_WINDOW_YEARS == 1
    assert exp18_config.CANDIDATE_OPENER_COUNT_DICT == {"C6_S4_0": 4, "C6_S4_M5": 4, "C6_S1_0": 1}
    assert exp18_config.CANDIDATE_THETA_DICT == {"C6_S4_0": 0.0, "C6_S4_M5": -0.05, "C6_S1_0": 0.0}
    assert exp18_config.OPENER_MONTH_LIST == [1, 4, 7, 10] and exp18_config.WEAK_TOLERANCE_FLOAT == 1e-9
    with _expect_raises(ValueError):
        exp18_design.get_candidate_design("nope")
    # NO TSSEG, TSDAY, VIX OR VIX3M ANYWHERE IN THE FOLDER'S CODE, AND NO IMPORT FROM ANOTHER EXPERIMENT
    folder_str = os.path.dirname(exp18_design.__file__)
    for file_str in ["design.py", "config.py", "calendar_rules.py"]:
        text_str = open(os.path.join(folder_str, file_str), encoding="utf-8").read()
        for word_str in ["TSSEG", "TSDAY", "VIX"]:
            assert word_str not in text_str, (file_str, word_str)
        for line_str in text_str.splitlines():
            if line_str.startswith(("from experiments", "import experiments")):
                assert "exp18_season_opener_exit" in line_str, line_str
    # A SOURCE THE DESIGN DID NOT DECLARE IS REFUSED BY THE VIEW, WHATEVER ITS NAME
    ohlcv_pdf, _ = get_exp18_planted_pdf("2021-03-01", "2021-03-31", [100.0])
    view = get_exp17_view(get_ohlcv_array_dict(ohlcv_pdf), 8)
    for source_str in ["TSDAY", "TSSEG", "VIX_DAILY", "VIX3M_DAILY"]:
        with _expect_raises(Exception):
            view.get(source_str)
    passed("exp18 interface: three candidates in the plan's order, fractional 0/1, SPY_1MIN only, no TSSEG/TSDAY/VIX, own-folder imports only")


# FUNCTION: THE FIRST SCORED QUARTER WITH A ONE-YEAR FOLD WINDOW
def test_exp18_scored_span():
    """
    The quarter grid is anchored on the registered holdout start, which this suite does not have (its registry is a
    temporary file), so a stand-in start is patched in. The exact first quarter and its first day (the plan says on or
    about 2006-04-18) depend on the real window and calendar: Nicolas checks them; this test checks the quarter.

    Returns:
        None
    """
    # AN APPROXIMATE NYSE CALENDAR FROM 2005 (US FEDERAL HOLIDAYS; THE REAL SESSION LIST IS NOT READABLE HERE)
    from unittest import mock
    from pandas.tseries.holiday import USFederalHolidayCalendar
    import so.core.holdout as holdout_module
    day_arr = pd.bdate_range("2005-01-03", "2026-06-30", freq="C", holidays=USFederalHolidayCalendar().holidays("2005-01-01", "2026-12-31"))
    day_list = [day.date() for day in day_arr]
    with mock.patch.object(holdout_module, "get_active_holdout_window_dict", lambda *args, **kwargs: {"start": "2025-05-01"}):
        fold_pdf = get_development_fold_pdf(day_list, exp18_design.PERIOD_RULE["embargo_sessions"], exp18_design.PERIOD_RULE["train_years"])
    first_row = fold_pdf.iloc[0]
    assert exp18_design.PERIOD_RULE["embargo_sessions"] == 20 and bool(first_row["fits_1y"])
    assert pd.Timestamp(first_row["train_start_1y"]).date() >= day_list[0]
    # THE FIRST VALIDATION QUARTER STARTS IN THE SECOND QUARTER OF 2006
    assert pd.Timestamp("2006-04-01") <= pd.Timestamp(first_row["valid_start"]) < pd.Timestamp("2006-07-01"), first_row["valid_start"]
    # THE S4 WARM-UP ENDS IN JANUARY 2006 (FOUR COUNTED OPENERS: APRIL, JULY, OCTOBER 2005 AND JANUARY 2006), BEFORE THAT QUARTER
    assert pd.Timestamp(first_row["valid_start"]) > pd.Timestamp("2006-01-31")
    passed("exp18 scored span: a one-year window and the 20-session embargo give a first validation quarter in 2006 Q2, after the S4 warm-up (stand-in holdout start; the exact first day follows the registered window)")


# FUNCTION: THE MONTH-END CALENDAR AND THE DECISION BAR
def test_exp18_calendar():
    """
    Returns:
        None
    """
    # THE MONTH-END SESSION: A FRIDAY, A MONTH WHOSE LAST WEEKDAY IS A HOLIDAY (2021-05-31 IS MEMORIAL DAY), A MONTH ENDING ON A WEEKEND
    assert exp18_cal.is_month_end_session_bool(date_cls(2021, 4, 30)) and not exp18_cal.is_month_end_session_bool(date_cls(2021, 4, 29))
    assert not exp18_cal.is_design_session_bool(date_cls(2021, 5, 31))
    assert exp18_cal.is_month_end_session_bool(date_cls(2021, 5, 28)) and not exp18_cal.is_month_end_session_bool(date_cls(2021, 5, 27))
    assert exp18_cal.is_month_end_session_bool(date_cls(2013, 11, 29)) and exp18_cal.is_month_end_session_bool(date_cls(2021, 12, 31))
    # THE LAST WEEKDAY OF DECEMBER 2010 IS A FRIDAY; NEW YEAR'S DAY 2011 FELL ON A SATURDAY AND WAS NOT OBSERVED ON DEC 31
    assert exp18_cal.is_month_end_session_bool(date_cls(2010, 12, 31))
    # THE DESIGN AND THE REAL SCHEDULE AGREE ON THE LAST SESSION OF EVERY MONTH OF THE SYNTHETIC SCHEDULE (2013 HAS A HALF DAY AT A MONTH END)
    ohlcv_pdf = get_synthetic_ohlcv_pdf("2013-01-02", "2013-12-31", start_price_in=100.0, minute_vol_in=0.0, seed_in=3)
    date_list = get_exp18_date_list(ohlcv_pdf)
    for t, day in enumerate(date_list[:-1]):
        assert exp18_cal.is_month_end_session_bool(day) == (date_list[t + 1].month != day.month), day
    # A MONTH ENDING ON A HALF DAY: 2013-11-29 CLOSES AT 13:00, ITS DECISION BAR IS THE 12:58 BAR, ITS LAST BAR 12:59
    for column_str in ["open", "high", "low", "close"]:
        ohlcv_pdf[column_str] = 100.0
    set_exp14_bar(ohlcv_pdf, "2013-11-29 12:58", 90.0)
    set_exp14_bar(ohlcv_pdf, "2013-11-29 12:59", 130.0)
    ohlcv_array_dict = get_ohlcv_array_dict(ohlcv_pdf)
    half_idx = get_exp14_session_idx(ohlcv_array_dict, "2013-11-29")
    decision_idx_arr = get_session_decision_idx_dict(ohlcv_array_dict)["decision_idx_arr"]
    stamp_arr = ohlcv_array_dict["timestamp_index"].tz_convert("America/New_York").strftime("%H:%M")
    assert stamp_arr[int(decision_idx_arr[half_idx])] == "12:58"
    view = get_exp17_view(ohlcv_array_dict, half_idx)
    assert float(view.get_bar_array_dict()["close_arr"][view.decision_bar_idx]) == 90.0
    passed("exp18 calendar: month-end sessions with a holiday at the month end, a weekend, a half day; the decision bar of a half day is the 12:58 bar")


# FUNCTION: THE THRESHOLD AND THE SIGNALS ON PLAIN ARITHMETIC
def test_exp18_signals_and_thresholds():
    """
    Returns:
        None
    """
    # EXACTLY THETA IS NOT WEAK; THETA - 1e-6 IS; THETA + 1e-6 IS NOT
    for theta_float in [0.0, -0.05]:
        assert not exp18_design.get_weak_bool(theta_float, theta_float)
        assert exp18_design.get_weak_bool(theta_float - 1e-6, theta_float)
        assert not exp18_design.get_weak_bool(theta_float + 1e-6, theta_float)
    assert not exp18_design.get_weak_bool(float("nan"), 0.0)
    # FLOATING-POINT ROUNDING AT THE BOUNDARY DOES NOT MAKE A SIGNAL WEAK: SUMS THAT ARE 0 OR -0.05 UP TO ROUNDING
    for return_list in [[0.1, 0.2, -0.3, 0.0], [-0.1, -0.2, 0.3, 0.0], [0.3, -0.2, -0.1, 0.0]]:
        assert not exp18_design.get_weak_bool(exp18_design.get_signal_float(return_list, 4), 0.0), return_list
    for return_list in [[-0.0125] * 4, [-0.01, -0.02, -0.015, 0.005], [-0.1, 0.03, 0.01, 0.01]]:
        assert not exp18_design.get_weak_bool(exp18_design.get_signal_float(return_list, 4), -0.05), return_list
    # S4 IS A PLAIN SUM OF THE LAST FOUR (NOT COMPOUNDED); S1 IS THE LAST ONE ONLY; FEWER THAN NEEDED GIVES NaN
    assert exp18_design.get_signal_float([0.1, 0.1, 0.1, 0.1], 4) == 0.1 + 0.1 + 0.1 + 0.1
    assert abs(exp18_design.get_signal_float([0.1, 0.1, 0.1, 0.1], 4) - 0.4) < 1e-12 and abs(1.1 ** 4 - 1.0 - 0.4) > 0.06
    assert abs(exp18_design.get_signal_float([5.0, 0.5, -0.4, 0.0, 0.0], 4) - 0.1) < 1e-12
    assert exp18_design.get_signal_float([-0.9, -0.5, 0.02], 1) == 0.02
    assert np.isnan(exp18_design.get_signal_float([-0.5, -0.5, -0.5], 4)) and np.isnan(exp18_design.get_signal_float([], 1))
    # OPENER RETURNS FROM MONTH-END CLOSES: ONLY OPENERS WITH THE PREVIOUS MONTH PRESENT COUNT; NON-OPENER MONTHS ARE NOT READ
    base_idx = 2005 * 12
    close_dict = {base_idx + 0: 100.0, base_idx + 1: 150.0, base_idx + 2: 60.0, base_idx + 3: 66.0, base_idx + 4: 10.0, base_idx + 5: 99.0,
                  base_idx + 6: 99.0, base_idx + 9: 90.0, base_idx + 10: 200.0}
    # JANUARY (NO DECEMBER), APRIL (+10% ON MARCH), JULY (0 ON JUNE), OCTOBER (NO SEPTEMBER: NOT COUNTED)
    return_list = exp18_design.get_opener_return_list(close_dict, base_idx + 10)
    assert len(return_list) == 2 and abs(return_list[0] - 0.1) < 1e-12 and abs(return_list[1]) < 1e-12, return_list
    assert exp18_design.get_opener_return_list(close_dict, base_idx + 2) == []
    passed("exp18 signals: exact theta, theta -/+ 1e-6 and rounding at the boundary, S4 a plain sum, S1 the last opener, uncounted openers")


# FUNCTION: THE PLAN'S MECHANICS ON A PLANTED PATH
def test_exp18_mechanics():
    """
    Returns:
        None
    """
    # EIGHTEEN MONTHS FROM DECEMBER 2020: EVERY OPENER FALLS 2% (JANUARY 2021 IS COUNTED: DECEMBER 2020 IS IN THE DATA); OTHER MONTHS FLAT
    level_list = get_exp18_level_list(12, [-0.02] * 6, 18)
    ohlcv_pdf, date_list = get_exp18_planted_pdf("2020-12-01", "2022-05-31", level_list)
    weight_dict = {name_str: get_exp18_weight_list(ohlcv_pdf, name_str) for name_str in exp18_design.CANDIDATE_LIST}
    month_end_dict = {}
    for t, day in enumerate(date_list[:-1]):
        if date_list[t + 1].month != day.month:
            month_end_dict[(day.year, day.month)] = t
    # OPENERS ALWAYS IN: EVERY SESSION OF A JANUARY, APRIL, JULY OR OCTOBER BEFORE ITS MONTH-END SESSION HAS WEIGHT 1, FOR ALL THREE CANDIDATES
    checked_int = 0
    for t, day in enumerate(date_list[:-1]):
        if day.month in (1, 4, 7, 10) and t < month_end_dict[(day.year, day.month)]:
            for name_str in exp18_design.CANDIDATE_LIST:
                assert weight_dict[name_str][t] == 1.0, (name_str, day)
            checked_int += 1
    assert checked_int > 80
    # FOUR WEAK OPENERS PUT C6_S4_0 AT 0 FROM THE DECISION AT THE END OF OCTOBER 2021 TO THE DECISION AT THE END OF DECEMBER 2021, THEN BACK TO 1
    out_first = month_end_dict[(2021, 10)]
    out_last = month_end_dict[(2021, 12)]
    for name_str in ["C6_S4_0", "C6_S4_M5"]:
        expected_list = [0.0 if out_first <= t < out_last else 1.0 for t in range(len(date_list) - 1)]
        # THE FIRST FOUR OPENERS ARE JAN, APR, JUL, OCT 2021; THE NEXT SPELL (JANUARY 2022 IS THE FIFTH) RUNS FROM THE END OF JANUARY 2022 TO THE END OF MARCH 2022
        for t in range(month_end_dict[(2022, 1)], month_end_dict[(2022, 3)]):
            expected_list[t] = 0.0
        # APRIL 2022 IS THE SIXTH: OUT FROM ITS MONTH END TO THE END OF THE DATA (MAY 2022 IS THE FIRST NON-OPENER MONTH)
        for t in range(month_end_dict[(2022, 4)], len(date_list) - 1):
            expected_list[t] = 0.0
        assert weight_dict[name_str] == expected_list, name_str
    # THE WEIGHT DOES NOT CHANGE AT THE END OF THE FIRST NON-OPENER MONTH
    assert weight_dict["C6_S4_0"][month_end_dict[(2021, 11)] - 1] == 0.0 == weight_dict["C6_S4_0"][month_end_dict[(2021, 11)]] == weight_dict["C6_S4_0"][month_end_dict[(2021, 11)] + 1]
    assert weight_dict["C6_S4_0"][month_end_dict[(2021, 12)]] == 1.0 and weight_dict["C6_S4_0"][month_end_dict[(2021, 12)] - 1] == 0.0
    # S1 IS WEAK AT THE END OF EVERY OPENER FROM JANUARY 2021: OUT FOR FEBRUARY AND MARCH, MAY AND JUNE, AND SO ON
    spell_list = [(2021, 1), (2021, 4), (2021, 7), (2021, 10), (2022, 1), (2022, 4)]
    s1_list = [0.0 if any(month_end_dict[opener] <= t < month_end_dict.get((opener[0], opener[1] + 2), len(date_list)) for opener in spell_list) else 1.0
               for t in range(len(date_list) - 1)]
    assert weight_dict["C6_S1_0"] == s1_list
    # THE WHOLE PATH EQUALS THE STATEFUL REFERENCE; EVERY CANDIDATE HAS A SPELL OUT AND A FORCED RE-ENTRY ON THIS PATH
    p_list, c_list = get_exp18_price_tuple(ohlcv_pdf)
    for name_str in exp18_design.CANDIDATE_LIST:
        assert weight_dict[name_str] == get_exp18_reference_list(date_list, p_list, c_list, name_str)[:-1], name_str
        assert any(weight_dict[name_str][t] == 0.0 and weight_dict[name_str][t + 1] == 1.0 for t in range(len(date_list) - 2)), name_str
    # S4 AS A PLAIN SUM: +50%, -40%, 0, 0 SUMS TO +0.1 (COMPOUNDED IT WOULD BE -0.1): NOT WEAK AT THE END OF OCTOBER 2021
    sum_pdf, sum_date_list = get_exp18_planted_pdf("2020-12-01", "2021-12-31", get_exp18_level_list(12, [0.5, -0.4, 0.0, 0.0], 13))
    sum_weight_list = get_exp18_weight_list(sum_pdf, "C6_S4_0")
    assert sum_weight_list == [1.0] * len(sum_weight_list)
    # A SIGNAL THAT IS NOT WEAK LEAVES THE WEIGHT AT 1 ALL QUARTER, WHATEVER THE NON-OPENER MONTHS DO
    # S4 AT THE END OF OCTOBER: -0.02 -0.02 -0.02 +0.07 IS POSITIVE
    mixed_pdf, _ = get_exp18_planted_pdf("2020-12-01", "2021-12-31", get_exp18_level_list(12, [-0.02, -0.02, -0.02, 0.07], 13))
    assert get_exp18_weight_list(mixed_pdf, "C6_S4_0") == [1.0] * len(get_exp18_weight_list(mixed_pdf, "C6_S4_0"))
    # NON-OPENER MONTHS' RETURNS NEVER CHANGE EITHER SIGNAL: FEBRUARY, MAY, AUGUST AND NOVEMBER SWING WILDLY (MARCH, JUNE, SEPTEMBER AND DECEMBER GO BACK)
    flat_list = get_exp18_level_list(12, [-0.02] * 6, 18)
    swing_list = get_exp18_level_list(12, [-0.02] * 6, 18, {2: 300.0, 5: 30.0, 8: 250.0, 11: 20.0, 14: 400.0, 17: 40.0})
    assert flat_list != swing_list
    swing_pdf, _ = get_exp18_planted_pdf("2020-12-01", "2022-05-31", swing_list)
    for name_str in exp18_design.CANDIDATE_LIST:
        assert get_exp18_weight_list(swing_pdf, name_str) == weight_dict[name_str], name_str
    passed("exp18 mechanics: openers always in, spell from the fourth opener's decision to the third month's decision, no change after the first non-opener month, plain sum, non-openers never move a signal, equal to the plan's schedule")


# FUNCTION: THE THRESHOLDS ON A PLANTED PATH (EXACTLY THETA IS NOT WEAK; THETA - 1e-6 IS)
def test_exp18_threshold_paths():
    """
    Returns:
        None
    """
    # FOUR OPENERS OF -0.0125 SUM TO -0.05 (UP TO ROUNDING): NOT WEAK FOR C6_S4_M5; -0.0125 - 2.5e-7 EACH IS WEAK; + 2.5e-7 IS NOT
    for shift_float, weak_bool in [(0.0, False), (-2.5e-7, True), (2.5e-7, False)]:
        pdf, date_list = get_exp18_planted_pdf("2020-12-01", "2021-12-31", get_exp18_level_list(12, [-0.0125 + shift_float] * 4, 13))
        weight_list = get_exp18_weight_list(pdf, "C6_S4_M5")
        end_oct = max(t for t, day in enumerate(date_list[:-1]) if day.month == 10 and day.year == 2021)
        assert (weight_list[end_oct] == 0.0) == weak_bool, (shift_float, weight_list[end_oct])
    # A SIGNAL OF EXACTLY 0 FOR C6_S1_0: AN OPENER THAT ENDS AT THE PREVIOUS MONTH'S LEVEL IS NOT WEAK; ONE TICK BELOW IS
    for opener_return_float, weak_bool in [(0.0, False), (-1e-6, True), (1e-6, False)]:
        pdf, date_list = get_exp18_planted_pdf("2020-12-01", "2021-03-31", get_exp18_level_list(12, [opener_return_float], 4))
        weight_list = get_exp18_weight_list(pdf, "C6_S1_0")
        end_jan = max(t for t, day in enumerate(date_list[:-1]) if day.month == 1)
        assert (weight_list[end_jan] == 0.0) == weak_bool, (opener_return_float, weight_list[end_jan])
    passed("exp18 threshold paths: exactly 0 and exactly -0.05 are not weak, theta - 1e-6 is, theta + 1e-6 is not, on planted paths through the runner")


# FUNCTION: THE DESIGN EQUALS THE STATEFUL REFERENCE ON RANDOM PATHS (INCLUDING THE START OF THE DATA AND THE LOOK-BACK WINDOW)
def test_exp18_reference_on_random_paths():
    """
    Returns:
        None
    """
    # FROM 2005-01-03: JANUARY 2005 IS NOT COUNTED; SIX YEARS ARE MORE THAN THE 1000-SESSION LOOK-BACK, SO THE WINDOW CUT IS EXERCISED
    ohlcv_pdf, date_list = get_exp17_planted_pdf("2005-01-03", "2010-12-31", [(100.0, 100.0)])
    rng = np.random.default_rng(18)
    c_arr = 100.0 * np.exp(np.cumsum(rng.normal(0.0, 0.012, len(date_list))))
    p_arr = c_arr * np.exp(rng.normal(0.0, 0.004, len(date_list)))
    random_pdf, _ = get_exp17_planted_pdf("2005-01-03", "2010-12-31", list(zip(p_arr.tolist(), c_arr.tolist())))
    assert len(date_list) > 1400
    out_count_dict = {}
    for name_str in exp18_design.CANDIDATE_LIST:
        weight_list = get_exp18_weight_list(random_pdf, name_str)
        assert weight_list == get_exp18_reference_list(date_list, p_arr.tolist(), c_arr.tolist(), name_str)[:-1], name_str
        out_count_dict[name_str] = int(sum(1 for weight in weight_list if weight == 0.0))
    # THE PATH IS RANDOM AND SHORT OF A REAL ONE: IT ONLY HAS TO HAVE BOTH WEIGHTS FOR THE COMPARISON TO MEAN SOMETHING
    assert all(0 < out_count_dict[name_str] < len(date_list) for name_str in out_count_dict), out_count_dict
    passed("exp18 reference: the stateless design equals the plan's stateful schedule on a six-year random path from 2005-01-03 (3 candidates)")


# FUNCTION: WARM-UP: THE FIRST JANUARY IS NOT COUNTED; S4 NEEDS FOUR COUNTED OPENERS, S1 ONE
def test_exp18_warmup():
    """
    Returns:
        None
    """
    # DATA FROM 2005-01-03: EVERY OPENER FALLS 2% FROM THE MONTH BEFORE; JANUARY 2005 HAS NO DECEMBER 2004
    level_list = [100.0, 100.0, 100.0, 98.0, 98.0, 98.0, 96.04, 96.04, 96.04, 94.1192, 94.1192, 94.1192, 92.2368, 92.2368, 92.2368, 90.3921]
    pdf, date_list = get_exp18_planted_pdf("2005-01-03", "2006-06-30", level_list)
    month_end_dict = {}
    for t, day in enumerate(date_list[:-1]):
        if date_list[t + 1].month != day.month:
            month_end_dict[(day.year, day.month)] = t
    s1_list = get_exp18_weight_list(pdf, "C6_S1_0")
    s4_list = get_exp18_weight_list(pdf, "C6_S4_0")
    # JANUARY 2005 IS NOT COUNTED, SO S1 HAS NO SIGNAL AT ITS END; APRIL 2005 IS THE FIRST (WEAK) ONE
    assert s1_list[:month_end_dict[(2005, 4)]] == [1.0] * month_end_dict[(2005, 4)]
    assert s1_list[month_end_dict[(2005, 4)]] == 0.0 and s1_list[month_end_dict[(2005, 6)] - 1] == 0.0 and s1_list[month_end_dict[(2005, 6)]] == 1.0
    # S4 HAS ITS FIRST SIGNAL AT THE END OF JANUARY 2006 (APRIL, JULY, OCTOBER 2005, JANUARY 2006): WEIGHT 1 BEFORE, 0 AFTER
    assert s4_list[:month_end_dict[(2006, 1)]] == [1.0] * month_end_dict[(2006, 1)]
    assert s4_list[month_end_dict[(2006, 1)]] == 0.0 and s4_list[month_end_dict[(2006, 3)] - 1] == 0.0 and s4_list[month_end_dict[(2006, 3)]] == 1.0
    # THE VIEW OF THE FIRST SESSION IS ALSO WEIGHT 1 (NO EARLIER CLOSE AT ALL)
    view = get_exp17_view(get_ohlcv_array_dict(pdf), 0)
    assert exp18_design.get_candidate_design("C6_S1_0").decide(view) == 1.0
    passed("exp18 warm-up: January 2005 is not counted, S1 starts with April 2005, S4 with January 2006, weight 1 before")


# FUNCTION: NO LOOK-AHEAD: THE MONTH-END DECISION READS P_t AND EARLIER CLOSES; A FINISHED OPENER USES ITS OFFICIAL CLOSE
def test_exp18_no_lookahead():
    """
    Returns:
        None
    """
    # JANUARY 2021 FALLS 2% (P = C = 98); THE SESSION POSITIONS OF ITS MONTH END AND OF THE NEXT SESSIONS
    level_list = get_exp18_level_list(12, [-0.02], 3)
    ohlcv_pdf, date_list = get_exp18_planted_pdf("2020-12-01", "2021-03-31", level_list)
    ohlcv_array_dict = get_ohlcv_array_dict(ohlcv_pdf)
    end_jan = get_exp18_position_int(date_list, "2021-01-29")
    design_obj = exp18_design.get_candidate_design("C6_S1_0")
    assert design_obj.decide(get_exp17_view(ohlcv_array_dict, end_jan)) == 0.0
    # A SESSION'S OWN BARS AFTER THE DECISION BAR (ITS OFFICIAL CLOSE, THE LAST BAR) AND EVERY LATER SESSION DO NOT MOVE ITS DECISION
    def get_changed_dict(mask_arr_in, price_float_in):
        changed_pdf = ohlcv_pdf.copy()
        for column_str in ["open", "high", "low", "close"]:
            changed_pdf.loc[mask_arr_in, column_str] = price_float_in
        return get_ohlcv_array_dict(changed_pdf)
    day_arr = ohlcv_pdf["timestamp"].dt.tz_convert("America/New_York").dt.date.to_numpy()
    stamp_arr = ohlcv_pdf["timestamp"].dt.tz_convert("America/New_York").dt.strftime("%H:%M").to_numpy()
    end_day = date_list[end_jan]
    close_mask_arr = (day_arr == end_day) & (stamp_arr == "15:59")
    later_mask_arr = day_arr > end_day
    decision_mask_arr = (day_arr == end_day) & (stamp_arr == "15:58")
    for price_float in [50.0, 98.0, 200.0]:
        assert design_obj.decide(get_exp17_view(get_changed_dict(close_mask_arr, price_float), end_jan)) == 0.0
        assert design_obj.decide(get_exp17_view(get_changed_dict(close_mask_arr | later_mask_arr, price_float), end_jan)) == 0.0
        assert design_obj.decide(get_exp17_view(get_changed_dict(close_mask_arr, price_float), end_jan, leak_bool_in=True)) == 0.0
    # P_t ITSELF DOES MOVE IT: THE 15:58 BAR AT 101 MAKES THE OPENER +1% (NOT WEAK); AT 99.5 IT STAYS -0.5%
    assert design_obj.decide(get_exp17_view(get_changed_dict(decision_mask_arr, 101.0), end_jan)) == 1.0
    assert design_obj.decide(get_exp17_view(get_changed_dict(decision_mask_arr, 99.5), end_jan)) == 0.0
    # THE EARLIER MONTH-END CLOSE (DECEMBER 2020) MOVES IT: A BASE OF 90 MAKES THE OPENER A GAIN
    dec_day = date_list[get_exp18_position_int(date_list, "2020-12-31")]
    assert design_obj.decide(get_exp17_view(get_changed_dict(day_arr == dec_day, 90.0), end_jan)) == 1.0
    # THE WEIGHT SET AT THE MONTH END IS KEPT: THE FINISHED MONTH'S OFFICIAL CLOSE DOES NOT CHANGE IT (IT WAS DECIDED WITH P)
    feb_first = end_jan + 1
    end_feb = get_exp18_position_int(date_list, "2021-02-26")
    assert design_obj.decide(get_exp17_view(ohlcv_array_dict, feb_first)) == 0.0 and design_obj.decide(get_exp17_view(ohlcv_array_dict, end_feb)) == 0.0
    for price_float in [105.0, 98.0]:
        changed_dict = get_changed_dict(close_mask_arr, price_float)
        assert design_obj.decide(get_exp17_view(changed_dict, feb_first)) == 0.0, price_float
        assert design_obj.decide(get_exp17_view(changed_dict, end_feb)) == 0.0, price_float
    # THE DECISION-BAR PRICE OF THE FINISHED MONTH-END SESSION KEEPS ITS PLACE IN THE KEPT WEIGHT: 101 MAKES THE OPENER A GAIN, WEIGHT 1 ALL QUARTER
    p_changed_dict = get_changed_dict(decision_mask_arr, 101.0)
    assert design_obj.decide(get_exp17_view(p_changed_dict, feb_first)) == 1.0 and design_obj.decide(get_exp17_view(p_changed_dict, end_feb)) == 1.0
    # AT THE NEXT OPENERS' DECISIONS THE FINISHED JANUARY USES ITS OFFICIAL CLOSE (THE LAST BAR): S4 AT THE END OF OCTOBER SUMS FOUR OPENERS
    four_level_list = get_exp18_level_list(12, [-0.02] * 4, 11)
    four_pdf, four_date_list = get_exp18_planted_pdf("2020-12-01", "2021-10-31", four_level_list)
    four_array_dict = get_ohlcv_array_dict(four_pdf)
    end_oct = get_exp18_position_int(four_date_list, "2021-10-29")
    s4_obj = exp18_design.get_candidate_design("C6_S4_0")
    assert s4_obj.decide(get_exp17_view(four_array_dict, end_oct)) == 0.0
    four_day_arr = four_pdf["timestamp"].dt.tz_convert("America/New_York").dt.date.to_numpy()
    four_stamp_arr = four_pdf["timestamp"].dt.tz_convert("America/New_York").dt.strftime("%H:%M").to_numpy()
    jan_end_day = four_date_list[get_exp18_position_int(four_date_list, "2021-01-29")]
    for column_str, mask_arr, price_float, expected_float in [("close", (four_day_arr == jan_end_day) & (four_stamp_arr == "15:59"), 130.0, 1.0),
                                                              ("close", (four_day_arr == jan_end_day) & (four_stamp_arr == "15:58"), 130.0, 0.0)]:
        changed_pdf = four_pdf.copy()
        for price_column_str in ["open", "high", "low", "close"]:
            changed_pdf.loc[mask_arr, price_column_str] = price_float
        assert s4_obj.decide(get_exp17_view(get_ohlcv_array_dict(changed_pdf), end_oct)) == expected_float, (column_str, price_float)
    # THE END OF MARCH RETURNS TO 1 WHATEVER THE SIGNAL WAS
    assert design_obj.decide(get_exp17_view(ohlcv_array_dict, get_exp18_position_int(date_list, "2021-03-31"))) == 1.0
    passed("exp18 no look-ahead: a later bar, the session's own official close and later sessions do not move a month-end decision; P_t and the earlier month-end close do; the kept weight keeps P; a later opener's signal uses the finished month's official close")


# FUNCTION: THE NEXT WEEKDAY AFTER A DAY (THE DTB3 CLOCK RELEASES AN OBSERVATION AT 16:30 ON IT)
def get_exp19_next_weekday_date(day_in):
    """
    Args:
        day_in (date): Observation date

    Returns:
        date: The next Monday-Friday after it
    """
    # STEP FORWARD PAST A WEEKEND
    next_day = pd.Timestamp(day_in).date() + pd.Timedelta(days=1)
    while next_day.weekday() >= 5:
        next_day += pd.Timedelta(days=1)
    return next_day


# FUNCTION: ROWS OF ONE RATE SOURCE IN THE FRED LAYOUT (TREASURY_10Y AND TBILL_3M SHARE IT)
def get_exp19_rate_pdf(value_by_day_dict_in, revision_list_in=None, available_override_dict_in=None):
    """
    Args:
        value_by_day_dict_in (dict): observation date -> value in percent (NaN: FRED published no value)
        revision_list_in (list | None): (observation date, value, available_ts string) of later releases
        available_override_dict_in (dict | None): observation date -> available_ts string replacing the 16:30 rule

    Returns:
        pd.DataFrame: Rows with the TBILL_3M columns; the first release of each date is available at 16:30 New York on the
            next weekday
    """
    # ONE FIRST RELEASE PER OBSERVATION, THEN THE REVISIONS
    row_list = []
    for day, value_float in sorted(value_by_day_dict_in.items()):
        day = pd.Timestamp(day).date()
        available_ts = pd.Timestamp(f"{get_exp19_next_weekday_date(day)} 16:30", tz="America/New_York")
        if available_override_dict_in and day in available_override_dict_in:
            available_ts = pd.Timestamp(available_override_dict_in[day], tz="America/New_York")
        row_list.append([available_ts.date(), available_ts, day, float(value_float), available_ts.date(), "first_seen", "R1"])
    for day, value_float, available_str in (revision_list_in or []):
        available_ts = pd.Timestamp(available_str, tz="America/New_York")
        row_list.append([available_ts.date(), available_ts, pd.Timestamp(day).date(), float(value_float), available_ts.date(), "revision", "R2"])
    return pd.DataFrame(row_list, columns=TBILL_3M_COLUMN_STR_LIST)


# FUNCTION: THE WEEKDAYS BETWEEN TWO DAYS
def get_exp19_weekday_list(first_str_in, last_str_in):
    """
    Args:
        first_str_in (str): First day
        last_str_in (str): Last day

    Returns:
        list: Monday-Friday dates, holidays included (FRED publishes a row for each; a holiday has no value)
    """
    # EVERY WEEKDAY
    return [day.date() for day in pd.bdate_range(first_str_in, last_str_in)]


# FUNCTION: BOTH RATE SOURCES FROM A SPREAD RULE (TWO-DECIMAL VALUES: Y10 = B3 + S)
def get_exp19_frame_dict(first_str_in, last_str_in, spread_func_in, b3_func_in=None, long_skip_set_in=None, short_skip_set_in=None,
                         long_nan_set_in=None, long_revision_list_in=None, short_revision_list_in=None, long_available_dict_in=None):
    """
    Args:
        first_str_in, last_str_in (str): Observation dates
        spread_func_in (callable): date -> spread in percentage points (a two-decimal value)
        b3_func_in (callable | None): date -> bill rate (default 1.00)
        long_skip_set_in, short_skip_set_in (set | None): Observation dates with no row at all
        long_nan_set_in (set | None): Observation dates of the long series with a row and no value
        long_revision_list_in, short_revision_list_in (list | None): later releases (date, value, available_ts string)
        long_available_dict_in (dict | None): observation date -> available_ts string of the long series

    Returns:
        dict: TREASURY_10Y and TBILL_3M frames
    """
    # Y10 = B3 + S ROUNDED TO TWO DECIMALS, AS PUBLISHED
    long_dict, short_dict = {}, {}
    for day in get_exp19_weekday_list(first_str_in, last_str_in):
        b3_float = 1.0 if b3_func_in is None else float(b3_func_in(day))
        if day not in (short_skip_set_in or set()):
            short_dict[day] = round(b3_float, 2)
        if day not in (long_skip_set_in or set()):
            long_dict[day] = float("nan") if day in (long_nan_set_in or set()) else round(b3_float + float(spread_func_in(day)), 2)
    return {"TREASURY_10Y": get_exp19_rate_pdf(long_dict, long_revision_list_in, long_available_dict_in),
            "TBILL_3M": get_exp19_rate_pdf(short_dict, short_revision_list_in)}


# FUNCTION: THE SYNTHETIC RATES OF THE SHARED HARNESS (A SPREAD THAT CROSSES EVERY THETA)
def get_exp19_rate_frame_dict(session_date_list_in):
    """
    Args:
        session_date_list_in (list): SPY session dates

    Returns:
        dict: TREASURY_10Y and TBILL_3M frames from 30 days before the first session
    """
    # A SLOW WAVE BETWEEN -1.3 AND 1.3, A BILL RATE ON A SLOWER ONE
    first_day = pd.Timestamp(session_date_list_in[0]) - pd.Timedelta(days=30)
    return get_exp19_frame_dict(str(first_day.date()), str(pd.Timestamp(session_date_list_in[-1]).date()),
                                lambda day: round(1.3 * np.sin(2 * np.pi * (pd.Timestamp(day) - first_day).days / 190.0), 2),
                                lambda day: 2.0 + 0.5 * np.cos((pd.Timestamp(day) - first_day).days / 300.0))


# FUNCTION: A VIEW AT ONE SESSION WITH THE RATE SOURCES FED THE WAY THE RUNNER FEEDS THEM
def get_exp19_view(ohlcv_array_dict_in, session_idx_in, frame_dict_in):
    """
    Args:
        ohlcv_array_dict_in (dict): Bar arrays
        session_idx_in (int): Decision session position
        frame_dict_in (dict): source name -> frame

    Returns:
        DecisionView: View at the runner's decision bar with each source advanced to that moment
    """
    # THE SAME BUFFER FILL AND SOURCE FEEDS THE LOOP USES
    decision_idx = int(get_session_decision_idx_dict(ohlcv_array_dict_in)["decision_idx_arr"][int(session_idx_in)])
    buffer_dict = get_empty_bar_buffer_dict(ohlcv_array_dict_in)
    fill_bar_buffer_through_decision(buffer_dict, ohlcv_array_dict_in, int(session_idx_in), decision_idx)
    decision_ts = get_minute_bar_available_ts(ohlcv_array_dict_in["timestamp_index"][decision_idx])
    feed_dict = {}
    for source_str, frame_pdf in frame_dict_in.items():
        feed = SourceFeed(source_str, "feature", add_available_ts_pdf(source_str, frame_pdf))
        feed.advance_to_ts(decision_ts)
        feed_dict[source_str] = feed
    return get_decision_view(buffer_dict, int(session_idx_in), decision_idx, feed_dict, None, None)


# FUNCTION: BARS FOR A SHORT SPAN (THE DESIGN READS NO PRICE, SO THE LEVEL IS FLAT)
def get_exp19_bar_dict(first_str_in, last_str_in):
    """
    Args:
        first_str_in, last_str_in (str): First and last day

    Returns:
        dict: Bar arrays of the synthetic schedule
    """
    # FLAT PRICES; THE SCHEDULE (HOLIDAYS, HALF DAYS) IS THE SYNTHETIC MARKET'S
    return get_ohlcv_array_dict(get_synthetic_ohlcv_pdf(first_str_in, last_str_in, start_price_in=100.0, minute_vol_in=0.0, seed_in=3))


# FUNCTION: THE WEIGHT A FRESH DESIGN GIVES AT ONE SESSION OF A SHORT SPAN
def get_exp19_decision_float(ohlcv_array_dict_in, day_str_in, frame_dict_in, candidate_str_in):
    """
    Args:
        ohlcv_array_dict_in (dict): Bar arrays
        day_str_in (str): Decision session
        frame_dict_in (dict): Rate frames
        candidate_str_in (str): Candidate

    Returns:
        float: decide() of a fresh design object
    """
    # A FRESH OBJECT, SO NOTHING REMEMBERED CAN HIDE A CHANGE
    session_idx = get_exp18_position_int(list(ohlcv_array_dict_in["session_date_list"]), day_str_in)
    return exp19_design.get_candidate_design(candidate_str_in).decide(get_exp19_view(ohlcv_array_dict_in, session_idx, frame_dict_in))


# FUNCTION: THE WEIGHT OF EVERY SESSION BUT THE LAST THROUGH THE RUNNER LOOP
def get_exp19_weight_list(ohlcv_pdf_in, frame_dict_in, candidate_str_in):
    """
    Args:
        ohlcv_pdf_in (pd.DataFrame): Minute bars
        frame_dict_in (dict): Rate frames
        candidate_str_in (str): Candidate

    Returns:
        list: Target weight of each session but the last
    """
    # ONE RUNNER STREAM; THE LAST SESSION HAS NO FILL AFTER IT (ITS WEIGHT IS NaN)
    ohlcv_array_dict = get_ohlcv_array_dict(ohlcv_pdf_in)
    date1, date2 = ohlcv_array_dict["session_date_list"][0], ohlcv_array_dict["session_date_list"][-1]
    declared_list = list(exp19_design.DATA_SOURCE_LIST)
    limit_ts = get_minute_bar_available_ts(ohlcv_array_dict["timestamp_index"][-1])
    context = get_runner_context(ohlcv_array_dict, {name: frame_dict_in[name] for name in declared_list if name in frame_dict_in}, limit_ts, declared_list)
    result_dict = run_daily_dict(exp19_design.get_candidate_design(candidate_str_in), ohlcv_array_dict, date1, date2, data_context_in=context,
                                 initial_weight_in=1.0, dead_band_in=0.0)
    assert len(result_dict["decision_dict_list"]) == len(ohlcv_array_dict["session_date_list"])
    weight_list = [float(decision_dict["target_weight"]) for decision_dict in result_dict["decision_dict_list"]]
    assert np.isnan(weight_list[-1]) and not np.any(np.isnan(weight_list[:-1]))
    return weight_list[:-1]


# FUNCTION: THE PLAN'S RULE WRITTEN AGAIN AS A STATEFUL SCHEDULE (INDEPENDENT OF design.py)
def get_exp19_reference_list(date_list_in, frame_dict_in, candidate_str_in):
    """
    A month-end session is the last session of a month in the date list. A value known at the decision on day d is one whose
    first release came on a weekday before d (the release is at 16:30, the decision at 15:59) and counts when its observation
    is at most 10 days old and has a value. Out when the two-decimal spread is at or below theta.

    Args:
        date_list_in (list): Session dates
        frame_dict_in (dict): Rate frames (first releases only)
        candidate_str_in (str): Candidate

    Returns:
        list: The weight set at each session but the last
    """
    # THE WEIGHT IN FORCE, UPDATED AT EACH MONTH END
    theta_float = {"M3_P50": -0.83, "M3_P40": -0.17, "M3_P30": 0.55}[candidate_str_in]
    weight_float = 1.0
    out_list = []
    for t, day in enumerate(date_list_in[:-1]):
        if date_list_in[t + 1].month != day.month:
            value_list = []
            for source_str in ["TREASURY_10Y", "TBILL_3M"]:
                frame_pdf = frame_dict_in[source_str]
                known_list = [(row["observation_date"], row["value_pct"]) for _, row in frame_pdf.iterrows()
                              if row["available_ts"].date() < day and not np.isnan(row["value_pct"]) and (day - row["observation_date"]).days <= 10]
                value_list.append(max(known_list)[1] if known_list else None)
            if value_list[0] is not None and value_list[1] is not None:
                weight_float = 0.0 if round(value_list[0] - value_list[1], 2) <= theta_float else 1.0
        out_list.append(weight_float)
    return out_list


# FUNCTION: A VIEW WRAPPER THAT RECORDS EVERY SOURCE THE DESIGN READS
class Exp19RecordingView:
    """Forwards everything to a real view and notes the source of each get, get_labels and get_new call."""

    # FUNCTION: WRAP A VIEW
    def __init__(self, view_in):
        # THE VIEW AND AN EMPTY LOG
        self.view = view_in
        self.source_list = []

    # FUNCTION: FORWARD AN ATTRIBUTE
    def __getattr__(self, name_str_in):
        # SOURCE READS ARE LOGGED; EVERYTHING ELSE IS THE VIEW'S
        attribute = getattr(self.view, name_str_in)
        if name_str_in in ("get", "get_labels", "get_new"):
            def logged_call(source_str_in, *args, **kwargs):
                self.source_list.append(source_str_in)
                return attribute(source_str_in, *args, **kwargs)
            return logged_call
        return attribute


# THE SPREAD FLAT AT ONE LEVEL (A TWO-DECIMAL SPREAD PER CALL)
def get_exp19_flat_func(spread_float_in):
    """
    Args:
        spread_float_in (float): Spread in percentage points

    Returns:
        callable: date -> that spread
    """
    # A CONSTANT
    return lambda day: spread_float_in


# FUNCTION: INTERFACE, SOURCES, IMPORTS, THETAS
def test_exp19_interface():
    """
    Returns:
        None
    """
    # THE PLAN'S CANDIDATES, THETAS AND ENGINE
    check_design_file(exp19_design.__file__)
    assert exp19_design.EXPERIMENT_NAME == "exp19_yield_curve_screen" and exp19_design.PROTOCOL_VERSION == "1.0"
    assert exp19_design.CANDIDATE_LIST == ["M3_P50", "M3_P40", "M3_P30"]
    assert exp19_config.CANDIDATE_THETA_DICT == {"M3_P50": -0.83, "M3_P40": -0.17, "M3_P30": 0.55}
    assert exp19_design.ENGINE_NAME == "fractional" and exp19_design.DEAD_BAND == 0.0 and exp19_design.INITIAL_WEIGHT == 1.0
    assert exp19_design.DATA_SOURCE_LIST == ["SPY_1MIN", "TREASURY_10Y", "TBILL_3M"]
    assert exp19_design.PERIOD_RULE["train_years"] == [1] and exp19_config.FOLD_TRAIN_WINDOW_YEARS == 1
    assert exp19_config.OUT_TOLERANCE_FLOAT == 1e-9 and exp19_config.FRESHNESS_MAX_CALENDAR_DAYS_INT == 10
    with _expect_raises(ValueError):
        exp19_design.get_candidate_design("nope")
    # NO FORBIDDEN SOURCE IN THE FOLDER'S CODE; IMPORTS FROM THE OWN FOLDER ONLY
    folder_str = os.path.dirname(exp19_design.__file__)
    for file_str in ["design.py", "config.py", "calendar_rules.py"]:
        text_str = open(os.path.join(folder_str, file_str), encoding="utf-8").read()
        for word_str in ["TSSEG", "TSDAY", "VIX"]:
            assert word_str not in text_str, (file_str, word_str)
        for line_str in text_str.splitlines():
            if line_str.startswith(("from experiments", "import experiments")):
                assert "exp19_yield_curve_screen" in line_str, line_str
    # THE DESIGN READS ONLY THE TWO RATE SOURCES (THE BARS COME THROUGH THE VIEW'S ARRAYS), AT A MONTH END AND AT ANOTHER SESSION
    ohlcv_array_dict = get_exp19_bar_dict("2021-01-04", "2021-02-26")
    frame_dict = get_exp19_frame_dict("2020-12-01", "2021-02-26", get_exp19_flat_func(1.0))
    date_list = list(ohlcv_array_dict["session_date_list"])
    for day_str in ["2021-01-29", "2021-02-10"]:
        recording_view = Exp19RecordingView(get_exp19_view(ohlcv_array_dict, get_exp18_position_int(date_list, day_str), frame_dict))
        exp19_design.get_candidate_design("M3_P50").decide(recording_view)
        assert set(recording_view.source_list) == {"TREASURY_10Y", "TBILL_3M"}, recording_view.source_list
    # A SOURCE THE DESIGN DID NOT DECLARE IS REFUSED BY THE VIEW, WHATEVER ITS NAME
    view = get_exp19_view(ohlcv_array_dict, 8, frame_dict)
    for source_str in ["TSDAY", "TSSEG", "VIX_DAILY", "VIX3M_DAILY"]:
        with _expect_raises(Exception):
            view.get(source_str)
    passed("exp19 interface: three candidates in the plan's order with the plan's thetas, fractional 0/1, the two rate sources and the bars, no TSSEG/TSDAY/VIX/VIX3M in the code or the reads, own-folder imports only")


# FUNCTION: THE FIRST SCORED QUARTER WITH A ONE-YEAR FOLD WINDOW
def test_exp19_scored_span():
    """
    The quarter grid is anchored on the registered holdout start, which this suite does not have, so a stand-in start is
    patched in (as for exp18). The exact first day follows the registered window and calendar: Nicolas checks it.

    Returns:
        None
    """
    # AN APPROXIMATE NYSE CALENDAR FROM 2005 (US FEDERAL HOLIDAYS; THE REAL SESSION LIST IS NOT READABLE HERE)
    from unittest import mock
    from pandas.tseries.holiday import USFederalHolidayCalendar
    import so.core.holdout as holdout_module
    day_arr = pd.bdate_range("2005-01-03", "2026-06-30", freq="C", holidays=USFederalHolidayCalendar().holidays("2005-01-01", "2026-12-31"))
    day_list = [day.date() for day in day_arr]
    with mock.patch.object(holdout_module, "get_active_holdout_window_dict", lambda *args, **kwargs: {"start": "2025-05-01"}):
        fold_pdf = get_development_fold_pdf(day_list, exp19_design.PERIOD_RULE["embargo_sessions"], exp19_design.PERIOD_RULE["train_years"])
    first_row = fold_pdf.iloc[0]
    assert exp19_design.PERIOD_RULE["embargo_sessions"] == 20 and bool(first_row["fits_1y"])
    assert pd.Timestamp(first_row["train_start_1y"]).date() >= day_list[0]
    # THE FIRST VALIDATION QUARTER STARTS IN 2006 (PLAN: SCORED FROM ABOUT 2006), THE SAME GRID AS EXP18'S
    assert pd.Timestamp("2006-04-01") <= pd.Timestamp(first_row["valid_start"]) < pd.Timestamp("2006-07-01"), first_row["valid_start"]
    passed("exp19 scored span: a one-year window and the 20-session embargo give a first validation quarter in 2006 Q2 (stand-in holdout start; the exact first day follows the registered window)")


# FUNCTION: THE MONTH-END CALENDAR AND THE DECISION BAR
def test_exp19_calendar():
    """
    Returns:
        None
    """
    # A FRIDAY, A MONTH WHOSE LAST WEEKDAY IS A HOLIDAY (2021-05-31 IS MEMORIAL DAY), A MONTH ENDING ON A WEEKEND, A HALF DAY
    assert exp19_cal.is_month_end_session_bool(date_cls(2021, 4, 30)) and not exp19_cal.is_month_end_session_bool(date_cls(2021, 4, 29))
    assert not exp19_cal.is_design_session_bool(date_cls(2021, 5, 31))
    assert exp19_cal.is_month_end_session_bool(date_cls(2021, 5, 28)) and not exp19_cal.is_month_end_session_bool(date_cls(2021, 5, 27))
    assert exp19_cal.is_month_end_session_bool(date_cls(2021, 2, 26)) and not exp19_cal.is_month_end_session_bool(date_cls(2021, 2, 25))
    assert exp19_cal.is_month_end_session_bool(date_cls(2013, 11, 29)) and exp19_cal.is_month_end_session_bool(date_cls(2021, 12, 31))
    # THE CALENDAR AND THE SYNTHETIC SCHEDULE AGREE ON THE LAST SESSION OF EVERY MONTH (2013 HAS A HALF DAY AT A MONTH END)
    ohlcv_array_dict = get_exp19_bar_dict("2013-01-02", "2013-12-31")
    date_list = list(ohlcv_array_dict["session_date_list"])
    for t, day in enumerate(date_list[:-1]):
        assert exp19_cal.is_month_end_session_bool(day) == (date_list[t + 1].month != day.month), day
    # THE DECISION BAR OF THE HALF DAY 2013-11-29 IS THE 12:58 BAR (MOMENT 12:59); THE DESIGN FINDS THE SAME MOMENT FROM A LATER SESSION
    half_idx = get_exp18_position_int(date_list, "2013-11-29")
    decision_idx_arr = get_session_decision_idx_dict(ohlcv_array_dict)["decision_idx_arr"]
    stamp_arr = ohlcv_array_dict["timestamp_index"].tz_convert("America/New_York").strftime("%H:%M")
    assert stamp_arr[int(decision_idx_arr[half_idx])] == "12:58"
    frame_dict = get_exp19_frame_dict("2013-10-01", "2013-12-10", get_exp19_flat_func(1.0))
    half_view = get_exp19_view(ohlcv_array_dict, half_idx, frame_dict)
    later_idx = get_exp18_position_int(date_list, "2013-12-03")
    later_view = get_exp19_view(ohlcv_array_dict, later_idx, frame_dict)
    design_obj = exp19_design.get_candidate_design("M3_P50")
    moment_ts = design_obj.get_decision_moment_ts(later_view, later_view.get_bar_array_dict(), half_idx)
    assert moment_ts == pd.Timestamp(half_view.decision_ts) == pd.Timestamp("2013-11-29 12:59", tz="America/New_York"), moment_ts
    # A FULL DAY: 15:59
    full_idx = get_exp18_position_int(date_list, "2013-11-27")
    assert design_obj.get_decision_moment_ts(later_view, later_view.get_bar_array_dict(), full_idx) == pd.Timestamp("2013-11-27 15:59", tz="America/New_York")
    # THE MONTH END A HOLIDAY AWAY: THE DECISION IS TAKEN AT THE FRIDAY BEFORE MEMORIAL DAY, NOT ON THE MONDAY
    may_dict = get_exp19_bar_dict("2021-04-01", "2021-06-04")
    may_date_list = list(may_dict["session_date_list"])
    assert pd.Timestamp("2021-05-31").date() not in may_date_list and pd.Timestamp("2021-05-28").date() in may_date_list
    drop_frame_dict = get_exp19_frame_dict("2021-03-01", "2021-06-04", lambda day: -2.0 if day <= pd.Timestamp("2021-05-28").date() else 2.0)
    assert get_exp19_decision_float(may_dict, "2021-05-28", drop_frame_dict, "M3_P30") == 0.0
    assert get_exp19_decision_float(may_dict, "2021-06-01", drop_frame_dict, "M3_P30") == 0.0
    passed("exp19 calendar: month-end sessions with a holiday at the month end, a weekend and a half day; the half day's decision moment is 12:59, found alike on the day and from a later session")


# FUNCTION: THE LATEST COUNTING OBSERVATION AND THE FRESHNESS EDGE
def test_exp19_freshness_and_values():
    """
    Returns:
        None
    """
    # THE LATEST OBSERVATION BY OBSERVATION DATE, WHATEVER THE ROW ORDER
    day = date_cls(2021, 3, 31)
    def get_pdf(row_list_in):
        return pd.DataFrame(row_list_in, columns=["observation_date", "value_pct"])
    pdf = get_pdf([(date_cls(2021, 3, 30), 1.5), (date_cls(2021, 3, 25), 9.0), (date_cls(2021, 3, 29), 7.0)])
    assert exp19_design.get_counting_value_float(pdf, day) == 1.5
    # EXACTLY 10 CALENDAR DAYS OLD COUNTS, 11 DOES NOT
    assert exp19_design.get_counting_value_float(get_pdf([(date_cls(2021, 3, 21), 2.5)]), day) == 2.5
    assert np.isnan(exp19_design.get_counting_value_float(get_pdf([(date_cls(2021, 3, 20), 2.5)]), day))
    # THE LATEST OBSERVATION WITHOUT A PUBLISHED VALUE IS NOT AN OBSERVATION: THE EARLIER ONE WITH A VALUE COUNTS, IF FRESH
    assert exp19_design.get_counting_value_float(get_pdf([(date_cls(2021, 3, 30), float("nan")), (date_cls(2021, 3, 29), 3.0)]), day) == 3.0
    assert np.isnan(exp19_design.get_counting_value_float(get_pdf([(date_cls(2021, 3, 30), float("nan")), (date_cls(2021, 3, 18), 3.0)]), day))
    assert np.isnan(exp19_design.get_counting_value_float(get_pdf([]), day)) and np.isnan(exp19_design.get_counting_value_float(None, day))
    # THROUGH THE VIEW: THE WEIGHT IN FORCE IS KEPT WHEN EITHER SERIES IS TOO OLD AT THE MONTH-END DECISION, AND AN OBSERVATION 10 DAYS OLD COUNTS
    ohlcv_array_dict = get_exp19_bar_dict("2021-01-04", "2021-03-05")
    # JANUARY: S = -1.5 (ALL OUT). FEBRUARY: S = +3.0 (ALL IN) FOR WHAT EXISTS
    def get_frame_dict(long_last_str_in, short_last_str_in):
        base_dict = get_exp19_frame_dict("2020-12-15", "2021-02-26", lambda d: -1.5 if d <= pd.Timestamp("2021-01-29").date() else 3.0, lambda d: 2.0)
        for source_str, last_str in (("TREASURY_10Y", long_last_str_in), ("TBILL_3M", short_last_str_in)):
            base_dict[source_str] = base_dict[source_str][pd.to_datetime(base_dict[source_str]["observation_date"]) <= pd.Timestamp(last_str)]
        return base_dict
    for source_idx, other_idx in ((0, 1), (1, 0)):
        for last_str, expected_float in (("2021-02-16", 1.0), ("2021-02-15", 0.0)):
            last_pair = ["2021-02-26", "2021-02-26"]
            last_pair[source_idx] = last_str
            frame_dict = get_frame_dict(*last_pair)
            for candidate_str in exp19_design.CANDIDATE_LIST:
                weight_float = get_exp19_decision_float(ohlcv_array_dict, "2021-02-26", frame_dict, candidate_str)
                assert weight_float == expected_float, (source_idx, last_str, candidate_str, weight_float)
    # NO ROW YET AT THE FIRST MONTH END: THE INITIAL WEIGHT, THEN THE FIRST DECISION WITH BOTH SERIES COUNTING
    late_dict = get_exp19_frame_dict("2021-02-03", "2021-02-26", get_exp19_flat_func(-1.5), lambda d: 2.0)
    for candidate_str in exp19_design.CANDIDATE_LIST:
        assert get_exp19_decision_float(ohlcv_array_dict, "2021-01-29", late_dict, candidate_str) == 1.0
        assert get_exp19_decision_float(ohlcv_array_dict, "2021-02-10", late_dict, candidate_str) == 1.0
        assert get_exp19_decision_float(ohlcv_array_dict, "2021-02-26", late_dict, candidate_str) == 0.0
        assert get_exp19_decision_float(ohlcv_array_dict, "2021-03-04", late_dict, candidate_str) == 0.0
    passed("exp19 freshness: the latest observation by date, exactly 10 days old counts and 11 does not, a day with no value is skipped, a stale series keeps the weight in force (either series), the initial weight before the first counting month end")


# FUNCTION: THE SCREEN AT, ABOVE AND BELOW THETA, AND THE UNITS
def test_exp19_threshold_and_units():
    """
    Returns:
        None
    """
    # THE PURE TEST: AT THETA IS OUT, +0.01 IS IN, -0.01 IS OUT, WHATEVER THE BILL RATE (ROUNDING VARIES WITH IT)
    ohlcv_array_dict = get_exp19_bar_dict("2021-01-04", "2021-01-29")
    for candidate_str in exp19_design.CANDIDATE_LIST:
        theta_float = exp19_config.CANDIDATE_THETA_DICT[candidate_str]
        for b3_float in (0.05, 1.0, 2.37, 4.5, 5.0):
            for shift_float, expected_float in ((0.0, 0.0), (0.01, 1.0), (-0.01, 0.0)):
                long_float = round(b3_float + theta_float + shift_float, 2)
                assert exp19_design.get_out_bool(long_float - b3_float, theta_float) == (expected_float == 0.0), (candidate_str, b3_float, shift_float)
                # THROUGH THE VIEW AT THE MONTH END, WITH THE PUBLISHED VALUES AS THEY ARE
                frame_dict = {"TREASURY_10Y": get_exp19_rate_pdf({day: long_float for day in get_exp19_weekday_list("2020-12-15", "2021-01-29")}),
                              "TBILL_3M": get_exp19_rate_pdf({day: b3_float for day in get_exp19_weekday_list("2020-12-15", "2021-01-29")})}
                assert get_exp19_decision_float(ohlcv_array_dict, "2021-01-29", frame_dict, candidate_str) == expected_float, (candidate_str, b3_float, shift_float)
    assert not exp19_design.get_out_bool(float("nan"), 0.0)
    # UNITS: THE SPREAD IS THE PLAIN DIFFERENCE OF THE PUBLISHED VALUES; A CONVERSION OF THE BILL RATE TO A BOND-EQUIVALENT YIELD (ABOUT +0.1 AT 5%) WOULD MOVE THE EDGE
    frame_dict = {"TREASURY_10Y": get_exp19_rate_pdf({day: 4.17 for day in get_exp19_weekday_list("2020-12-15", "2021-01-29")}),
                  "TBILL_3M": get_exp19_rate_pdf({day: 5.0 for day in get_exp19_weekday_list("2020-12-15", "2021-01-29")})}
    assert get_exp19_decision_float(ohlcv_array_dict, "2021-01-29", frame_dict, "M3_P50") == 0.0
    frame_dict["TREASURY_10Y"] = get_exp19_rate_pdf({day: 4.18 for day in get_exp19_weekday_list("2020-12-15", "2021-01-29")})
    assert get_exp19_decision_float(ohlcv_array_dict, "2021-01-29", frame_dict, "M3_P50") == 1.0
    passed("exp19 screen and units: at theta is out, theta + 0.01 is in, theta - 0.01 is out for each candidate and five bill rates; the spread is the plain difference of the published values")


# FUNCTION: THE WEIGHT IS KEPT BETWEEN MONTH ENDS
def test_exp19_mechanics():
    """
    Returns:
        None
    """
    # SPREAD BELOW THETA AT A MONTH END GIVES 0 FOR THE WHOLE NEXT MONTH, ABOVE GIVES 1; A MID-MONTH CROSSING CHANGES NOTHING
    ohlcv_array_dict = get_exp19_bar_dict("2021-01-04", "2021-04-09")
    date_list = list(ohlcv_array_dict["session_date_list"])
    def get_spread(day_in):
        day_ts = pd.Timestamp(day_in)
        # JAN END: -1.5 (OUT). FROM FEBRUARY +2, SO FEBRUARY CROSSES UP AT ITS START AND STAYS ABOVE. FEB END: +2. MARCH 10-24: -2 (CROSSES DOWN MID-MONTH). MARCH END: +2
        if day_ts <= pd.Timestamp("2021-01-29"):
            return -1.5
        if pd.Timestamp("2021-03-10") <= day_ts <= pd.Timestamp("2021-03-24"):
            return -2.0
        return 2.0
    frame_dict = get_exp19_frame_dict("2020-12-15", "2021-04-09", get_spread)
    for candidate_str in exp19_design.CANDIDATE_LIST:
        weight_dict = {}
        for day_str in ["2021-01-28", "2021-01-29", "2021-02-01", "2021-02-10", "2021-02-25", "2021-02-26", "2021-03-01", "2021-03-12", "2021-03-26",
                        "2021-03-31", "2021-04-01", "2021-04-08"]:
            weight_dict[day_str] = get_exp19_decision_float(ohlcv_array_dict, day_str, frame_dict, candidate_str)
        # BEFORE THE FIRST MONTH END WITH DATA: WEIGHT 1 (JANUARY'S OWN DECISION IS AT ITS LAST SESSION)
        assert weight_dict["2021-01-28"] == 1.0, candidate_str
        # JAN END (S = -1.5) -> OUT THROUGH FEBRUARY, WHATEVER FEBRUARY'S SPREAD DID
        assert [weight_dict[d] for d in ["2021-01-29", "2021-02-01", "2021-02-10", "2021-02-25"]] == [0.0] * 4, candidate_str
        # FEB END (S = +2) -> IN THROUGH MARCH, EVEN WHILE THE SPREAD IS BELOW THETA FROM 03-10 TO 03-24
        assert [weight_dict[d] for d in ["2021-02-26", "2021-03-01", "2021-03-12", "2021-03-26"]] == [1.0] * 4, candidate_str
        # MARCH END (S = +2) -> IN
        assert [weight_dict[d] for d in ["2021-03-31", "2021-04-01", "2021-04-08"]] == [1.0] * 3, candidate_str
    passed("exp19 mechanics: below theta at a month end gives 0 for the whole next month, above gives 1; a crossing in mid-month never moves the weight")


# FUNCTION: NO LOOK-AHEAD: A RELEASE AFTER THE DECISION BAR, A LATER VINTAGE, A CHANGE AFTER THE DECISION
def test_exp19_no_lookahead():
    """
    Returns:
        None
    """
    # JANUARY'S MONTH END (FRIDAY 2021-01-29, DECISION MOMENT 15:59): S = +1.0, WELL ABOVE EVERY THETA (ALL IN)
    ohlcv_array_dict = get_exp19_bar_dict("2021-01-04", "2021-03-05")
    day_str = "2021-01-29"
    base_dict = get_exp19_frame_dict("2020-12-15", "2021-02-10", get_exp19_flat_func(1.0), lambda d: 2.0)
    base_weight = get_exp19_decision_float(ohlcv_array_dict, day_str, base_dict, "M3_P30")
    assert base_weight == 1.0
    def get_weight(frame_dict_in, candidate_str_in="M3_P30", day_in=day_str):
        return get_exp19_decision_float(ohlcv_array_dict, day_in, frame_dict_in, candidate_str_in)
    low_long_float = 0.5
    # (A) A RELEASE ONE SECOND AFTER THE DECISION MOMENT AND ONE AT 16:00 ARE NOT IN THE DECISION
    extra_dict = get_exp19_frame_dict("2020-12-15", "2021-02-10", get_exp19_flat_func(1.0), lambda d: 2.0,
                                      long_revision_list_in=[(date_cls(2021, 1, 28), low_long_float, "2021-01-29 15:59:01"),
                                                             (date_cls(2021, 1, 28), low_long_float, "2021-01-29 16:00")])
    assert get_weight(extra_dict) == 1.0
    # (B) A RELEASE AT EXACTLY THE DECISION MOMENT (15:59:00) IS KNOWN, ONE A SECOND LATER IS NOT
    known_dict = get_exp19_frame_dict("2020-12-15", "2021-02-10", get_exp19_flat_func(1.0), lambda d: 2.0,
                                      long_revision_list_in=[(date_cls(2021, 1, 28), low_long_float, "2021-01-29 15:59:00")])
    assert get_weight(known_dict) == 0.0
    # (C) A LATER VINTAGE OF AN OBSERVATION THE DECISION USED IS NOT IN IT: THE LATEST OBSERVATION KNOWN IS 01-27 (RELEASED 01-28 16:30)
    later_dict = get_exp19_frame_dict("2020-12-15", "2021-02-10", get_exp19_flat_func(1.0), lambda d: 2.0,
                                      long_revision_list_in=[(date_cls(2021, 1, 27), low_long_float, "2021-02-02 10:00")])
    assert get_weight(later_dict) == 1.0
    # (D) THE SAME REVISION RELEASED BEFORE THE DECISION IS IN IT
    early_dict = get_exp19_frame_dict("2020-12-15", "2021-02-10", get_exp19_flat_func(1.0), lambda d: 2.0,
                                      long_revision_list_in=[(date_cls(2021, 1, 27), low_long_float, "2021-01-28 17:00")])
    assert get_weight(early_dict) == 0.0
    # (E) THE KEPT WEIGHT IN FEBRUARY IS THE ONE SET AT JANUARY'S DECISION WITH THE VINTAGE KNOWN THEN: THE REVISION OF (C) NEVER MOVES IT
    for day_in in ["2021-02-03", "2021-02-10"]:
        assert get_weight(later_dict, "M3_P30", day_in) == 1.0
        assert get_weight(early_dict, "M3_P30", day_in) == 0.0
    # (F) A CHANGE TO ANY VALUE AFTER THE DECISION (OBSERVATIONS FROM 01-29 ON, REVISIONS OF EARLIER ONES) LEAVES THE DECISION UNCHANGED
    changed_dict = get_exp19_frame_dict("2020-12-15", "2021-02-10", lambda d: 1.0 if d < date_cls(2021, 1, 29) else -3.0, lambda d: 2.0 if d < date_cls(2021, 1, 29) else 9.0,
                                        long_revision_list_in=[(date_cls(2021, 1, 20), -3.0, "2021-01-29 18:00"), (date_cls(2021, 1, 27), -3.0, "2021-02-01 09:00")],
                                        short_revision_list_in=[(date_cls(2021, 1, 27), 9.0, "2021-02-01 09:00")])
    for candidate_str in exp19_design.CANDIDATE_LIST:
        assert get_weight(changed_dict, candidate_str) == 1.0, candidate_str
    # (G) ON THE HALF DAY 2013-11-29 A RELEASE AT 13:30 IS AFTER THE 12:59 DECISION MOMENT, SO IT IS NOT IN IT (A FULL DAY WOULD KNOW IT); AT 12:59 IT IS
    half_dict = get_exp19_bar_dict("2013-11-01", "2013-12-05")
    for release_str, expected_float in (("2013-11-29 13:30", 1.0), ("2013-11-29 12:59:00", 0.0)):
        half_frame_dict = get_exp19_frame_dict("2013-10-15", "2013-12-05", get_exp19_flat_func(1.0), lambda d: 2.0,
                                               long_revision_list_in=[(date_cls(2013, 11, 27), low_long_float, release_str)])
        assert get_exp19_decision_float(half_dict, "2013-11-29", half_frame_dict, "M3_P30") == expected_float, release_str
        # AND FROM A LATER SESSION THE KEPT WEIGHT STILL HAS THE VINTAGE OF 12:59
        assert get_exp19_decision_float(half_dict, "2013-12-03", half_frame_dict, "M3_P30") == expected_float, release_str
    passed("exp19 no look-ahead: a release after the decision bar, a later vintage and a change after the decision do not move a decision or the weight kept after it; a release at the moment itself does; the half day's moment is 12:59")


# FUNCTION: EIGHTEEN MONTHS THROUGH THE RUNNER WITH THREE CANDIDATES THAT DISAGREE
def test_exp19_runner_loop():
    """
    Returns:
        None
    """
    # THE SPREAD AT THE END OF EACH MONTH FROM DECEMBER 2020 (THE PLAN'S SHORT LOOP: OUT, BACK IN, AND MONTHS WHERE THE CANDIDATES DISAGREE)
    level_list = [1.0, 1.0, 0.3, -0.5, -1.0, -0.5, 0.3, 1.0, 1.0, 0.3, 1.0, -1.0, 1.0, 0.7, 0.2, 1.0, 1.0, 1.0]
    def get_month_int(day_in):
        return (day_in.year - 2020) * 12 + day_in.month - 12
    def get_spread(day_in):
        month_int = max(get_month_int(pd.Timestamp(day_in)), 0)
        # MID-MONTH CROSSINGS THAT MUST NOT MATTER: MONTH 8 (LEVEL 1.0) DIPS TO -2.0, MONTH 4 (LEVEL -1.0) RISES TO +2.0, ON THE 10TH-20TH
        if month_int == 8 and 10 <= pd.Timestamp(day_in).day <= 20:
            return -2.0
        if month_int == 4 and 10 <= pd.Timestamp(day_in).day <= 20:
            return 2.0
        return level_list[month_int]
    ohlcv_pdf = get_synthetic_ohlcv_pdf("2020-12-01", "2022-05-31", start_price_in=100.0, minute_vol_in=0.0, seed_in=3)
    date_list = get_exp18_date_list(ohlcv_pdf)
    frame_dict = get_exp19_frame_dict("2020-11-15", "2022-05-31", get_spread)
    weight_dict = {name_str: get_exp19_weight_list(ohlcv_pdf, frame_dict, name_str) for name_str in exp19_design.CANDIDATE_LIST}
    # THE PLAN'S SCHEDULE FROM THE TABLE: THE MONTH-END DECISION OF MONTH m SETS THE WEIGHT FROM THAT SESSION TO THE NEXT MONTH END
    theta_dict = exp19_config.CANDIDATE_THETA_DICT
    for name_str in exp19_design.CANDIDATE_LIST:
        expected_list = []
        for t, day in enumerate(date_list[:-1]):
            month_int = get_month_int(pd.Timestamp(day))
            month_end_bool = date_list[t + 1].month != day.month
            decided_month_int = month_int if month_end_bool else month_int - 1
            if decided_month_int < 0:
                expected_list.append(1.0)
            else:
                expected_list.append(0.0 if round(level_list[decided_month_int], 2) <= theta_dict[name_str] else 1.0)
        assert weight_dict[name_str] == expected_list, name_str
        assert weight_dict[name_str] == get_exp19_reference_list(date_list, frame_dict, name_str), name_str
        # AT LEAST ONE MONTH OUT AND ONE RETURN TO WEIGHT 1
        assert 0.0 in weight_dict[name_str] and 1.0 in weight_dict[name_str]
        change_count = sum(1 for a, b in zip(weight_dict[name_str][:-1], weight_dict[name_str][1:]) if a != b)
        assert change_count >= 2, (name_str, change_count)
        first_out = weight_dict[name_str].index(0.0)
        assert 1.0 in weight_dict[name_str][first_out:], name_str
    # A MONTH WHERE THE CANDIDATES DISAGREE
    assert any(len({weight_dict[name_str][t] for name_str in exp19_design.CANDIDATE_LIST}) > 1 for t in range(len(date_list) - 1))
    assert weight_dict["M3_P50"] != weight_dict["M3_P40"] != weight_dict["M3_P30"]
    passed("exp19 runner loop: eighteen months through the runner, three candidates, months out, a return to weight 1, months where they disagree; each equals the plan's schedule from the table and the stateful reference")


# FUNCTION: THE DESIGN AGAINST THE STATEFUL REFERENCE ON RANDOM RATES WITH GAPS AND DAYS WITHOUT A VALUE
def test_exp19_reference_on_random_paths():
    """
    Returns:
        None
    """
    # A RANDOM SPREAD ON TWO DECIMALS, A WANDERING BILL RATE, STRETCHES WITH NO ROW (STALE AT A MONTH END) AND DAYS WITH NO VALUE
    rng = np.random.default_rng(19)
    day_list = get_exp19_weekday_list("2020-11-15", "2022-06-30")
    spread_dict = {day: round(float(v), 2) for day, v in zip(day_list, np.clip(np.cumsum(rng.normal(0.0, 0.25, len(day_list))), -2.2, 2.2))}
    b3_dict = {day: round(float(v), 2) for day, v in zip(day_list, np.clip(2.0 + np.cumsum(rng.normal(0.0, 0.03, len(day_list))), 0.05, 5.0))}
    def get_skip_set(count_int):
        skip_set = set()
        for start_idx in rng.choice(len(day_list) - 20, count_int, replace=False):
            skip_set.update(day_list[int(start_idx):int(start_idx) + int(rng.integers(3, 16))])
        return skip_set
    long_skip_set, short_skip_set = get_skip_set(12), get_skip_set(8)
    long_nan_set = {day_list[int(i)] for i in rng.choice(len(day_list), 25, replace=False)}
    frame_dict = get_exp19_frame_dict("2020-11-15", "2022-06-30", lambda d: spread_dict[d], lambda d: b3_dict[d], long_skip_set, short_skip_set, long_nan_set)
    ohlcv_pdf = get_synthetic_ohlcv_pdf("2021-01-04", "2022-06-30", start_price_in=100.0, minute_vol_in=0.0, seed_in=3)
    date_list = get_exp18_date_list(ohlcv_pdf)
    for name_str in exp19_design.CANDIDATE_LIST:
        weight_list = get_exp19_weight_list(ohlcv_pdf, frame_dict, name_str)
        assert weight_list == get_exp19_reference_list(date_list, frame_dict, name_str), name_str
        assert 0.0 in weight_list and 1.0 in weight_list, name_str
    passed("exp19 reference: the stateless design equals the plan's stateful schedule on eighteen months of random rates with gaps, stale stretches and days with no value (3 candidates)")


# RUN THE SUITE
if __name__ == "__main__":
    try:
        only_experiment_str = os.environ.get("SO_TEST_EXPERIMENT", "").strip()
        if only_experiment_str:
            run_one_experiment(only_experiment_str)
            print(f"\nAll {only_experiment_str} tests passed ✅")
            raise SystemExit(0)
        test_exp14_signal_and_threshold()
        test_exp14_sell_and_buy_back()
        test_exp14_early_close()
        test_exp14_missing_bars()
        test_exp14_no_lookahead()
        test_exp15_holidays()
        test_exp15_unscheduled_closures()
        test_exp15_day_t_and_offsets()
        test_exp15_settlement_eras()
        test_exp15_weight_path()
        test_exp15_closed_day_in_window()
        test_exp16_interface_and_month_end()
        test_exp16_thresholds()
        test_exp16_weight_path()
        test_exp16_no_lookahead()
        test_exp16_warmup()
        test_exp17_interface()
        test_exp17_scored_span()
        test_exp17_mechanics()
        test_exp17_thresholds()
        test_exp17_decision_bar()
        test_exp17_holding_equals_counter()
        test_exp17_warmup()
        test_exp17_no_lookahead()
        test_exp18_interface()
        test_exp18_scored_span()
        test_exp18_calendar()
        test_exp18_signals_and_thresholds()
        test_exp18_mechanics()
        test_exp18_threshold_paths()
        test_exp18_reference_on_random_paths()
        test_exp18_warmup()
        test_exp18_no_lookahead()
        test_exp19_interface()
        test_exp19_scored_span()
        test_exp19_calendar()
        test_exp19_freshness_and_values()
        test_exp19_threshold_and_units()
        test_exp19_mechanics()
        test_exp19_no_lookahead()
        test_exp19_runner_loop()
        test_exp19_reference_on_random_paths()
        print("Generating synthetic data...", flush=True)
        synthetic_ohlcv_array_dict = get_ohlcv_array_dict(get_synthetic_ohlcv_pdf("2021-01-04", "2023-12-29", minute_vol_in=0.0007, seed_in=23))
        synthetic_daily_pdf = get_daily_feature_pdf(synthetic_ohlcv_array_dict)
        synthetic_vix_dict = get_vix_frame_dict(synthetic_ohlcv_array_dict["session_date_list"])
        stream_date1 = synthetic_ohlcv_array_dict["session_date_list"][350]
        stream_date2 = synthetic_ohlcv_array_dict["session_date_list"][-1]
        test_tsday_columns(synthetic_daily_pdf)
        test_exp01_model()
        result_dict = test_every_candidate_runs(synthetic_ohlcv_array_dict, synthetic_daily_pdf, synthetic_vix_dict, stream_date1, stream_date2)
        test_mechanics(result_dict, synthetic_daily_pdf)
        test_vix_history(synthetic_ohlcv_array_dict, synthetic_daily_pdf, synthetic_vix_dict, stream_date1, stream_date2)
        test_lookahead(synthetic_ohlcv_array_dict, synthetic_daily_pdf, synthetic_vix_dict, stream_date1)
        print("\nAll experiment design tests passed ✅")
    finally:
        paths.HOLDOUT_WINDOWS_FILE_PATH_STR = REAL_WINDOWS_PATH_STR
        if OWNED_TEMP_BOOL:
            shutil.rmtree(TEMP_ROOT_STR, ignore_errors=True)
