"""
Workspace Tests: runner baselines, verdict, report, manifest (infrastructure 4b-1b)

Run from the workspace root:   python tests/test_runner_verdict.py   (or python tests/run_all_tests.py)
(Plain asserts, no test framework required.)

Synthetic data only. The data root is a temporary folder. records/holdout_windows.csv is not written.
SO_HOLDOUT_PATH and SO_HOLDOUT_EVALUATION_TOKEN are not set. No real-data run.
"""

import json
import re
import os
import sys
import tempfile
import shutil
import numpy as np
import pandas as pd

# FORCE UTF-8 SO THE PASS MARK PRINTS ON A WINDOWS CONSOLE
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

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
    TEMP_ROOT_STR = tempfile.mkdtemp(prefix="so_runner_verdict_")
    os.environ["SO_DATA_PATH"] = TEMP_ROOT_STR
    OWNED_TEMP_BOOL = True
os.environ.pop("SO_HOLDOUT_PATH", None)
os.environ.pop("SO_HOLDOUT_EVALUATION_TOKEN", None)
os.environ.pop("SO_QUARANTINE_PATH", None)
# THE DATA ROOT MUST BE INSIDE A TEMPORARY FOLDER
from temporary_data_root import assert_temporary_data_root
assert_temporary_data_root()
# IMPORT THE SHARED MODULES
from so import config, paths
from so.core.evaluation import get_success_criteria_dict, get_rolling_month_window_pdf
from so.core.trade_execution import get_ohlcv_array_dict
from so.runner import (run_development_dict, check_clean_tree, CLEAN_TREE_MESSAGE_STR, get_code_hash_str,
                       get_guarded_code_folder_list, get_runner_baseline_dict, get_random_timing_weight_arr,
                       get_random_timing_seed_list, run_weight_path_dict, get_runner_verdict_dict,
                       get_return_verdict_dict, get_consistency_verdict_dict, get_baseline_verdict_dict,
                       LOOK_AHEAD_PENDING_STR, LOOK_AHEAD_PASS_STR, LOOK_AHEAD_FAIL_STR, VERDICT_PASS_STR,
                       VERDICT_FAIL_STR, MANIFEST_FILE_STR, LOOKAHEAD_FILE_STR)
from so.runner.checkpoint import get_run_folder_str
from so.runner.baselines import (get_filled_target_weight_arr, get_leading_filled_weight_arr, get_unique_weight_list,
                                 get_weight_time_dict, get_base_weight_float, get_non_base_spell_list,
                                 get_weight_equal_bool, get_random_timing_draw_return_float)
from so.runner.verdict import REPORT_JSON_FILE_STR, REPORT_MD_FILE_STR
from synthetic_data import get_synthetic_ohlcv_pdf
import runner_candidate_design as cand_design

# KEEP THE REAL REGISTRY PATH AND POINT THIS SUITE AT A TEMPORARY FILE
REAL_WINDOWS_PATH_STR = paths.HOLDOUT_WINDOWS_FILE_PATH_STR
REGISTRY_PATH_STR = os.path.join(TEMP_ROOT_STR, "holdout_windows.csv")
paths.HOLDOUT_WINDOWS_FILE_PATH_STR = REGISTRY_PATH_STR


# FUNCTION: RUNS OF THE FILLED TARGET-WEIGHT PATH (MOVED FROM so/runner/baselines.py, M7-02)
def get_weight_run_list(target_weight_arr_in):
    """
    Consecutive sessions at the same weight (within NUMERIC_TOLERANCE) are one run.

    Args:
        target_weight_arr_in (array-like): One target per window session

    Returns:
        list[tuple[float, int]]: (weight, length) in path order
    """
    # EMPTY PATHS HAVE NO RUNS
    filled_arr = get_filled_target_weight_arr(target_weight_arr_in)
    if len(filled_arr) == 0:
        return []
    run_list = []
    current_weight = float(filled_arr[0])
    length_int = 1
    for weight in filled_arr[1:]:
        if abs(float(weight) - current_weight) <= float(config.NUMERIC_TOLERANCE):
            length_int += 1
        else:
            run_list.append((current_weight, length_int))
            current_weight = float(weight)
            length_int = 1
    run_list.append((current_weight, length_int))
    return run_list


# FUNCTION: BASE-WEIGHT GAP LENGTHS OF A PLACED PATH (MOVED FROM so/runner/baselines.py, M7-02)
def get_base_gap_list(target_weight_arr_in, base_weight_in=None):
    """
    First and last gaps may be 0. Middle gaps are the base-weight runs between spells.

    Args:
        target_weight_arr_in (array-like): One target per window session
        base_weight_in (float | None): Base weight (None = get_base_weight_float)

    Returns:
        list[int]: spell_count + 1 gap lengths
    """
    # ONE GAP BEFORE EACH SPELL, THEN THE TRAILING GAP
    filled_arr = get_filled_target_weight_arr(target_weight_arr_in)
    if len(filled_arr) == 0:
        return []
    base_weight = float(get_base_weight_float(filled_arr) if base_weight_in is None else base_weight_in)
    spell_list, _base_count = get_non_base_spell_list(filled_arr, base_weight)
    if len(spell_list) == 0:
        return [int(len(filled_arr))]
    gap_list = []
    idx = 0
    session_count = int(len(filled_arr))
    for _spell in spell_list:
        gap_int = 0
        while idx < session_count and get_weight_equal_bool(filled_arr[idx], base_weight):
            gap_int += 1
            idx += 1
        gap_list.append(int(gap_int))
        while idx < session_count and not get_weight_equal_bool(filled_arr[idx], base_weight):
            idx += 1
    gap_int = 0
    while idx < session_count and get_weight_equal_bool(filled_arr[idx], base_weight):
        gap_int += 1
        idx += 1
    gap_list.append(int(gap_int))
    return gap_list


# FUNCTION: PRINT A PASSED TEST
def passed(name_str_in):
    """
    Prints the passing line for one test.

    Args:
        name_str_in (str): What was checked

    Returns:
        None
    """
    # PRINT THE CHECK
    print(f"✅ {name_str_in}")


# FUNCTION: ONE SESSION PER MONTH WITH A CONSTANT DAILY RETURN
def get_month_return_pdf(start_str_in, return_list_in):
    """
    Args:
        start_str_in (str): First month start
        return_list_in (list[float]): One return per month

    Returns:
        pd.DataFrame: date, daily_return
    """
    # THE FIRST CALENDAR DAY OF EACH MONTH
    date_index = pd.date_range(start_str_in, periods=len(return_list_in), freq="MS")
    return pd.DataFrame({"date": list(date_index.date), "daily_return": [float(value) for value in return_list_in]})


# FUNCTION: A BASELINE DICT THE VERDICT CAN BEAT OR LOSE TO
def get_hand_baseline_dict(constant_return_in, random_return_in, draw_count_int_in=100):
    """
    Args:
        constant_return_in (float): Constant-exposure total return
        random_return_in (float): Each random draw's total return
        draw_count_int_in (int): How many identical draws

    Returns:
        dict: Fields get_baseline_verdict_dict reads
    """
    # FIXED SEEDS ARE RECORDED BUT NOT USED
    return {"constant_exposure_total_return": float(constant_return_in), "constant_exposure_weight": 0.5,
            "random_timing_return_list": [float(random_return_in)] * int(draw_count_int_in),
            "random_timing_seed_list": get_random_timing_seed_list(draw_count_int_in),
            "random_timing_switch_count": 2, "buy_hold_total_return": 0.0}


# FUNCTION: THREE INJECTED PERIODS ON A SHORT SYNTHETIC SPAN
def get_injected_period_pdf(session_date_list_in):
    """
    Args:
        session_date_list_in (list): Session dates (at least 12)

    Returns:
        pd.DataFrame: period_id, period_start, period_end, session_count, valid_start, valid_end
    """
    # THE SAME SPLIT AS test_runner_candidates
    session_date_list = [pd.Timestamp(session_date).date() for session_date in session_date_list_in]
    assert len(session_date_list) >= 12
    bound_list = [(0, 3), (4, 7), (8, len(session_date_list) - 1)]
    row_dict_list = []
    for period_id, (start_idx, end_idx) in enumerate(bound_list):
        start_date, end_date = session_date_list[start_idx], session_date_list[end_idx]
        row_dict_list.append({"period_id": period_id, "period_start": start_date, "period_end": end_date,
                              "session_count": int(end_idx - start_idx + 1), "valid_start": start_date, "valid_end": end_date})
    return pd.DataFrame(row_dict_list)


# FUNCTION: A TRIAL-LOG PATH INSIDE THE TEMPORARY DATA ROOT
def get_test_trial_log_path_str(file_name_str_in):
    """
    Args:
        file_name_str_in (str): File name

    Returns:
        str: CSV path
    """
    # THE FOLDER IS CREATED HERE
    folder_str = os.path.join(paths.LOCAL_EXPERIMENTZONE_PATH_STR, "runner_verdict_test")
    os.makedirs(folder_str, exist_ok=True)
    return os.path.join(folder_str, file_name_str_in)


# FUNCTION: EACH RETURN PART PASSES AND FAILS, INCLUDING THE 90-100% BAND
def test_return_verdict_parts():
    """
    Strictly above buy-and-hold passes (2026-11-14: "beats buy-and-hold"); equal does not. The comparable band never
    passes; its flag comparable_with_secondary_bool reports a smaller drawdown or a higher Sharpe. Below 90% fails.

    Returns:
        None
    """
    # CONSTANT POSITIVE BUY-AND-HOLD
    buy_hold_pdf = pd.DataFrame({"date": pd.bdate_range("2010-01-04", periods=20).date,
                                 "daily_return": np.full(20, 0.001)})
    same_pdf = buy_hold_pdf.copy()
    same_success_dict = get_success_criteria_dict(same_pdf, buy_hold_pdf)
    same_dict = get_return_verdict_dict(same_success_dict)
    assert not same_dict["pass_bool"] and same_dict["reason_str"] == "comparable_without_secondary"
    better_pdf = buy_hold_pdf.assign(daily_return=0.002)
    better_dict = get_return_verdict_dict(get_success_criteria_dict(better_pdf, buy_hold_pdf))
    assert better_dict["pass_bool"] and better_dict["reason_str"] == "total_return_above_buy_hold"
    # BELOW 90%: HALF THE DAILY RETURN
    below_pdf = buy_hold_pdf.assign(daily_return=0.0004)
    below_success_dict = get_success_criteria_dict(below_pdf, buy_hold_pdf)
    below_dict = get_return_verdict_dict(below_success_dict)
    assert not below_dict["pass_bool"] and below_dict["reason_str"] == "below_comparable"
    assert below_success_dict["strategy_total_return"] < 0.9 * below_success_dict["buy_hold_total_return"]
    # 90-100% BAND, ZERO VOLATILITY: NO SECONDARY WIN
    band_pdf = buy_hold_pdf.assign(daily_return=0.00095)
    band_success_dict = get_success_criteria_dict(band_pdf, buy_hold_pdf)
    band_dict = get_return_verdict_dict(band_success_dict)
    assert band_success_dict["comparable_return"] and band_success_dict["strategy_total_return"] < band_success_dict["buy_hold_total_return"]
    assert not band_dict["pass_bool"] and band_dict["reason_str"] == "comparable_without_secondary"
    assert not band_dict["comparable_with_secondary_bool"]
    # 90-100% BAND WITH A SMALLER DRAWDOWN (ALWAYS-UP VS AN OSCILLATING BUY-AND-HOLD)
    osc_pdf = pd.DataFrame({"date": pd.bdate_range("2010-01-04", periods=20).date,
                            "daily_return": np.array([0.04, -0.02] * 10, dtype=float)})
    flat_pdf = osc_pdf.assign(daily_return=np.full(20, 0.009))
    scaled_success_dict = get_success_criteria_dict(flat_pdf, osc_pdf)
    scaled_dict = get_return_verdict_dict(scaled_success_dict)
    assert scaled_success_dict["comparable_return"] and scaled_success_dict["strategy_total_return"] < scaled_success_dict["buy_hold_total_return"]
    assert scaled_success_dict["secondary_drawdown"] and not scaled_dict["pass_bool"]
    assert scaled_dict["reason_str"] == "comparable_with_secondary" and scaled_dict["comparable_with_secondary_bool"]
    # 90-100% BAND WITH A HIGHER SHARPE (LOWER VOLATILITY, STILL SOME MOVEMENT)
    low_vol_pdf = osc_pdf.assign(daily_return=np.array([0.012, 0.006] * 10, dtype=float))
    sharpe_success_dict = get_success_criteria_dict(low_vol_pdf, osc_pdf)
    sharpe_dict = get_return_verdict_dict(sharpe_success_dict)
    assert sharpe_success_dict["comparable_return"] and sharpe_success_dict["strategy_total_return"] < sharpe_success_dict["buy_hold_total_return"]
    assert sharpe_success_dict["secondary_sharpe"] and not sharpe_dict["pass_bool"]
    assert sharpe_dict["comparable_with_secondary_bool"]
    passed("return part: strictly above buy-and-hold passes; equal and the 90-100% band fail; the band flag is reported")


# FUNCTION: CONSISTENCY PASSES AT 60% AND FAILS BELOW
def test_consistency_verdict_parts():
    """
    16 months, 5 rolling 12-month windows. Three windows ahead is 60% (pass). One window ahead is 20% (fail).
    Zero windows fail.

    Returns:
        None
    """
    # BUY-AND-HOLD FLAT; STRATEGY GETS A +10% MONTH IN THE FIRST THREE MONTHS
    buy_hold_pdf = get_month_return_pdf("2010-01-01", [0.0] * 16)
    pass_pdf = get_month_return_pdf("2010-01-01", [0.10, 0.10, 0.10] + [0.0] * 13)
    # THE OLD RULE (NO TIE BAND): 3 OF 5 AHEAD PASSES, 1 OF 5 FAILS
    pass_dict = get_consistency_verdict_dict(pass_pdf, buy_hold_pdf, tie_tolerance_in=-1.0, min_decisive_in=1)
    assert pass_dict["window_count"] == 5 and pass_dict["ahead_count"] == 3
    assert np.isclose(pass_dict["ahead_share"], 0.6) and pass_dict["pass_bool"]
    fail_pdf = get_month_return_pdf("2010-01-01", [0.10] + [0.0] * 15)
    fail_dict = get_consistency_verdict_dict(fail_pdf, buy_hold_pdf, tie_tolerance_in=-1.0, min_decisive_in=1)
    assert fail_dict["window_count"] == 5 and fail_dict["ahead_count"] == 1
    assert not fail_dict["pass_bool"]
    # THE TIE BAND (AUDIT S1): THE TWO WINDOWS WITH ZERO EXCESS ARE TIES, SO 3 OF 3 DECISIVE ARE AHEAD
    tie_dict = get_consistency_verdict_dict(pass_pdf, buy_hold_pdf, min_decisive_in=1)
    assert tie_dict["tie_count"] == 2 and tie_dict["decisive_count"] == 3 and np.isclose(tie_dict["ahead_share"], 1.0)
    assert tie_dict["pass_bool"]
    # A RARE-EXIT DESIGN: AHEAD ONLY IN THE WINDOWS WITH ITS ONE EXIT, IDENTICAL ELSEWHERE, IS NO LONGER PUNISHED
    rare_pdf = get_month_return_pdf("2010-01-01", [0.0] * 6 + [0.05] + [0.0] * 33)
    flat_pdf = get_month_return_pdf("2010-01-01", [0.0] * 40)
    old_rare_dict = get_consistency_verdict_dict(rare_pdf, flat_pdf, tie_tolerance_in=-1.0, min_decisive_in=1)
    assert not old_rare_dict["pass_bool"]
    rare_dict = get_consistency_verdict_dict(rare_pdf, flat_pdf, min_decisive_in=1)
    assert rare_dict["decisive_count"] == 7 and rare_dict["ahead_count"] == 7 and rare_dict["pass_bool"]
    # TOO FEW DECISIVE WINDOWS IS INSUFFICIENT EVIDENCE (THE DEFAULT MINIMUM IS 24)
    default_rare_dict = get_consistency_verdict_dict(rare_pdf, flat_pdf)
    assert default_rare_dict["min_decisive_count"] == 24 and not default_rare_dict["enough_decisive_bool"]
    assert not default_rare_dict["pass_bool"]
    short_pdf = get_month_return_pdf("2010-01-01", [0.01] * 3)
    short_dict = get_consistency_verdict_dict(short_pdf, get_month_return_pdf("2010-01-01", [0.0] * 3))
    assert short_dict["window_count"] == 0 and not short_dict["pass_bool"]
    window_pdf = get_rolling_month_window_pdf(pass_pdf, buy_hold_pdf, 12, 1)
    assert list(window_pdf["ahead_bool"]) == [True, True, True, False, False]
    passed("consistency: 60% of decisive windows, ties within +/-0.5 pp excluded, at least 24 decisive windows")


# FUNCTION: BASELINE VERDICT PASSES AND FAILS ON HAND-BUILT RETURNS
def test_baseline_verdict_parts():
    """
    Above the constant baseline and 95 of 100 random draws passes. Below the constant, or only 94 of 100, fails.

    Returns:
        None
    """
    # 96 OF 100 DRAWS BELOW THE PATH, CONSTANT BELOW THE PATH
    pass_baseline_dict = {"constant_exposure_total_return": 0.10, "constant_exposure_weight": 0.5,
                          "random_timing_return_list": [0.05] * 96 + [0.40] * 4, "random_timing_seed_list": list(range(100)),
                          "random_timing_switch_count": 2, "buy_hold_total_return": 0.12}
    pass_dict = get_baseline_verdict_dict(0.20, pass_baseline_dict)
    assert pass_dict["constant_pass_bool"] and pass_dict["random_pass_bool"] and pass_dict["pass_bool"]
    assert pass_dict["random_timing_beaten_count"] == 96
    constant_fail_dict = get_baseline_verdict_dict(0.20, {**pass_baseline_dict, "constant_exposure_total_return": 0.25})
    assert not constant_fail_dict["constant_pass_bool"] and not constant_fail_dict["pass_bool"]
    random_fail_dict = get_baseline_verdict_dict(0.20, {**pass_baseline_dict,
                                                       "random_timing_return_list": [0.05] * 94 + [0.40] * 6})
    assert random_fail_dict["random_timing_beaten_count"] == 94 and not random_fail_dict["random_pass_bool"]
    passed("baseline verdict passes and fails on constant exposure and the 95% random rule")


# FUNCTION: A PASS ONLY WHEN EVERY PART PASSES
def test_pass_needs_every_part():
    """
    A path that beats buy-and-hold, 60% of windows, the constant baseline and 95% of random draws is a pass
    only when look-ahead is pass. pending or a failed part is a fail.

    Returns:
        None
    """
    # 48 MONTHS AHEAD OF A FLAT BUY-AND-HOLD (37 DECISIVE WINDOWS), EASY BASELINES, ONE DESIGN TRIED (EMPTY RECORDS)
    strategy_pdf = get_month_return_pdf("2010-01-01", [0.012, 0.006] * 24)
    buy_hold_pdf = get_month_return_pdf("2010-01-01", [0.0] * 48)
    easy_baseline_dict = get_hand_baseline_dict(-0.5, -0.5, 100)
    empty_log_str = os.path.join(TEMP_ROOT_STR, "verdict_empty_trial_log.csv")

    def get_runner_verdict_dict(strategy_pdf_in, buy_hold_pdf_in, baseline_dict_in, status_str_in, log_str_in=None,
                                legacy_list_in=None):
        from so.runner.verdict import get_runner_verdict_dict as verdict_func
        return verdict_func(strategy_pdf_in, buy_hold_pdf_in, baseline_dict_in, status_str_in,
                            trial_log_path_str_in=log_str_in or empty_log_str, legacy_path_list_in=legacy_list_in or [])
    pass_dict = get_runner_verdict_dict(strategy_pdf, buy_hold_pdf, easy_baseline_dict, LOOK_AHEAD_PASS_STR)
    assert pass_dict["return_dict"]["pass_bool"] and pass_dict["consistency_dict"]["pass_bool"]
    assert pass_dict["baseline_dict"]["pass_bool"] and pass_dict["look_ahead_dict"]["pass_bool"]
    assert pass_dict["verdict_pass_bool"] and pass_dict["label_str"] == VERDICT_PASS_STR == "pass"
    assert pass_dict["failed_list"] == []
    pending_dict = get_runner_verdict_dict(strategy_pdf, buy_hold_pdf, easy_baseline_dict, LOOK_AHEAD_PENDING_STR)
    assert not pending_dict["verdict_pass_bool"] and pending_dict["label_str"] == VERDICT_FAIL_STR == "fail"
    assert pending_dict["failed_list"] == ["look-ahead"]
    look_fail_dict = get_runner_verdict_dict(strategy_pdf, buy_hold_pdf, easy_baseline_dict, LOOK_AHEAD_FAIL_STR)
    assert look_fail_dict["failed_list"] == ["look-ahead"]
    hard_baseline_dict = get_hand_baseline_dict(10.0, 10.0, 100)
    base_fail_dict = get_runner_verdict_dict(strategy_pdf, buy_hold_pdf, hard_baseline_dict, LOOK_AHEAD_PASS_STR)
    assert "baselines" in base_fail_dict["failed_list"] and not base_fail_dict["verdict_pass_bool"]
    # THE SAME PATH AFTER 2,000 DESIGNS WERE TRIED: THE RANDOM-TIMING DRAWS ARE NO LONGER FAR ENOUGH BELOW IT
    many_path_str = os.path.join(TEMP_ROOT_STR, "verdict_many_designs.csv")
    pd.DataFrame({"experiment": ["expZZ"] * 2000, "stage": ["validation"] * 2000,
                  "setting_json": [json.dumps({"candidate": f"c{idx}"}) for idx in range(2000)],
                  "metric_json": ["{}"] * 2000}).to_csv(many_path_str, index=False)
    close_baseline_dict = {**easy_baseline_dict, "random_timing_return_list": list(np.linspace(0.085, 0.415, 100))}
    one_dict = get_runner_verdict_dict(strategy_pdf, buy_hold_pdf, close_baseline_dict, LOOK_AHEAD_PASS_STR)
    many_dict = get_runner_verdict_dict(strategy_pdf, buy_hold_pdf, close_baseline_dict, LOOK_AHEAD_PASS_STR, many_path_str)
    assert one_dict["multiple_testing_dict"]["design_count"] == 1 and "multiple-testing" not in one_dict["failed_list"]
    assert many_dict["multiple_testing_dict"]["design_count"] == 2000
    assert "multiple-testing" in many_dict["failed_list"] and not many_dict["verdict_pass_bool"]
    # PILOT INCLUDED (2026-11-10): 2,000 DESIGNS IN THE LEDGER RAISE THE VERDICT'S N AS IF THEY WERE IN THE TRIAL LOG
    pilot_dict = get_runner_verdict_dict(strategy_pdf, buy_hold_pdf, close_baseline_dict, LOOK_AHEAD_PASS_STR, None, [many_path_str])
    pilot_multiple_dict = pilot_dict["multiple_testing_dict"]
    assert pilot_multiple_dict["design_count"] == 2000 and pilot_multiple_dict["current_design_count"] == 0
    assert pilot_multiple_dict["pilot_design_count"] == 2000 and pilot_multiple_dict["design_count_scope_str"] == "pilot_included"
    assert "multiple-testing" in pilot_dict["failed_list"] and not pilot_dict["verdict_pass_bool"]
    assert "pilot_included_dict" not in pilot_multiple_dict                 # ONE N, NO SIDE VERDICT
    assert pilot_multiple_dict["random_timing_p_max"] == many_dict["multiple_testing_dict"]["random_timing_p_max"]
    passed("pass only when every verdict part passes, including the multiple-testing part")


# FUNCTION: THE MULTIPLE-TESTING PIECES (AUDIT B5)
def test_multiple_testing_parts():
    """
    The deflated Sharpe ratio reproduces the paper's example (0.9004). Designs are counted once: folds, runs and a _v2
    port of the same rule do not add designs; notes do not count; the verdict's N is the union of the trial log and the
    pilot ledger (2026-11-10; the trial log alone from 2026-11-03 to 2026-11-10). The random-timing
    p-value falls as the path moves above the draws.

    Returns:
        None
    """
    # BAILEY AND LOPEZ DE PRADO (2014): SR 2.5 A YEAR, 1,250 DAYS, SKEW -3, KURTOSIS 10, 100 TRIALS, V[SR] 0.5 A YEAR
    from so.core.multiple_testing import (get_deflated_sharpe_dict, get_tried_design_count_dict, get_design_key_str,
                                          get_random_timing_draw_target_int, get_random_timing_at_or_above_max_int,
                                          get_random_timing_count_dict, get_multiple_testing_verdict_dict)
    paper_dict = get_deflated_sharpe_dict(2.5 / np.sqrt(250), 1250, -3.0, 10.0, 0.5 / 250, 100)
    assert abs(paper_dict["probability"] - 0.9004) < 1e-3, paper_dict
    assert get_deflated_sharpe_dict(0.3, 40, 0.0, 3.0, float("nan"), 1)["variance_source_str"] == "null_1_over_T"
    # COUNTING
    log_path_str = os.path.join(TEMP_ROOT_STR, "mt_trial_log.csv")
    legacy_path_str = os.path.join(TEMP_ROOT_STR, "mt_legacy.csv")
    row_list = [{"experiment": "exp02_stop_reentry", "stage": "validation", "setting_json": json.dumps({"candidate": "A", "run_id": f"r{run}", "commit": "x"}), "metric_json": "{}"}
                for run in range(3)]
    row_list += [{"experiment": "exp02_stop_reentry", "stage": "validation", "setting_json": json.dumps({"candidate": "B", "run_id": "r0"}), "metric_json": "{}"},
                 {"experiment": "exp02_stop_reentry", "stage": "note", "setting_json": json.dumps({"candidate": "C"}), "metric_json": "{}"}]
    pd.DataFrame(row_list).to_csv(log_path_str, index=False)
    pd.DataFrame([{"experiment": "exp02_stop_reentry_v2", "stage": "validation", "setting_json": json.dumps({"candidate": "A", "window": "w1"}), "metric_json": "{}"},
                  {"experiment": "exp03_ath_exit", "stage": "exploration", "setting_json": json.dumps({"rule": "x"}), "metric_json": "{}"}]).to_csv(legacy_path_str, index=False)
    count_dict = get_tried_design_count_dict(log_path_str, [legacy_path_str])
    assert count_dict == {"current_count": 2, "pilot_count": 2, "total_count": 3, "pilot_included_count": 3}, count_dict
    assert get_tried_design_count_dict(os.path.join(TEMP_ROOT_STR, "mt_no_log.csv"), [])["total_count"] == 1
    assert get_design_key_str("exp02_stop_reentry_v2_1", {"candidate": "A", "commit": "y"}) == get_design_key_str("exp02_stop_reentry", {"candidate": "A"})
    # THE PILOT LEDGER IS IN THE REPOSITORY: 260 DESIGNS (THE TWO PRE-RESET RECORDS SLIMMED TO FAMILY AND SETTINGS ON
    # 2026-11-03, SAME KEYS); IT IS PART OF THE VERDICT'S N (2026-11-10)
    restored_dict = get_tried_design_count_dict(log_path_str)
    assert restored_dict["pilot_count"] == 260 and restored_dict["total_count"] == restored_dict["pilot_included_count"] >= 260, restored_dict
    # RANDOM TIMING, COUNTED (R3, 2026-11-02): THE BUDGET AND THE ALLOWED COUNT
    assert get_random_timing_draw_target_int(260) == 10399 and get_random_timing_at_or_above_max_int(10399, 260) == 1
    assert get_random_timing_draw_target_int(1) == 39 and get_random_timing_at_or_above_max_int(39, 1) == 1
    assert get_random_timing_draw_target_int(1000) == 39999 and get_random_timing_at_or_above_max_int(39999, 1000) == 1
    assert get_random_timing_at_or_above_max_int(100, 260) == -1          # 100 DRAWS CANNOT PASS AT N = 260
    assert get_random_timing_at_or_above_max_int(100, 1) == 4              # (4 + 1) / 101 <= 0.05 < (5 + 1) / 101
    assert get_random_timing_at_or_above_max_int(10398, 260) == 0          # ONE DRAW SHORT OF THE BUDGET: ONLY k = 0
    # THE STRICT COUNT OF GIVEN DRAWS: TIES AND NON-FINITE DRAWS COUNT AGAINST THE PATH; A NaN PATH NEVER PASSES
    draw_list = list(np.linspace(0.0, 1.0, 100))
    assert get_random_timing_count_dict(2.0, draw_list, 1)["pass_bool"]
    tie_dict = get_random_timing_count_dict(1.0, draw_list, 1)
    assert tie_dict["at_or_above_count"] == 1 and abs(tie_dict["p"] - 2 / 101) < 1e-15 and tie_dict["pass_bool"]
    assert get_random_timing_count_dict(2.0, draw_list[:99] + [float("nan")], 1)["at_or_above_count"] == 1
    assert not get_random_timing_count_dict(float("nan"), draw_list, 1)["pass_bool"]
    assert not get_random_timing_count_dict(2.0, draw_list, 260)["pass_bool"]       # 1 / 101 > 0.05 / 260
    assert get_random_timing_count_dict(0.95, draw_list, 1)["at_or_above_count"] == 5
    assert not get_random_timing_count_dict(0.95, draw_list, 1)["pass_bool"]       # (5 + 1) / 101 > 0.05
    # THE VERDICT USES THE RUNNER'S COUNT WHEN IT WAS MADE FOR THE SAME N; OTHERWISE THE STRICT COUNT
    quarter_pdf = get_month_return_pdf("2010-01-01", [0.01] * 24)
    flat_pdf = get_month_return_pdf("2010-01-01", [0.0] * 24)
    empty_log_str = os.path.join(TEMP_ROOT_STR, "mt_empty_trial_log.csv")
    good_tail_dict = {**get_random_timing_count_dict(2.0, draw_list, 1), "draw_count": 39, "draw_target": 39,
                      "at_or_above_count": 0, "p": 1 / 40, "pass_bool": True, "extension_bool": True}
    used_dict = get_multiple_testing_verdict_dict(quarter_pdf, flat_pdf, 2.0, draw_list, empty_log_str, [],
                                                  random_timing_tail_dict_in=good_tail_dict)
    assert used_dict["design_count"] == 1 and used_dict["random_pass_bool"]
    assert used_dict["random_timing_tail_dict"]["draw_count"] == 39 and not used_dict["random_timing_tail_dict"]["tail_mismatch_bool"]
    other_dict = get_multiple_testing_verdict_dict(quarter_pdf, flat_pdf, 2.0, draw_list, empty_log_str, [],
                                                   random_timing_tail_dict_in={**good_tail_dict, "design_count": 7})
    assert other_dict["random_timing_tail_dict"]["tail_mismatch_bool"]
    assert other_dict["random_timing_tail_dict"]["draw_count"] == 100      # FELL BACK TO THE STRICT COUNT
    passed(f"multiple testing: deflated Sharpe matches the paper, designs counted once ({restored_dict['pilot_count']} "
           f"pre-reset); random timing counted: budget, allowed count, ties and NaN against the path, runner count only "
           f"for the same N")


# FUNCTION: THE EXTENDED RANDOM-TIMING COUNT (R3, 2026-11-02): EXACT, EARLY STOP, WORKERS, BUDGET, STRICT FALLBACKS
def test_random_timing_tail_count():
    """
    On synthetic bars: the draws beyond the registered ones are the same seeds and the same code; the count stops
    exactly where the batch rule says; worker processes give the same count; a budget above the maximum, a reduced
    seed count and non-default seeds draw nothing extra.

    Returns:
        None
    """
    # A PATH IN THE MARKET EXCEPT A FEW SPELLS (REALIZED EXPOSURE), SIX REGISTERED DRAWS
    from so.runner.baselines import (get_runner_baseline_dict, get_random_timing_tail_dict, get_exposure_weight_arr,
                                     get_random_timing_draw_return_float)
    from so.core.multiple_testing import get_random_timing_at_or_above_max_int
    ohlcv_array_dict = get_ohlcv_array_dict(get_synthetic_ohlcv_pdf("2010-06-01", "2010-07-30", seed_in=11))
    session_list = list(ohlcv_array_dict["session_date_list"])
    date1, date2 = session_list[0], session_list[-1]
    in_position_arr = np.ones(len(session_list), dtype=bool)
    in_position_arr[[4, 5, 15, 16, 17, 30]] = False

    def path_dict_for(return_float_in):
        return {"daily_equity_pdf": pd.DataFrame({"in_position": in_position_arr}), "metric_dict": {"total_return": return_float_in}}
    baseline_dict = get_runner_baseline_dict(ohlcv_array_dict, date1, date2, path_dict_for(0.0), seed_count_int_in=6,
                                             realized_exposure_bool_in=True)
    exposure_arr = get_exposure_weight_arr(path_dict_for(0.0), True)
    # EVERY DRAW OF THE N = 1 BUDGET (39), ONE BY ONE; THE FIRST SIX ARE THE REGISTERED ONES
    all_list = [get_random_timing_draw_return_float(42 + idx, ohlcv_array_dict, date1, date2, exposure_arr) for idx in range(39)]
    assert np.allclose(all_list[:6], baseline_dict["random_timing_return_list"], rtol=0, atol=0)
    ordered_arr = np.sort(np.asarray(all_list))[::-1]

    def tail_for(path_float_in, **kwarg_dict_in):
        return get_random_timing_tail_dict(ohlcv_array_dict, date1, date2, baseline_dict, path_dict_for(path_float_in), 1,
                                           realized_exposure_bool_in=True, **{"process_count_int_in": 1, "batch_int_in": 5,
                                                                              **kwarg_dict_in})
    # ABOVE EVERY DRAW: THE FULL BUDGET IS DRAWN, k = 0, PASS
    top_dict = tail_for(float(ordered_arr[0]) + 1.0)
    assert top_dict["draw_count"] == 39 and top_dict["at_or_above_count"] == 0 and top_dict["pass_bool"]
    assert top_dict["extension_bool"] and not top_dict["stopped_early_bool"] and abs(top_dict["p"] - 1 / 40) < 1e-15
    # EQUAL TO THE SECOND-HIGHEST DRAW: k = 2 > 1 ALLOWED; IT STOPS AFTER THE BATCH IN WHICH k FIRST EXCEEDS 1
    path_float = float(ordered_arr[1])
    expected_count, k_int = 6, int(np.sum(~(np.asarray(all_list[:6]) < path_float)))
    while expected_count < 39 and k_int <= 1:
        next_count = min(expected_count + 5, 39)
        k_int += int(np.sum(~(np.asarray(all_list[expected_count:next_count]) < path_float)))
        expected_count = next_count
    second_dict = tail_for(path_float)
    assert second_dict["draw_count"] == expected_count and second_dict["at_or_above_count"] == k_int and not second_dict["pass_bool"]
    assert second_dict["stopped_early_bool"] == (expected_count < 39)
    # BELOW MOST REGISTERED DRAWS: NO EXTRA DRAW AT ALL
    low_dict = tail_for(float(np.min(all_list)) - 1.0)
    assert low_dict["draw_count"] == 6 and not low_dict["extension_bool"] and low_dict["stopped_early_bool"] and not low_dict["pass_bool"]
    # WORKER PROCESSES: THE SAME COUNT
    pool_dict = tail_for(float(ordered_arr[0]) + 1.0, process_count_int_in=2, batch_int_in=16)
    assert pool_dict["draw_count"] == 39 and pool_dict["at_or_above_count"] == 0 and pool_dict["pass_bool"]
    # STRICT FALLBACKS: BUDGET ABOVE THE MAXIMUM, EXTENSION OFF, NON-DEFAULT SEEDS
    budget_dict = tail_for(float(ordered_arr[0]) + 1.0, max_draw_int_in=10)
    assert budget_dict["budget_exceeded_bool"] and budget_dict["draw_count"] == 6 and not budget_dict["pass_bool"]
    off_dict = tail_for(float(ordered_arr[0]) + 1.0, extend_bool_in=False)
    assert off_dict["draw_count"] == 6 and not off_dict["extension_bool"]
    assert off_dict["pass_bool"] == (0 <= get_random_timing_at_or_above_max_int(6, 1))
    shifted_dict = get_random_timing_tail_dict(ohlcv_array_dict, date1, date2,
                                               {**baseline_dict, "random_timing_seed_list": list(range(7, 13))},
                                               path_dict_for(float(ordered_arr[0]) + 1.0), 1, realized_exposure_bool_in=True)
    assert shifted_dict["draw_count"] == 6 and not shifted_dict["extension_bool"]
    # ONE N SIZES THE BUDGET (2026-11-10: NO SECOND, PILOT-INCLUDED BUDGET); NO PILOT FIELDS ARE LEFT
    assert not any(key_str.startswith("pilot") for key_str in pool_dict)
    try:
        tail_for(float(ordered_arr[0]) + 1.0, pilot_design_count_int_in=2)
        raise AssertionError("the removed pilot budget argument was accepted")
    except TypeError:
        pass
    passed("random-timing count: extra draws are the same seeds and code, the stop point follows the batch rule exactly, "
           "workers give the same count; budget above the maximum, extension off and other seeds draw nothing extra; "
           "one N sizes the budget")


# FUNCTION: RANDOM TIMING IS REPRODUCIBLE AND CONSTANT WEIGHT 1 EQUALS BUY-AND-HOLD
def test_baselines_reproducible_and_constant_one_equals_buy_hold():
    """
    The same bars and seeds give the same random-timing returns. Constant exposure at weight 1 matches buy-and-hold
    through the same engine.

    Returns:
        None
    """
    # A SHORT SYNTHETIC SPAN
    ohlcv_pdf = get_synthetic_ohlcv_pdf("2010-06-01", "2010-06-22", seed_in=4)
    ohlcv_array_dict = get_ohlcv_array_dict(ohlcv_pdf)
    date1, date2 = ohlcv_array_dict["session_date_list"][0], ohlcv_array_dict["session_date_list"][-1]
    session_count = len(ohlcv_array_dict["session_date_list"])
    one_arr = np.ones(session_count, dtype=float)
    one_dict = run_weight_path_dict(ohlcv_array_dict, date1, date2, one_arr, 1.0, 0.0)
    one_dict["metric_dict"]["mean_weight"] = 1.0
    baseline_dict = get_runner_baseline_dict(ohlcv_array_dict, date1, date2, one_dict, seed_count_int_in=8)
    assert np.isclose(baseline_dict["constant_exposure_total_return"], baseline_dict["buy_hold_total_return"], atol=0.0)
    assert np.allclose(baseline_dict["constant_exposure_daily_equity_pdf"]["equity"].to_numpy(dtype=float),
                       baseline_dict["buy_hold_daily_equity_pdf"]["equity"].to_numpy(dtype=float), atol=0.0)
    # TWO SWITCHES SO THE FIXED SEEDS MOVE THE SWITCH DATES
    alt_arr = np.ones(session_count, dtype=float)
    if session_count > 6:
        alt_arr[3:6] = 0.0
    alt_dict = run_weight_path_dict(ohlcv_array_dict, date1, date2, alt_arr, 1.0, 0.0)
    first_dict = get_runner_baseline_dict(ohlcv_array_dict, date1, date2, alt_dict, seed_count_int_in=8)
    second_dict = get_runner_baseline_dict(ohlcv_array_dict, date1, date2, alt_dict, seed_count_int_in=8)
    assert first_dict["random_timing_return_list"] == second_dict["random_timing_return_list"]
    assert first_dict["random_timing_seed_list"] == get_random_timing_seed_list(8)
    seed_int = get_random_timing_seed_list(1)[0]
    assert np.allclose(get_random_timing_weight_arr(alt_arr, seed_int),
                       get_random_timing_weight_arr(alt_arr, seed_int), atol=0.0)
    assert get_weight_time_dict(get_random_timing_weight_arr(alt_arr, seed_int)) == get_weight_time_dict(alt_arr)
    assert get_unique_weight_list(alt_arr) == [1.0, 0.0]
    passed("baselines are reproducible with the fixed seeds and constant weight 1 equals buy-and-hold")


# FUNCTION: A WEIGHT PATH FROM (WEIGHT, LENGTH) RUNS
def get_run_weight_arr(run_list_in):
    """
    Args:
        run_list_in (list[tuple]): (weight, length) in order

    Returns:
        np.ndarray: One weight per session
    """
    # CONCATENATE THE SPELLS
    value_list = []
    for weight, length_int in run_list_in:
        value_list.extend([float(weight)] * int(length_int))
    return np.asarray(value_list, dtype=float)


# FUNCTION: SPELL TUPLES IN PATH ORDER
def get_spell_tuple_list(target_weight_arr_in):
    """
    Args:
        target_weight_arr_in (array-like): Path targets

    Returns:
        list[tuple]: One tuple per non-base spell
    """
    # THE SAME SPELLS THE PLACEMENT DRAWS SHUFFLE
    spell_list, _base_count = get_non_base_spell_list(target_weight_arr_in)
    return [tuple(spell) for spell in spell_list]


# FUNCTION: INDEX OF THE FIRST SESSION NOT AT THE BASE WEIGHT
def get_first_spell_start_int(target_weight_arr_in):
    """
    Args:
        target_weight_arr_in (array-like): Path targets

    Returns:
        int: Start index, or -1 if there is no spell
    """
    # BASE WEIGHT IS THE SESSION-COUNT MODE
    base_weight = get_base_weight_float(target_weight_arr_in)
    for idx, weight in enumerate(np.asarray(target_weight_arr_in, dtype=float)):
        if not get_weight_equal_bool(weight, base_weight):
            return int(idx)
    return -1


# FUNCTION: SPELL PLACEMENT KEEPS TIME AT EACH WEIGHT AND DOES NOT MERGE SPELLS
def check_random_timing_preserves_exposure(path_arr_in, seed_list_in, require_distinct_bool_in=True):
    """
    Every draw has the path's time at each weight, the same spell sequences (order may change), and middle gaps
    of at least 1. The same seed reproduces.

    Args:
        path_arr_in (np.ndarray): Path targets
        seed_list_in (list[int]): Seeds
        require_distinct_bool_in (bool): Require some draw to differ from the path

    Returns:
        list[np.ndarray]: The draws
    """
    # THE PATH'S EXPOSURE AND SPELL MULTISET
    path_time_dict = get_weight_time_dict(path_arr_in)
    path_spell_list = get_spell_tuple_list(path_arr_in)
    base_weight = get_base_weight_float(path_arr_in)
    draw_list = [get_random_timing_weight_arr(path_arr_in, seed_int) for seed_int in seed_list_in]
    for draw_arr in draw_list:
        assert len(draw_arr) == len(path_arr_in)
        assert get_weight_time_dict(draw_arr) == path_time_dict
        assert sorted(get_spell_tuple_list(draw_arr)) == sorted(path_spell_list)
        gap_list = get_base_gap_list(draw_arr, base_weight)
        assert len(gap_list) == len(path_spell_list) + 1
        assert all(int(gap_int) >= 1 for gap_int in gap_list[1:-1])
        assert all(int(gap_int) >= 0 for gap_int in gap_list)
        assert int(sum(gap_list)) == int(path_time_dict[base_weight])
    assert np.allclose(draw_list[0], get_random_timing_weight_arr(path_arr_in, seed_list_in[0]), atol=0.0)
    if require_distinct_bool_in:
        assert any(not np.array_equal(draw_arr, path_arr_in) for draw_arr in draw_list)
        assert len({draw_arr.tobytes() for draw_arr in draw_list}) >= 2
    return draw_list


# FUNCTION: TIME AT EACH WEIGHT IS KEPT FOR 2, 3 AND 4 WEIGHTS
def test_random_timing_preserves_time_two_three_four_weights():
    """
    Two, three and four distinct weights. Every draw keeps time-at-weight, the spell sequences, and middle gaps
    of at least 1. Draws differ from the path and from each other. Fixed seeds reproduce.

    Returns:
        None
    """
    # TWO WEIGHTS, SEVERAL CASH SPELLS
    two_arr = get_run_weight_arr([(1.0, 8), (0.0, 3), (1.0, 5), (0.0, 2), (1.0, 7), (0.0, 4), (1.0, 6)])
    seed_list = get_random_timing_seed_list(12)
    check_random_timing_preserves_exposure(two_arr, seed_list)
    assert get_unique_weight_list(two_arr) == [1.0, 0.0]
    # THREE WEIGHTS: A SPELL MAY HOLD MORE THAN ONE NON-BASE WEIGHT
    three_arr = get_run_weight_arr([(1.0, 15), (0.5, 4), (0.0, 3), (1.0, 10), (0.0, 2), (0.5, 5), (1.0, 12),
                                   (0.5, 3), (0.0, 1), (1.0, 8)])
    check_random_timing_preserves_exposure(three_arr, seed_list)
    assert get_unique_weight_list(three_arr) == [1.0, 0.5, 0.0]
    # FOUR WEIGHTS
    four_arr = get_run_weight_arr([(1.0, 10), (0.75, 4), (0.25, 7), (0.0, 3), (1.0, 6), (0.75, 9), (0.25, 2),
                                  (0.0, 5), (1.0, 8), (0.75, 3), (0.25, 6), (0.0, 4)])
    check_random_timing_preserves_exposure(four_arr, seed_list)
    assert get_unique_weight_list(four_arr) == [1.0, 0.75, 0.25, 0.0]
    passed("random timing keeps time at each weight for 2, 3 and 4 weights")


# FUNCTION: ONE EXIT YIELDS MANY DISTINCT DRAWS WITH THE SPELL START SPREAD
def test_random_timing_one_exit_spreads_over_the_window():
    """
    One cash spell on an otherwise invested path. At least 90 of 100 fixed-seed draws are distinct, and the spell
    start is spread over the window. Shuffling run lengths would have returned the path every time.

    Returns:
        None
    """
    # 1000 SESSIONS, ONE 20-SESSION CASH SPELL (980 PLACES FOR IT)
    path_arr = get_run_weight_arr([(1.0, 200), (0.0, 20), (1.0, 780)])
    seed_list = get_random_timing_seed_list(100)
    draw_list = check_random_timing_preserves_exposure(path_arr, seed_list)
    distinct_count = len({draw_arr.tobytes() for draw_arr in draw_list})
    assert distinct_count >= 90, f"one-exit path produced only {distinct_count} distinct draws"
    start_list = [get_first_spell_start_int(draw_arr) for draw_arr in draw_list]
    assert min(start_list) <= len(path_arr) // 5
    assert max(start_list) >= (4 * len(path_arr)) // 5 - 20
    assert max(start_list) - min(start_list) >= len(path_arr) // 3
    passed("one-exit random timing yields many distinct draws with the spell start spread")


# FUNCTION: A PATH WITH NO SPELLS IS RETURNED UNCHANGED
def test_random_timing_no_spells_returns_itself():
    """
    A constant-weight path has no non-base spells. Every seed returns that path.

    Returns:
        None
    """
    # ALL SESSIONS AT THE BASE WEIGHT
    path_arr = get_run_weight_arr([(1.0, 40)])
    seed_list = get_random_timing_seed_list(100)
    draw_list = check_random_timing_preserves_exposure(path_arr, seed_list, require_distinct_bool_in=False)
    for draw_arr in draw_list:
        assert np.array_equal(draw_arr, path_arr)
    cash_arr = get_run_weight_arr([(0.0, 25)])
    assert np.array_equal(get_random_timing_weight_arr(cash_arr, seed_list[0]), cash_arr)
    passed("a path with no spells returns itself")


# FUNCTION: A 94%-INVESTED PATH WITH 9 SHORT CASH SPELLS
def test_random_timing_preserves_ninety_four_percent_invested():
    """
    150 sessions, 9 cash spells of length 1, 141 invested (94%). Every one of the 100 fixed-seed draws stays at
    94% invested with 9 cash spells. Placing switches independently would not.

    Returns:
        None
    """
    # START INVESTED; NINE ONE-SESSION CASH SPELLS
    run_list = [(1.0, 50), (0.0, 1), (1.0, 20), (0.0, 1), (1.0, 15), (0.0, 1), (1.0, 10), (0.0, 1), (1.0, 8),
                (0.0, 1), (1.0, 7), (0.0, 1), (1.0, 12), (0.0, 1), (1.0, 9), (0.0, 1), (1.0, 6), (0.0, 1), (1.0, 4)]
    path_arr = get_run_weight_arr(run_list)
    assert len(path_arr) == 150
    path_time_dict = get_weight_time_dict(path_arr)
    assert path_time_dict[1.0] == 141 and path_time_dict[0.0] == 9
    assert path_time_dict[1.0] / len(path_arr) == 0.94
    cash_spell_count = sum(1 for weight, _length_int in get_weight_run_list(path_arr) if weight == 0.0)
    assert cash_spell_count == 9
    seed_list = get_random_timing_seed_list(100)
    draw_list = check_random_timing_preserves_exposure(path_arr, seed_list)
    invested_share_list = [get_weight_time_dict(draw_arr)[1.0] / len(draw_arr) for draw_arr in draw_list]
    assert all(share == 0.94 for share in invested_share_list)
    assert min(invested_share_list) == 0.94 and max(invested_share_list) == 0.94
    start_set = {get_first_spell_start_int(draw_arr) for draw_arr in draw_list}
    assert len(start_set) > 1
    passed("random timing keeps 94% invested on a path with 9 short cash spells")


# FUNCTION: A CRASHED RUN LEAVES NO MANIFEST; A FINISHED RUN WRITES IT LAST
def test_crashed_run_leaves_no_manifest():
    """
    Crash after the first period's checkpoint. The run folder has no manifest.json. A finished run has the
    manifest, the two report files, lookahead.json, and look-ahead pass.

    Returns:
        None
    """
    # THE SAME SHORT BARS AS THE CANDIDATE SUITE
    ohlcv_pdf = get_synthetic_ohlcv_pdf("2010-06-01", "2010-06-22", seed_in=4)
    ohlcv_array_dict = get_ohlcv_array_dict(ohlcv_pdf)
    period_pdf = get_injected_period_pdf(ohlcv_array_dict["session_date_list"])
    crash_log_str = get_test_trial_log_path_str("crash_manifest.csv")
    crashed_bool = False
    try:
        run_development_dict(cand_design, ohlcv_array_dict, run_id_str_in="verdict_crash", n_jobs_int_in=1,
                             period_pdf_in=period_pdf, trial_log_path_str_in=crash_log_str, commit_str_in="testcommit",
                             code_hash_str_in="testhash", crash_after_period_id_in=0, check_clean_tree_bool_in=False,
                             check_view_bool_in=False, baseline_seed_count_int_in=2)
    except RuntimeError as error:
        crashed_bool = "runner crash after period 0" in str(error)
    assert crashed_bool, "the crash hook did not fire"
    crash_folder_str = get_run_folder_str("verdict_crash")
    assert not os.path.isfile(os.path.join(crash_folder_str, MANIFEST_FILE_STR))
    assert not os.path.isfile(os.path.join(crash_folder_str, REPORT_JSON_FILE_STR))
    finish_log_str = get_test_trial_log_path_str("finish_manifest.csv")
    result_dict = run_development_dict(cand_design, ohlcv_array_dict, run_id_str_in="verdict_finish", n_jobs_int_in=1,
                                       period_pdf_in=period_pdf, trial_log_path_str_in=finish_log_str,
                                       commit_str_in="testcommit", code_hash_str_in="testhash",
                                       check_clean_tree_bool_in=False, check_view_bool_in=False,
                                       baseline_seed_count_int_in=2)
    run_folder_str = result_dict["run_folder_str"]
    manifest_path_str = os.path.join(run_folder_str, MANIFEST_FILE_STR)
    assert os.path.isfile(manifest_path_str)
    assert os.path.isfile(os.path.join(run_folder_str, REPORT_JSON_FILE_STR))
    assert os.path.isfile(os.path.join(run_folder_str, REPORT_MD_FILE_STR))
    with open(manifest_path_str, "r", encoding="utf-8") as manifest_file:
        manifest_dict = json.load(manifest_file)
    assert manifest_dict["status"] == "finished" and manifest_dict["run_id"] == "verdict_finish"
    assert manifest_dict["commit"] == "testcommit" and manifest_dict["code_hash"] == "testhash"
    assert len(manifest_dict["judge_hash"]) == 64 and manifest_dict["judge_file_count"] > 20, manifest_dict["judge_hash"]
    assert manifest_dict["verdict"]["label"] == VERDICT_FAIL_STR
    assert manifest_dict["verdict"]["look_ahead"] == LOOK_AHEAD_PASS_STR
    assert "look-ahead" not in manifest_dict["verdict"]["failed_list"]
    assert REPORT_JSON_FILE_STR in manifest_dict["output_files"]
    assert LOOKAHEAD_FILE_STR in manifest_dict["output_files"]
    with open(os.path.join(run_folder_str, REPORT_JSON_FILE_STR), "r", encoding="utf-8") as report_file:
        report_dict = json.load(report_file)
    assert report_dict["look_ahead_dict"]["status_str"] == LOOK_AHEAD_PASS_STR
    assert "strategy_total_return" in report_dict["return_dict"]
    assert os.path.isfile(os.path.join(run_folder_str, LOOKAHEAD_FILE_STR))
    with open(os.path.join(run_folder_str, REPORT_MD_FILE_STR), "r", encoding="utf-8") as markdown_file:
        markdown_str = markdown_file.read()
    assert "two window edges" in markdown_str
    passed("a crashed run leaves no manifest and a finished run writes report then manifest")


# FUNCTION: A DESIGN IMPORTING A DIRTY SIBLING EXPERIMENT FOLDER IS REFUSED
def test_dirty_sibling_experiment_folder_is_refused():
    """
    Design A imports helper B. Uncommitted changes under B refuse. Changes under an unimported sibling C are
    allowed. The code hash covers B and changes when B's files change, not when C's files change.

    Returns:
        None
    """
    # THREE TEMPORARY PACKAGES UNDER experiments/
    folder_a_str = os.path.join(WORKSPACE_PATH_STR, "experiments", "_runner_guard_a")
    folder_b_str = os.path.join(WORKSPACE_PATH_STR, "experiments", "_runner_guard_b")
    folder_c_str = os.path.join(WORKSPACE_PATH_STR, "experiments", "_runner_guard_c")
    design_path_str = os.path.join(folder_a_str, "design.py")
    helper_b_path_str = os.path.join(folder_b_str, "helper.py")
    helper_c_path_str = os.path.join(folder_c_str, "helper.py")
    try:
        os.makedirs(folder_a_str, exist_ok=True)
        os.makedirs(folder_b_str, exist_ok=True)
        os.makedirs(folder_c_str, exist_ok=True)
        with open(helper_b_path_str, "w", encoding="utf-8") as helper_b_file:
            helper_b_file.write("WEIGHT = 1.0\n")
        with open(helper_c_path_str, "w", encoding="utf-8") as helper_c_file:
            helper_c_file.write("WEIGHT = 0.0\n")
        with open(design_path_str, "w", encoding="utf-8") as design_file:
            design_file.write("from experiments._runner_guard_b.helper import WEIGHT\n")
        guarded_list = get_guarded_code_folder_list(folder_a_str, design_file_path_str_in=design_path_str)
        guarded_name_list = [os.path.basename(folder_str) for folder_str in guarded_list]
        assert "_runner_guard_a" in guarded_name_list and "_runner_guard_b" in guarded_name_list
        assert "_runner_guard_c" not in guarded_name_list
        dirty_raised_bool = False
        try:
            check_clean_tree(folder_a_str, porcelain_str_in=" M experiments/_runner_guard_b/helper.py\n",
                             design_file_path_str_in=design_path_str)
        except RuntimeError as error:
            dirty_raised_bool = CLEAN_TREE_MESSAGE_STR in str(error) and "experiments/_runner_guard_b/helper.py" in str(error)
        assert dirty_raised_bool, "a dirty sibling experiment folder was accepted"
        check_clean_tree(folder_a_str, porcelain_str_in=" M experiments/_runner_guard_c/helper.py\n",
                         design_file_path_str_in=design_path_str)
        check_clean_tree(folder_a_str, porcelain_str_in="?? scripts/foo.py\n", design_file_path_str_in=design_path_str)
        hash_one_str = get_code_hash_str(folder_a_str, design_file_path_str_in=design_path_str)
        with open(helper_b_path_str, "w", encoding="utf-8") as helper_b_file:
            helper_b_file.write("WEIGHT = 0.5\n")
        hash_two_str = get_code_hash_str(folder_a_str, design_file_path_str_in=design_path_str)
        assert hash_one_str != hash_two_str
        with open(helper_c_path_str, "w", encoding="utf-8") as helper_c_file:
            helper_c_file.write("WEIGHT = 0.9\n")
        hash_three_str = get_code_hash_str(folder_a_str, design_file_path_str_in=design_path_str)
        assert hash_three_str == hash_two_str
    finally:
        shutil.rmtree(folder_a_str, ignore_errors=True)
        shutil.rmtree(folder_b_str, ignore_errors=True)
        shutil.rmtree(folder_c_str, ignore_errors=True)
    passed("a design importing a dirty sibling experiment folder is refused")


# FUNCTION: TRAILING-STOP BASELINES READ THE POSITION ACTUALLY HELD (AUDIT B1)
def test_trailing_baselines_use_realized_position():
    """
    A trailing-stop path whose decision targets never show its stop-outs. Constant exposure must use the share of
    sessions actually in position, and the random draws must keep that time in the market (not collapse to
    buy-and-hold).

    Returns:
        None
    """
    # A STOP AND A FIVE-DECISION DELAYED RE-ENTRY: REAL CASH SPELLS THE TARGETS DO NOT SHOW
    from so.runner import run_daily_dict, TrailingStopEngine
    from so.runner.baselines import get_exposure_weight_arr, get_filled_target_weight_arr
    import runner_trailing_design as trail_design
    ohlcv_array_dict = get_ohlcv_array_dict(get_synthetic_ohlcv_pdf("2011-01-03", "2011-12-30", seed_in=11))
    date1, date2 = ohlcv_array_dict["session_date_list"][0], ohlcv_array_dict["session_date_list"][-1]
    class DelayedTrailDesign(trail_design.TrailDesign):
        def decide(self, view_in):
            state_dict = view_in.get_engine_state_dict()
            reenter_bool = (not state_dict["in_position"]) and state_dict["cash_session_count"] >= 5
            return {"target_weight": 1.0 if reenter_bool else float("nan"), "flatten_bool": False,
                    "trail_multiple": 2.0, "volatility": 0.006, "reentry_reason": "delay"}
    path_dict = run_daily_dict(DelayedTrailDesign(), ohlcv_array_dict, date1, date2,
                               engine_in=TrailingStopEngine(None), initial_weight_in=1.0)
    held_arr = path_dict["daily_equity_pdf"]["in_position"].astype(bool).to_numpy()[:-1].astype(float)
    assert 0.05 < held_arr.mean() < 0.95, held_arr.mean()
    # THE OLD BEHAVIOUR: NO mean_weight ON A TRAILING RESULT, SO THE DECISION-TARGET PATH IS REFUSED
    refused_bool = False
    try:
        get_runner_baseline_dict(ohlcv_array_dict, date1, date2, path_dict, seed_count_int_in=4)
    except ValueError:
        refused_bool = True
    assert refused_bool, "a trailing result without mean_weight was accepted as a fractional path"
    baseline_dict = get_runner_baseline_dict(ohlcv_array_dict, date1, date2, path_dict, seed_count_int_in=8,
                                             realized_exposure_bool_in=True)
    assert baseline_dict["exposure_source_str"] == "realized_position"
    assert np.isclose(baseline_dict["constant_exposure_weight"], held_arr.mean(), atol=1e-12)
    random_list = baseline_dict["random_timing_return_list"]
    assert len(set(np.round(random_list, 10))) > 1, "random draws collapsed to one path"
    assert not np.allclose(random_list, baseline_dict["buy_hold_total_return"]), "random draws equal buy-and-hold"
    exposure_arr = get_exposure_weight_arr(path_dict, True)
    from so.runner.baselines import get_random_timing_weight_arr
    draw_arr = get_random_timing_weight_arr(exposure_arr, 42)
    assert get_weight_time_dict(draw_arr) == get_weight_time_dict(get_filled_target_weight_arr(exposure_arr))
    passed(f"trailing-stop baselines use the realized position ({held_arr.mean():.0%} in position) and keep its time in the market")


# FUNCTION: A SYNTHETIC TRIAL LOG FOR THE V TESTS
def write_v_trial_log_str(file_name_str_in, design_value_dict_in):
    """
    Args:
        file_name_str_in (str): File name under the temporary root
        design_value_dict_in (dict): (candidate, run id, logged_ts) -> list of quarterly excess returns

    Returns:
        str: CSV path
    """
    # ONE VALIDATION ROW PER QUARTER
    row_list = []
    for (candidate_str, run_id_str, logged_str), value_list in design_value_dict_in.items():
        for fold_id, value_float in enumerate(value_list):
            row_list.append({"trial_id": f"{run_id_str}_{candidate_str}_{fold_id}", "logged_ts": logged_str,
                             "experiment": "expV", "stage": "validation", "fold_id": fold_id,
                             "setting_json": json.dumps({"run_id": run_id_str, "candidate": candidate_str, "commit": "x"}),
                             "metric_json": json.dumps({"excess_return": float(value_float)})})
    path_str = os.path.join(TEMP_ROOT_STR, file_name_str_in)
    pd.DataFrame(row_list).to_csv(path_str, index=False)
    return path_str


# FUNCTION: THE FROZEN REFERENCE V (R4d, 2026-11-12)
def test_v_reference():
    """
    The live spread keeps each design's latest run only (a rerun of the same quarters does not count twice; a newer
    run replaces an older one). The reference is built from it, carries its own content hash, and a missing, edited or
    too small reference is refused. The verdict with a reference uses its variance, labels it, and reports the live
    spread beside it; without one it is the live spread as before.

    Returns:
        None
    """
    # SIX DESIGNS OF FIVE QUARTERS; c0 RERUN WITH THE SAME QUARTERS, c1 RERUN WITH OTHER ONES
    from so.core.multiple_testing import (get_trial_sharpe_variance_dict, build_v_reference_dict, read_v_reference_dict,
                                          VReferenceError, get_sharpe_float, V_SOURCE_REFERENCE_STR)
    rng = np.random.default_rng(7)
    base_dict = {f"c{idx}": list(rng.normal(0.005 * idx, 0.02, 5)) for idx in range(6)}
    value_dict = {(candidate_str, "run_a", "2026-11-11T01:00:00"): value_list for candidate_str, value_list in base_dict.items()}
    value_dict[("c0", "run_b", "2026-11-12T01:00:00")] = list(base_dict["c0"])
    rerun_list = list(rng.normal(0.03, 0.02, 5))
    value_dict[("c1", "run_c", "2026-11-12T02:00:00")] = rerun_list
    log_str = write_v_trial_log_str("v_trial_log.csv", value_dict)
    variance_dict = get_trial_sharpe_variance_dict(log_str)
    expected_list = [get_sharpe_float(base_dict[f"c{idx}"]) for idx in range(6)]
    expected_list[1] = get_sharpe_float(rerun_list)
    assert variance_dict["design_count"] == 6 and variance_dict["quarter_count_list"] == [5] * 6
    assert abs(variance_dict["variance"] - float(np.var(expected_list, ddof=1))) < 1e-12
    assert variance_dict["run_id_list"] == ["run_a", "run_b", "run_c"]
    # THE REFERENCE: BUILT, WRITTEN, READ BACK; EDITED, MISSING OR TOO SMALL IS REFUSED
    import datetime as datetime_module
    reference_dict = build_v_reference_dict(log_str, "tester", "test", datetime_module.datetime(2026, 11, 12, 17, 0, 0))
    assert reference_dict["variance"] == variance_dict["variance"] and reference_dict["design_count"] == 6
    assert reference_dict["built_ts"] == "2026-11-12T17:00:00" and len(reference_dict["content_sha256"]) == 64
    reference_path_str = os.path.join(TEMP_ROOT_STR, "v_reference_test.json")
    with open(reference_path_str, "w", encoding="utf-8") as json_file:
        json.dump(reference_dict, json_file)
    read_dict = read_v_reference_dict(reference_path_str)
    assert read_dict["variance"] == reference_dict["variance"] and len(read_dict["file_sha256"]) == 64
    def expect_reference_error(func_in, text_str_in):
        try:
            func_in()
        except VReferenceError as error:
            assert text_str_in in str(error), str(error)
            return
        raise AssertionError(f"not refused: {text_str_in}")
    edited_path_str = os.path.join(TEMP_ROOT_STR, "v_reference_edited.json")
    with open(edited_path_str, "w", encoding="utf-8") as json_file:
        json.dump({**reference_dict, "variance": reference_dict["variance"] * 2}, json_file)
    expect_reference_error(lambda: read_v_reference_dict(edited_path_str), "content hash")
    expect_reference_error(lambda: read_v_reference_dict(os.path.join(TEMP_ROOT_STR, "no_such_reference.json")), "no V reference")
    # THE PIN (D7; B9 PART 2a, 2026-12-01): THE RUN'S READER ALSO REQUIRES THE FILE'S SHA-256 TO BE THE PINNED ONE
    from so.core.multiple_testing import read_pinned_v_reference_dict
    from so import config as so_config
    assert re.fullmatch(r"[0-9a-f]{64}", so_config.V_REFERENCE_FILE_SHA256)
    assert read_pinned_v_reference_dict(reference_path_str, read_dict["file_sha256"])["variance"] == reference_dict["variance"]
    assert read_pinned_v_reference_dict(reference_path_str, read_dict["file_sha256"].upper())["file_sha256"] == read_dict["file_sha256"]
    expect_reference_error(lambda: read_pinned_v_reference_dict(reference_path_str, "0" * 64), "not the pinned")
    expect_reference_error(lambda: read_pinned_v_reference_dict(reference_path_str), "not the pinned")
    expect_reference_error(lambda: read_pinned_v_reference_dict(edited_path_str, read_dict["file_sha256"]), "content hash")
    small_str = write_v_trial_log_str("v_small_log.csv", {(f"c{idx}", "run_a", "2026-11-11T01:00:00"): base_dict[f"c{idx}"] for idx in range(4)})
    expect_reference_error(lambda: build_v_reference_dict(small_str, "tester"), "gives no spread")
    short_str = write_v_trial_log_str("v_short_log.csv", {(f"c{idx}", "run_a", "2026-11-11T01:00:00"): base_dict[f"c{idx}"][:3] for idx in range(6)})
    expect_reference_error(lambda: build_v_reference_dict(short_str, "tester"), "gives no spread")
    # THE VERDICT: THE REFERENCE'S VARIANCE, LABELLED, THE LIVE SPREAD BESIDE IT; WITHOUT IT THE LIVE SPREAD AS BEFORE
    strategy_pdf = get_month_return_pdf("2010-01-01", [0.012, 0.006] * 24)
    buy_hold_pdf = get_month_return_pdf("2010-01-01", [0.0] * 48)
    easy_baseline_dict = get_hand_baseline_dict(-0.5, -0.5, 100)
    other_reference_dict = {**read_dict, "variance": 0.0123, "design_count": 80}
    used_dict = get_runner_verdict_dict(strategy_pdf, buy_hold_pdf, easy_baseline_dict, LOOK_AHEAD_PASS_STR,
                                        trial_log_path_str_in=log_str, legacy_path_list_in=[],
                                        v_reference_dict_in=other_reference_dict)["multiple_testing_dict"]
    assert used_dict["trial_sharpe_variance_source_str"] == V_SOURCE_REFERENCE_STR
    assert used_dict["trial_sharpe_variance"] == 0.0123 and used_dict["trial_sharpe_design_count"] == 80
    assert used_dict["live_trial_sharpe_variance"] == variance_dict["variance"] and used_dict["live_trial_sharpe_design_count"] == 6
    assert used_dict["v_reference_sha256"] == read_dict["file_sha256"] and used_dict["design_count"] == 6
    live_dict = get_runner_verdict_dict(strategy_pdf, buy_hold_pdf, easy_baseline_dict, LOOK_AHEAD_PASS_STR,
                                        trial_log_path_str_in=log_str, legacy_path_list_in=[])["multiple_testing_dict"]
    assert live_dict["trial_sharpe_variance_source_str"] == "trial_log" and "v_reference_sha256" not in live_dict
    assert live_dict["trial_sharpe_variance"] == variance_dict["variance"]
    assert used_dict["expected_max_sharpe"] != live_dict["expected_max_sharpe"]
    try:
        get_runner_verdict_dict(strategy_pdf, buy_hold_pdf, easy_baseline_dict, LOOK_AHEAD_PASS_STR, trial_log_path_str_in=log_str,
                                legacy_path_list_in=[], v_reference_dict_in={**other_reference_dict, "variance": float("nan")})
        raise AssertionError("a reference without a finite variance was used")
    except VReferenceError:
        pass
    passed("frozen V: latest run per design (reruns not counted twice), reference built and read back, edited / missing / "
           "too small refused, the verdict uses and labels it, the live spread reported beside it")


# FUNCTION: CALENDAR YEARS AND THE REPORT TEXT (REPORTED ONLY; 2026-11-14)
def test_calendar_years_and_report_text():
    """
    Calendar years are counted non-overlapping, a year within the tie band is a tie, partial first and last years are
    flagged, and no verdict part depends on them. The report header says PASS or FAIL and shows the 90% flag, the
    calendar years and the cash-rate row.

    Returns:
        None
    """
    # TWO AND A HALF YEARS: 2010 AHEAD, 2011 TIED, 2012 (HALF) BEHIND
    from so.runner.verdict import get_calendar_year_dict, get_report_payload_dict, get_report_markdown_str
    date_list = list(pd.bdate_range("2010-01-04", "2012-06-29").date)
    buy_hold_pdf = pd.DataFrame({"date": date_list, "daily_return": np.full(len(date_list), 0.0002)})
    strategy_arr = np.array([0.0006 if day.year == 2010 else 0.0002 if day.year == 2011 else -0.0002 for day in date_list])
    strategy_pdf = pd.DataFrame({"date": date_list, "daily_return": strategy_arr})
    year_dict = get_calendar_year_dict(strategy_pdf, buy_hold_pdf)
    assert year_dict["year_count"] == 3 and year_dict["tie_count"] == 1 and year_dict["decisive_count"] == 2
    assert year_dict["ahead_count"] == 1, year_dict
    assert not year_dict["first_year_partial_bool"] and year_dict["last_year_partial_bool"]
    assert [row["year"] for row in year_dict["year_list"]] == [2010, 2011, 2012]
    # THE REPORT TEXT OF A FAILING VERDICT
    from so.runner.verdict import get_runner_verdict_dict
    empty_log_str = os.path.join(TEMP_ROOT_STR, "verdict_year_trial_log.csv")
    verdict_dict = get_runner_verdict_dict(strategy_pdf, buy_hold_pdf, get_hand_baseline_dict(-0.5, -0.5, 100),
                                           LOOK_AHEAD_PASS_STR, trial_log_path_str_in=empty_log_str, legacy_path_list_in=[])
    assert verdict_dict["consistency_dict"]["calendar_year_dict"]["year_count"] == 3
    assert verdict_dict["label_str"] == VERDICT_FAIL_STR and not verdict_dict["verdict_pass_bool"]
    report_dict = get_report_payload_dict(verdict_dict, {"cash_rate_sensitivity_dict": {
        "spread": 0.005, "strategy_total_return": 0.1, "buy_hold_total_return": 0.2, "strategy_above_buy_hold_bool": False}})
    markdown_str = get_report_markdown_str(report_dict)
    assert "## Verdict: FAIL (" in markdown_str and "email" not in markdown_str
    assert "Calendar years (non-overlapping; reported only)" in markdown_str
    assert "with a higher Sharpe ratio or a smaller drawdown:" in markdown_str
    assert "### Cash-rate sensitivity" in markdown_str
    passed("calendar years (non-overlapping, ties, partial years) and the PASS / FAIL report text")


# FUNCTION: THE DISTANCE TO THE BAR (B9 PART 2b; RULE 2026-12-02 A2)
def test_bar_quarter_excess_sharpe():
    """
    The bar is where the deflated Sharpe probability reaches 0.95 (within 1e-9, and below it a hair under); NaN when
    T < 2, when the moments are not finite, when 0.95 is unreachable, and in the verdict when the path's Sharpe is NaN
    (JSON null). It never changes a pass.

    Returns:
        None
    """
    # SEVERAL T, SKEW, KURTOSIS, V AND N (N = 1 IS THE PROBABILISTIC SHARPE RATIO; A NaN V FALLS BACK TO 1 / T)
    from so.core.multiple_testing import get_bar_quarter_excess_sharpe_float, get_deflated_sharpe_dict, get_multiple_testing_verdict_dict
    from so.runner.verdict import get_json_value
    v_float = 0.013139771685914705
    for period_int, skew_float, kurtosis_float, variance_float, design_int in [
            (42, 0.0, 3.0, v_float, 270), (42, -0.8, 6.0, v_float, 270), (42, 0.5, 2.5, v_float, 1),
            (5, 0.0, 3.0, v_float, 270), (42, 0.0, 3.0, float("nan"), 270), (3, 0.0, 3.0, v_float, 270)]:
        bar_float = get_bar_quarter_excess_sharpe_float(period_int, skew_float, kurtosis_float, variance_float, design_int)
        assert np.isfinite(bar_float), (period_int, skew_float, kurtosis_float)
        at_dict = get_deflated_sharpe_dict(bar_float, period_int, skew_float, kurtosis_float, variance_float, design_int)
        below_dict = get_deflated_sharpe_dict(bar_float - 1e-9, period_int, skew_float, kurtosis_float, variance_float, design_int)
        assert at_dict["probability"] >= 0.95 and abs(at_dict["probability"] - 0.95) < 1e-9, at_dict
        assert below_dict["probability"] < 0.95 and bar_float >= at_dict["expected_max_sharpe"]
    assert abs(get_bar_quarter_excess_sharpe_float(42, 0.0, 3.0, v_float, 270) - 0.6077) < 1e-3
    # UNDEFINED AND UNREACHABLE: NaN (T = 10, SKEW -2, KURTOSIS 40: THE PROBABILITY LEVELS OFF NEAR 0.83)
    assert np.isnan(get_bar_quarter_excess_sharpe_float(1, 0.0, 3.0, v_float, 270))
    assert np.isnan(get_bar_quarter_excess_sharpe_float(42, float("nan"), 3.0, v_float, 270))
    assert np.isnan(get_bar_quarter_excess_sharpe_float(10, -2.0, 40.0, v_float, 270))
    assert get_deflated_sharpe_dict(50.0, 10, -2.0, 40.0, v_float, 270)["probability"] < 0.95
    # IN THE VERDICT DICT: FINITE ON A NORMAL PATH, NaN (JSON null) WHEN THE PATH'S SHARPE IS NaN (CONSTANT EXCESS)
    empty_log_str = os.path.join(TEMP_ROOT_STR, "bar_trial_log.csv")
    flat_pdf = get_month_return_pdf("2010-01-01", [0.0] * 36)
    noisy_pdf = get_month_return_pdf("2010-01-01", list(np.random.default_rng(3).normal(0.002, 0.01, 36)))
    noisy_dict = get_multiple_testing_verdict_dict(noisy_pdf, flat_pdf, 0.1, [0.0] * 100, empty_log_str, [])
    assert np.isfinite(noisy_dict["bar_quarter_excess_sharpe"])
    assert noisy_dict["bar_quarter_excess_sharpe"] == get_bar_quarter_excess_sharpe_float(
        noisy_dict["quarter_count"], noisy_dict["quarter_excess_skew"], noisy_dict["quarter_excess_kurtosis"],
        noisy_dict["trial_sharpe_variance"], noisy_dict["design_count"])
    constant_dict = get_multiple_testing_verdict_dict(get_month_return_pdf("2010-01-01", [0.01] * 36), flat_pdf, 0.1,
                                                      [0.0] * 100, empty_log_str, [])
    assert np.isnan(constant_dict["bar_quarter_excess_sharpe"])
    assert get_json_value(constant_dict)["bar_quarter_excess_sharpe"] is None
    passed("distance to the bar: probability 0.95 at the bar and below just under it; NaN when undefined or unreachable")


# FUNCTION: THE report.md LINES OF B9 PART 2b (RULE 2026-12-02 A2)
def test_report_bound_count_bar_and_intraday_lines():
    """
    The p-value says "at least" only after an early stop; the plain count is the registered draws at or above the
    tail's path return; the bar line shows 3 decimals; a daily report keeps the switch count and has no intraday field,
    an intraday report shows non-base sessions and spells and carries the three fields.

    Returns:
        None
    """
    # A FAILING VERDICT WITH 40 OF 100 DRAWS AT OR ABOVE THE PATH (PATH RETURN 0.6; DRAWS 0.0 ... 0.99)
    from so.runner.verdict import (get_runner_verdict_dict, get_report_payload_dict, get_report_markdown_str,
                                   get_registered_at_or_above_tuple, get_json_value, INTRADAY_REPORT_KEY_LIST)
    empty_log_str = os.path.join(TEMP_ROOT_STR, "report_lines_trial_log.csv")
    date_list = list(pd.bdate_range("2010-01-04", "2014-12-31").date)
    buy_hold_pdf = pd.DataFrame({"date": date_list, "daily_return": np.full(len(date_list), 0.0002)})
    rng = np.random.default_rng(7)
    strategy_pdf = pd.DataFrame({"date": date_list, "daily_return": 0.0002 + rng.normal(0.0, 0.003, len(date_list))})
    baseline_dict = get_hand_baseline_dict(-0.5, 0.0, 100)
    baseline_dict["random_timing_return_list"] = [index_int / 100 for index_int in range(100)]
    verdict_dict = get_runner_verdict_dict(strategy_pdf, buy_hold_pdf, baseline_dict, LOOK_AHEAD_PASS_STR,
                                           trial_log_path_str_in=empty_log_str, legacy_path_list_in=[])
    report_dict = get_report_payload_dict(verdict_dict)
    for key_str in INTRADAY_REPORT_KEY_LIST:
        assert key_str not in report_dict["baseline_dict"]
    tail_dict = report_dict["multiple_testing_dict"]["random_timing_tail_dict"]
    tail_dict["path_return_used"] = 0.6
    assert get_registered_at_or_above_tuple(report_dict["multiple_testing_dict"], report_dict["baseline_dict"]) == (40, 100)
    markdown_str = get_report_markdown_str(report_dict)
    assert "Random-timing p-value at least" not in markdown_str and "switches): path above" in markdown_str
    assert "plain random-timing count: 40 of 100 registered draws at or above the path (plain p (k + 1) / (draws + 1) = 0.41)" in markdown_str
    bar_float = report_dict["multiple_testing_dict"]["bar_quarter_excess_sharpe"]
    assert np.isfinite(bar_float) and f"bar {bar_float:.3f} (the Sharpe at which" in markdown_str
    assert re.search(r"Distance to the bar \(reported only; changes no verdict or grade\): path quarterly excess Sharpe "
                     r"-?\d+\.\d{3}, bar \d+\.\d{3} ", markdown_str)
    # AFTER AN EARLY STOP: A BOUND; THE SAME TEXT FROM THE JSON FORM (NaN AS null)
    tail_dict["stopped_early_bool"] = True
    markdown_str = get_report_markdown_str(report_dict)
    assert "Random-timing p-value at least " in markdown_str and "(stopped early: a bound, not an estimate)" in markdown_str
    json_report_dict = get_json_value(report_dict)
    json_report_dict["multiple_testing_dict"]["bar_quarter_excess_sharpe"] = None
    assert "bar n/a (undefined or unreachable)" in get_report_markdown_str(json_report_dict)
    # AN INTRADAY BASELINE: THE THREE COUNTS IN THE REPORT AND IN ITS LINE
    intraday_baseline_dict = {**baseline_dict, "random_timing_non_base_session_count": 37,
                              "random_timing_spell_count": 12, "random_timing_intraday_skip_count": 2,
                              "random_timing_base_pattern": [1.0, 1.0]}
    intraday_dict = get_report_payload_dict(get_runner_verdict_dict(
        strategy_pdf, buy_hold_pdf, intraday_baseline_dict, LOOK_AHEAD_PASS_STR, trial_log_path_str_in=empty_log_str,
        legacy_path_list_in=[]))
    assert {key_str: intraday_dict["baseline_dict"][key_str] for key_str in INTRADAY_REPORT_KEY_LIST} == {
        "random_timing_non_base_session_count": 37, "random_timing_spell_count": 12, "random_timing_intraday_skip_count": 2}
    assert "random_timing_base_pattern" not in intraday_dict["baseline_dict"]
    intraday_markdown_str = get_report_markdown_str(intraday_dict)
    assert "path has 37 non-base sessions in 12 spells; 2 draw entries could not be placed (skipped)" in intraday_markdown_str
    assert "switches): path above" not in intraday_markdown_str
    passed("report lines: p-value bound only after an early stop, plain count, bar to 3 decimals, intraday counts")


# FUNCTION: THE HOLDOUT LABEL (B9 PART 2b; RULE 2026-12-02 A2)
def test_holdout_label():
    """
    Confirmed only when valid (look-ahead pass, no undeclared source) and strictly above buy-and-hold and constant
    exposure; invalid when the look-ahead failed or is pending or a source was undeclared.

    Returns:
        None
    """
    # EVERY CASE
    from so.runner.verdict import get_holdout_label_dict, get_holdout_label_line_str
    above_dict, below_dict = {"pass_bool": True}, {"pass_bool": False}
    constant_above_dict, constant_below_dict = {"constant_pass_bool": True}, {"constant_pass_bool": False}
    assert get_holdout_label_dict(LOOK_AHEAD_PASS_STR, False, above_dict, constant_above_dict)["label_str"] == "confirmed"
    assert get_holdout_label_dict(LOOK_AHEAD_PASS_STR, False, below_dict, constant_above_dict)["label_str"] == "not confirmed"
    assert get_holdout_label_dict(LOOK_AHEAD_PASS_STR, False, above_dict, constant_below_dict)["label_str"] == "not confirmed"
    assert get_holdout_label_dict(LOOK_AHEAD_PASS_STR, False, below_dict, constant_below_dict)["label_str"] == "not confirmed"
    for status_str, undeclared_bool in [(LOOK_AHEAD_FAIL_STR, False), (LOOK_AHEAD_PENDING_STR, False), (LOOK_AHEAD_PASS_STR, True)]:
        label_dict = get_holdout_label_dict(status_str, undeclared_bool, above_dict, constant_above_dict)
        assert label_dict["label_str"] == "invalid" and not label_dict["valid_bool"], (status_str, undeclared_bool)
    label_dict = get_holdout_label_dict(LOOK_AHEAD_PASS_STR, False, above_dict, constant_below_dict)
    assert set(label_dict) == {"label_str", "valid_bool", "return_above_buy_hold_bool", "above_constant_exposure_bool", "rule_str"}
    assert label_dict["return_above_buy_hold_bool"] and not label_dict["above_constant_exposure_bool"]
    line_str = get_holdout_label_line_str(label_dict)
    assert line_str.startswith("Holdout rule: NOT CONFIRMED (valid: yes; total return above buy-and-hold after costs: yes; "
                               "above constant exposure: no). Rule (docs/STAGE1_RESEARCH_PLAN.md section 1.1 point 5)")
    assert get_holdout_label_dict(LOOK_AHEAD_PENDING_STR, True)["label_str"] == "invalid"
    passed("holdout label: confirmed only when valid and above buy-and-hold and constant exposure; invalid otherwise")


# FUNCTION: LEADING KEEPS ARE FILLED WITH THE WINDOW-START WEIGHT BEFORE RANDOM TIMING (M4-01)
def test_random_timing_leading_keeps():
    """
    A fractional path with leading NaN keeps starts at the window-start weight (never cash 0.0), and every draw
    preserves the filled path's time at each weight. Without the fill, some draws would start in cash.

    Returns:
        None
    """
    # 15 LEADING KEEPS, THEN 0.5, THEN 1.0, THEN TRAILING KEEP
    target_arr = np.array([np.nan] * 15 + [0.5] * 30 + [1.0] * 40 + [np.nan], dtype=float)
    filled_arr = get_leading_filled_weight_arr(target_arr, 1.0)
    assert np.allclose(filled_arr[:15], 1.0) and np.isnan(filled_arr[-1])
    assert np.allclose(get_leading_filled_weight_arr([np.nan] * 4, 1.0), [1.0] * 4)
    expected_time_dict = get_weight_time_dict(filled_arr)
    for seed_int in range(42, 62):
        draw_arr = get_random_timing_weight_arr(filled_arr, seed_int)
        assert np.all(np.isfinite(draw_arr)) and float(draw_arr[0]) > 0.0
        assert get_weight_time_dict(draw_arr) == expected_time_dict
    # OLD BEHAVIOUR (UNFILLED): AT LEAST ONE DRAW STARTS WITH NaN (WHICH THE ENGINE STARTED IN CASH 0.0)
    assert any(not np.isfinite(get_random_timing_weight_arr(target_arr, seed_int)[0]) for seed_int in range(42, 542))
    passed("random timing leading keeps: filled at window-start weight, never cash 0.0, same time at each weight")


# FUNCTION: FRACTIONAL RANDOM-TIMING DRAWS USE THE DESIGN'S DEAD BAND (M4-01)
def test_random_timing_dead_band():
    """
    A fractional path whose targets alternate between 0.55 and 0.65 daily under dead band 0.2 has draws with at
    most the path's own rebalance count; at dead band 0, at least one draw rebalances more. Registered and tail
    draws of the same seed give the same return.

    Returns:
        None
    """
    # SYNTHETIC BARS AND DAILY 0.55 / 0.65 TARGETS
    ohlcv_array_dict = get_ohlcv_array_dict(get_synthetic_ohlcv_pdf("2010-06-01", "2010-07-30", seed_in=11))
    session_list = list(ohlcv_array_dict["session_date_list"])
    date1, date2 = session_list[0], session_list[-1]
    target_arr = np.array([0.55 if idx % 2 == 0 else 0.65 for idx in range(len(session_list))], dtype=float)
    target_arr[-1] = np.nan
    path_dict = run_weight_path_dict(ohlcv_array_dict, date1, date2, target_arr, 0.55, dead_band_in=0.2)
    path_rebalance_int = int(path_dict["metric_dict"]["rebalance_count"])
    filled_arr = get_leading_filled_weight_arr(target_arr, 0.55)
    zero_band_rebalance_list = []
    for seed_int in get_random_timing_seed_list(10):
        draw_arr = get_random_timing_weight_arr(filled_arr, seed_int)
        start_weight = float(draw_arr[0])
        dead_band_draw_dict = run_weight_path_dict(ohlcv_array_dict, date1, date2, draw_arr, start_weight, dead_band_in=0.2)
        assert int(dead_band_draw_dict["metric_dict"]["rebalance_count"]) <= path_rebalance_int
        zero_band_draw_dict = run_weight_path_dict(ohlcv_array_dict, date1, date2, draw_arr, start_weight, dead_band_in=0.0)
        zero_band_rebalance_list.append(int(zero_band_draw_dict["metric_dict"]["rebalance_count"]))
    assert any(count_int > path_rebalance_int for count_int in zero_band_rebalance_list)
    # REGISTERED DRAWS AND TAIL DRAW HELPER AGREE FOR THE SAME DEAD BAND AND INITIAL WEIGHT
    prior_only_dict = {**path_dict, "target_weight_arr": target_arr}
    baseline_dict = get_runner_baseline_dict(ohlcv_array_dict, date1, date2, prior_only_dict, seed_count_int_in=4,
                                             realized_exposure_bool_in=False, initial_weight_in=0.55,
                                             draw_dead_band_in=0.2)
    direct_list = [get_random_timing_draw_return_float(42 + idx, ohlcv_array_dict, date1, date2, filled_arr,
                                                       draw_dead_band_in=0.2) for idx in range(4)]
    assert np.allclose(direct_list, baseline_dict["random_timing_return_list"], rtol=0, atol=0)
    passed("random timing dead band: draws at dead band 0.2 match path rebalances; dead band 0 rebalances more")


# FUNCTION: LOWER-TIER BEST-WINDOW-REMOVED CHECK (D9, 2026-12-08)
def test_best_window_removed():
    """
    Over 30 months: (i) beating buy-and-hold only inside one 12-month block fails once that block is removed and
    identifies that block; (ii) leading slightly every month passes; (iii) 11 months has 0 windows and fails;
    (iv) equal excess picks the earliest start_month.

    Returns:
        None
    """
    # (i) ONE 12-MONTH BLOCK (2010-07..2011-06) CARRIES THE ENTIRE LEAD; SLIGHT LAG ELSEWHERE
    from so.runner.verdict import get_best_window_removed_dict
    buy_hold_pdf = get_month_return_pdf("2010-01-01", [0.0] * 30)
    one_block_pdf = get_month_return_pdf("2010-01-01", [-0.002] * 6 + [0.02] * 12 + [-0.002] * 12)
    one_window_pdf = get_rolling_month_window_pdf(one_block_pdf, buy_hold_pdf, 12, 1)
    assert float(np.prod(1.0 + one_block_pdf["daily_return"]) - 1.0) > 0.0
    one_dict = get_best_window_removed_dict(one_block_pdf, buy_hold_pdf, one_window_pdf)
    assert not one_dict["pass_bool"] and one_dict["window_count"] == 19
    assert one_dict["best_start_month"] == "2010-07" and one_dict["best_end_month"] == "2011-06"
    assert one_dict["removed_session_count"] == 12
    assert one_dict["strategy_return_without_best"] < one_dict["buy_hold_return_without_best"]
    # (ii) STEADY LEAD EVERY MONTH: STILL AHEAD AFTER THE BEST WINDOW IS REMOVED
    steady_pdf = get_month_return_pdf("2010-01-01", [0.005] * 30)
    steady_window_pdf = get_rolling_month_window_pdf(steady_pdf, buy_hold_pdf, 12, 1)
    steady_dict = get_best_window_removed_dict(steady_pdf, buy_hold_pdf, steady_window_pdf)
    assert steady_dict["pass_bool"] and steady_dict["strategy_return_without_best"] > steady_dict["buy_hold_return_without_best"]
    # (iii) 11 MONTHS: NO 12-MONTH WINDOW, FAILS
    short_buy_hold_pdf = get_month_return_pdf("2010-01-01", [0.0] * 11)
    short_strategy_pdf = get_month_return_pdf("2010-01-01", [0.01] * 11)
    short_window_pdf = get_rolling_month_window_pdf(short_strategy_pdf, short_buy_hold_pdf, 12, 1)
    short_dict = get_best_window_removed_dict(short_strategy_pdf, short_buy_hold_pdf, short_window_pdf)
    assert short_dict["window_count"] == 0 and not short_dict["pass_bool"]
    # (iv) TIE IN EXCESS RETURN: THE EARLIEST START_MONTH WINS
    assert steady_dict["best_start_month"] == "2010-01" and steady_dict["best_end_month"] == "2010-12"
    passed("best-window removed (D9): single-block lead fails, steady lead passes, <12 months fails, tie picks earliest")


# FUNCTION: LOWER-TIER PARTS (a), (b), (c) AND report.md LINE (D2, D9)
def test_lower_tier_parts():
    """
    Every condition of parts (a), (b), (c) flips only the part it belongs to; consistency failing alone does not
    block "reached, (c) to confirm"; the verdict string is never plain "reached"; report.md includes the lower-tier
    line only when lower_tier_dict is present.

    Returns:
        None
    """
    # BASE PASSING INPUTS (CONSISTENCY AND MULTIPLE TESTING BOTH FAIL, STILL REACHES LOWER TIER)
    from so.runner.verdict import (get_lower_tier_dict, get_lower_tier_line_str, get_report_markdown_str,
                                   get_report_payload_dict, LOWER_TIER_REACHED_STR, LOWER_TIER_NOT_REACHED_STR)
    buy_hold_pdf = get_month_return_pdf("2010-01-01", [0.0] * 30)
    steady_pdf = get_month_return_pdf("2010-01-01", [0.005] * 30)
    steady_window_pdf = get_rolling_month_window_pdf(steady_pdf, buy_hold_pdf, 12, 1)
    one_block_pdf = get_month_return_pdf("2010-01-01", [-0.002] * 6 + [0.02] * 12 + [-0.002] * 12)
    one_window_pdf = get_rolling_month_window_pdf(one_block_pdf, buy_hold_pdf, 12, 1)

    def make_verdict_dict(return_bool_in=True, consistency_bool_in=False, baselines_bool_in=True,
                          look_ahead_bool_in=True, window_pdf_in=None):
        return {
            "return_dict": {"pass_bool": return_bool_in},
            "consistency_dict": {"pass_bool": consistency_bool_in, "window_pdf": steady_window_pdf if window_pdf_in is None else window_pdf_in},
            "baseline_dict": {"pass_bool": baselines_bool_in, "constant_pass_bool": baselines_bool_in,
                              "random_pass_bool": baselines_bool_in, "random_timing_beaten_count": 96 if baselines_bool_in else 50,
                              "random_timing_count": 100},
            "look_ahead_dict": {"pass_bool": look_ahead_bool_in},
            "multiple_testing_dict": {"pass_bool": False},
        }
    good_cost_list = [{"slippage_per_share": 0.01, "strategy_total_return": 0.25, "buy_hold_total_return": 0.10},
                      {"slippage_per_share": 0.02, "strategy_total_return": 0.20, "buy_hold_total_return": 0.10}]
    good_cash_dict = {"spread": 0.005, "strategy_above_buy_hold_bool": True}
    good_prereg_dict = {"status_str": "first_run", "protocol_version": "1.0", "derived_from_str": "None.",
                        "amendment_label_str": None}
    reached_dict = get_lower_tier_dict(make_verdict_dict(), good_cost_list, good_cash_dict, good_prereg_dict,
                                       steady_pdf, buy_hold_pdf)
    assert reached_dict["reached_bool"] and reached_dict["verdict_str"] == LOWER_TIER_REACHED_STR
    assert reached_dict["verdict_str"] != "reached" and not reached_dict["consistency_pass_bool"]
    assert reached_dict["part_a_dict"]["pass_bool"] and reached_dict["part_b_dict"]["pass_bool"] and reached_dict["part_c_dict"]["pass_bool"]
    # PART (a) FAILURES
    for bad_verdict_dict, strat_pdf in [
        (make_verdict_dict(return_bool_in=False), steady_pdf),
        (make_verdict_dict(window_pdf_in=one_window_pdf), one_block_pdf),
        (make_verdict_dict(baselines_bool_in=False), steady_pdf),
        (make_verdict_dict(look_ahead_bool_in=False), steady_pdf),
    ]:
        out_dict = get_lower_tier_dict(bad_verdict_dict, good_cost_list, good_cash_dict, good_prereg_dict,
                                       strat_pdf, buy_hold_pdf)
        assert not out_dict["part_a_dict"]["pass_bool"] and out_dict["part_b_dict"]["pass_bool"] and out_dict["part_c_dict"]["pass_bool"]
        assert not out_dict["reached_bool"] and out_dict["verdict_str"] == LOWER_TIER_NOT_REACHED_STR
    # PART (b) FAILURES: EQUAL AT $0.02 (STRICT), MISSING $0.02 ROW, MISSING CASH DICT, FALSE CASH DICT
    equal_cost_list = [{"slippage_per_share": 0.02, "strategy_total_return": 0.10, "buy_hold_total_return": 0.10}]
    no_002_cost_list = [{"slippage_per_share": 0.01, "strategy_total_return": 0.25, "buy_hold_total_return": 0.10}]
    for bad_cost_list, bad_cash_dict in [
        (equal_cost_list, good_cash_dict),
        (no_002_cost_list, good_cash_dict),
        (good_cost_list, None),
        (good_cost_list, {"spread": 0.005, "strategy_above_buy_hold_bool": False}),
    ]:
        out_dict = get_lower_tier_dict(make_verdict_dict(), bad_cost_list, bad_cash_dict, good_prereg_dict,
                                       steady_pdf, buy_hold_pdf)
        assert out_dict["part_a_dict"]["pass_bool"] and not out_dict["part_b_dict"]["pass_bool"] and out_dict["part_c_dict"]["pass_bool"]
        assert not out_dict["reached_bool"] and out_dict["verdict_str"] == LOWER_TIER_NOT_REACHED_STR
    # PART (c): BUG-FIX AMENDMENT PASSES; DATA-DEPENDENT, DERIVED FROM ANOTHER, AND MISSING PREREG FAIL
    bugfix_dict = get_lower_tier_dict(
        make_verdict_dict(), good_cost_list, good_cash_dict,
        {"protocol_version": "1.1", "amendment_label_str": "bug-fix", "derived_from_str": "None."},
        steady_pdf, buy_hold_pdf)
    assert bugfix_dict["part_c_dict"]["pass_bool"] and bugfix_dict["reached_bool"]
    for bad_prereg_dict in [
        {"protocol_version": "1.1", "amendment_label_str": "data-dependent", "derived_from_str": "None."},
        {"protocol_version": "1.0", "amendment_label_str": None, "derived_from_str": "exp12 E1M1"},
        None,
    ]:
        out_dict = get_lower_tier_dict(make_verdict_dict(), good_cost_list, good_cash_dict, bad_prereg_dict,
                                       steady_pdf, buy_hold_pdf)
        assert out_dict["part_a_dict"]["pass_bool"] and out_dict["part_b_dict"]["pass_bool"] and not out_dict["part_c_dict"]["pass_bool"]
        assert not out_dict["reached_bool"] and out_dict["verdict_str"] == LOWER_TIER_NOT_REACHED_STR
    # REPORT.MD LINE: PRESENT WHEN lower_tier_dict IS IN REPORT, ABSENT OTHERWISE
    empty_log_str = os.path.join(TEMP_ROOT_STR, "lower_tier_report_log.csv")
    full_verdict_dict = get_runner_verdict_dict(steady_pdf, buy_hold_pdf, get_hand_baseline_dict(-0.5, -0.5, 100),
                                                LOOK_AHEAD_PASS_STR, trial_log_path_str_in=empty_log_str,
                                                legacy_path_list_in=[])
    without_md_str = get_report_markdown_str(get_report_payload_dict(full_verdict_dict))
    assert "Lower tier (for Nicolas; never a pass; not shown to agents):" not in without_md_str
    with_md_str = get_report_markdown_str(get_report_payload_dict(full_verdict_dict, {"lower_tier_dict": reached_dict}))
    assert get_lower_tier_line_str(reached_dict) in with_md_str
    assert "Lower tier (for Nicolas; never a pass; not shown to agents): REACHED, (C) TO CONFIRM" in with_md_str
    assert "idea: to confirm by Nicolas" in with_md_str
    passed("lower tier parts (a), (b), (c), strict checks, never plain 'reached', and report.md line")


# FUNCTION: NO KEY OF lower_tier_dict MATCHES check_equivalence.IGNORED_KEY_PATTERN
def test_lower_tier_keys_not_skipped():
    """
    Every key at every depth of a full lower_tier_dict must not match check_equivalence.IGNORED_KEY_PATTERN so
    equivalence checks never skip it silently.

    Returns:
        None
    """
    # IMPORT check_equivalence THE SAME WAY tests/test_tools.py DOES
    from so.runner.verdict import get_lower_tier_dict
    scripts_dir_str = os.path.join(WORKSPACE_PATH_STR, "scripts")
    if scripts_dir_str not in sys.path:
        sys.path.insert(0, scripts_dir_str)
    import check_equivalence
    buy_hold_pdf = get_month_return_pdf("2010-01-01", [0.0] * 30)
    steady_pdf = get_month_return_pdf("2010-01-01", [0.005] * 30)
    empty_log_str = os.path.join(TEMP_ROOT_STR, "lower_tier_keys_log.csv")
    verdict_dict = get_runner_verdict_dict(steady_pdf, buy_hold_pdf, get_hand_baseline_dict(-0.5, -0.5, 100),
                                           LOOK_AHEAD_PASS_STR, trial_log_path_str_in=empty_log_str,
                                           legacy_path_list_in=[])
    lower_tier_dict = get_lower_tier_dict(
        verdict_dict,
        [{"slippage_per_share": 0.02, "strategy_total_return": 0.20, "buy_hold_total_return": 0.10}],
        {"spread": 0.005, "strategy_above_buy_hold_bool": True},
        {"protocol_version": "1.0", "derived_from_str": "None.", "amendment_label_str": None},
        steady_pdf, buy_hold_pdf)

    def check_keys(value_in, prefix_str_in=""):
        if isinstance(value_in, dict):
            for key_str, child_value in value_in.items():
                assert not check_equivalence.IGNORED_KEY_PATTERN.search(str(key_str)), f"skipped key {prefix_str_in}{key_str}"
                check_keys(child_value, f"{prefix_str_in}{key_str}.")
        elif isinstance(value_in, list):
            for item_value in value_in:
                check_keys(item_value, prefix_str_in)
    check_keys(lower_tier_dict)
    passed("lower_tier_dict keys: none match check_equivalence.IGNORED_KEY_PATTERN at any depth")


# RUN THE SUITE
if __name__ == "__main__":
    # RUN EVERY CHECK, THEN REMOVE A TEMPORARY FOLDER THIS FILE CREATED
    try:
        test_return_verdict_parts()
        test_consistency_verdict_parts()
        test_baseline_verdict_parts()
        test_pass_needs_every_part()
        test_calendar_years_and_report_text()
        test_multiple_testing_parts()
        test_bar_quarter_excess_sharpe()
        test_report_bound_count_bar_and_intraday_lines()
        test_holdout_label()
        test_best_window_removed()
        test_lower_tier_parts()
        test_lower_tier_keys_not_skipped()
        test_v_reference()
        test_random_timing_tail_count()
        test_random_timing_leading_keeps()
        test_random_timing_dead_band()
        test_baselines_reproducible_and_constant_one_equals_buy_hold()
        test_random_timing_preserves_time_two_three_four_weights()
        test_random_timing_one_exit_spreads_over_the_window()
        test_random_timing_no_spells_returns_itself()
        test_random_timing_preserves_ninety_four_percent_invested()
        test_crashed_run_leaves_no_manifest()
        test_dirty_sibling_experiment_folder_is_refused()
        test_trailing_baselines_use_realized_position()
        print("\nAll runner verdict tests passed ✅")
    finally:
        paths.HOLDOUT_WINDOWS_FILE_PATH_STR = REAL_WINDOWS_PATH_STR
        os.environ.pop("SO_HOLDOUT_PATH", None)
        os.environ.pop("SO_HOLDOUT_EVALUATION_TOKEN", None)
        os.environ.pop("SO_QUARANTINE_PATH", None)
        if OWNED_TEMP_BOOL:
            shutil.rmtree(TEMP_ROOT_STR, ignore_errors=True)
            if _CURRENT_DATA_PATH_STR:
                os.environ["SO_DATA_PATH"] = _CURRENT_DATA_PATH_STR
            else:
                os.environ.pop("SO_DATA_PATH", None)
