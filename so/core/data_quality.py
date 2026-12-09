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
import numpy as np
import pandas as pd
from so import config
from so.core.datetime_utils import get_date_range_market_schedule_pdf, ny_tz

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


# FUNCTION: COUNTS-ONLY MINUTE-BAR QUALITY CHECK OVER A DATE SPAN (AUDIT M5-03)
def get_bar_quality_count_dict(ohlcv_pdf_in, first_date_in, last_date_in):
    """
    Counts structural and bad-tick issues over sessions from first_date_in to last_date_in (inclusive) without
    returning or printing any price.

    Args:
        ohlcv_pdf_in (pd.DataFrame): Minute bars with timestamp, open, high, low, close
        first_date_in, last_date_in: Inclusive session date bounds (date, Timestamp or YYYY-MM-DD str)

    Returns:
        dict: repeated_timestamp_count, short_session_count, no_entry_bar_session_count,
              outside_schedule_bar_count, missing_session_count, broken_candle_count, bad_tick_count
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
    if ohlcv_pdf_in is None or len(ohlcv_pdf_in) == 0:
        return {"repeated_timestamp_count": 0, "short_session_count": 0, "no_entry_bar_session_count": 0,
                "outside_schedule_bar_count": 0, "missing_session_count": len(schedule_map_dict),
                "broken_candle_count": 0, "bad_tick_count": 0}
    ts_series = pd.to_datetime(ohlcv_pdf_in["timestamp"], utc=True).dt.tz_convert(ny_tz)
    date_series = ts_series.dt.date
    span_mask = (date_series >= first_date) & (date_series <= last_date)
    span_pdf = ohlcv_pdf_in.loc[span_mask].copy()
    span_ts_series = ts_series.loc[span_mask]
    span_date_series = date_series.loc[span_mask]
    # MISSING SCHEDULED SESSIONS
    present_date_set = set(span_date_series.tolist())
    missing_session_count = int(sum(sched_date not in present_date_set for sched_date in schedule_map_dict))
    if len(span_pdf) == 0:
        return {"repeated_timestamp_count": 0, "short_session_count": 0, "no_entry_bar_session_count": 0,
                "outside_schedule_bar_count": 0, "missing_session_count": missing_session_count,
                "broken_candle_count": 0, "bad_tick_count": 0}
    # REPEATED TIMESTAMPS
    repeated_timestamp_count = int(span_ts_series.duplicated().sum())
    # PER-SESSION SHORT SESSIONS AND MISSING ENTRY BAR (OPEN + TRADING_START_DELAY_MINUTES)
    delay_delta = timedelta(minutes=int(config.TRADING_START_DELAY_MINUTES))
    short_session_count = 0
    no_entry_bar_session_count = 0
    outside_schedule_bar_count = 0
    for session_date, group_ts_series in span_ts_series.groupby(span_date_series, sort=True):
        if len(group_ts_series) < 2:
            short_session_count += 1
        bounds_tuple = schedule_map_dict.get(session_date)
        if bounds_tuple is None:
            outside_schedule_bar_count += int(len(group_ts_series))
            default_open_ts = pd.Timestamp(year=session_date.year, month=session_date.month, day=session_date.day,
                                           hour=9, minute=30, tz=ny_tz)
            if not bool((group_ts_series >= default_open_ts + delay_delta).any()):
                no_entry_bar_session_count += 1
        else:
            open_ts, close_ts = bounds_tuple
            outside_schedule_bar_count += int(((group_ts_series < open_ts) | (group_ts_series > close_ts)).sum())
            if not bool((group_ts_series >= open_ts + delay_delta).any()):
                no_entry_bar_session_count += 1
    # BROKEN CANDLES: NON-FINITE OR NON-POSITIVE PRICE, OR HIGH/LOW NOT ENCLOSING OPEN/CLOSE
    price_pdf = span_pdf[["open", "high", "low", "close"]].apply(pd.to_numeric, errors="coerce")
    val_arr = price_pdf.to_numpy(dtype=float)
    finite_positive_mask = np.all(np.isfinite(val_arr) & (val_arr > 0.0), axis=1)
    body_high_arr = np.maximum(val_arr[:, 0], val_arr[:, 3])
    body_low_arr = np.minimum(val_arr[:, 0], val_arr[:, 3])
    envelope_ok_mask = (val_arr[:, 1] >= body_high_arr) & (val_arr[:, 2] <= body_low_arr)
    broken_candle_count = int(np.sum(~(finite_positive_mask & envelope_ok_mask)))
    # BAD TICKS (DECIDED 3% RULE)
    bad_tick_count = int(len(get_bad_tick_pdf(span_pdf)))
    return {"repeated_timestamp_count": repeated_timestamp_count, "short_session_count": short_session_count,
            "no_entry_bar_session_count": no_entry_bar_session_count,
            "outside_schedule_bar_count": outside_schedule_bar_count,
            "missing_session_count": missing_session_count, "broken_candle_count": broken_candle_count,
            "bad_tick_count": bad_tick_count}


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


