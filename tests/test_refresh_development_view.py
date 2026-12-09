"""
Workspace Tests: development-view refresh (scripts/refresh_development_view.py)

Run from the workspace root:   python tests/test_refresh_development_view.py   (or python tests/run_all_tests.py)
(Plain asserts, no test framework required.)

Synthetic trees in temporary folders only. SO_DATA_PATH is the development view, SO_QUARANTINE_PATH is the complete
tree. records/holdout_windows.csv is not written. If that registry file already exists, its size is unchanged.
"""

import os
import sys
import json
import tempfile
import shutil
import io
from contextlib import redirect_stdout

# POINT BOTH ROOTS AT EMPTY TEMPORARY FOLDERS BEFORE so.paths IS IMPORTED
TEMP_VIEW_STR = tempfile.mkdtemp(prefix="so_view_")
TEMP_QUARANTINE_STR = tempfile.mkdtemp(prefix="so_quarantine_")
os.environ["SO_DATA_PATH"] = TEMP_VIEW_STR
os.environ["SO_QUARANTINE_PATH"] = TEMP_QUARANTINE_STR
os.environ.pop("SO_HOLDOUT_PATH", None)
os.environ.pop("SO_HOLDOUT_EVALUATION_TOKEN", None)
# ADD THE WORKSPACE AND THE SCRIPTS FOLDER TO THE PATH
WORKSPACE_PATH_STR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_PATH_STR)
sys.path.insert(0, os.path.join(WORKSPACE_PATH_STR, "scripts"))
sys.path.insert(0, os.path.join(WORKSPACE_PATH_STR, "tests"))
# THE DATA ROOT MUST BE INSIDE A TEMPORARY FOLDER
from temporary_data_root import assert_temporary_data_root
assert_temporary_data_root()
# IMPORT THE SHARED MODULES AND THE REFRESH SCRIPT
import pandas as pd
from so import paths, config
from so.core.data_quality import get_bar_quality_issue_pdf
from so.core.datetime_utils import ny_tz, get_date_range_market_schedule_pdf
from so.core.holdout import compute_holdout_window_dict, open_holdout_window_dict, get_active_holdout_window_dict
from so.core.raw_data import get_complete_ohlcv_pdf
from so.features.barrier_labels import encode_TSBAR_cell_str
import refresh_development_view
from refresh_development_view import (
    UNRESOLVED_TSBAR_CELL_STR,
    check_refresh_roots_dict,
    get_bar_position_dict,
    get_file_name_date_span_tuple,
    get_source_file_action_str,
    get_tsbar_exit_on_or_after_bool,
    run_refresh_development_view_dict,
)

# KEEP THE REAL REGISTRY UNCHANGED
REAL_WINDOWS_PATH_STR = paths.HOLDOUT_WINDOWS_FILE_PATH_STR
REAL_WINDOWS_EXISTS_BOOL = os.path.isfile(REAL_WINDOWS_PATH_STR)
REAL_WINDOWS_SIZE_INT = os.path.getsize(REAL_WINDOWS_PATH_STR) if REAL_WINDOWS_EXISTS_BOOL else None
# POINT THE SUITE AT A TEMPORARY REGISTRY AND A TEMPORARY BAR-QUALITY ALLOW-LIST
REGISTRY_PATH_STR = os.path.join(TEMP_VIEW_STR, "holdout_windows.csv")
TEMP_ALLOW_PATH_STR = os.path.join(TEMP_VIEW_STR, "bar_quality_allow.csv")
paths.HOLDOUT_WINDOWS_FILE_PATH_STR = REGISTRY_PATH_STR
refresh_development_view.BAR_QUALITY_ALLOW_PATH_STR = TEMP_ALLOW_PATH_STR


# FUNCTION: WRITE A TEMPORARY BAR-QUALITY ALLOW-LIST FROM THE SYNTHETIC TREE'S PRE-WINDOW ISSUES
def write_allow_list_from_bars_str(raw_path_str_in, start_date_in, dest_path_str_in):
    """
    Computes get_bar_quality_issue_pdf on a synthetic raw folder and writes pre-window issues as the allow-list.

    Args:
        raw_path_str_in (str): Synthetic raw SPY folder
        start_date_in (datetime.date): Window start
        dest_path_str_in (str): Destination allow-list CSV

    Returns:
        str: Destination path
    """
    # TWO-BAR SYNTHETIC SESSIONS HAVE KNOWN QUALITY ISSUES BEFORE THE WINDOW START
    ohlcv_pdf = get_complete_ohlcv_pdf(raw_path_str_in, enforce_holdout_bool_in=False)
    session_list = sorted(set(ohlcv_pdf["date"].tolist()))
    issue_pdf = get_bar_quality_issue_pdf(ohlcv_pdf, session_list[0], session_list[-1])
    before_pdf = issue_pdf[issue_pdf["session_date"] < pd.Timestamp(start_date_in).date()].copy()
    before_pdf["reason"] = "synthetic fixture"
    before_pdf[["session_date", "kind", "count", "reason"]].to_csv(dest_path_str_in, index=False)
    return dest_path_str_in

# FUNCTION: PRINT A PASSED TEST
def passed(name_str_in):
    """
    Prints a passing check.

    Args:
        name_str_in (str): What was checked

    Returns:
        None
    """
    # PRINT THE CHECK
    print(f"✅ {name_str_in}")

# FUNCTION: NYSE SESSION DATES
def get_session_date_list(date1_str_in, date2_str_in):
    """
    Session dates of the real NYSE calendar between two dates.

    Args:
        date1_str_in, date2_str_in (str): Inclusive bounds

    Returns:
        list[datetime.date]: Session dates
    """
    # READ THE CALENDAR AND RETURN THE NEW YORK DATES
    schedule_pdf = get_date_range_market_schedule_pdf(date1_str_in, date2_str_in)
    return list(pd.to_datetime(schedule_pdf["market_open_ts"]).dt.tz_convert(ny_tz).dt.date)

# FUNCTION: TWO UTC BAR TIMESTAMPS OF ONE SESSION
def get_session_bar_str_list(session_date_in):
    """
    Two UTC timestamp strings (14:30 and 14:31) for one session.

    Args:
        session_date_in (datetime.date): Session

    Returns:
        list[str]: Timestamp texts
    """
    # THE RAW LOADER PARSES THESE AS UTC AND CONVERTS TO NEW YORK
    day_str = pd.Timestamp(session_date_in).strftime("%Y-%m-%d")
    return [f"{day_str} 14:30:00+00:00", f"{day_str} 14:31:00+00:00"]

# FUNCTION: WRITE A RAW-STYLE CSV WITH EXACT BYTES
def write_raw_csv_bytes(file_path_str_in, session_date_list_in):
    """
    Writes a raw OHLCV CSV (two bars per session) and returns the bytes written.

    Args:
        file_path_str_in (str): Destination
        session_date_list_in (list): Session dates

    Returns:
        bytes: File contents
    """
    # BUILD THE TEXT SO A LATER COPY CAN BE COMPARED BYTE FOR BYTE
    os.makedirs(os.path.dirname(file_path_str_in), exist_ok=True)
    line_list = ["timestamp,open,high,low,close,volume"]
    for session_date in session_date_list_in:
        for stamp_str in get_session_bar_str_list(session_date):
            line_list.append(f"{stamp_str},100.0,101.0,99.0,100.5,1000")
    text_str = "\n".join(line_list) + "\n"
    file_bytes = text_str.encode("utf-8")
    with open(file_path_str_in, "wb") as file_handle:
        file_handle.write(file_bytes)
    return file_bytes

# FUNCTION: WRITE A ONE-ROW-PER-DATE TABLE
def write_dated_csv(file_path_str_in, session_date_list_in, extra_column_dict_in=None):
    """
    Writes a CSV with a date column and optional extra columns (same value on every row unless a dict of lists).

    Args:
        file_path_str_in (str): Destination
        session_date_list_in (list): Session dates
        extra_column_dict_in (dict | None): Column -> value or list

    Returns:
        None
    """
    # ONE ROW PER SESSION
    os.makedirs(os.path.dirname(file_path_str_in), exist_ok=True)
    extra_dict = extra_column_dict_in or {}
    row_dict_list = []
    for row_idx, session_date in enumerate(session_date_list_in):
        row_dict = {"date": str(pd.Timestamp(session_date).date())}
        for column_str, value in extra_dict.items():
            row_dict[column_str] = value[row_idx] if isinstance(value, list) else value
        row_dict_list.append(row_dict)
    pd.DataFrame(row_dict_list).to_csv(file_path_str_in, index=False)

# FUNCTION: WRITE ONE TSBAR FILE
def write_tsbar_csv(file_path_str_in, session_date_in, cell_0010_str_in, cell_0020_str_in):
    """
    Writes one TSBAR day file with two distance cells.

    Args:
        file_path_str_in (str): Destination
        session_date_in (datetime.date): Session
        cell_0010_str_in, cell_0020_str_in (str): Encoded cells

    Returns:
        None
    """
    # ENTRY IS THE FIRST UTC BAR OF THE SESSION
    os.makedirs(os.path.dirname(file_path_str_in), exist_ok=True)
    stamp_str = get_session_bar_str_list(session_date_in)[0]
    day_str = str(pd.Timestamp(session_date_in).date())
    pd.DataFrame([{"decision_ts": stamp_str, "entry_ts": stamp_str, "entry_price": "100.0", "horizon_complete": "True",
                   "rr_ratio": "1.0", "0.0010": cell_0010_str_in, "0.0020": cell_0020_str_in, "date": day_str}]).to_csv(file_path_str_in, index=False)

# FUNCTION: RELATIVE PATH UNDER A ROOT
def get_rel_str(root_str_in, *part_str_in):
    """
    Joins a root and path parts.

    Args:
        root_str_in (str): Root
        *part_str_in: Path parts

    Returns:
        str: Joined path
    """
    # JOIN ON THIS PLATFORM
    return os.path.join(root_str_in, *part_str_in)

# FUNCTION: BUILD THE SYNTHETIC QUARANTINE TREE
def build_quarantine_tree_dict(add_later_bool_in=False):
    """
    Writes a small quarantine tree: yearly, monthly and daily raw names, cache day files, TSBAR exits that cross
    the first holdout start, and a TSDAY table. Optional later sessions slide the window.

    Args:
        add_later_bool_in (bool): Append 2025-06-16 to raw and TSDAY

    Returns:
        dict: session lists, expected first window, paths of files used in checks
    """
    # SESSIONS: 25 BEFORE 2024-01-16, HOLDOUT FROM THAT DATE, LAST SESSION 2025-01-15
    before_list = get_session_date_list("2023-01-03", "2024-01-12")
    pre_s_list = before_list[-25:]
    early_list = [session_date for session_date in before_list if session_date < pre_s_list[0]][:3]
    start_date = get_session_date_list("2024-01-16", "2024-01-16")[0]
    june_date = get_session_date_list("2024-06-03", "2024-06-03")[0]
    holdout_mid_list = get_session_date_list("2024-01-16", "2024-06-28")
    last_date = get_session_date_list("2025-01-15", "2025-01-15")[0]
    later_date = get_session_date_list("2025-06-16", "2025-06-16")[0]
    session_date_list = []
    for session_date in early_list + pre_s_list + holdout_mid_list + [last_date]:
        if session_date not in session_date_list:
            session_date_list.append(session_date)
    if add_later_bool_in and later_date not in session_date_list:
        session_date_list.append(later_date)
    window_dict = compute_holdout_window_dict(session_date_list)
    # FOLDERS THE RESEARCH CODE READS
    spy_str = get_rel_str(TEMP_QUARANTINE_STR, "store01_rawzone", "ibkr_spy_1min")
    vix_1min_str = get_rel_str(TEMP_QUARANTINE_STR, "store01_rawzone", "ibkr_vix_family", "vix_1min")
    vix_daily_str = get_rel_str(TEMP_QUARANTINE_STR, "store01_rawzone", "ibkr_vix_family", "vix_daily")
    vix3m_1min_str = get_rel_str(TEMP_QUARANTINE_STR, "store01_rawzone", "ibkr_vix_family", "vix3m_1min")
    vix3m_daily_str = get_rel_str(TEMP_QUARANTINE_STR, "store01_rawzone", "ibkr_vix_family", "vix3m_daily")
    pa_str = get_rel_str(TEMP_QUARANTINE_STR, "store02_workzone", "step01_PA_ohlcv_data")
    tsind_str = get_rel_str(TEMP_QUARANTINE_STR, "store02_workzone", "step02_TSIND_data")
    tsseg_str = get_rel_str(TEMP_QUARANTINE_STR, "store02_workzone", "step03_TSSEG_data")
    tsctx_str = get_rel_str(TEMP_QUARANTINE_STR, "store02_workzone", "step04_TSCTX_data")
    tsbar_str = get_rel_str(TEMP_QUARANTINE_STR, "store03_goldzone", "step05_TSBAR_data")
    tsday_str = get_rel_str(TEMP_QUARANTINE_STR, "store02_workzone", "step06_TSDAY_data")
    os.makedirs(spy_str, exist_ok=True)
    # EACH SESSION LIVES IN EXACTLY ONE RAW FILE (THE LOADER REFUSES DUPLICATE ROWS)
    daily_before_date = pre_s_list[-1]
    year_2023_list = [session_date for session_date in early_list + pre_s_list if session_date.year == 2023]
    month_202401_list = [session_date for session_date in pre_s_list
                         if session_date.year == 2024 and session_date.month == 1 and session_date != daily_before_date]
    year_2024_list = [session_date for session_date in holdout_mid_list if session_date > start_date and session_date != june_date]
    year_2025_list = [last_date] + ([later_date] if add_later_bool_in else [])
    # YEARLY 2023 (ENTIRELY BEFORE THE FIRST S)
    path_year_2023_str = os.path.join(spy_str, "ohlcv_data_2023.csv")
    bytes_year_2023 = write_raw_csv_bytes(path_year_2023_str, year_2023_list)
    # MONTHLY 202401 (NAME STRADDLES THE FIRST S; ROWS ARE ALL BEFORE S)
    path_month_202401_str = os.path.join(spy_str, "ohlcv_data_202401.csv")
    bytes_month_202401 = write_raw_csv_bytes(path_month_202401_str, month_202401_list)
    # DAILY FILE ON S (NOT COPIED ON THE FIRST BUILD) AND ONE DAILY FILE BEFORE S
    path_daily_before_str = os.path.join(spy_str, f"ohlcv_data_{daily_before_date.strftime('%Y%m%d')}.csv")
    bytes_daily_before = write_raw_csv_bytes(path_daily_before_str, [daily_before_date])
    path_daily_s_str = os.path.join(spy_str, f"ohlcv_data_{start_date.strftime('%Y%m%d')}.csv")
    write_raw_csv_bytes(path_daily_s_str, [start_date])
    # YEARLY 2024: HOLDOUT SESSIONS AFTER S, EXCLUDING THE JUNE MONTHLY FILE
    path_year_2024_str = os.path.join(spy_str, "ohlcv_data_2024.csv")
    write_raw_csv_bytes(path_year_2024_str, year_2024_list)
    # YEARLY 2025: THE FIRST-WAVE LAST SESSION, AND THE LATER SESSION WHEN ASKED
    path_year_2025_str = os.path.join(spy_str, "ohlcv_data_2025.csv")
    write_raw_csv_bytes(path_year_2025_str, year_2025_list)
    # MONTHLY JUNE 2024 (AFTER THE FIRST S, BEFORE THE SLID S)
    path_month_202406_str = os.path.join(spy_str, "ohlcv_data_202406.csv")
    write_raw_csv_bytes(path_month_202406_str, [june_date])
    # VIX FAMILY: YEARLY DAILY AND ONE 1-MINUTE FILE BEFORE S AND ONE ON S
    write_raw_csv_bytes(os.path.join(vix_daily_str, "ohlcv_data_2023.csv"), year_2023_list[-2:])
    write_raw_csv_bytes(os.path.join(vix_daily_str, "ohlcv_data_2024.csv"), [start_date, last_date])
    write_raw_csv_bytes(os.path.join(vix_1min_str, f"ohlcv_data_{pre_s_list[-1].strftime('%Y%m%d')}.csv"), [pre_s_list[-1]])
    write_raw_csv_bytes(os.path.join(vix_1min_str, f"ohlcv_data_{start_date.strftime('%Y%m%d')}.csv"), [start_date])
    write_raw_csv_bytes(os.path.join(vix3m_daily_str, "ohlcv_data_2023.csv"), year_2023_list[-1:])
    write_raw_csv_bytes(os.path.join(vix3m_1min_str, f"ohlcv_data_{pre_s_list[-2].strftime('%Y%m%d')}.csv"), [pre_s_list[-2]])
    write_raw_csv_bytes(os.path.join(vix3m_1min_str, f"ohlcv_data_{start_date.strftime('%Y%m%d')}.csv"), [start_date])
    # CACHE DAY FILES (INCLUDING ONE ON S)
    write_dated_csv(os.path.join(pa_str, f"PA_ohlcv_{pre_s_list[-1].strftime('%Y%m%d')}.csv"), [pre_s_list[-1]], {"close": "100.5"})
    write_dated_csv(os.path.join(pa_str, f"PA_ohlcv_{start_date.strftime('%Y%m%d')}.csv"), [start_date], {"close": "101.0"})
    write_dated_csv(os.path.join(tsind_str, f"TSIND_{pre_s_list[-1].strftime('%Y%m%d')}.csv"), [pre_s_list[-1]], {"rsi": "50"})
    write_dated_csv(os.path.join(tsseg_str, f"TSSEG_{pre_s_list[-1].strftime('%Y%m%d')}.csv"), [pre_s_list[-1]], {"seg": "1"})
    write_dated_csv(os.path.join(tsctx_str, f"TSCTX_{pre_s_list[-1].strftime('%Y%m%d')}.csv"), [pre_s_list[-1]], {"ctx": "1"})
    write_dated_csv(os.path.join(tsind_str, f"TSIND_{start_date.strftime('%Y%m%d')}.csv"), [start_date], {"rsi": "99"})
    # TSBAR: A FILE 15 SESSIONS BEFORE S (SAFE EXIT) AND A FILE 5 SESSIONS BEFORE S (EXIT ON S)
    safe_date = pre_s_list[-15]
    cross_date = pre_s_list[-5]
    safe_cell_str = encode_TSBAR_cell_str(2, 100.25, "TP")
    cross_cell_str = encode_TSBAR_cell_str(10, 100.75, "TP")
    near_cell_str = encode_TSBAR_cell_str(1, 100.10, "SL")
    write_tsbar_csv(os.path.join(tsbar_str, f"TSBAR_{safe_date.strftime('%Y%m%d')}.csv"), safe_date, safe_cell_str, near_cell_str)
    write_tsbar_csv(os.path.join(tsbar_str, f"TSBAR_{cross_date.strftime('%Y%m%d')}.csv"), cross_date, cross_cell_str, near_cell_str)
    write_tsbar_csv(os.path.join(tsbar_str, f"TSBAR_{start_date.strftime('%Y%m%d')}.csv"), start_date, cross_cell_str, near_cell_str)
    # TSDAY: EVERY SESSION, FORWARD COLUMNS FILLED
    tsday_session_list = list(session_date_list)
    write_dated_csv(os.path.join(tsday_str, "TSDAY_data.csv"), tsday_session_list,
                    {"close": "100.5", "fwd_net_return_20d": "0.01", "y_fwd_positive": "1"})
    # FOLDERS THE VIEW MUST NEVER COPY
    os.makedirs(get_rel_str(TEMP_QUARANTINE_STR, "store01_rawzone", "ibkr_vix_family_staging"), exist_ok=True)
    os.makedirs(get_rel_str(TEMP_QUARANTINE_STR, "store01_rawzone", "ibkr_spy_1min_backup"), exist_ok=True)
    os.makedirs(get_rel_str(TEMP_QUARANTINE_STR, "store02_workzone", "step00_data_quality_report"), exist_ok=True)
    with open(get_rel_str(TEMP_QUARANTINE_STR, "store01_rawzone", "ibkr_vix_family_staging", "secret.csv"), "w", encoding="utf-8") as secret_file:
        secret_file.write("secret,1\n")
    with open(get_rel_str(TEMP_QUARANTINE_STR, "store01_rawzone", "ibkr_spy_1min_backup", "ohlcv_data_2023.csv"), "w", encoding="utf-8") as backup_file:
        backup_file.write("timestamp,open\n2026-01-02 14:30:00+00:00,1\n")
    with open(get_rel_str(TEMP_QUARANTINE_STR, "store02_workzone", "step00_data_quality_report", "report.csv"), "w", encoding="utf-8") as step00_file:
        step00_file.write("date,ok\n2024-01-16,1\n")
    return {"session_date_list": session_date_list, "pre_s_list": pre_s_list, "early_list": early_list,
            "start_date": start_date, "june_date": june_date, "last_date": last_date, "later_date": later_date,
            "window_dict": window_dict, "safe_date": safe_date, "cross_date": cross_date,
            "safe_cell_str": safe_cell_str, "cross_cell_str": cross_cell_str, "near_cell_str": near_cell_str,
            "path_year_2023_str": path_year_2023_str, "bytes_year_2023": bytes_year_2023,
            "path_month_202401_str": path_month_202401_str, "bytes_month_202401": bytes_month_202401,
            "path_daily_before_str": path_daily_before_str, "bytes_daily_before": bytes_daily_before,
            "path_daily_s_str": path_daily_s_str, "path_month_202406_str": path_month_202406_str,
            "path_year_2024_str": path_year_2024_str}

# FUNCTION: OPEN THE FIRST-WAVE WINDOW ON THE TEMPORARY REGISTRY
def open_first_window(tree_dict_in):
    """
    Opens the holdout computed from the first-wave sessions.

    Args:
        tree_dict_in (dict): Tree description

    Returns:
        dict: Opened row
    """
    # THE FIRST WAVE DOES NOT INCLUDE THE LATER 2025 SESSION
    first_list = [session_date for session_date in tree_dict_in["session_date_list"] if session_date <= tree_dict_in["last_date"]]
    window_dict = compute_holdout_window_dict(first_list)
    return open_holdout_window_dict(first_list, f"OPEN {window_dict['start']} {window_dict['end']}", file_path_str_in=REGISTRY_PATH_STR)

# FUNCTION: VIEW PATH OF A QUARANTINE FILE
def get_view_path_str(source_path_str_in):
    """
    The same relative path under the development view.

    Args:
        source_path_str_in (str): Quarantine file

    Returns:
        str: View file
    """
    # RELATIVE TO THE QUARANTINE ROOT
    rel_str = os.path.relpath(source_path_str_in, TEMP_QUARANTINE_STR)
    return os.path.join(TEMP_VIEW_STR, rel_str)

# FUNCTION: DATES FOUND IN A VIEW TREE
def get_view_row_date_list(view_root_str_in):
    """
    Session dates of every CSV row under store01-store03 of the view.

    Args:
        view_root_str_in (str): View root

    Returns:
        list[datetime.date]: Dates
    """
    # WALK THE THREE ZONES
    date_list = []
    for zone_str in ("store01_rawzone", "store02_workzone", "store03_goldzone"):
        zone_str_path = os.path.join(view_root_str_in, zone_str)
        if not os.path.isdir(zone_str_path):
            continue
        for walk_root_str, _dir_list, file_list in os.walk(zone_str_path):
            for file_name_str in file_list:
                if not file_name_str.lower().endswith(".csv"):
                    continue
                file_path_str = os.path.join(walk_root_str, file_name_str)
                try:
                    frame_pdf = pd.read_csv(file_path_str)
                except (pd.errors.EmptyDataError, ValueError):
                    continue
                for column_str in ("date", "timestamp", "decision_ts", "entry_ts"):
                    if column_str not in frame_pdf.columns:
                        continue
                    if column_str == "date":
                        date_list.extend(pd.to_datetime(frame_pdf[column_str]).dt.date.tolist())
                    else:
                        stamp_series = pd.to_datetime(frame_pdf[column_str], utc=True).dt.tz_convert(ny_tz)
                        date_list.extend(stamp_series.dt.date.tolist())
                    break
    return date_list

# FUNCTION: TEST FILENAME SPAN PARSING
def test_file_name_span():
    """
    Yearly, monthly and daily tokens become calendar spans; other names have none.

    Returns:
        None
    """
    # THREE GRANULARITIES AND AN UNDATED NAME
    assert get_file_name_date_span_tuple("ohlcv_data_2023.csv") == (pd.Timestamp("2023-01-01").date(), pd.Timestamp("2023-12-31").date())
    assert get_file_name_date_span_tuple("ohlcv_data_202401.csv") == (pd.Timestamp("2024-01-01").date(), pd.Timestamp("2024-01-31").date())
    assert get_file_name_date_span_tuple("ohlcv_data_20240116.csv") == (pd.Timestamp("2024-01-16").date(), pd.Timestamp("2024-01-16").date())
    assert get_file_name_date_span_tuple("TSDAY_data.csv") is None
    passed("file-name date spans (yearly, monthly, daily, undated)")

# FUNCTION: TEST THE START REFUSALS
def test_refresh_refuses_without_roots():
    """
    The refresh refuses when a variable is missing, when both variables name the same folder, and when the
    quarantine has no store01_rawzone.

    Returns:
        None
    """
    # MISSING QUARANTINE
    saved_view_str = os.environ["SO_DATA_PATH"]
    saved_quarantine_str = os.environ["SO_QUARANTINE_PATH"]
    os.environ.pop("SO_QUARANTINE_PATH", None)
    try:
        check_refresh_roots_dict()
        raise AssertionError("an unset SO_QUARANTINE_PATH was accepted")
    except RuntimeError as error:
        assert "SO_QUARANTINE_PATH" in str(error)
    os.environ["SO_QUARANTINE_PATH"] = saved_view_str
    try:
        check_refresh_roots_dict()
        raise AssertionError("the same folder for both variables was accepted")
    except RuntimeError as error:
        assert "different folders" in str(error)
    empty_str = tempfile.mkdtemp(prefix="so_empty_q_")
    os.environ["SO_QUARANTINE_PATH"] = empty_str
    try:
        check_refresh_roots_dict()
        raise AssertionError("a quarantine without store01_rawzone was accepted")
    except RuntimeError as error:
        assert "store01_rawzone" in str(error)
    finally:
        shutil.rmtree(empty_str, ignore_errors=True)
        os.environ["SO_DATA_PATH"] = saved_view_str
        os.environ["SO_QUARANTINE_PATH"] = saved_quarantine_str
    passed("refresh refuses unless both roots are set, distinct, and the quarantine has store01_rawzone")

# FUNCTION: WRITE THE EXTERNAL CONTRACT FILES INTO THE QUARANTINE
def write_external_quarantine_files(start_date_in):
    """
    Writes the T-bill and dividend contract files into the quarantine with rows on both sides of the holdout start S.
    A revision of a value observed before S, but published on S, must not reach the view.

    Args:
        start_date_in (datetime.date): Holdout start S

    Returns:
        dict: relative path -> the data lines the view must keep
    """
    # NEW YORK CLOCK TEXT AS THE INGEST WRITES IT
    def get_clock_str(day_in, time_str_in):
        return pd.Timestamp(f"{day_in} {time_str_in}", tz="America/New_York").isoformat(sep=" ")
    day_list = [start_date_in + pd.Timedelta(days=offset_int).to_pytimedelta() for offset_int in (-30, -7, -6, -1, 0, 2)]
    before_30, before_7, before_6, before_1, on_s, after_2 = day_list
    rate_line_list = [f"{before_6},{get_clock_str(before_6, '16:30:00')},{before_7},4.50,{before_6},first_seen,R1",
                      f"{on_s},{get_clock_str(on_s, '16:30:00')},{before_7},4.51,{on_s},revision,R2",
                      f"{on_s},{get_clock_str(on_s, '16:30:00')},{before_1},4.52,{on_s},first_seen,R2"]
    dividend_line_list = [f"{before_30},{get_clock_str(before_30, '09:30:00')},{before_30},{before_30},{after_2},,0.500000,regular,USD,first_seen,R1",
                          f"{after_2},{get_clock_str(after_2, '10:00:00')},{before_30},{before_30},{after_2},,0.510000,regular,USD,revision,R2"]
    file_dict = {"store01_rawzone/fred_dtb3/dtb3.csv": ("date,available_ts,observation_date,value_pct,vintage_realtime_start,vintage_kind,ingest_run_id", rate_line_list),
                 "store01_rawzone/spy_dividends/spy_dividends.csv": ("date,available_ts,ex_date,record_date,pay_date,declared_date,amount_usd,distribution_type,currency,vintage_kind,ingest_run_id", dividend_line_list)}
    for relative_str, (header_str, line_list) in file_dict.items():
        file_path_str = os.path.join(TEMP_QUARANTINE_STR, relative_str)
        os.makedirs(os.path.dirname(file_path_str), exist_ok=True)
        with open(file_path_str, "w", encoding="utf-8", newline="\n") as external_file:
            external_file.write("\n".join([header_str] + line_list) + "\n")
    # ONLY THE ROWS PUBLIC BEFORE S SURVIVE
    return {"store01_rawzone/fred_dtb3/dtb3.csv": rate_line_list[:1], "store01_rawzone/spy_dividends/spy_dividends.csv": dividend_line_list[:1]}

# FUNCTION: TEST THE FIRST BUILD
def test_first_view_cut_and_redact():
    """
    The first refresh copies nothing on or after S, keeps raw lines byte-identical, redacts TSBAR exits that land
    on S and TSDAY forward columns whose horizon ends on or after S, cuts the undated SPY-dividend and T-bill files on date
    (a revision published on S stays out), and writes a VIEW.json that matches the window.

    Returns:
        dict: Tree description (for later tests)
    """
    # BUILD THE TREE AND OPEN THE FIRST WINDOW
    tree_dict = build_quarantine_tree_dict(add_later_bool_in=False)
    open_first_window(tree_dict)
    start_date = tree_dict["window_dict"]["start"]
    assert start_date == tree_dict["start_date"]
    # A MARKER IN STORE04 MUST SURVIVE
    store04_str = os.path.join(TEMP_VIEW_STR, "store04_experiments", "marker.txt")
    os.makedirs(os.path.dirname(store04_str), exist_ok=True)
    with open(store04_str, "w", encoding="utf-8") as marker_file:
        marker_file.write("keep\n")
    # THE TWO UNDATED CONTRACT FILES (SPY DIVIDENDS, T-BILL): ROWS ARE CUT ON date, THE DAY EACH VALUE BECAME PUBLIC
    external_dict = write_external_quarantine_files(start_date)
    write_allow_list_from_bars_str(paths.get_quarantine_named_path_str("LOCAL_OHLCV_DATA_FILE_PATH_STR"), start_date, TEMP_ALLOW_PATH_STR)
    result_dict = run_refresh_development_view_dict(run_pipeline_bool_in=False)
    assert result_dict["slid_bool"] is False
    for relative_str, kept_line_list in external_dict.items():
        view_bytes = Path_read_bytes(os.path.join(TEMP_VIEW_STR, relative_str))
        assert view_bytes.decode("utf-8").splitlines()[1:] == kept_line_list, relative_str
    view_path_str = os.path.join(TEMP_VIEW_STR, "VIEW.json")
    assert os.path.isfile(view_path_str)
    with open(view_path_str, encoding="utf-8") as view_file:
        stamp_dict = json.load(view_file)
    window_dict = get_active_holdout_window_dict()
    assert stamp_dict["window_id"] == str(window_dict["window_id"])
    assert stamp_dict["window_start"] == str(pd.Timestamp(window_dict["start"]).date())
    assert stamp_dict["window_end"] == str(pd.Timestamp(window_dict["end"]).date())
    assert stamp_dict["quarantine_last_session"] == str(tree_dict["last_date"])
    manifest_path_str = os.path.join(TEMP_VIEW_STR, "view_manifest.json")
    assert stamp_dict["manifest_sha256"]
    assert os.path.isfile(manifest_path_str)
    # NOTHING ON OR AFTER S IN A FILE NAME OR A ROW
    for walk_root_str, _dir_list, file_list in os.walk(TEMP_VIEW_STR):
        if "store04_experiments" in walk_root_str:
            continue
        for file_name_str in file_list:
            span_tup = get_file_name_date_span_tuple(file_name_str)
            if span_tup is not None:
                assert span_tup[0] < start_date, file_name_str
    row_date_list = get_view_row_date_list(TEMP_VIEW_STR)
    assert row_date_list
    assert max(row_date_list) < start_date
    # KEPT RAW LINES ARE BYTE-IDENTICAL
    assert Path_read_bytes(get_view_path_str(tree_dict["path_year_2023_str"])) == tree_dict["bytes_year_2023"]
    assert Path_read_bytes(get_view_path_str(tree_dict["path_month_202401_str"])) == tree_dict["bytes_month_202401"]
    assert Path_read_bytes(get_view_path_str(tree_dict["path_daily_before_str"])) == tree_dict["bytes_daily_before"]
    assert not os.path.isfile(get_view_path_str(tree_dict["path_daily_s_str"]))
    assert not os.path.isfile(get_view_path_str(tree_dict["path_month_202406_str"]))
    assert not os.path.isfile(get_view_path_str(tree_dict["path_year_2024_str"]))
    # STAGING, BACKUPS AND STEP00 ARE ABSENT; STORE04 IS UNTOUCHED
    assert not os.path.exists(os.path.join(TEMP_VIEW_STR, "store01_rawzone", "ibkr_vix_family_staging"))
    assert not os.path.exists(os.path.join(TEMP_VIEW_STR, "store01_rawzone", "ibkr_spy_1min_backup"))
    assert not os.path.exists(os.path.join(TEMP_VIEW_STR, "store02_workzone", "step00_data_quality_report"))
    with open(store04_str, encoding="utf-8") as marker_file:
        assert marker_file.read() == "keep\n"
    # TSBAR: THE CROSSING CELL IS UNRESOLVED; THE SAFE FILE AND THE NEAR CELL ARE UNCHANGED
    cross_view_str = os.path.join(TEMP_VIEW_STR, "store03_goldzone", "step05_TSBAR_data", f"TSBAR_{tree_dict['cross_date'].strftime('%Y%m%d')}.csv")
    safe_view_str = os.path.join(TEMP_VIEW_STR, "store03_goldzone", "step05_TSBAR_data", f"TSBAR_{tree_dict['safe_date'].strftime('%Y%m%d')}.csv")
    cross_pdf = pd.read_csv(cross_view_str, dtype=str, keep_default_na=False)
    safe_pdf = pd.read_csv(safe_view_str, dtype=str, keep_default_na=False)
    assert cross_pdf.iloc[0]["0.0010"] == UNRESOLVED_TSBAR_CELL_STR
    assert cross_pdf.iloc[0]["0.0020"] == tree_dict["near_cell_str"]
    assert safe_pdf.iloc[0]["0.0010"] == tree_dict["safe_cell_str"]
    assert not os.path.isfile(os.path.join(TEMP_VIEW_STR, "store03_goldzone", "step05_TSBAR_data", f"TSBAR_{start_date.strftime('%Y%m%d')}.csv"))
    # TSDAY: LAST LABEL_HORIZON SESSIONS BEFORE S ARE EMPTY; EARLIER ROWS KEEP THE FILLED LABELS
    tsday_pdf = pd.read_csv(os.path.join(TEMP_VIEW_STR, "store02_workzone", "step06_TSDAY_data", "TSDAY_data.csv"), dtype=str, keep_default_na=False)
    tsday_pdf["date"] = pd.to_datetime(tsday_pdf["date"]).dt.date
    assert tsday_pdf["date"].max() < start_date
    before_list = [session_date for session_date in tree_dict["session_date_list"] if session_date < start_date]
    redact_set = set(before_list[-int(config.LABEL_HORIZON_SESSIONS):])
    for _, row in tsday_pdf.iterrows():
        if row["date"] in redact_set:
            assert str(row["fwd_net_return_20d"]).strip() == ""
            assert str(row["y_fwd_positive"]).strip() == ""
        else:
            assert str(row["fwd_net_return_20d"]).strip() == "0.01"
            assert str(row["y_fwd_positive"]).strip() == "1"
    # A LOG WAS WRITTEN UNDER THE QUARANTINE
    log_folder_str = os.path.join(TEMP_QUARANTINE_STR, "refresh_logs")
    assert os.path.isdir(log_folder_str) and os.listdir(log_folder_str)
    passed("first view (nothing on or after S, byte-identical raw lines, TSBAR/TSDAY redactions, VIEW.json matches)")
    tree_dict["store04_str"] = store04_str
    tree_dict["year_2023_view_str"] = get_view_path_str(tree_dict["path_year_2023_str"])
    return tree_dict

# FUNCTION: READ FILE BYTES
def Path_read_bytes(file_path_str_in):
    """
    Bytes of a file.

    Args:
        file_path_str_in (str): File

    Returns:
        bytes: Contents
    """
    # READ THE WHOLE FILE
    with open(file_path_str_in, "rb") as file_handle:
        return file_handle.read()

# FUNCTION: TEST THAT A SECOND RUN COPIES NOTHING
def test_second_run_copies_nothing(tree_dict_in):
    """
    A second refresh with the same quarantine and the same window copies no source file.

    Args:
        tree_dict_in (dict): Tree from the first build

    Returns:
        None
    """
    # RECORD THE DESTINATION MTIME OF A FILE THAT WAS COPIED
    view_path_str = tree_dict_in["year_2023_view_str"]
    before_mtime_ns = os.stat(view_path_str).st_mtime_ns
    before_stamp_dict = json.loads(open(os.path.join(TEMP_VIEW_STR, "VIEW.json"), encoding="utf-8").read())
    result_dict = run_refresh_development_view_dict(run_pipeline_bool_in=False)
    assert result_dict["slid_bool"] is False
    assert os.stat(view_path_str).st_mtime_ns == before_mtime_ns
    with open(os.path.join(TEMP_VIEW_STR, "view_manifest.json"), encoding="utf-8") as manifest_file:
        manifest_dict = json.load(manifest_file)
    copy_record_dict = next(record_dict for record_dict in manifest_dict["file_list"] if record_dict["relative_path"].endswith("ohlcv_data_2023.csv"))
    assert copy_record_dict["action"] == "copy"
    after_stamp_dict = json.loads(open(os.path.join(TEMP_VIEW_STR, "VIEW.json"), encoding="utf-8").read())
    assert after_stamp_dict["window_id"] == before_stamp_dict["window_id"]
    passed("second run copies nothing")

# FUNCTION: TEST SLIDE, NEW SESSIONS AND FILLED LABELS
def test_slide_moves_sessions_and_fills_labels(tree_dict_in):
    """
    Checks every branch of --keep-window / --slide (M5-05): --slide refused when nothing differs; both flags refused;
    with newer sessions, neither flag or a wrong id exits 1 leaving VIEW.json and registry byte-identical;
    --keep-window builds the same view files without sliding; --slide <new id> slides, copies newly unlocked sessions,
    and fills earlier TSBAR and TSDAY redactions.

    Args:
        tree_dict_in (dict): Tree from the first build

    Returns:
        dict: Updated tree
    """
    # SNAPSHOT VIEW FILES (STORE01-STORE03), VIEW.json AND REGISTRY BEFORE ADDING A LATER SESSION
    def get_view_data_bytes_dict():
        snap_dict = {}
        for zone_str in ("store01_rawzone", "store02_workzone", "store03_goldzone"):
            zone_path_str = os.path.join(TEMP_VIEW_STR, zone_str)
            if not os.path.isdir(zone_path_str):
                continue
            for walk_root_str, _dir_list, file_list in os.walk(zone_path_str):
                for file_name_str in file_list:
                    full_str = os.path.join(walk_root_str, file_name_str)
                    rel_str = os.path.relpath(full_str, TEMP_VIEW_STR).replace("\\", "/")
                    snap_dict[rel_str] = Path_read_bytes(full_str)
        return snap_dict

    view_path_str = os.path.join(TEMP_VIEW_STR, "VIEW.json")
    before_view_bytes = Path_read_bytes(view_path_str)
    before_reg_bytes = Path_read_bytes(REGISTRY_PATH_STR)
    before_files_dict = get_view_data_bytes_dict()
    active_id_str = str(get_active_holdout_window_dict()["window_id"])
    # --slide WHEN NOTHING DIFFERS REFUSES
    try:
        run_refresh_development_view_dict(run_pipeline_bool_in=False, slide_window_id_str_in=active_id_str)
        raise AssertionError("--slide was accepted when nothing differed")
    except SystemExit as error:
        assert error.code == 1
    # --keep-window AND --slide TOGETHER RAISE ValueError
    try:
        run_refresh_development_view_dict(run_pipeline_bool_in=False, keep_window_bool_in=True, slide_window_id_str_in=active_id_str)
        raise AssertionError("both --keep-window and --slide were accepted")
    except ValueError:
        pass
    # APPEND THE LATER SESSION TO RAW AND TSDAY
    tree_dict = build_quarantine_tree_dict(add_later_bool_in=True)
    later_list = tree_dict["session_date_list"]
    later_window_dict = compute_holdout_window_dict(later_list)
    assert later_window_dict["start"] > tree_dict_in["start_date"]
    later_id_str = f"w{later_window_dict['start']:%Y%m%d}_{later_window_dict['end']:%Y%m%d}"
    # NEITHER FLAG: EXIT 1, PRINTS BOTH IDS AND OPTIONS, VIEW.json AND REGISTRY BYTE-IDENTICAL
    refuse_buf = io.StringIO()
    with redirect_stdout(refuse_buf):
        try:
            run_refresh_development_view_dict(run_pipeline_bool_in=False)
            raise AssertionError("slide without --slide or --keep-window was accepted")
        except SystemExit as error:
            assert error.code == 1
    refuse_text_str = refuse_buf.getvalue()
    assert active_id_str in refuse_text_str and later_id_str in refuse_text_str
    assert "--keep-window" in refuse_text_str and "--slide" in refuse_text_str
    assert Path_read_bytes(view_path_str) == before_view_bytes
    assert Path_read_bytes(REGISTRY_PATH_STR) == before_reg_bytes
    # WRONG --slide ID: EXIT 1, VIEW.json AND REGISTRY BYTE-IDENTICAL
    try:
        run_refresh_development_view_dict(run_pipeline_bool_in=False, slide_window_id_str_in="w19990101_19991231")
        raise AssertionError("wrong --slide window id was accepted")
    except SystemExit as error:
        assert error.code == 1
    assert Path_read_bytes(view_path_str) == before_view_bytes
    assert Path_read_bytes(REGISTRY_PATH_STR) == before_reg_bytes
    # --plan --keep-window PRINTS DECISION AND DOES NOT WRITE
    plan_keep_buf = io.StringIO()
    with redirect_stdout(plan_keep_buf):
        plan_keep_res = run_refresh_development_view_dict(run_pipeline_bool_in=False, plan_bool_in=True, keep_window_bool_in=True)
    assert plan_keep_res["plan_bool"] is True and "would keep window" in plan_keep_buf.getvalue()
    assert Path_read_bytes(REGISTRY_PATH_STR) == before_reg_bytes
    # --keep-window: NEVER SLIDES, BUILDS THE EXACT SAME VIEW FILES AS BEFORE THE LATER SESSION WAS ADDED
    keep_res = run_refresh_development_view_dict(run_pipeline_bool_in=False, keep_window_bool_in=True)
    assert keep_res["slid_bool"] is False
    assert Path_read_bytes(REGISTRY_PATH_STR) == before_reg_bytes
    assert get_view_data_bytes_dict() == before_files_dict
    # --slide <new id>: UPDATE ALLOW-LIST FOR THE NEW START, CHECK --plan --slide, THEN SLIDE
    write_allow_list_from_bars_str(paths.get_quarantine_named_path_str("LOCAL_OHLCV_DATA_FILE_PATH_STR"),
                                   later_window_dict["start"], TEMP_ALLOW_PATH_STR)
    plan_slide_buf = io.StringIO()
    with redirect_stdout(plan_slide_buf):
        plan_slide_res = run_refresh_development_view_dict(run_pipeline_bool_in=False, plan_bool_in=True,
                                                           slide_window_id_str_in=later_id_str)
    assert plan_slide_res["plan_bool"] is True and f"would slide {active_id_str} -> {later_id_str}" in plan_slide_buf.getvalue()
    assert Path_read_bytes(REGISTRY_PATH_STR) == before_reg_bytes
    result_dict = run_refresh_development_view_dict(run_pipeline_bool_in=False, slide_window_id_str_in=later_id_str)
    assert result_dict["slid_bool"] is True
    window_dict = get_active_holdout_window_dict()
    assert pd.Timestamp(window_dict["start"]).date() == later_window_dict["start"]
    new_start_date = later_window_dict["start"]
    # SESSIONS THAT WERE IN THE FIRST HOLDOUT AND ARE NOW BEFORE THE NEW START ARE IN THE VIEW
    assert os.path.isfile(get_view_path_str(tree_dict["path_daily_s_str"]))
    assert Path_read_bytes(get_view_path_str(tree_dict["path_daily_s_str"])) == Path_read_bytes(tree_dict["path_daily_s_str"])
    row_date_list = get_view_row_date_list(TEMP_VIEW_STR)
    assert tree_dict["start_date"] in row_date_list
    assert max(row_date_list) < new_start_date
    assert tree_dict["later_date"] not in row_date_list
    # THE CROSSING TSBAR CELL IS FILLED AGAIN (ITS EXIT IS BEFORE THE NEW START)
    cross_view_str = os.path.join(TEMP_VIEW_STR, "store03_goldzone", "step05_TSBAR_data", f"TSBAR_{tree_dict['cross_date'].strftime('%Y%m%d')}.csv")
    cross_pdf = pd.read_csv(cross_view_str, dtype=str, keep_default_na=False)
    assert cross_pdf.iloc[0]["0.0010"] == tree_dict["cross_cell_str"]
    # THE ORIGINAL TSDAY REDACTIONS ARE FILLED
    tsday_pdf = pd.read_csv(os.path.join(TEMP_VIEW_STR, "store02_workzone", "step06_TSDAY_data", "TSDAY_data.csv"), dtype=str, keep_default_na=False)
    tsday_pdf["date"] = pd.to_datetime(tsday_pdf["date"]).dt.date
    first_redact_set = set(tree_dict_in["pre_s_list"][-int(config.LABEL_HORIZON_SESSIONS):])
    for _, row in tsday_pdf.iterrows():
        if row["date"] in first_redact_set:
            assert str(row["fwd_net_return_20d"]).strip() == "0.01"
            assert str(row["y_fwd_positive"]).strip() == "1"
    with open(os.path.join(TEMP_VIEW_STR, "VIEW.json"), encoding="utf-8") as view_file:
        stamp_dict = json.load(view_file)
    assert stamp_dict["window_start"] == str(new_start_date)
    assert stamp_dict["quarantine_last_session"] == str(tree_dict["later_date"])
    # THE REAL REGISTRY WAS NOT THE FILE THAT SLID
    if REAL_WINDOWS_EXISTS_BOOL:
        assert os.path.getsize(REAL_WINDOWS_PATH_STR) == REAL_WINDOWS_SIZE_INT
    passed("slide moves sessions into the view and fills the earlier redactions")
    tree_dict["new_start_date"] = new_start_date
    return tree_dict

# FUNCTION: TEST THAT A PLANTED HOLDOUT FILE FAILS THE SCAN
def test_planted_file_fails_scan(tree_dict_in):
    """
    A file dated on or after the active start, planted in the view, makes the scan fail and leaves VIEW.json absent.

    Args:
        tree_dict_in (dict): Tree after the slide

    Returns:
        None
    """
    # PLANT A DAILY FILE DATED ON THE ACTIVE START
    start_date = tree_dict_in["new_start_date"]
    planted_str = os.path.join(TEMP_VIEW_STR, "store01_rawzone", "ibkr_spy_1min", f"ohlcv_data_{start_date.strftime('%Y%m%d')}.csv")
    write_raw_csv_bytes(planted_str, [start_date])
    assert os.path.isfile(os.path.join(TEMP_VIEW_STR, "VIEW.json"))
    try:
        run_refresh_development_view_dict(run_pipeline_bool_in=False)
        raise AssertionError("a planted holdout file was accepted")
    except SystemExit as error:
        assert error.code == 1
    assert not os.path.isfile(os.path.join(TEMP_VIEW_STR, "VIEW.json"))
    assert os.path.isfile(planted_str)
    passed("planted window file fails the scan and leaves VIEW.json absent")

# FUNCTION: TEST THAT --run-pipeline USES THE BUILDER SCRIPT AND DOES NOT WRITE pipeline_runs
def test_run_pipeline_command_and_env():
    """
    --run-pipeline invokes scripts/build_pipeline_data.py --run with SO_DATA_PATH and SO_QUARANTINE_PATH both set
    to the quarantine root, and writes nothing to pipeline_runs/.

    Returns:
        None
    """
    # INJECT AN EXECUTOR THAT RECORDS THE COMMAND AND CHILD ENVIRONMENT
    recorded_list = []

    def execute_builder(command_list_in, env_dict_in):
        recorded_list.append((list(command_list_in), dict(env_dict_in)))

    run_refresh_development_view_dict(run_pipeline_bool_in=True, execute_func_in=execute_builder)
    assert len(recorded_list) == 1
    command_list, child_env_dict = recorded_list[0]
    expected_script_str = os.path.join(WORKSPACE_PATH_STR, "scripts", "build_pipeline_data.py")
    assert command_list == [sys.executable, expected_script_str, "--run"], command_list
    quarantine_abs_str = os.path.abspath(TEMP_QUARANTINE_STR)
    assert os.path.abspath(child_env_dict["SO_DATA_PATH"]) == quarantine_abs_str
    assert os.path.abspath(child_env_dict["SO_QUARANTINE_PATH"]) == quarantine_abs_str
    assert not os.path.exists(os.path.join(TEMP_QUARANTINE_STR, "pipeline_runs"))
    # CHECK PROVENANCE FIELDS IN view_manifest.json
    with open(os.path.join(TEMP_VIEW_STR, "view_manifest.json"), encoding="utf-8") as manifest_file:
        manifest_dict = json.load(manifest_file)
    assert manifest_dict.get("workspace_commit")
    assert "scripts/build_pipeline_data.py" in manifest_dict.get("builder_sha256_dict", {})
    assert len(manifest_dict["builder_sha256_dict"]) == 9
    passed("run-pipeline invokes build_pipeline_data.py --run with quarantine roots and writes manifest provenance")

# FUNCTION: LINEAR TSBAR EXIT PLACEMENT (THE PRE-SCALE RULE)
def get_linear_tsbar_exit_on_or_after_bool(cell_str_in, entry_value_in, bar_timestamp_list_in, first_holdout_ts_in):
    """
    The original linear walk over bar_timestamp_list_in. Used only to check that the dict lookup agrees.

    Args:
        cell_str_in (str): Encoded cell
        entry_value_in: entry_ts
        bar_timestamp_list_in (list[pd.Timestamp]): Bars
        first_holdout_ts_in (pd.Timestamp): First holdout bar

    Returns:
        bool: Exit on or after the holdout
    """
    # SAME RULE AS get_tsbar_exit_on_or_after_bool BEFORE THE DICT INDEX
    from refresh_development_view import get_tsbar_cell_tuple
    cell_tup = get_tsbar_cell_tuple(cell_str_in)
    if cell_tup is None:
        return False
    count_int, _price_str, reason_str = cell_tup
    if count_int < 0 or reason_str == config.EXIT_REASON_NA:
        return False
    if first_holdout_ts_in is None or not bar_timestamp_list_in:
        return True
    entry_ts = pd.to_datetime(entry_value_in, utc=True).tz_convert(ny_tz)
    entry_idx = None
    for bar_idx, bar_ts in enumerate(bar_timestamp_list_in):
        if pd.Timestamp(bar_ts) == entry_ts:
            entry_idx = bar_idx
            break
    if entry_idx is None:
        return True
    exit_idx = entry_idx + int(count_int)
    if exit_idx < 0 or exit_idx >= len(bar_timestamp_list_in):
        return True
    return pd.Timestamp(bar_timestamp_list_in[exit_idx]) >= pd.Timestamp(first_holdout_ts_in)

# FUNCTION: TEST THAT THE BAR-INDEX DICT MATCHES THE LINEAR WALK
def test_tsbar_exit_dict_matches_linear_walk():
    """
    Exit placement with the timestamp->position dict gives the same answers as walking the bar list.

    Returns:
        None
    """
    # TWENTY ONE-MINUTE BARS; HOLDOUT STARTS AT BAR 10
    bar_list = [pd.Timestamp("2024-01-16 09:30:00", tz=ny_tz) + pd.Timedelta(minutes=idx) for idx in range(20)]
    position_dict = get_bar_position_dict(bar_list)
    first_holdout_ts = bar_list[10]
    entry_ts = bar_list[0]
    unresolved_str = encode_TSBAR_cell_str(-1, float("nan"), config.EXIT_REASON_NA)
    case_list = [0, 1, 9, 10, 15, 19, 20, 30]
    for count_int in case_list:
        cell_str = encode_TSBAR_cell_str(count_int, 100.0, "TP")
        dict_bool = get_tsbar_exit_on_or_after_bool(cell_str, entry_ts, bar_list, first_holdout_ts, bar_position_dict_in=position_dict)
        linear_bool = get_linear_tsbar_exit_on_or_after_bool(cell_str, entry_ts, bar_list, first_holdout_ts)
        assert dict_bool == linear_bool, (count_int, dict_bool, linear_bool)
    assert get_tsbar_exit_on_or_after_bool(unresolved_str, entry_ts, bar_list, first_holdout_ts, bar_position_dict_in=position_dict) is False
    assert get_linear_tsbar_exit_on_or_after_bool(unresolved_str, entry_ts, bar_list, first_holdout_ts) is False
    missing_entry_str = "2020-01-01 14:30:00+00:00"
    missing_cell_str = encode_TSBAR_cell_str(1, 100.0, "TP")
    assert get_tsbar_exit_on_or_after_bool(missing_cell_str, missing_entry_str, bar_list, first_holdout_ts, bar_position_dict_in=position_dict) is True
    assert get_linear_tsbar_exit_on_or_after_bool(missing_cell_str, missing_entry_str, bar_list, first_holdout_ts) is True
    passed("TSBAR exit dict lookup matches the linear walk")

# FUNCTION: TEST --plan WRITES NOTHING
def test_plan_does_not_write(tree_dict_in):
    """
    --plan prints per-folder counts and bytes and does not change VIEW.json or the registry.

    Args:
        tree_dict_in (dict): Tree after the first build

    Returns:
        None
    """
    # RECORD THE STAMP AND THE REGISTRY BEFORE THE PLAN
    view_path_str = os.path.join(TEMP_VIEW_STR, "VIEW.json")
    before_mtime_ns = os.stat(view_path_str).st_mtime_ns
    before_stamp_str = open(view_path_str, encoding="utf-8").read()
    before_registry_size_int = os.path.getsize(REGISTRY_PATH_STR)
    stdout_buf = io.StringIO()
    with redirect_stdout(stdout_buf):
        result_dict = run_refresh_development_view_dict(run_pipeline_bool_in=False, plan_bool_in=True)
    plan_text_str = stdout_buf.getvalue()
    assert result_dict["plan_bool"] is True
    assert result_dict["slid_bool"] is False
    assert result_dict["view_path_str"] is None
    assert os.stat(view_path_str).st_mtime_ns == before_mtime_ns
    assert open(view_path_str, encoding="utf-8").read() == before_stamp_str
    assert os.path.getsize(REGISTRY_PATH_STR) == before_registry_size_int
    assert "folder " in plan_text_str
    assert "copy" in plan_text_str
    assert "skip" in plan_text_str
    skip_total_int = sum(int(plan_dict["skip_count"]) for plan_dict in result_dict["folder_plan_list"])
    assert skip_total_int >= 1
    spy_action_str = get_source_file_action_str("ohlcv_data_2023.csv", "store01_rawzone/ibkr_spy_1min/ohlcv_data_2023.csv",
                                                tree_dict_in["start_date"], set())
    assert spy_action_str == "copy"
    passed("--plan prints per-folder counts and does not write VIEW.json or the registry")

# FUNCTION: TIMING TREE OF REALISTIC SHAPE
def build_timing_tree_dict(quarantine_root_str_in):
    """
    Writes a quarantine tree shaped like production: 300 per-day ~5 MB step01 files, one yearly raw file of
    100,000 rows, 30 TSBAR files with 390 rows and 6 distance cells, and a TSDAY table of 5,436 rows.

    Args:
        quarantine_root_str_in (str): Quarantine root

    Returns:
        dict: session list, start date, file and byte counts
    """
    # SESSIONS 2022-2024 SO THE HOLDOUT START IS IN 2023
    session_2022_list = get_session_date_list("2022-01-03", "2022-12-30")
    session_2023_list = get_session_date_list("2023-01-03", "2023-12-29")
    session_2024_list = get_session_date_list("2024-01-02", "2024-01-16")
    spy_session_list = session_2022_list + session_2023_list + session_2024_list
    pad_session_list = get_session_date_list("2002-01-02", "2021-12-31")
    tsday_session_list = (pad_session_list + spy_session_list)[-5436:]
    assert len(tsday_session_list) == 5436
    assert tsday_session_list[-1] == spy_session_list[-1]
    window_dict = compute_holdout_window_dict(spy_session_list)
    start_date = window_dict["start"]
    spy_str = get_rel_str(quarantine_root_str_in, "store01_rawzone", "ibkr_spy_1min")
    pa_str = get_rel_str(quarantine_root_str_in, "store02_workzone", "step01_PA_ohlcv_data")
    tsbar_str = get_rel_str(quarantine_root_str_in, "store03_goldzone", "step05_TSBAR_data")
    tsday_str = get_rel_str(quarantine_root_str_in, "store02_workzone", "step06_TSDAY_data")
    os.makedirs(spy_str, exist_ok=True)
    # YEARLY 2022: ABOUT 100,000 UNIQUE BARS
    n_rows_int = 100000
    n_sessions_int = len(session_2022_list)
    bars_per_int = n_rows_int // n_sessions_int
    extra_int = n_rows_int - bars_per_int * n_sessions_int
    line_list = ["timestamp,open,high,low,close,volume"]
    for session_idx, session_date in enumerate(session_2022_list):
        n_int = bars_per_int + (1 if session_idx < extra_int else 0)
        day_str = pd.Timestamp(session_date).strftime("%Y-%m-%d")
        for bar_idx in range(n_int):
            minute_int = 14 * 60 + 30 + bar_idx
            hour_int, minute_only_int = divmod(minute_int, 60)
            line_list.append(f"{day_str} {hour_int:02d}:{minute_only_int:02d}:00+00:00,100.0,101.0,99.0,100.5,1000")
    os.makedirs(spy_str, exist_ok=True)
    with open(os.path.join(spy_str, "ohlcv_data_2022.csv"), "w", encoding="utf-8", newline="\n") as spy_file:
        spy_file.write("\n".join(line_list) + "\n")
    write_raw_csv_bytes(os.path.join(spy_str, "ohlcv_data_2023.csv"), session_2023_list)
    write_raw_csv_bytes(os.path.join(spy_str, "ohlcv_data_2024.csv"), session_2024_list)
    # 300 PER-DAY ~5 MB FILES IN STEP01, DATED WELL BEFORE THE SCAN TAIL
    pa_date_list = get_session_date_list("2021-01-04", "2022-06-30")[:300]
    assert len(pa_date_list) == 300
    fill_bytes = b"2020-01-02,1.0\n"
    header_bytes = b"date,close\n"
    target_int = 5 * 1024 * 1024
    fill_count_int = max(1, (target_int - 80) // len(fill_bytes))
    body_bytes = fill_bytes * fill_count_int
    os.makedirs(pa_str, exist_ok=True)
    for session_date in pa_date_list:
        last_bytes = f"{session_date},100.5\n".encode("utf-8")
        file_path_str = os.path.join(pa_str, f"PA_ohlcv_{session_date.strftime('%Y%m%d')}.csv")
        with open(file_path_str, "wb") as pa_file:
            pa_file.write(header_bytes)
            pa_file.write(body_bytes)
            pa_file.write(last_bytes)
    # 30 TSBAR FILES: 390 ROWS, 6 DISTANCE CELLS
    os.makedirs(tsbar_str, exist_ok=True)
    before_s_list = [session_date for session_date in spy_session_list if session_date < start_date]
    tsbar_date_list = before_s_list[-30:]
    distance_list = ["0.0010", "0.0020", "0.0030", "0.0040", "0.0050", "0.0060"]
    near_cell_str = encode_TSBAR_cell_str(1, 100.10, "SL")
    for session_date in tsbar_date_list:
        stamp_str = get_session_bar_str_list(session_date)[0]
        day_str = str(session_date)
        row_dict_list = []
        for row_idx in range(390):
            row_dict = {"decision_ts": stamp_str, "entry_ts": stamp_str, "entry_price": "100.0",
                        "horizon_complete": "True", "rr_ratio": "1.0", "date": day_str}
            for column_str in distance_list:
                row_dict[column_str] = near_cell_str
            row_dict_list.append(row_dict)
        pd.DataFrame(row_dict_list).to_csv(os.path.join(tsbar_str, f"TSBAR_{session_date.strftime('%Y%m%d')}.csv"), index=False)
    write_dated_csv(os.path.join(tsday_str, "TSDAY_data.csv"), tsday_session_list,
                    {"close": "100.5", "fwd_net_return_20d": "0.01", "y_fwd_positive": "1"})
    for folder_str in (
        get_rel_str(quarantine_root_str_in, "store01_rawzone", "ibkr_vix_family", "vix_1min"),
        get_rel_str(quarantine_root_str_in, "store01_rawzone", "ibkr_vix_family", "vix_daily"),
        get_rel_str(quarantine_root_str_in, "store01_rawzone", "ibkr_vix_family", "vix3m_1min"),
        get_rel_str(quarantine_root_str_in, "store01_rawzone", "ibkr_vix_family", "vix3m_daily"),
        get_rel_str(quarantine_root_str_in, "store02_workzone", "step02_TSIND_data"),
        get_rel_str(quarantine_root_str_in, "store02_workzone", "step03_TSSEG_data"),
        get_rel_str(quarantine_root_str_in, "store02_workzone", "step04_TSCTX_data"),
    ):
        os.makedirs(folder_str, exist_ok=True)
    file_count_int = 0
    byte_count_int = 0
    for walk_root_str, _dir_list, file_list in os.walk(quarantine_root_str_in):
        for file_name_str in file_list:
            file_path_str = os.path.join(walk_root_str, file_name_str)
            file_count_int += 1
            byte_count_int += int(os.path.getsize(file_path_str))
    return {"session_date_list": spy_session_list, "start_date": start_date, "window_dict": window_dict,
            "file_count": file_count_int, "byte_count": byte_count_int, "pa_file_count": 300}

# FUNCTION: TIMING AND PROJECTION ON A REALISTIC-SHAPE TREE
def test_refresh_timing_and_projection():
    """
    Build and scan a tree of realistic shape, print seconds, and project the real 61,405-file / 62 GB tree.

    Returns:
        dict: Timings and projection
    """
    # ISOLATED ROOTS SO THE SMALL-TREE TESTS ARE UNTOUCHED
    timing_view_str = tempfile.mkdtemp(prefix="so_timing_view_")
    timing_quarantine_str = tempfile.mkdtemp(prefix="so_timing_q_")
    saved_view_str = os.environ["SO_DATA_PATH"]
    saved_quarantine_str = os.environ["SO_QUARANTINE_PATH"]
    saved_registry_str = paths.HOLDOUT_WINDOWS_FILE_PATH_STR
    saved_allow_str = refresh_development_view.BAR_QUALITY_ALLOW_PATH_STR
    try:
        os.environ["SO_DATA_PATH"] = timing_view_str
        os.environ["SO_QUARANTINE_PATH"] = timing_quarantine_str
        paths.HOLDOUT_WINDOWS_FILE_PATH_STR = os.path.join(timing_view_str, "holdout_windows.csv")
        tree_dict = build_timing_tree_dict(timing_quarantine_str)
        timing_allow_str = os.path.join(timing_view_str, "bar_quality_allow.csv")
        write_allow_list_from_bars_str(paths.get_quarantine_named_path_str("LOCAL_OHLCV_DATA_FILE_PATH_STR"),
                                       tree_dict["start_date"], timing_allow_str)
        refresh_development_view.BAR_QUALITY_ALLOW_PATH_STR = timing_allow_str
        open_holdout_window_dict(tree_dict["session_date_list"],
                                 f"OPEN {tree_dict['window_dict']['start']} {tree_dict['window_dict']['end']}",
                                 file_path_str_in=paths.HOLDOUT_WINDOWS_FILE_PATH_STR)
        result_dict = run_refresh_development_view_dict(run_pipeline_bool_in=False)
        build_seconds = float(result_dict["build_seconds"])
        scan_seconds = float(result_dict["scan_seconds"])
        n_int = int(tree_dict["file_count"])
        bytes_int = int(tree_dict["byte_count"])
        real_files_int = 61405
        real_bytes_int = 62 * (10 ** 9)
        file_scale_float = real_files_int / max(n_int, 1)
        byte_scale_float = real_bytes_int / max(bytes_int, 1)
        proj_build_files_float = build_seconds * file_scale_float
        proj_build_bytes_float = build_seconds * byte_scale_float
        proj_scan_float = scan_seconds * file_scale_float
        proj_total_float = proj_build_bytes_float + proj_scan_float
        print(
            f"TIMING build={build_seconds:.3f}s scan={scan_seconds:.3f}s "
            f"files={n_int} bytes={bytes_int} pa_files={tree_dict['pa_file_count']}"
        )
        print(
            f"PROJECTION 61405 files / 62 GB: "
            f"build_file_scaled={proj_build_files_float:.1f}s "
            f"build_byte_scaled={proj_build_bytes_float:.1f}s "
            f"scan_file_scaled={proj_scan_float:.1f}s "
            f"total_byte_plus_scan={proj_total_float:.1f}s"
        )
        assert build_seconds >= 0.0
        assert scan_seconds >= 0.0
        assert n_int >= 300
        assert os.path.isfile(os.path.join(timing_view_str, "VIEW.json"))
        passed("timing tree: build and scan seconds plus real-tree projection")
        return {"build_seconds": build_seconds, "scan_seconds": scan_seconds, "file_count": n_int,
                "byte_count": bytes_int, "proj_build_files": proj_build_files_float,
                "proj_build_bytes": proj_build_bytes_float, "proj_scan": proj_scan_float,
                "proj_total": proj_total_float}
    finally:
        os.environ["SO_DATA_PATH"] = saved_view_str
        os.environ["SO_QUARANTINE_PATH"] = saved_quarantine_str
        paths.HOLDOUT_WINDOWS_FILE_PATH_STR = saved_registry_str
        refresh_development_view.BAR_QUALITY_ALLOW_PATH_STR = saved_allow_str
        shutil.rmtree(timing_view_str, ignore_errors=True)
        shutil.rmtree(timing_quarantine_str, ignore_errors=True)

# FUNCTION: TEST COPY FROM A 0400 SOURCE PRODUCES A WRITABLE AND REPLACEABLE VIEW FILE
def test_copy_mode_from_0400_source():
    """
    A source file of mode 0400 copied into the view is writable by the owner and replaceable on a later build when
    the source changes. Skipped on Windows.

    Returns:
        None
    """
    # POSIX PERMISSION BITS ONLY
    if os.name == "nt":
        passed("copy mode from 0400 source (skipped on Windows)")
        return
    import stat
    from refresh_development_view import build_development_view_list, write_manifest_file
    tmp_view_str = tempfile.mkdtemp(prefix="so_mode_view_")
    tmp_q_str = tempfile.mkdtemp(prefix="so_mode_q_")
    saved_view_str = os.environ["SO_DATA_PATH"]
    saved_q_str = os.environ["SO_QUARANTINE_PATH"]
    src_path_str = os.path.join(tmp_q_str, "store01_rawzone", "ibkr_spy_1min", "ohlcv_data_2023.csv")
    try:
        os.environ["SO_DATA_PATH"] = tmp_view_str
        os.environ["SO_QUARANTINE_PATH"] = tmp_q_str
        session_list = get_session_date_list("2023-01-03", "2023-01-04")
        start_date = pd.Timestamp("2024-01-16").date()
        first_bytes = write_raw_csv_bytes(src_path_str, session_list[:1])
        os.chmod(src_path_str, 0o400)
        record_list = build_development_view_list(tmp_view_str, tmp_q_str, start_date, session_list)
        write_manifest_file(tmp_view_str, start_date, record_list)
        dest_path_str = os.path.join(tmp_view_str, "store01_rawzone", "ibkr_spy_1min", "ohlcv_data_2023.csv")
        assert os.path.isfile(dest_path_str)
        assert bool(os.stat(dest_path_str).st_mode & stat.S_IWUSR), "view file is not owner-writable"
        assert Path_read_bytes(dest_path_str) == first_bytes
        # UPDATE THE SOURCE (STILL 0400) AND REBUILD: THE VIEW FILE MUST BE REPLACED
        os.chmod(src_path_str, 0o600)
        second_bytes = write_raw_csv_bytes(src_path_str, session_list)
        os.chmod(src_path_str, 0o400)
        build_development_view_list(tmp_view_str, tmp_q_str, start_date, session_list)
        assert Path_read_bytes(dest_path_str) == second_bytes
    finally:
        if os.path.isfile(src_path_str):
            os.chmod(src_path_str, 0o600)
        os.environ["SO_DATA_PATH"] = saved_view_str
        os.environ["SO_QUARANTINE_PATH"] = saved_q_str
        shutil.rmtree(tmp_view_str, ignore_errors=True)
        shutil.rmtree(tmp_q_str, ignore_errors=True)
    passed("copy mode from 0400 source: view file is owner-writable and replaceable on a second build")


# FUNCTION: TEST THAT A STRAY CSV IN THE VIEW'S SPY FOLDER FAILS THE SCAN
def test_stray_spy_csv_fails_scan(tree_dict_in):
    """
    A non-dated CSV planted in the view's SPY folder produces a scan finding.

    Args:
        tree_dict_in (dict): Tree after the build

    Returns:
        None
    """
    # PLANT A STRAY CSV IN THE VIEW'S SPY FOLDER AND SCAN
    from refresh_development_view import get_view_scan_finding_list
    stray_path_str = os.path.join(TEMP_VIEW_STR, "store01_rawzone", "ibkr_spy_1min", "ohlcv_data_2023 - Copy.csv")
    write_raw_csv_bytes(stray_path_str, [tree_dict_in["early_list"][0]])
    try:
        finding_list = get_view_scan_finding_list(TEMP_VIEW_STR, tree_dict_in["start_date"], tree_dict_in["session_date_list"])
        assert any("ohlcv_data_2023 - Copy.csv" in finding_str for finding_str in finding_list), finding_list
    finally:
        if os.path.isfile(stray_path_str):
            os.remove(stray_path_str)
    passed("stray CSV planted in the view's SPY folder fails the scan")


# FUNCTION: TEST THE BAR-QUALITY GATE INSIDE THE REFRESH (AUDIT M5-03)
def test_bar_quality_gate_in_refresh(tree_dict_in):
    """
    An unaccepted pre-window issue, a count mismatch, or an unmatched allow row makes the refresh exit 1 with
    VIEW.json byte-identical; an allow row on the window start raises; printed text holds no date on or after the
    window start; --plan prints the gate lines and continues.

    Args:
        tree_dict_in (dict): Tree after the first build

    Returns:
        None
    """
    # SAVE THE EXISTING VIEW.json BYTES AND THE VALID ALLOW-LIST
    view_path_str = os.path.join(TEMP_VIEW_STR, "VIEW.json")
    before_view_bytes = Path_read_bytes(view_path_str)
    valid_allow_pdf = pd.read_csv(TEMP_ALLOW_PATH_STR)
    assert len(valid_allow_pdf) >= 1
    start_date = tree_dict_in["start_date"]
    window_date_str_list = [str(d) for d in tree_dict_in["session_date_list"] if d >= start_date]
    try:
        # UNACCEPTED ISSUE: DROP THE FIRST ALLOW ROW -> EXIT 1, VIEW.json UNTOUCHED, NO WINDOW DATE PRINTED
        valid_allow_pdf.iloc[1:].to_csv(TEMP_ALLOW_PATH_STR, index=False)
        out_buf = io.StringIO()
        with redirect_stdout(out_buf):
            try:
                run_refresh_development_view_dict(run_pipeline_bool_in=False)
                raise AssertionError("unaccepted bar quality issue was allowed")
            except SystemExit as error:
                assert error.code == 1
        gate_text_str = out_buf.getvalue()
        assert "bar quality unaccepted:" in gate_text_str, gate_text_str
        assert "bar quality window_issue_count=" in gate_text_str, gate_text_str
        for win_date_str in window_date_str_list:
            assert win_date_str not in gate_text_str, f"window date leaked: {win_date_str}"
        assert Path_read_bytes(view_path_str) == before_view_bytes
        # --plan PRINTS THE SAME GATE LINES AND CONTINUES
        plan_buf = io.StringIO()
        with redirect_stdout(plan_buf):
            plan_res = run_refresh_development_view_dict(run_pipeline_bool_in=False, plan_bool_in=True)
        assert plan_res["plan_bool"] is True
        assert "bar quality unaccepted:" in plan_buf.getvalue()
        assert Path_read_bytes(view_path_str) == before_view_bytes
        # DIFFERENT COUNT -> EXIT 1, VIEW.json UNTOUCHED
        diff_pdf = valid_allow_pdf.copy()
        diff_pdf.loc[0, "count"] = int(diff_pdf.loc[0, "count"]) + 1
        diff_pdf.to_csv(TEMP_ALLOW_PATH_STR, index=False)
        try:
            run_refresh_development_view_dict(run_pipeline_bool_in=False)
            raise AssertionError("allow row with wrong count was accepted")
        except SystemExit as error:
            assert error.code == 1
        assert Path_read_bytes(view_path_str) == before_view_bytes
        # UNMATCHED ALLOW ROW -> EXIT 1, VIEW.json UNTOUCHED
        extra_pdf = pd.concat([valid_allow_pdf, pd.DataFrame([{"session_date": "2020-01-02", "kind": "missing", "count": 1, "reason": "gone"}])], ignore_index=True)
        extra_pdf.to_csv(TEMP_ALLOW_PATH_STR, index=False)
        try:
            run_refresh_development_view_dict(run_pipeline_bool_in=False)
            raise AssertionError("unmatched allow row was accepted")
        except SystemExit as error:
            assert error.code == 1
        assert Path_read_bytes(view_path_str) == before_view_bytes
        # ALLOW ROW ON WINDOW START -> RAISES ValueError, VIEW.json UNTOUCHED
        bad_start_pdf = pd.concat([valid_allow_pdf, pd.DataFrame([{"session_date": str(start_date), "kind": "no_entry", "count": 1, "reason": "bad"}])], ignore_index=True)
        bad_start_pdf.to_csv(TEMP_ALLOW_PATH_STR, index=False)
        try:
            run_refresh_development_view_dict(run_pipeline_bool_in=False)
            raise AssertionError("allow row on window start was accepted")
        except ValueError as error:
            assert str(start_date) not in str(error)
        assert Path_read_bytes(view_path_str) == before_view_bytes
    finally:
        valid_allow_pdf.to_csv(TEMP_ALLOW_PATH_STR, index=False)
    passed("bar-quality gate in refresh: unaccepted/mismatch/unmatched exit 1 leaving VIEW.json untouched; window dates hidden; --plan continues")


# FUNCTION: TEST SPY TIMESTAMP DATING AND VIX MIDNIGHT-UTC DATING (AUDIT M5-10)
def test_spy_timestamp_dating_and_vix_midnight():
    """
    A SPY row whose date is before S but whose timestamp is on S is cut and fails the scan if planted; a pre-S
    SPY date/timestamp mismatch is logged as info only (never a finding); a VIX daily file with midnight-UTC
    timestamps still uses date so a row dated on S is cut.

    Returns:
        None
    """
    # ISOLATED TEMPORARY VIEW FOLDER
    from refresh_development_view import get_view_scan_finding_list, write_cut_file_bytes
    tmp_dir_str = tempfile.mkdtemp(prefix="so_m510_")
    try:
        start_date = pd.Timestamp("2024-01-16").date()
        # SPY FILE WITH ONE CLEAN PRE-S ROW, ONE PRE-S MISMATCH ROW, AND ONE ROW WITH date < S BUT timestamp ON S
        spy_src_str = os.path.join(tmp_dir_str, "src_spy.csv")
        spy_dst_str = os.path.join(tmp_dir_str, "store01_rawzone", "ibkr_spy_1min", "ohlcv_data_2024.csv")
        spy_rel_str = "store01_rawzone/ibkr_spy_1min/ohlcv_data_2024.csv"
        with open(spy_src_str, "w", encoding="utf-8", newline="\n") as f:
            f.write("date,timestamp,open,high,low,close,volume\n")
            f.write("2024-01-11,2024-01-12 14:30:00+00:00,100,101,99,100,100\n")
            f.write("2024-01-12,2024-01-16 14:30:00+00:00,100,101,99,100,100\n")
        assert write_cut_file_bytes(spy_src_str, spy_dst_str, start_date, relative_path_str_in=spy_rel_str) is True
        kept_spy_pdf = pd.read_csv(spy_dst_str, dtype=str)
        assert len(kept_spy_pdf) == 1 and kept_spy_pdf.iloc[0]["timestamp"].startswith("2024-01-12")
        # SCAN THE CUT VIEW: PRE-S MISMATCH IS NOT A FINDING AND IS LOGGED
        log_buf = io.StringIO()
        clean_findings = get_view_scan_finding_list(tmp_dir_str, start_date, [pd.Timestamp("2024-01-12").date(), start_date], log_file_in=log_buf)
        assert clean_findings == [], clean_findings
        assert "SPY date/timestamp mismatch: 1 rows in 1 files" in log_buf.getvalue(), log_buf.getvalue()
        # PLANT THE UNCUT FILE IN THE VIEW -> SCAN FAILS BECAUSE timestamp IS ON S
        shutil.copyfile(spy_src_str, spy_dst_str)
        bad_findings = get_view_scan_finding_list(tmp_dir_str, start_date, [pd.Timestamp("2024-01-12").date(), start_date])
        assert any("ohlcv_data_2024.csv" in item_str for item_str in bad_findings), bad_findings
        # VIX DAILY FILE WITH MIDNIGHT-UTC TIMESTAMPS: date WINS SO 2024-01-16 (WHICH IS 2024-01-15 IN NY) IS CUT
        vix_src_str = os.path.join(tmp_dir_str, "src_vix.csv")
        vix_dst_str = os.path.join(tmp_dir_str, "store01_rawzone", "ibkr_vix_family", "vix_daily", "ohlcv_data_2024.csv")
        vix_rel_str = "store01_rawzone/ibkr_vix_family/vix_daily/ohlcv_data_2024.csv"
        with open(vix_src_str, "w", encoding="utf-8", newline="\n") as f:
            f.write("date,timestamp,open,high,low,close,volume\n")
            f.write("2024-01-15,2024-01-15 00:00:00+00:00,13,14,12,13,0\n")
            f.write("2024-01-16,2024-01-16 00:00:00+00:00,14,15,13,14,0\n")
        assert write_cut_file_bytes(vix_src_str, vix_dst_str, start_date, relative_path_str_in=vix_rel_str) is True
        kept_vix_pdf = pd.read_csv(vix_dst_str, dtype=str)
        assert list(kept_vix_pdf["date"]) == ["2024-01-15"], list(kept_vix_pdf["date"])
    finally:
        shutil.rmtree(tmp_dir_str, ignore_errors=True)
    passed("SPY timestamp dating (cut, scan, info-only mismatch log) and VIX midnight-UTC dating (M5-10)")


# RUN THE SUITE
if __name__ == "__main__":
    # RUN EVERY CHECK, THEN REMOVE THE TEMPORARY FOLDERS
    try:
        test_file_name_span()
        test_refresh_refuses_without_roots()
        test_tsbar_exit_dict_matches_linear_walk()
        tree_dict = test_first_view_cut_and_redact()
        test_plan_does_not_write(tree_dict)
        test_bar_quality_gate_in_refresh(tree_dict)
        test_stray_spy_csv_fails_scan(tree_dict)
        test_second_run_copies_nothing(tree_dict)
        test_run_pipeline_command_and_env()
        slid_tree_dict = test_slide_moves_sessions_and_fills_labels(tree_dict)
        test_planted_file_fails_scan(slid_tree_dict)
        test_copy_mode_from_0400_source()
        test_spy_timestamp_dating_and_vix_midnight()
        test_refresh_timing_and_projection()
        # THE REAL REGISTRY IS UNCHANGED
        assert os.path.isfile(REAL_WINDOWS_PATH_STR) == REAL_WINDOWS_EXISTS_BOOL
        if REAL_WINDOWS_EXISTS_BOOL:
            assert os.path.getsize(REAL_WINDOWS_PATH_STR) == REAL_WINDOWS_SIZE_INT
        print("\nAll development-view refresh tests passed ✅")
    finally:
        shutil.rmtree(TEMP_VIEW_STR, ignore_errors=True)
        shutil.rmtree(TEMP_QUARANTINE_STR, ignore_errors=True)
        os.environ.pop("SO_QUARANTINE_PATH", None)
