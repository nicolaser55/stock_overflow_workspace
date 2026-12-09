import json
import os
import numpy as np
import pandas as pd
# IMPORT THE SHARED CONFIGURATION (THRESHOLDS, DISPLAY)
from so import config, paths
# IMPORT THE SUCCESS CRITERIA AND THE ROLLING MONTH WINDOWS
from so.core.evaluation import (get_chained_daily_return_pdf, get_success_criteria_dict, get_rolling_month_window_pdf,
                                get_report_float_str)
# IMPORT THE MULTIPLE-TESTING PART
from so.core.multiple_testing import get_multiple_testing_verdict_dict

"""
Runner Verdict, Report And Manifest (infrastructure step 4b-1b)

One shared function, applied to the prior-only path:

    return       total return strictly above buy-and-hold passes; anything else fails (decided by Nicolas on
                 2026-11-14: the success rule is "beats buy-and-hold"). Whether the path reaches the comparable band
                 (at least 90% of buy-and-hold) with a higher Sharpe ratio or a smaller max drawdown is reported as
                 comparable_with_secondary_bool, for information only: it never passes the part. Numbers come from
                 so.core.evaluation.get_success_criteria_dict (comparable floor, Sharpe, drawdown).
    consistency  ahead of buy-and-hold on at least 60% of the decisive rolling 12-month windows, stepped monthly. A
                 window within +/- RUNNER_CONSISTENCY_TIE_TOLERANCE of buy-and-hold is a tie and is not counted;
                 fewer than RUNNER_CONSISTENCY_MIN_DECISIVE_WINDOWS decisive windows fails (audit S1, 2026-10-25: a
                 design invested like buy-and-hold in most windows lost every tied window under the old rule).
                 The calendar years ahead (non-overlapping; first and last years may be partial) are reported
                 beside it as calendar_year_dict, for information only (2026-11-14).
    baselines    total return strictly above the constant-exposure baseline and above at least 95% of the random
                 draws.
    look-ahead   "pass" or "fail" from the automatic truncation and perturbation check (4b-1c). "pending" is not a
                 pass (only used when that check is skipped).
    multiple testing  the deflated Sharpe ratio of quarterly excess returns and a Bonferroni random-timing test, both
                 scaled by N, the number of designs tried on the development data (so.core.multiple_testing; audit
                 B5, 2026-10-25).

The verdict is "pass" only if every part passes (a pass means "not rejected", audit pending; never "proven").
look-ahead "pending" is not a pass. Otherwise "fail", listing what failed. Until 2026-11-14 the labels were
"email-worthy" and "not email-worthy"; earlier rows of docs/RESULTS_LOG.md keep those words.

report.json holds every number behind the verdict. report.md is a short readable summary. manifest.json is written
last, so a manifest only exists for a finished run.
"""

# FILES WRITTEN IN THE RUN FOLDER
REPORT_JSON_FILE_STR = "report.json"
REPORT_MD_FILE_STR = "report.md"
MANIFEST_FILE_STR = "manifest.json"
MANIFEST_TMP_FILE_STR = "manifest.json.tmp"
# LOOK-AHEAD STATUSES (4B-1C FILLS PASS OR FAIL)
LOOK_AHEAD_PENDING_STR = "pending"
LOOK_AHEAD_PASS_STR = "pass"
LOOK_AHEAD_FAIL_STR = "fail"
LOOK_AHEAD_STATUS_SET = {LOOK_AHEAD_PENDING_STR, LOOK_AHEAD_PASS_STR, LOOK_AHEAD_FAIL_STR}
# VERDICT LABELS (2026-11-14; BEFORE: "email-worthy" / "not email-worthy")
VERDICT_PASS_STR = "pass"
VERDICT_FAIL_STR = "fail"
# B9 PART 2b: THE INTRADAY baseline_dict FIELDS THE REPORT CARRIES (INTRADAY DESIGNS ONLY; REVIEW A6)
INTRADAY_REPORT_KEY_LIST = ["random_timing_non_base_session_count", "random_timing_spell_count",
                            "random_timing_intraday_skip_count"]
# B9 PART 2b: DECIMALS OF THE DISTANCE-TO-THE-BAR LINE (DECIDED 2026-12-01; report.json KEEPS THE FULL VALUE)
BAR_DECIMALS_INT = 3
# B9 PART 2b: THE HOLDOUT LABEL (STAGE 1 PLAN SECTION 1.1 POINT 5; REVIEW A12)
HOLDOUT_LABEL_CONFIRMED_STR = "confirmed"
HOLDOUT_LABEL_NOT_CONFIRMED_STR = "not confirmed"
HOLDOUT_LABEL_INVALID_STR = "invalid"
HOLDOUT_RULE_STR = ("Rule (docs/STAGE1_RESEARCH_PLAN.md section 1.1 point 5): a valid evaluation (look-ahead pass, no "
                    "undeclared source) is confirmed when its total return after costs is strictly above buy-and-hold "
                    "and strictly above constant exposure over the window; the development verdict above cannot pass "
                    "on one year and is not the holdout rule.")
# LOWER TIER (DOCS/STAGE1_RESEARCH_PLAN.MD 1.1 POINT 4; 2026-11-17; D2 AND D9, 2026-12-08)
LOWER_TIER_SLIPPAGE_PER_SHARE = 0.02
LOWER_TIER_REACHED_STR = "reached, (c) to confirm"
LOWER_TIER_NOT_REACHED_STR = "not reached"
LOWER_TIER_IDEA_TO_CONFIRM_STR = "to confirm by Nicolas"
LOWER_TIER_RULE_STR = ("Rule (docs/STAGE1_RESEARCH_PLAN.md section 1.1 point 4; lower tier 2026-11-17; D2 and D9 "
                       "2026-12-08): a development run reaches the lower tier when (a) return, baselines, look-ahead "
                       "and the best-12-month-window-removed check all pass, (b) total return stays strictly above "
                       "buy-and-hold at $0.02 slippage and under the cash-rate sensitivity spread, and (c) the version "
                       "is 1.0 or a bug-fix amendment with Derived from: none, plus Nicolas confirms the idea was "
                       "recorded in docs/IDEA_LIST.md before the first run. Never a pass; not shown to agents.")


# FUNCTION: JSON-SAFE SCALARS AND NESTED STRUCTURES
def get_json_value(value_in):
    """
    NaN and Inf become None. DataFrames become lists of row dicts.

    Args:
        value_in: Any value

    Returns:
        object: JSON-serializable value
    """
    # LEAVES
    if value_in is None:
        return None
    if isinstance(value_in, (bool, str)):
        return value_in
    if isinstance(value_in, (np.bool_,)):
        return bool(value_in)
    if isinstance(value_in, (int, np.integer)):
        return int(value_in)
    if isinstance(value_in, (float, np.floating)):
        value_float = float(value_in)
        return value_float if np.isfinite(value_float) else None
    if isinstance(value_in, pd.Timestamp):
        return None if pd.isna(value_in) else str(value_in.date())
    if isinstance(value_in, dict):
        return {str(key): get_json_value(value) for key, value in value_in.items()}
    if isinstance(value_in, pd.DataFrame):
        return get_json_value(value_in.to_dict(orient="records"))
    if isinstance(value_in, (list, tuple, np.ndarray)):
        return [get_json_value(value) for value in list(value_in)]
    return str(value_in)


# FUNCTION: THE VIEW.json STAMP IN A DATA ROOT
def get_view_stamp_dict(root_str_in=None):
    """
    window_start and built_ts when VIEW.json is present and readable. None when the file is missing. A broken file
    is None as well: the run guard check_development_view already refused a stale stamp when that check is on.

    Args:
        root_str_in (str | None): Data root (None = the development SO_DATA_PATH root)

    Returns:
        dict | None: Stamp fields, or None
    """
    # THE CALLER PASSES THE QUARANTINE ROOT ON A HOLDOUT RUN; DEVELOPMENT LEAVES THIS AT THE VIEW
    root_str = paths.get_data_root_str() if root_str_in is None else str(root_str_in)
    view_path_str = root_str.rstrip("\\/") + "/VIEW.json"
    if not os.path.isfile(view_path_str):
        return None
    try:
        with open(view_path_str, "r", encoding="utf-8") as view_file:
            view_dict = json.load(view_file)
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return None
    if not isinstance(view_dict, dict):
        return None
    return {"window_start": view_dict.get("window_start"), "built_ts": view_dict.get("built_ts"),
            "window_id": view_dict.get("window_id"), "window_end": view_dict.get("window_end"),
            "manifest_sha256": view_dict.get("manifest_sha256")}


# FUNCTION: WRITE A JSON FILE (UTF-8, INDENTED)
def write_json_file(file_path_str_in, payload_in):
    """
    Overwrites the file. Used only for files this run created.

    Args:
        file_path_str_in (str): Path
        payload_in (dict | list): JSON payload

    Returns:
        None
    """
    # THE FOLDER IS CREATED HERE
    os.makedirs(os.path.dirname(file_path_str_in), exist_ok=True)
    with open(file_path_str_in, "w", encoding="utf-8") as json_file:
        json.dump(get_json_value(payload_in), json_file, indent=2)
        json_file.write("\n")


# FUNCTION: THE RETURN PART OF THE VERDICT
def get_return_verdict_dict(success_dict_in):
    """
    Strictly above buy-and-hold passes (primary_success; decided 2026-11-14). Everything else fails, with the reason
    comparable_with_secondary, comparable_without_secondary or below_comparable. comparable_with_secondary_bool
    (comparable band with a higher Sharpe or a smaller drawdown) is reported whether or not the part passes.

    Args:
        success_dict_in (dict): Output of get_success_criteria_dict

    Returns:
        dict: pass_bool, reason_str, and the numbers
    """
    # THE NUMBERS ARE ALREADY COMPUTED
    strategy_return = float(success_dict_in["strategy_total_return"])
    buy_hold_return = float(success_dict_in["buy_hold_total_return"])
    comparable_bool = bool(success_dict_in["comparable_return"])
    secondary_bool = bool(success_dict_in["secondary_success"])
    if bool(success_dict_in["primary_success"]):
        pass_bool, reason_str = True, "total_return_above_buy_hold"
    elif comparable_bool and secondary_bool:
        pass_bool, reason_str = False, "comparable_with_secondary"
    elif comparable_bool:
        pass_bool, reason_str = False, "comparable_without_secondary"
    else:
        pass_bool, reason_str = False, "below_comparable"
    return {"pass_bool": bool(pass_bool), "reason_str": reason_str, "strategy_total_return": strategy_return,
            "buy_hold_total_return": buy_hold_return, "comparable_return": comparable_bool,
            "comparable_floor": float(success_dict_in["comparable_floor"]),
            "strategy_sharpe_ratio": float(success_dict_in["strategy_sharpe_ratio"]),
            "buy_hold_sharpe_ratio": float(success_dict_in["buy_hold_sharpe_ratio"]),
            "strategy_max_drawdown": float(success_dict_in["strategy_max_drawdown"]),
            "buy_hold_max_drawdown": float(success_dict_in["buy_hold_max_drawdown"]),
            "secondary_sharpe": bool(success_dict_in["secondary_sharpe"]),
            "secondary_drawdown": bool(success_dict_in["secondary_drawdown"]),
            "secondary_success": secondary_bool,
            "comparable_with_secondary_bool": bool(comparable_bool and secondary_bool)}


# FUNCTION: CALENDAR YEARS AHEAD OF BUY-AND-HOLD (REPORTED ONLY; 2026-11-14)
def get_calendar_year_dict(strategy_return_pdf_in, buy_hold_return_pdf_in, tie_tolerance_in=None):
    """
    Each calendar year's chained return of the path and of buy-and-hold (non-overlapping; the first and last years of
    the span may be partial). A year within the consistency tie band is a tie. Information only: no verdict part
    reads it.

    Args:
        strategy_return_pdf_in, buy_hold_return_pdf_in (pd.DataFrame): date, daily_return
        tie_tolerance_in (float | None): Tie band on the absolute excess return (None = RUNNER_CONSISTENCY_TIE_TOLERANCE)

    Returns:
        dict: year_count, tie_count, decisive_count, ahead_count, first_year_partial_bool, last_year_partial_bool, year_list
    """
    # CHAIN EACH SIDE WITHIN THE YEAR
    tie_float = float(config.RUNNER_CONSISTENCY_TIE_TOLERANCE if tie_tolerance_in is None else tie_tolerance_in)
    merged_pdf = strategy_return_pdf_in.merge(buy_hold_return_pdf_in, on="date", suffixes=("_strategy", "_buy_hold"))
    if len(merged_pdf) == 0:
        return {"year_count": 0, "tie_count": 0, "decisive_count": 0, "ahead_count": 0, "first_year_partial_bool": False,
                "last_year_partial_bool": False, "year_list": []}
    date_series = pd.to_datetime(merged_pdf["date"])
    merged_pdf = merged_pdf.assign(year=date_series.dt.year)
    year_list = []
    for year_int, group_pdf in merged_pdf.groupby("year", sort=True):
        strategy_float = float(np.prod(1.0 + group_pdf["daily_return_strategy"].to_numpy(dtype=float)) - 1.0)
        buy_hold_float = float(np.prod(1.0 + group_pdf["daily_return_buy_hold"].to_numpy(dtype=float)) - 1.0)
        excess_float = strategy_float - buy_hold_float
        year_list.append({"year": int(year_int), "session_count": int(len(group_pdf)), "strategy_return": strategy_float,
                          "buy_hold_return": buy_hold_float, "excess_return": excess_float,
                          "tie_bool": bool(abs(excess_float) <= tie_float),
                          "ahead_bool": bool(excess_float > tie_float)})
    first_date, last_date = date_series.min(), date_series.max()
    tie_count = int(sum(row["tie_bool"] for row in year_list))
    return {"year_count": len(year_list), "tie_count": tie_count, "decisive_count": len(year_list) - tie_count,
            "ahead_count": int(sum(row["ahead_bool"] for row in year_list)),
            "first_year_partial_bool": bool(first_date.month > 1 or first_date.day > 7),
            "last_year_partial_bool": bool(last_date.month < 12 or last_date.day < 24), "year_list": year_list}


# FUNCTION: THE CONSISTENCY PART OF THE VERDICT
def get_consistency_verdict_dict(strategy_return_pdf_in, buy_hold_return_pdf_in, window_months_in=None, step_months_in=None,
                                 min_share_in=None, tie_tolerance_in=None, min_decisive_in=None):
    """
    Ahead of buy-and-hold on at least 60% of the decisive rolling 12-month windows, stepped monthly. A window whose
    excess return is within the tie band is not counted. Too few decisive windows fail.

    Args:
        strategy_return_pdf_in, buy_hold_return_pdf_in (pd.DataFrame): date, daily_return
        window_months_in, step_months_in (int | None): Window and step (None = config)
        min_share_in (float | None): Required share of decisive windows (None = config)
        tie_tolerance_in (float | None): Tie band on the absolute excess return (None = config)
        min_decisive_in (int | None): Minimum decisive windows (None = config)

    Returns:
        dict: pass_bool, window_count, tie_count, decisive_count, ahead_count, ahead_share, min_share, window_pdf
    """
    # THE SHARED ROLLING-MONTH TABLE, THEN THE TIE BAND
    window_int = int(config.RUNNER_CONSISTENCY_WINDOW_MONTHS if window_months_in is None else window_months_in)
    step_int = int(config.RUNNER_CONSISTENCY_STEP_MONTHS if step_months_in is None else step_months_in)
    min_share = float(config.RUNNER_CONSISTENCY_MIN_SHARE if min_share_in is None else min_share_in)
    tie_float = float(config.RUNNER_CONSISTENCY_TIE_TOLERANCE if tie_tolerance_in is None else tie_tolerance_in)
    min_decisive_int = int(config.RUNNER_CONSISTENCY_MIN_DECISIVE_WINDOWS if min_decisive_in is None else min_decisive_in)
    window_pdf = get_rolling_month_window_pdf(strategy_return_pdf_in, buy_hold_return_pdf_in, window_int, step_int)
    window_count = int(len(window_pdf))
    if window_count:
        window_pdf = window_pdf.copy()
        window_pdf["tie_bool"] = window_pdf["excess_return"].abs() <= tie_float
    tie_count = int(window_pdf["tie_bool"].sum()) if window_count else 0
    decisive_count = window_count - tie_count
    ahead_count = int((window_pdf["ahead_bool"] & ~window_pdf["tie_bool"]).sum()) if window_count else 0
    ahead_share = float(ahead_count / decisive_count) if decisive_count else float("nan")
    enough_bool = decisive_count >= max(1, min_decisive_int)
    pass_bool = bool(enough_bool and ahead_share >= min_share)
    return {"pass_bool": pass_bool, "window_count": window_count, "tie_count": tie_count,
            "decisive_count": int(decisive_count), "ahead_count": ahead_count, "ahead_share": ahead_share,
            "min_share": min_share, "tie_tolerance": tie_float, "min_decisive_count": min_decisive_int,
            "enough_decisive_bool": bool(enough_bool), "window_months": window_int, "step_months": step_int,
            "window_pdf": window_pdf,
            "calendar_year_dict": get_calendar_year_dict(strategy_return_pdf_in, buy_hold_return_pdf_in, tie_float)}


# FUNCTION: THE BASELINE PART OF THE VERDICT
def get_baseline_verdict_dict(strategy_total_return_in, baseline_dict_in, beat_share_in=None):
    """
    Strictly above the constant-exposure total return, and strictly above at least 95% of the random draws.

    Args:
        strategy_total_return_in (float): Prior-only total return
        baseline_dict_in (dict): Output of get_runner_baseline_dict
        beat_share_in (float | None): Required share of random draws (None = config)

    Returns:
        dict: pass_bool, constant and random comparisons
    """
    # THE PATH MUST BE STRICTLY ABOVE EACH COMPARISON
    min_share = float(config.RUNNER_RANDOM_TIMING_BEAT_SHARE if beat_share_in is None else beat_share_in)
    strategy_return = float(strategy_total_return_in)
    constant_return = float(baseline_dict_in["constant_exposure_total_return"])
    random_list = [float(value) for value in list(baseline_dict_in.get("random_timing_return_list") or [])]
    random_count = int(len(random_list))
    beaten_count = int(sum(value < strategy_return for value in random_list))
    beaten_share = float(beaten_count / random_count) if random_count else float("nan")
    constant_pass_bool = bool(strategy_return > constant_return)
    random_pass_bool = bool(random_count > 0 and beaten_share >= min_share)
    return {"pass_bool": bool(constant_pass_bool and random_pass_bool),
            "constant_exposure_total_return": constant_return,
            "constant_exposure_weight": float(baseline_dict_in.get("constant_exposure_weight", np.nan)),
            "constant_pass_bool": constant_pass_bool,
            "random_timing_return_list": random_list, "random_timing_count": random_count,
            "random_timing_beaten_count": beaten_count, "random_timing_beaten_share": beaten_share,
            "random_timing_min_share": min_share, "random_pass_bool": random_pass_bool,
            "random_timing_switch_count": int(baseline_dict_in.get("random_timing_switch_count", 0)),
            "random_timing_seed_list": list(baseline_dict_in.get("random_timing_seed_list") or []),
            "buy_hold_total_return": float(baseline_dict_in.get("buy_hold_total_return", np.nan)),
            "exposure_source_str": str(baseline_dict_in.get("exposure_source_str", "decision_target")),
            **{key_str: int(baseline_dict_in[key_str]) for key_str in INTRADAY_REPORT_KEY_LIST if key_str in baseline_dict_in}}


# FUNCTION: THE LOOK-AHEAD PART OF THE VERDICT
def get_look_ahead_verdict_dict(status_str_in=LOOK_AHEAD_PENDING_STR):
    """
    The automatic look-ahead check fills pass or fail. pending is not a pass.

    Args:
        status_str_in (str): pending, pass, or fail

    Returns:
        dict: status_str, pass_bool
    """
    # UNKNOWN STATUSES ARE TREATED AS PENDING
    status_str = str(status_str_in) if status_str_in in LOOK_AHEAD_STATUS_SET else LOOK_AHEAD_PENDING_STR
    return {"status_str": status_str, "pass_bool": bool(status_str == LOOK_AHEAD_PASS_STR)}


# FUNCTION: THE SHARED VERDICT ON THE PRIOR-ONLY PATH
def get_runner_verdict_dict(strategy_return_pdf_in, buy_hold_return_pdf_in, baseline_dict_in,
                            look_ahead_status_str_in=LOOK_AHEAD_PENDING_STR, trial_log_path_str_in=None,
                            legacy_path_list_in=None, v_reference_dict_in=None):
    """
    One decision rule. "pass" only if return, consistency, baselines, look-ahead and multiple testing all pass.

    Args:
        strategy_return_pdf_in, buy_hold_return_pdf_in (pd.DataFrame): date, daily_return
        baseline_dict_in (dict): Output of get_runner_baseline_dict
        look_ahead_status_str_in (str): pending, pass, or fail
        trial_log_path_str_in (str | None): Trial log that counts the designs tried (None = the shared log)
        legacy_path_list_in (list[str] | None): Pre-reset records (None = records/legacy)
        v_reference_dict_in (dict | None): The frozen V (so.core.multiple_testing.read_v_reference_dict; R4d);
            None = the live spread (synthetic tests)

    Returns:
        dict: parts, failed_list, verdict_pass_bool, label_str, success_dict
    """
    # RETURN NUMBERS FROM THE EXISTING SUCCESS CRITERIA
    success_dict = get_success_criteria_dict(strategy_return_pdf_in, buy_hold_return_pdf_in)
    return_dict = get_return_verdict_dict(success_dict)
    consistency_dict = get_consistency_verdict_dict(strategy_return_pdf_in, buy_hold_return_pdf_in)
    baseline_verdict_dict = get_baseline_verdict_dict(return_dict["strategy_total_return"], baseline_dict_in)
    look_ahead_dict = get_look_ahead_verdict_dict(look_ahead_status_str_in)
    multiple_testing_dict = get_multiple_testing_verdict_dict(
        strategy_return_pdf_in, buy_hold_return_pdf_in, return_dict["strategy_total_return"],
        list(baseline_dict_in.get("random_timing_return_list") or []), trial_log_path_str_in, legacy_path_list_in,
        random_timing_tail_dict_in=baseline_dict_in.get("random_timing_tail_dict"), v_reference_dict_in=v_reference_dict_in)
    failed_list = []
    if not return_dict["pass_bool"]:
        failed_list.append("return")
    if not consistency_dict["pass_bool"]:
        failed_list.append("consistency")
    if not baseline_verdict_dict["pass_bool"]:
        failed_list.append("baselines")
    if not look_ahead_dict["pass_bool"]:
        failed_list.append("look-ahead")
    if not multiple_testing_dict["pass_bool"]:
        failed_list.append("multiple-testing")
    verdict_pass_bool = len(failed_list) == 0
    return {"return_dict": return_dict, "consistency_dict": consistency_dict, "baseline_dict": baseline_verdict_dict,
            "look_ahead_dict": look_ahead_dict, "multiple_testing_dict": multiple_testing_dict, "failed_list": failed_list,
            "verdict_pass_bool": bool(verdict_pass_bool),
            "label_str": VERDICT_PASS_STR if verdict_pass_bool else VERDICT_FAIL_STR,
            "success_dict": success_dict}


# FUNCTION: DAILY RETURNS OF ONE EQUITY CURVE THAT STARTED AT INITIAL CAPITAL
def get_equity_daily_return_pdf(daily_equity_pdf_in, initial_capital_in=config.INITIAL_CAPITAL):
    """
    Args:
        daily_equity_pdf_in (pd.DataFrame): date, equity
        initial_capital_in (float): Starting capital

    Returns:
        pd.DataFrame: date, daily_return
    """
    # THE SAME CHAINING THE SUCCESS CRITERIA ALREADY USE
    return get_chained_daily_return_pdf([daily_equity_pdf_in], initial_capital_in)


# FUNCTION: THE REPORT PAYLOAD (EVERY NUMBER BEHIND THE VERDICT)
def get_report_payload_dict(verdict_dict_in, extra_dict_in=None):
    """
    Args:
        verdict_dict_in (dict): Output of get_runner_verdict_dict
        extra_dict_in (dict | None): Run identity fields folded in

    Returns:
        dict: JSON payload
    """
    # THE PARTS STAY NESTED SO 4B-1C CAN ADD LOOK-AHEAD NUMBERS IN PLACE
    payload_dict = {"label_str": verdict_dict_in["label_str"],
                    "verdict_pass_bool": bool(verdict_dict_in["verdict_pass_bool"]),
                    "failed_list": list(verdict_dict_in["failed_list"]),
                    "return_dict": dict(verdict_dict_in["return_dict"]),
                    "consistency_dict": dict(verdict_dict_in["consistency_dict"]),
                    "baseline_dict": dict(verdict_dict_in["baseline_dict"]),
                    "look_ahead_dict": dict(verdict_dict_in["look_ahead_dict"]),
                    "multiple_testing_dict": dict(verdict_dict_in.get("multiple_testing_dict") or {}),
                    "success_dict": dict(verdict_dict_in["success_dict"])}
    if extra_dict_in:
        payload_dict.update(dict(extra_dict_in))
    return payload_dict


# FUNCTION: THE PLAIN RANDOM-TIMING COUNT OF THE REGISTERED DRAWS (report.md ONLY)
def get_registered_at_or_above_tuple(multiple_dict_in, baseline_dict_in):
    """
    The plain random-timing count (B9 part 2b, review A5): the registered draws (baseline_dict's list) at or above the
    path return the multiple-testing count used (the tail's path_return_used; a NaN draw counts as at or above, as there).

    Args:
        multiple_dict_in (dict): multiple_testing_dict of a report
        baseline_dict_in (dict): baseline_dict of a report

    Returns:
        tuple[int, int] | None: (at or above, registered draws); None when the path return or the draws are missing
    """
    # THE SAME COMPARISON AS so.core.multiple_testing.get_random_timing_count_dict
    tail_dict = multiple_dict_in.get("random_timing_tail_dict") or {}
    path_value = tail_dict.get("path_return_used")
    draw_list = list(baseline_dict_in.get("random_timing_return_list") or [])
    if path_value is None or not np.isfinite(float(path_value)) or not draw_list:
        return None
    path_float = float(path_value)
    at_or_above_int = int(sum(not (value is not None and np.isfinite(float(value)) and float(value) < path_float)
                              for value in draw_list))
    return at_or_above_int, int(len(draw_list))


# FUNCTION: THE DISTANCE-TO-THE-BAR LINE OF report.md (B9 PART 2b; STAGE 1 PLAN SECTION 1.1 POINT 3)
def get_bar_line_str(multiple_dict_in, baseline_dict_in):
    """
    Args:
        multiple_dict_in (dict): multiple_testing_dict of a report
        baseline_dict_in (dict): baseline_dict of a report

    Returns:
        str: One line: the path's quarterly excess Sharpe, the bar (3 decimals), and the plain random-timing count
    """
    # NaN AND None (JSON) BOTH SHOW AS n/a
    def get_three_str(value_in):
        return f"{float(value_in):.{BAR_DECIMALS_INT}f}" if value_in is not None and np.isfinite(float(value_in)) else "n/a"
    bar_value = multiple_dict_in.get("bar_quarter_excess_sharpe")
    bar_str = get_three_str(bar_value)
    if bar_str == "n/a":
        bar_str = "n/a (undefined or unreachable)"
    count_tuple = get_registered_at_or_above_tuple(multiple_dict_in, baseline_dict_in)
    if count_tuple is None:
        count_str = "plain random-timing count: n/a"
    else:
        count_str = (f"plain random-timing count: {count_tuple[0]} of {count_tuple[1]} registered draws at or above the "
                     f"path (plain p (k + 1) / (draws + 1) = {(count_tuple[0] + 1) / (count_tuple[1] + 1):.2f})")
    return (f"Distance to the bar (reported only; changes no verdict or grade): path quarterly excess Sharpe "
            f"{get_three_str(multiple_dict_in.get('quarter_excess_sharpe'))}, bar {bar_str} (the Sharpe at which the "
            f"deflated Sharpe probability reaches {get_report_float_str(multiple_dict_in.get('deflated_sharpe_min', np.nan))}"
            f" with this path's {multiple_dict_in.get('quarter_count')} quarters, skew and kurtosis, N "
            f"{multiple_dict_in.get('design_count')} and the same V); {count_str}.")


# FUNCTION: THE HOLDOUT LABEL (B9 PART 2b; STAGE 1 PLAN SECTION 1.1 POINT 5; REVIEW A12)
def get_holdout_label_dict(look_ahead_status_str_in, undeclared_bool_in, return_dict_in=None, baseline_dict_in=None):
    """
    The written holdout rule: a valid evaluation (look-ahead pass, no undeclared source) whose total return after
    costs is strictly above buy-and-hold and strictly above constant exposure over the window is "confirmed". The
    development verdict cannot pass on one year (24 rolling windows, the DSR at this N), so it is not the holdout rule.

    Args:
        look_ahead_status_str_in (str): The evaluation's look-ahead status (only pass is valid)
        undeclared_bool_in (bool): An undeclared source was read
        return_dict_in (dict | None): The verdict's return part (pass_bool: strictly above buy-and-hold)
        baseline_dict_in (dict | None): The verdict's baseline part (constant_pass_bool: strictly above)

    Returns:
        dict: label_str (confirmed / not confirmed / invalid), valid_bool, return_above_buy_hold_bool,
            above_constant_exposure_bool, rule_str
    """
    # INVALID FIRST; THEN BOTH COMPARISONS STRICTLY ABOVE
    valid_bool = bool(str(look_ahead_status_str_in) == LOOK_AHEAD_PASS_STR and not undeclared_bool_in)
    return_bool = bool((return_dict_in or {}).get("pass_bool", False))
    constant_bool = bool((baseline_dict_in or {}).get("constant_pass_bool", False))
    if not valid_bool:
        label_str = HOLDOUT_LABEL_INVALID_STR
    elif return_bool and constant_bool:
        label_str = HOLDOUT_LABEL_CONFIRMED_STR
    else:
        label_str = HOLDOUT_LABEL_NOT_CONFIRMED_STR
    return {"label_str": label_str, "valid_bool": valid_bool, "return_above_buy_hold_bool": return_bool,
            "above_constant_exposure_bool": constant_bool, "rule_str": HOLDOUT_RULE_STR}


# FUNCTION: THE HOLDOUT LABEL AS ONE LINE (report.md AND scripts/holdout_evaluate.py)
def get_holdout_label_line_str(holdout_label_dict_in):
    """
    Args:
        holdout_label_dict_in (dict): Output of get_holdout_label_dict

    Returns:
        str: One line
    """
    # THE LABEL, THEN EACH CONDITION
    label_dict = holdout_label_dict_in or {}
    yes_no = lambda value_in: "yes" if value_in else "no"
    return (f"Holdout rule: {str(label_dict.get('label_str', '')).upper()} (valid: {yes_no(label_dict.get('valid_bool'))}; "
            f"total return above buy-and-hold after costs: {yes_no(label_dict.get('return_above_buy_hold_bool'))}; "
            f"above constant exposure: {yes_no(label_dict.get('above_constant_exposure_bool'))}). "
            f"{label_dict.get('rule_str', '')}")


# FUNCTION: LOWER-TIER BEST-WINDOW-REMOVED CHECK (D9, 2026-12-08)
def get_best_window_removed_dict(strategy_return_pdf_in, buy_hold_return_pdf_in, window_pdf_in):
    """
    Finds the rolling 12-month window with the largest excess_return (tie -> earliest start_month), removes every
    session in that window's months from both daily-return series, and chains what remains. Passes when the
    strategy's remainder is strictly above buy-and-hold's. No window fails.

    Args:
        strategy_return_pdf_in, buy_hold_return_pdf_in (pd.DataFrame): date, daily_return
        window_pdf_in (pd.DataFrame | list[dict] | None): consistency_dict["window_pdf"]

    Returns:
        dict: pass_bool, window_count, best_start_month, best_end_month, best_excess_return,
              removed_session_count, strategy_return_without_best, buy_hold_return_without_best
    """
    # NORMALIZE THE WINDOW TABLE
    if window_pdf_in is None:
        window_pdf = pd.DataFrame()
    elif isinstance(window_pdf_in, pd.DataFrame):
        window_pdf = window_pdf_in
    else:
        window_pdf = pd.DataFrame(window_pdf_in)
    window_count = int(len(window_pdf))
    if window_count == 0 or "excess_return" not in window_pdf.columns:
        return {"pass_bool": False, "window_count": 0, "best_start_month": None, "best_end_month": None,
                "best_excess_return": float("nan"), "removed_session_count": 0,
                "strategy_return_without_best": float("nan"), "buy_hold_return_without_best": float("nan")}
    valid_pdf = window_pdf.copy()
    valid_pdf["excess_return"] = pd.to_numeric(valid_pdf["excess_return"], errors="coerce")
    valid_pdf = valid_pdf.dropna(subset=["excess_return"])
    if len(valid_pdf) == 0:
        return {"pass_bool": False, "window_count": window_count, "best_start_month": None, "best_end_month": None,
                "best_excess_return": float("nan"), "removed_session_count": 0,
                "strategy_return_without_best": float("nan"), "buy_hold_return_without_best": float("nan")}
    # LARGEST EXCESS RETURN; EARLIEST START_MONTH BREAKS A TIE
    valid_pdf["start_month"] = valid_pdf["start_month"].astype(str)
    valid_pdf["end_month"] = valid_pdf["end_month"].astype(str)
    best_row = valid_pdf.sort_values(["excess_return", "start_month"], ascending=[False, True]).iloc[0]
    best_start_month = str(best_row["start_month"])
    best_end_month = str(best_row["end_month"])
    best_excess_return = float(best_row["excess_return"])
    # REMOVE EVERY SESSION IN THE BEST WINDOW'S MONTHS FROM BOTH SERIES AND CHAIN THE REMAINDER
    merged_pdf = strategy_return_pdf_in.merge(buy_hold_return_pdf_in, on="date", suffixes=("_strategy", "_buy_hold"))
    if len(merged_pdf) == 0:
        return {"pass_bool": False, "window_count": window_count, "best_start_month": best_start_month,
                "best_end_month": best_end_month, "best_excess_return": best_excess_return,
                "removed_session_count": 0, "strategy_return_without_best": float("nan"),
                "buy_hold_return_without_best": float("nan")}
    month_series = pd.to_datetime(merged_pdf["date"]).dt.to_period("M").astype(str)
    in_best_mask = (month_series >= best_start_month) & (month_series <= best_end_month)
    removed_session_count = int(in_best_mask.sum())
    remain_pdf = merged_pdf.loc[~in_best_mask]
    if len(remain_pdf) == 0:
        strategy_without = float("nan")
        buy_hold_without = float("nan")
        pass_bool = False
    else:
        strategy_without = float(np.prod(1.0 + remain_pdf["daily_return_strategy"].to_numpy(dtype=float)) - 1.0)
        buy_hold_without = float(np.prod(1.0 + remain_pdf["daily_return_buy_hold"].to_numpy(dtype=float)) - 1.0)
        pass_bool = bool(np.isfinite(strategy_without) and np.isfinite(buy_hold_without)
                         and strategy_without > buy_hold_without)
    return {"pass_bool": pass_bool, "window_count": window_count, "best_start_month": best_start_month,
            "best_end_month": best_end_month, "best_excess_return": best_excess_return,
            "removed_session_count": removed_session_count, "strategy_return_without_best": strategy_without,
            "buy_hold_return_without_best": buy_hold_without}


# FUNCTION: THE LOWER-TIER ASSESSMENT OF A DEVELOPMENT RUN (D2 AND D9, 2026-12-08)
def get_lower_tier_dict(verdict_dict_in, cost_sensitivity_list_in, cash_rate_sensitivity_dict_in,
                        preregistration_dict_in, strategy_return_pdf_in, buy_hold_return_pdf_in):
    """
    Evaluates parts (a), (b), and the code-checkable half of (c) for the lower tier ("candidate for a small live
    test"; docs/STAGE1_RESEARCH_PLAN.md section 1.1 point 4). Never writes plain "reached": Nicolas confirms the
    second half of (c). Never read by grade.py, manifest.json, visible/ or run_index.csv.

    Args:
        verdict_dict_in (dict): Output of get_runner_verdict_dict
        cost_sensitivity_list_in (list[dict] | None): Cost sensitivity rows
        cash_rate_sensitivity_dict_in (dict | None): Cash-rate sensitivity dict
        preregistration_dict_in (dict | None): Output of check_preregistration_dict
        strategy_return_pdf_in, buy_hold_return_pdf_in (pd.DataFrame): date, daily_return

    Returns:
        dict: verdict_str, reached_bool, part_a_dict, part_b_dict, part_c_dict, idea_condition_str,
              consistency_pass_bool, multiple_testing_pass_bool, rule_str
    """
    # PART (a): RETURN, BEST-WINDOW REMOVED (D9), BASELINES, LOOK-AHEAD
    verdict_dict = verdict_dict_in or {}
    return_dict = verdict_dict.get("return_dict") or {}
    consistency_dict = verdict_dict.get("consistency_dict") or {}
    baseline_dict = verdict_dict.get("baseline_dict") or {}
    look_ahead_dict = verdict_dict.get("look_ahead_dict") or {}
    multiple_testing_dict = verdict_dict.get("multiple_testing_dict") or {}
    return_pass_bool = bool(return_dict.get("pass_bool", False))
    best_window_dict = get_best_window_removed_dict(strategy_return_pdf_in, buy_hold_return_pdf_in,
                                                    consistency_dict.get("window_pdf"))
    best_window_pass_bool = bool(best_window_dict["pass_bool"])
    baselines_pass_bool = bool(baseline_dict.get("pass_bool", False))
    look_ahead_pass_bool = bool(look_ahead_dict.get("pass_bool", False))
    part_a_pass_bool = bool(return_pass_bool and best_window_pass_bool and baselines_pass_bool and look_ahead_pass_bool)
    part_a_dict = {"pass_bool": part_a_pass_bool, "return_pass_bool": return_pass_bool,
                   "best_window_pass_bool": best_window_pass_bool, "best_window_dict": best_window_dict,
                   "baselines_pass_bool": baselines_pass_bool,
                   "constant_pass_bool": bool(baseline_dict.get("constant_pass_bool", False)),
                   "random_pass_bool": bool(baseline_dict.get("random_pass_bool", False)),
                   "random_timing_beaten_count": int(baseline_dict.get("random_timing_beaten_count", 0)),
                   "random_timing_count": int(baseline_dict.get("random_timing_count", 0)),
                   "look_ahead_pass_bool": look_ahead_pass_bool}
    # PART (b): $0.02 SLIPPAGE STRICTLY ABOVE BUY-AND-HOLD AND CASH-RATE SENSITIVITY ABOVE BUY-AND-HOLD
    cost_row_dict = None
    for row_dict in list(cost_sensitivity_list_in or []):
        if isinstance(row_dict, dict) and "slippage_per_share" in row_dict:
            if abs(float(row_dict["slippage_per_share"]) - float(LOWER_TIER_SLIPPAGE_PER_SHARE)) <= 1e-9:
                cost_row_dict = row_dict
                break
    if cost_row_dict is not None:
        cost_strategy_float = float(cost_row_dict.get("strategy_total_return", float("nan")))
        cost_buy_hold_float = float(cost_row_dict.get("buy_hold_total_return", float("nan")))
        cost_pass_bool = bool(np.isfinite(cost_strategy_float) and np.isfinite(cost_buy_hold_float)
                              and cost_strategy_float > cost_buy_hold_float)
    else:
        cost_strategy_float = float("nan")
        cost_buy_hold_float = float("nan")
        cost_pass_bool = False
    cash_present_bool = isinstance(cash_rate_sensitivity_dict_in, dict) and len(cash_rate_sensitivity_dict_in) > 0
    cash_pass_bool = bool(cash_present_bool and cash_rate_sensitivity_dict_in.get("strategy_above_buy_hold_bool") is True)
    part_b_pass_bool = bool(cost_pass_bool and cash_pass_bool)
    part_b_dict = {"pass_bool": part_b_pass_bool, "slippage_per_share": float(LOWER_TIER_SLIPPAGE_PER_SHARE),
                   "cost_row_present_bool": bool(cost_row_dict is not None),
                   "cost_strategy_total_return": cost_strategy_float,
                   "cost_buy_hold_total_return": cost_buy_hold_float, "cost_pass_bool": cost_pass_bool,
                   "cash_row_present_bool": cash_present_bool, "cash_pass_bool": cash_pass_bool}
    # PART (c) CODE HALF: VERSION 1.0 OR BUG-FIX AMENDMENT, AND DERIVED FROM NONE
    record_present_bool = isinstance(preregistration_dict_in, dict) and len(preregistration_dict_in) > 0
    protocol_version_str = str(preregistration_dict_in.get("protocol_version") or "").strip() if record_present_bool else ""
    raw_label = preregistration_dict_in.get("amendment_label_str") if record_present_bool else None
    amendment_label_str = str(raw_label).strip().lower() if raw_label is not None else None
    version_pass_bool = bool(record_present_bool and (protocol_version_str == "1.0" or amendment_label_str == "bug-fix"))
    derived_from_str = str(preregistration_dict_in.get("derived_from_str") or "") if record_present_bool else ""
    derived_norm_str = derived_from_str.strip().rstrip(".").strip().lower()
    derived_from_pass_bool = bool(record_present_bool and derived_norm_str == "none")
    part_c_pass_bool = bool(record_present_bool and version_pass_bool and derived_from_pass_bool)
    part_c_dict = {"pass_bool": part_c_pass_bool, "record_present_bool": record_present_bool,
                   "protocol_version_str": protocol_version_str, "amendment_label_str": amendment_label_str,
                   "version_pass_bool": version_pass_bool, "derived_from_str": derived_from_str,
                   "derived_from_pass_bool": derived_from_pass_bool}
    reached_bool = bool(part_a_pass_bool and part_b_pass_bool and part_c_pass_bool)
    return {"verdict_str": LOWER_TIER_REACHED_STR if reached_bool else LOWER_TIER_NOT_REACHED_STR,
            "reached_bool": reached_bool, "part_a_dict": part_a_dict, "part_b_dict": part_b_dict,
            "part_c_dict": part_c_dict, "idea_condition_str": LOWER_TIER_IDEA_TO_CONFIRM_STR,
            "consistency_pass_bool": bool(consistency_dict.get("pass_bool", False)),
            "multiple_testing_pass_bool": bool(multiple_testing_dict.get("pass_bool", False)),
            "rule_str": LOWER_TIER_RULE_STR}


# FUNCTION: THE LOWER TIER AS ONE LINE (report.md ONLY; D2, D9)
def get_lower_tier_line_str(lower_tier_dict_in):
    """
    Args:
        lower_tier_dict_in (dict): Output of get_lower_tier_dict

    Returns:
        str: One line
    """
    # THE VERDICT, EACH CONDITION AS YES/NO, THE BEST WINDOW MONTHS, AND THE IDEA CONFIRMATION NOTE
    lt_dict = lower_tier_dict_in or {}
    part_a_dict = lt_dict.get("part_a_dict") or {}
    part_b_dict = lt_dict.get("part_b_dict") or {}
    part_c_dict = lt_dict.get("part_c_dict") or {}
    best_dict = part_a_dict.get("best_window_dict") or {}
    yes_no = lambda value_in: "yes" if value_in else "no"
    start_month = best_dict.get("best_start_month")
    end_month = best_dict.get("best_end_month")
    window_str = f"{start_month}..{end_month}" if start_month and end_month else "n/a"
    verdict_upper_str = str(lt_dict.get("verdict_str", LOWER_TIER_NOT_REACHED_STR)).upper()
    idea_str = str(lt_dict.get("idea_condition_str", LOWER_TIER_IDEA_TO_CONFIRM_STR))
    return (f"Lower tier (for Nicolas; never a pass; not shown to agents): {verdict_upper_str} "
            f"(return: {yes_no(part_a_dict.get('return_pass_bool'))}; "
            f"best-window removed [{window_str}]: {yes_no(part_a_dict.get('best_window_pass_bool'))}; "
            f"baselines: {yes_no(part_a_dict.get('baselines_pass_bool'))}; "
            f"look-ahead: {yes_no(part_a_dict.get('look_ahead_pass_bool'))}; "
            f"cost $0.02: {yes_no(part_b_dict.get('cost_pass_bool'))}; "
            f"cash rate: {yes_no(part_b_dict.get('cash_pass_bool'))}; "
            f"version/amendment: {yes_no(part_c_dict.get('version_pass_bool'))}; "
            f"derived-from none: {yes_no(part_c_dict.get('derived_from_pass_bool'))}; "
            f"idea: {idea_str}).")


# FUNCTION: A SHORT MARKDOWN SUMMARY OF THE VERDICT
def get_report_markdown_str(report_dict_in):
    """
    Args:
        report_dict_in (dict): Output of get_report_payload_dict

    Returns:
        str: Markdown
    """
    # DISPLAY NUMBERS USE THE SHARED REPORT DECIMALS
    return_dict = report_dict_in["return_dict"]
    consistency_dict = report_dict_in["consistency_dict"]
    baseline_dict = report_dict_in["baseline_dict"]
    look_ahead_dict = report_dict_in["look_ahead_dict"]
    run_id_str = str(report_dict_in.get("run_id_str") or "")
    experiment_str = str(report_dict_in.get("experiment_name_str") or "")
    line_list = [f"# Run {run_id_str}".rstrip(), ""]
    if experiment_str:
        line_list.append(f"Experiment: {experiment_str}")
        line_list.append("")
    if report_dict_in["failed_list"]:
        line_list.append(f"## Verdict: FAIL ({', '.join(report_dict_in['failed_list'])})")
        line_list.append("")
        line_list.append("Failed: " + ", ".join(report_dict_in["failed_list"]) + ".")
    else:
        line_list.append("## Verdict: PASS, audit pending")
        line_list.append("")
        line_list.append("Every part passed. A pass means \"not rejected\", not \"proven\"; the audit and the holdout follow.")
    holdout_label_dict = report_dict_in.get("holdout_label_dict") or {}
    if holdout_label_dict:
        line_list.extend(["", get_holdout_label_line_str(holdout_label_dict)])
    lower_tier_dict = report_dict_in.get("lower_tier_dict") or {}
    if lower_tier_dict:
        line_list.extend(["", get_lower_tier_line_str(lower_tier_dict)])
    grade_dict = report_dict_in.get("grade_dict") or {}
    if grade_dict:
        line_list.extend(["", f"Grade (what the planner sees): {grade_dict.get('grade_str')}; "
                              f"{grade_dict.get('reason_str')} ({grade_dict.get('reason_code_str')})."])
    line_list.extend(["", "### Return", ""])
    basis_str = str(report_dict_in.get("return_basis_str") or "price_only")
    if basis_str == "total_return":
        line_list.append("Total returns on both sides: SPY dividends credited at the ex-date open; cash earns the 3-month T-bill rate.")
        income_dict = report_dict_in.get("income_dict") or {}
        strategy_income_dict, buy_hold_income_dict = income_dict.get("strategy") or {}, income_dict.get("buy_hold") or {}
        if strategy_income_dict or buy_hold_income_dict:
            line_list.append(
                f"Credited (dollars): strategy dividends {get_report_float_str(strategy_income_dict.get('dividend_income', np.nan))}, "
                f"interest {get_report_float_str(strategy_income_dict.get('interest_income', np.nan))}; buy-and-hold dividends "
                f"{get_report_float_str(buy_hold_income_dict.get('dividend_income', np.nan))}, interest "
                f"{get_report_float_str(buy_hold_income_dict.get('interest_income', np.nan))}.")
    else:
        line_list.append("Price returns: no dividends, cash at 0% (a bundle without the total-return schedule).")
    line_list.append(
        f"Prior-only total return {get_report_float_str(return_dict['strategy_total_return'])} vs buy-and-hold "
        f"{get_report_float_str(return_dict['buy_hold_total_return'])}: "
        f"{'pass' if return_dict['pass_bool'] else 'fail'} ({return_dict['reason_str']}; the part passes only "
        f"strictly above buy-and-hold)."
    )
    if "comparable_with_secondary_bool" in return_dict:
        line_list.append(
            f"Comparable return (at least 90% of buy-and-hold) with a higher Sharpe ratio or a "
            f"smaller drawdown: {'yes' if return_dict['comparable_with_secondary_bool'] else 'no'} (reported only; no "
            f"significance test stands behind it).")
    line_list.append(
        f"Sharpe {get_report_float_str(return_dict['strategy_sharpe_ratio'])} vs "
        f"{get_report_float_str(return_dict['buy_hold_sharpe_ratio'])}. "
        f"Max drawdown {get_report_float_str(return_dict['strategy_max_drawdown'])} vs "
        f"{get_report_float_str(return_dict['buy_hold_max_drawdown'])}."
    )
    line_list.extend(["", "### Consistency", ""])
    share_str = get_report_float_str(consistency_dict["ahead_share"]) if np.isfinite(consistency_dict["ahead_share"]) else "n/a"
    line_list.append(
        f"Ahead of buy-and-hold on {consistency_dict['ahead_count']} of {consistency_dict.get('decisive_count', consistency_dict['window_count'])} "
        f"decisive rolling {consistency_dict['window_months']}-month windows ({share_str}; need "
        f"{get_report_float_str(consistency_dict['min_share'])}; {consistency_dict.get('tie_count', 0)} of "
        f"{consistency_dict['window_count']} windows tied within +/-{consistency_dict.get('tie_tolerance', 0):.3f}; at least "
        f"{consistency_dict.get('min_decisive_count', 0)} decisive windows required): "
        f"{'pass' if consistency_dict['pass_bool'] else 'fail'}."
    )
    year_dict = consistency_dict.get("calendar_year_dict") or {}
    if year_dict.get("year_count"):
        partial_list = [label for label, flag in (("first", year_dict.get("first_year_partial_bool")),
                                                  ("last", year_dict.get("last_year_partial_bool"))) if flag]
        line_list.append(
            f"Calendar years (non-overlapping; reported only): ahead in {year_dict['ahead_count']} of "
            f"{year_dict['decisive_count']} decisive years ({year_dict['tie_count']} of {year_dict['year_count']} tied)"
            + (f"; the {' and '.join(partial_list)} year partial." if partial_list else "."))
    line_list.extend(["", "### Baselines", ""])
    line_list.append(
        f"Exposure read from the {str(baseline_dict.get('exposure_source_str', 'decision_target')).replace('_', ' ')}. "
        f"Constant exposure (weight {get_report_float_str(baseline_dict['constant_exposure_weight'])}, "
        f"daily rebalanced): {get_report_float_str(baseline_dict['constant_exposure_total_return'])}. "
        f"Path is above: {'pass' if baseline_dict['constant_pass_bool'] else 'fail'}."
    )
    random_share_str = (get_report_float_str(baseline_dict["random_timing_beaten_share"])
                        if np.isfinite(baseline_dict["random_timing_beaten_share"]) else "n/a")
    if INTRADAY_REPORT_KEY_LIST[0] in baseline_dict:
        # INTRADAY DESIGNS (B9 PART 2b, REVIEW A6): THE DRAWS MOVE SESSIONS AND SPELLS, NOT DAILY SWITCHES
        how_str = (f"the path's non-base sessions moved as whole spells; path has "
                   f"{baseline_dict['random_timing_non_base_session_count']} non-base sessions in "
                   f"{baseline_dict['random_timing_spell_count']} spells; "
                   f"{baseline_dict.get('random_timing_intraday_skip_count', 0)} draw entries could not be placed "
                   f"(skipped)")
    else:
        how_str = (f"switch count may differ from the path only at the two window edges; path has "
                   f"{baseline_dict['random_timing_switch_count']} switches")
    line_list.append(
        f"Random timing ({baseline_dict['random_timing_count']} seeds; same time at each weight as the path; "
        f"{how_str}): path above "
        f"{baseline_dict['random_timing_beaten_count']} of {baseline_dict['random_timing_count']} "
        f"({random_share_str}; need {get_report_float_str(baseline_dict['random_timing_min_share'])}): "
        f"{'pass' if baseline_dict['random_pass_bool'] else 'fail'}."
    )
    line_list.extend(["", "### Look-ahead", ""])
    if look_ahead_dict["status_str"] == LOOK_AHEAD_PENDING_STR:
        line_list.append("pending.")
    elif look_ahead_dict["status_str"] == LOOK_AHEAD_FAIL_STR:
        fail_dict = look_ahead_dict.get("first_fail_dict") or {}
        session_str = str(fail_dict.get("session_date") or "")
        if session_str:
            line_list.append(f"fail (first differing session {session_str}).")
        else:
            line_list.append("fail.")
    else:
        line_list.append(f"{look_ahead_dict['status_str']}.")
    cost_list = report_dict_in.get("cost_sensitivity_list") or []
    if cost_list:
        line_list.extend(["", "### Cost sensitivity (reported, not part of the verdict)", ""])
        for row_dict in cost_list:
            line_list.append(f"Slippage ${float(row_dict['slippage_per_share']):.2f} per share: prior-only "
                             f"{get_report_float_str(row_dict['strategy_total_return'])} vs buy-and-hold "
                             f"{get_report_float_str(row_dict['buy_hold_total_return'])}.")
    cash_dict = report_dict_in.get("cash_rate_sensitivity_dict") or {}
    if cash_dict:
        line_list.extend(["", "### Cash-rate sensitivity (reported, not part of the verdict)", ""])
        line_list.append(f"Cash at the T-bill yield minus {float(cash_dict['spread']):.3f} (floored at 0), standard "
                         f"slippage: prior-only {get_report_float_str(cash_dict['strategy_total_return'])} vs buy-and-hold "
                         f"{get_report_float_str(cash_dict['buy_hold_total_return'])} "
                         f"({'above' if cash_dict.get('strategy_above_buy_hold_bool') else 'not above'} buy-and-hold).")
    multiple_dict = report_dict_in.get("multiple_testing_dict") or {}
    if multiple_dict:
        line_list.extend(["", "### Multiple testing", ""])
        # B9 PART 2b (REVIEW A5): AFTER AN EARLY STOP THE p-VALUE IS A LOWER BOUND, NOT AN ESTIMATE
        stopped_early_bool = bool((multiple_dict.get("random_timing_tail_dict") or {}).get("stopped_early_bool"))
        p_prefix_str = "at least " if stopped_early_bool else ""
        p_suffix_str = " (stopped early: a bound, not an estimate)" if stopped_early_bool else ""
        line_list.append(
            f"Designs tried on the development data (the verdict's N, pilot included: the trial log and "
            f"records/legacy/pilot_designs.csv): {multiple_dict['design_count']} (counted once each; "
            f"{multiple_dict.get('current_design_count', 'n/a')} of them in the trial log). Deflated Sharpe probability "
            f"{get_report_float_str(multiple_dict['deflated_sharpe_probability'])} over {multiple_dict['quarter_count']} "
            f"quarters (need {get_report_float_str(multiple_dict['deflated_sharpe_min'])}; trial spread from "
            f"{str(multiple_dict['trial_sharpe_variance_source_str']).replace('_', ' ')}). Random-timing p-value "
            f"{p_prefix_str}{multiple_dict['random_timing_p']:.2e}{p_suffix_str} (need at most {multiple_dict['random_timing_p_max']:.2e}): "
            f"{'pass' if multiple_dict['pass_bool'] else 'fail'}.")
        tail_dict = multiple_dict.get("random_timing_tail_dict") or {}
        if tail_dict:
            if tail_dict.get("budget_exceeded_bool"):
                how_str = "the draw budget for this N exceeds the allowed maximum, so the test cannot pass"
            elif tail_dict.get("stopped_early_bool"):
                how_str = "stopped early: already more draws at or above the path than the budget allows"
            elif tail_dict.get("extension_bool"):
                how_str = "the full budget was drawn"
            else:
                how_str = "no extra draws (the registered draws decide)"
            line_list.append(
                f"Random timing counted, not fitted: {tail_dict.get('at_or_above_count')} of "
                f"{tail_dict.get('draw_count')} draws at or above the path (budget {tail_dict.get('draw_target')} draws, "
                f"at most {tail_dict.get('at_or_above_max')} allowed; {how_str}); p = (k + 1) / (budget + 1).")
        line_list.append(get_bar_line_str(multiple_dict, baseline_dict))
    unread_dict = report_dict_in.get("unread_dict") or {}
    if unread_dict:
        line_list.extend(["", "### Never-read tail", ""])
        count_value = unread_dict.get("unread_session_count")
        count_int = 0 if count_value is None or (isinstance(count_value, float) and not np.isfinite(count_value)) else int(count_value)
        label_str = str(unread_dict.get("label_str") or "")
        line_list.append(f"{label_str} ({count_int} sessions).")
    line_list.append("")
    return "\r\n".join(line_list)


# FUNCTION: WRITE report.json AND report.md IN THE RUN FOLDER
def write_run_report_dict(run_folder_str_in, report_dict_in):
    """
    Args:
        run_folder_str_in (str): Run folder
        report_dict_in (dict): Output of get_report_payload_dict

    Returns:
        dict: json_path_str, md_path_str
    """
    # JSON FIRST, THEN THE READABLE SUMMARY
    json_path_str = os.path.join(run_folder_str_in, REPORT_JSON_FILE_STR)
    md_path_str = os.path.join(run_folder_str_in, REPORT_MD_FILE_STR)
    write_json_file(json_path_str, report_dict_in)
    with open(md_path_str, "w", encoding="utf-8", newline="") as md_file:
        md_file.write(get_report_markdown_str(report_dict_in))
    return {"json_path_str": json_path_str, "md_path_str": md_path_str}


# FUNCTION: WRITE manifest.json LAST (ATOMIC REPLACE)
def write_run_manifest_dict(run_folder_str_in, manifest_dict_in):
    """
    Writes a temporary file, then replaces manifest.json. A crash before this call leaves no manifest.

    Args:
        run_folder_str_in (str): Run folder
        manifest_dict_in (dict): Manifest payload

    Returns:
        str: Manifest path
    """
    # THE TMP FILE IS REPLACED ONTO THE FINAL NAME
    os.makedirs(run_folder_str_in, exist_ok=True)
    tmp_path_str = os.path.join(run_folder_str_in, MANIFEST_TMP_FILE_STR)
    manifest_path_str = os.path.join(run_folder_str_in, MANIFEST_FILE_STR)
    write_json_file(tmp_path_str, manifest_dict_in)
    os.replace(tmp_path_str, manifest_path_str)
    return manifest_path_str
