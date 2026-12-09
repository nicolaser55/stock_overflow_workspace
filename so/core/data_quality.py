"""
Data Quality Helpers

Provides lightweight runtime validation helpers (`check_var_type`, `pdf_is_empty`, `validate_all_pdf_cols`) used by
file loaders and feature builders across `so.core` and `so.features`, plus a counts-only minute-bar quality check
(`get_bar_quality_count_dict`, `get_bar_quality_signature_str`; audit M5-03) that reports structural and bad-tick
counts without printing or returning any price.
Inputs are arbitrary Python values, pandas DataFrames, and required column name lists; outputs are booleans indicating
whether the type, non-emptiness, and schema checks pass (with optional console alerts), or integer count dicts for the
bar check.
Callers of the boolean helpers must check the return value before using the DataFrame, because those helpers return
`False` rather than raising exceptions.
"""

from datetime import timedelta
import os
import numpy as np
import pandas as pd
from so import config
from so.core.datetime_utils import get_date_range_market_schedule_pdf, ny_tz

# THE SEVEN BAR-QUALITY ISSUE KINDS AND THEIR AGGREGATE COUNT KEYS (AUDIT M5-03)
BAR_QUALITY_KIND_LIST = ["repeated", "short", "no_entry", "outside", "missing", "candle", "tick"]
BAR_QUALITY_KIND_TO_COUNT_KEY_DICT = {
    "repeated": "repeated_timestamp_count",
    "short": "short_session_count",
    "no_entry": "no_entry_bar_session_count",
    "outside": "outside_schedule_bar_count",
    "missing": "missing_session_count",
    "candle": "broken_candle_count",
    "tick": "bad_tick_count",
}
BAR_QUALITY_ALLOW_COLUMN_LIST = ["session_date", "kind", "count", "reason"]

# FUNCTION: CHECK VARIABLE TYPE
def check_var_type(var_in, var_type_in, alert_in=True):
    """
    Checks if a variable is of a specific type.
    
    Args:
        var_in: Variable to check
        var_type_in: Type to check against
    """
    # IF THE VARIABLE IS NOT OF THE SPECIFIED TYPE
    if not isinstance(var_in, var_type_in):
        # DISPLAY INFORMATION
        print(f"❌ Variable is type mismatch!\nExpected Type:\t{var_type_in}\nFound Type:\t{type(var_in)}") if alert_in else None
        # RETURN FALSE
        return False
    # RETURN TRUE
    return True

# FUNCTION: CHECK EMPTY DATAFRAME
def pdf_is_empty(pdf_in, alert_in=True):
    """
    Checks if a dataframe is empty.
    
    Args:
        pdf_in: DataFrame to check
    """
    # CHECK IF THE VARIABLE IS A DATAFRAME
    if not check_var_type(pdf_in, pd.DataFrame):
        # RETURN TRUE
        return True
    # IF THE DATAFRAME IS EMPTY
    if pdf_in.empty:
        # DISPLAY INFORMATION
        print("❌ DataFrame is empty!") if alert_in else None
        # RETURN FALSE
        return True
    # RETURN TRUE
    return False

# FUNCTION: VALIDATE DATAFRAME COLS
def validate_all_pdf_cols(pdf_in, column_str_list_in, alert_in=True):
    """
    Validates the columns of an OHLCV DataFrame.
    
    Args:
        ohlcv_pdf_in: DataFrame containing OHLCV data with columns:
        column_str_list_in: List of required columns
        
    Returns:
        None
        
    Raises:
        TypeError: If input is not a pandas DataFrame
        ValueError: If DataFrame is empty or does not contain required columns
    """
    # CHECK IF THE DATAFRAME IS EMPTY
    if pdf_is_empty(pdf_in):
        # RETURN FALSE
        return False
    # IF THE OHLCV DATAFRAME DOES NOT CONTAIN THE REQUIRED COLUMNS
    if not all(col in pdf_in.columns for col in column_str_list_in):
        # DISPLAY INFORMATION
        print(f"❌ DataFrame does not contain the required columns!\nExpected Cols:\t{column_str_list_in}\nFound Cols:\t{pdf_in.columns.tolist()}") if alert_in else None
        # RETURN FALSE
        return False
    # IF ALL THE COLUMNS ARE VALID
    return True


# FUNCTION: PER-SESSION MINUTE-BAR QUALITY ISSUES OVER A DATE SPAN (AUDIT M5-03)
def get_bar_quality_issue_pdf(ohlcv_pdf_in, first_date_in, last_date_in):
    """
    Returns one row per (session_date, kind) with a count above 0 over sessions from first_date_in to last_date_in
    (inclusive), without printing or returning any price.

    Args:
        ohlcv_pdf_in (pd.DataFrame): Minute bars with timestamp, open, high, low, close
        first_date_in, last_date_in: Inclusive session date bounds (date, Timestamp or YYYY-MM-DD str)

    Returns:
        pd.DataFrame: Columns session_date (datetime.date), kind (str), count (int)
    """
    # IMPORTED HERE: bad_ticks IMPORTS local_file_management, WHICH IMPORTS THIS MODULE (CYCLE)
    from so.core.bad_ticks import get_bad_tick_pdf
    # PARSE SPAN BOUNDS AND BUILD THE NYSE SCHEDULE MAP (market_close_ts IS ALREADY NYSE CLOSE - 1 MIN)
    first_date = pd.Timestamp(first_date_in).date()
    last_date = pd.Timestamp(last_date_in).date()
    schedule_pdf = get_date_range_market_schedule_pdf(str(first_date), str(last_date))
    schedule_map_dict = {}
    if not schedule_pdf.empty:
        for row in schedule_pdf.itertuples(index=False):
            open_ts = pd.Timestamp(row.market_open_ts).tz_convert(ny_tz)
            close_ts = pd.Timestamp(row.market_close_ts).tz_convert(ny_tz)
            schedule_map_dict[open_ts.date()] = (open_ts, close_ts)
    row_dict_list = []
    if ohlcv_pdf_in is None or len(ohlcv_pdf_in) == 0:
        for sched_date in sorted(schedule_map_dict):
            row_dict_list.append({"session_date": sched_date, "kind": "missing", "count": 1})
        return pd.DataFrame(row_dict_list, columns=["session_date", "kind", "count"])
    ts_series = pd.to_datetime(ohlcv_pdf_in["timestamp"], utc=True).dt.tz_convert(ny_tz)
    date_series = ts_series.dt.date
    span_mask = (date_series >= first_date) & (date_series <= last_date)
    span_pdf = ohlcv_pdf_in.loc[span_mask].copy()
    span_ts_series = ts_series.loc[span_mask]
    span_date_series = date_series.loc[span_mask]
    # MISSING SCHEDULED SESSIONS
    present_date_set = set(span_date_series.tolist())
    for sched_date in sorted(schedule_map_dict):
        if sched_date not in present_date_set:
            row_dict_list.append({"session_date": sched_date, "kind": "missing", "count": 1})
    if len(span_pdf) == 0:
        return pd.DataFrame(row_dict_list, columns=["session_date", "kind", "count"])
    # PER-SESSION REPEATED TIMESTAMPS, SHORT SESSIONS, OUTSIDE-SCHEDULE BARS AND MISSING ENTRY BAR
    delay_delta = timedelta(minutes=int(config.TRADING_START_DELAY_MINUTES))
    for session_date, group_ts_series in span_ts_series.groupby(span_date_series, sort=True):
        rep_int = int(group_ts_series.duplicated().sum())
        if rep_int > 0:
            row_dict_list.append({"session_date": session_date, "kind": "repeated", "count": rep_int})
        if len(group_ts_series) < 2:
            row_dict_list.append({"session_date": session_date, "kind": "short", "count": 1})
        bounds_tuple = schedule_map_dict.get(session_date)
        if bounds_tuple is None:
            out_int = int(len(group_ts_series))
            if out_int > 0:
                row_dict_list.append({"session_date": session_date, "kind": "outside", "count": out_int})
            default_open_ts = pd.Timestamp(year=session_date.year, month=session_date.month, day=session_date.day,
                                           hour=9, minute=30, tz=ny_tz)
            if not bool((group_ts_series >= default_open_ts + delay_delta).any()):
                row_dict_list.append({"session_date": session_date, "kind": "no_entry", "count": 1})
        else:
            open_ts, close_ts = bounds_tuple
            out_int = int(((group_ts_series < open_ts) | (group_ts_series > close_ts)).sum())
            if out_int > 0:
                row_dict_list.append({"session_date": session_date, "kind": "outside", "count": out_int})
            if not bool((group_ts_series >= open_ts + delay_delta).any()):
                row_dict_list.append({"session_date": session_date, "kind": "no_entry", "count": 1})
    # BROKEN CANDLES: NON-FINITE OR NON-POSITIVE PRICE, OR HIGH/LOW NOT ENCLOSING OPEN/CLOSE
    price_pdf = span_pdf[["open", "high", "low", "close"]].apply(pd.to_numeric, errors="coerce")
    val_arr = price_pdf.to_numpy(dtype=float)
    finite_positive_mask = np.all(np.isfinite(val_arr) & (val_arr > 0.0), axis=1)
    body_high_arr = np.maximum(val_arr[:, 0], val_arr[:, 3])
    body_low_arr = np.minimum(val_arr[:, 0], val_arr[:, 3])
    envelope_ok_mask = (val_arr[:, 1] >= body_high_arr) & (val_arr[:, 2] <= body_low_arr)
    broken_mask = ~(finite_positive_mask & envelope_ok_mask)
    if bool(np.any(broken_mask)):
        broken_counts = span_date_series.loc[broken_mask].value_counts()
        for session_date, cnt_int in sorted(broken_counts.items()):
            row_dict_list.append({"session_date": session_date, "kind": "candle", "count": int(cnt_int)})
    # BAD TICKS (DECIDED 3% RULE)
    bad_tick_pdf = get_bad_tick_pdf(span_pdf)
    if len(bad_tick_pdf) > 0:
        tick_date_series = pd.to_datetime(bad_tick_pdf["timestamp"], utc=True).dt.tz_convert(ny_tz).dt.date
        tick_counts = tick_date_series.value_counts()
        for session_date, cnt_int in sorted(tick_counts.items()):
            row_dict_list.append({"session_date": session_date, "kind": "tick", "count": int(cnt_int)})
    # SORT DETERMINISTICALLY BY SESSION DATE AND KIND ORDER
    kind_rank_dict = {kind_str: idx for idx, kind_str in enumerate(BAR_QUALITY_KIND_LIST)}
    row_dict_list.sort(key=lambda row_dict: (row_dict["session_date"], kind_rank_dict[row_dict["kind"]]))
    return pd.DataFrame(row_dict_list, columns=["session_date", "kind", "count"])


# FUNCTION: COUNTS-ONLY MINUTE-BAR QUALITY CHECK OVER A DATE SPAN (AUDIT M5-03)
def get_bar_quality_count_dict(ohlcv_pdf_in, first_date_in, last_date_in):
    """
    Counts structural and bad-tick issues over sessions from first_date_in to last_date_in (inclusive) without
    returning or printing any price. Sums get_bar_quality_issue_pdf so both gates share one code path.

    Args:
        ohlcv_pdf_in (pd.DataFrame): Minute bars with timestamp, open, high, low, close
        first_date_in, last_date_in: Inclusive session date bounds (date, Timestamp or YYYY-MM-DD str)

    Returns:
        dict: repeated_timestamp_count, short_session_count, no_entry_bar_session_count,
              outside_schedule_bar_count, missing_session_count, broken_candle_count, bad_tick_count
    """
    # SUM THE PER-SESSION ISSUE TABLE
    issue_pdf = get_bar_quality_issue_pdf(ohlcv_pdf_in, first_date_in, last_date_in)
    count_dict = {key_str: 0 for key_str in BAR_QUALITY_KIND_TO_COUNT_KEY_DICT.values()}
    if not issue_pdf.empty:
        for kind_str, total_int in issue_pdf.groupby("kind")["count"].sum().items():
            count_dict[BAR_QUALITY_KIND_TO_COUNT_KEY_DICT[str(kind_str)]] = int(total_int)
    return count_dict


# FUNCTION: READ AND VALIDATE THE BAR-QUALITY ALLOW-LIST CSV (AUDIT M5-03)
def read_bar_quality_allow_pdf(file_path_str_in):
    """
    Reads records/bar_quality_allow.csv. A missing file is an empty table. A wrong header, an unknown kind, a
    non-positive count, or a repeated (session_date, kind) raises ValueError.

    Args:
        file_path_str_in (str): Path to the allow-list CSV

    Returns:
        pd.DataFrame: Columns session_date (datetime.date), kind (str), count (int), reason (str)
    """
    # A MISSING FILE MEANS AN EMPTY ALLOW-LIST
    if not os.path.isfile(file_path_str_in):
        return pd.DataFrame(columns=BAR_QUALITY_ALLOW_COLUMN_LIST)
    allow_pdf = pd.read_csv(file_path_str_in)
    if list(allow_pdf.columns) != BAR_QUALITY_ALLOW_COLUMN_LIST:
        raise ValueError(f"❌ bar quality allow-list has wrong header: {list(allow_pdf.columns)}")
    if allow_pdf.empty:
        return pd.DataFrame(columns=BAR_QUALITY_ALLOW_COLUMN_LIST)
    # PARSE AND VALIDATE EACH ROW
    parsed_date_series = pd.to_datetime(allow_pdf["session_date"], errors="coerce")
    if bool(parsed_date_series.isna().any()):
        raise ValueError("❌ bar quality allow-list has an invalid session_date.")
    row_dict_list = []
    seen_set = set()
    for row_idx, row in allow_pdf.iterrows():
        session_date = parsed_date_series.loc[row_idx].date()
        kind_str = str(row["kind"]).strip()
        if kind_str not in BAR_QUALITY_KIND_TO_COUNT_KEY_DICT:
            raise ValueError(f"❌ bar quality allow-list has unknown kind: {kind_str!r}")
        try:
            count_int = int(row["count"])
        except (TypeError, ValueError):
            raise ValueError("❌ bar quality allow-list has a non-integer count.")
        if count_int <= 0 or float(row["count"]) != float(count_int):
            raise ValueError("❌ bar quality allow-list count must be a positive integer.")
        key_tup = (session_date, kind_str)
        if key_tup in seen_set:
            raise ValueError(f"❌ bar quality allow-list has repeated (session_date, kind): {session_date} {kind_str}")
        seen_set.add(key_tup)
        reason_str = "" if pd.isna(row["reason"]) else str(row["reason"]).strip()
        row_dict_list.append({"session_date": session_date, "kind": kind_str, "count": count_int, "reason": reason_str})
    return pd.DataFrame(row_dict_list, columns=BAR_QUALITY_ALLOW_COLUMN_LIST)


# FUNCTION: EVALUATE THE BAR-QUALITY GATE AGAINST AN ALLOW-LIST (AUDIT M5-03)
def get_bar_quality_gate_dict(issue_pdf_in, allow_pdf_in, start_date_in):
    """
    Compares pre-window bar-quality issues against the allow-list. Raises if any allow-list row is dated on or after
    start_date_in. Reports unaccepted issues, unmatched allow rows, and the total issue count on or after start_date_in
    as one integer (never dates on or after the window start).

    Args:
        issue_pdf_in (pd.DataFrame): Output of get_bar_quality_issue_pdf
        allow_pdf_in (pd.DataFrame): Output of read_bar_quality_allow_pdf
        start_date_in (datetime.date | str): Active or target holdout window start

    Returns:
        dict: unaccepted (list[dict]), unmatched (list[dict]), window_issue_count (int), pass_bool (bool)
    """
    # REFUSE ANY ALLOW-LIST ENTRY ON OR AFTER THE WINDOW START (NOBODY MAY LOOK THERE)
    start_date = pd.Timestamp(start_date_in).date()
    allow_map_dict = {}
    if allow_pdf_in is not None and len(allow_pdf_in) > 0:
        for row in allow_pdf_in.itertuples(index=False):
            allow_date = pd.Timestamp(row.session_date).date()
            if allow_date >= start_date:
                raise ValueError("❌ bar quality allow-list contains a row on or after the holdout window start.")
            allow_map_dict[(allow_date, str(row.kind))] = int(row.count)
    # SPLIT ISSUES INTO PRE-WINDOW AND WINDOW/FORWARD (COUNTS ONLY ON OR AFTER START)
    before_issue_map_dict = {}
    window_issue_count_int = 0
    if issue_pdf_in is not None and len(issue_pdf_in) > 0:
        for row in issue_pdf_in.itertuples(index=False):
            issue_date = pd.Timestamp(row.session_date).date()
            count_int = int(row.count)
            if issue_date >= start_date:
                window_issue_count_int += count_int
            else:
                before_issue_map_dict[(issue_date, str(row.kind))] = count_int
    # COMPARE EXACT (session_date, kind, count)
    unaccepted_list = [
        {"session_date": session_date, "kind": kind_str, "count": count_int}
        for (session_date, kind_str), count_int in sorted(before_issue_map_dict.items())
        if allow_map_dict.get((session_date, kind_str)) != count_int
    ]
    unmatched_list = [
        {"session_date": session_date, "kind": kind_str, "count": count_int}
        for (session_date, kind_str), count_int in sorted(allow_map_dict.items())
        if before_issue_map_dict.get((session_date, kind_str)) != count_int
    ]
    return {
        "unaccepted": unaccepted_list,
        "unmatched": unmatched_list,
        "window_issue_count": window_issue_count_int,
        "pass_bool": len(unaccepted_list) == 0 and len(unmatched_list) == 0,
    }


# FUNCTION: FORMAT THE BAR QUALITY COUNTS AS A COMPACT SIGNATURE STRING (AUDIT M5-03)
def get_bar_quality_signature_str(count_dict_in):
    """
    Args:
        count_dict_in (dict): Output of get_bar_quality_count_dict

    Returns:
        str: Compact signature such as repeated=0,short=0,no_entry=0,outside=0,missing=0,candle=0,tick=0
    """
    # FIXED ORDER SO --accept-quality MATCHES EXACTLY
    return (f"repeated={int(count_dict_in['repeated_timestamp_count'])},"
            f"short={int(count_dict_in['short_session_count'])},"
            f"no_entry={int(count_dict_in['no_entry_bar_session_count'])},"
            f"outside={int(count_dict_in['outside_schedule_bar_count'])},"
            f"missing={int(count_dict_in['missing_session_count'])},"
            f"candle={int(count_dict_in['broken_candle_count'])},"
            f"tick={int(count_dict_in['bad_tick_count'])}")


