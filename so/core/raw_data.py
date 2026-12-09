from datetime import datetime
import os
import re
import pandas as pd
# IMPORT PATHS
from so import paths
# IMPORT LOCAL FILE MANAGEMENT FUNCTIONS
from so.core.local_file_management import get_path_file_list, read_pdf_from_csv_file_path_list
# IMPORT MARKET DATETIME FUNCTIONS
from so.core.datetime_utils import ny_tz
# IMPORT TRANSFORM OHLCV DATA FUNCTIONS
from so.features.ohlcv_data_utils import format_ohlcv_pdf

"""
Raw Data Loading (the same reading in every notebook)

The raw IBKR files are dated CSVs (yearly YYYY, monthly YYYYMM or daily YYYYMMDD) in paths.LOCAL_OHLCV_DATA_FILE_PATH_STR.
Timestamps are parsed as UTC and converted to New York time; the session date is taken from the New York timestamp.
"""

# VALID RAW SPY CSV NAME: ohlcv_data_ + YYYY, YYYYMM OR YYYYMMDD + .csv
SPY_FILE_NAME_PATTERN = re.compile(r"^ohlcv_data_(\d{4}|\d{6}|\d{8})\.csv$")


# FUNCTION: WHETHER A FILE NAME IS A VALID DATED RAW SPY CSV
def is_valid_spy_file_name_bool(file_name_str_in):
    """
    True when file_name_str_in is exactly ohlcv_data_<YYYY|YYYYMM|YYYYMMDD>.csv with a real calendar date.

    Args:
        file_name_str_in (str): Base file name

    Returns:
        bool: Valid dated SPY CSV name
    """
    # MATCH PREFIX, DIGIT LENGTH AND EXACT .csv SUFFIX
    match = SPY_FILE_NAME_PATTERN.match(str(file_name_str_in))
    if match is None:
        return False
    token_str = match.group(1)
    fmt_str = "%Y" if len(token_str) == 4 else "%Y%m" if len(token_str) == 6 else "%Y%m%d"
    try:
        datetime.strptime(token_str, fmt_str)
    except ValueError:
        return False
    return True


# FUNCTION: LIST AND VALIDATE THE DATED RAW SPY CSV FILES
def get_spy_file_path_list(raw_path_str_in=None):
    """
    Sorted .csv files in raw_path_str_in. Raises ValueError naming any .csv file whose name is not
    ohlcv_data_<YYYY|YYYYMM|YYYYMMDD>.csv with a real calendar date. Other extensions are ignored.

    Args:
        raw_path_str_in (str | None): Raw folder (None = paths.LOCAL_OHLCV_DATA_FILE_PATH_STR)

    Returns:
        list[str]: Sorted CSV file paths
    """
    # COLLECT EVERY CSV FILE AND REFUSE ANY UNEXPECTED NAME
    raw_path_str = raw_path_str_in or paths.LOCAL_OHLCV_DATA_FILE_PATH_STR
    csv_path_list = sorted(file_path for file_path in get_path_file_list(raw_path_str) if file_path.lower().endswith(".csv"))
    bad_name_list = [os.path.basename(file_path) for file_path in csv_path_list
                     if not is_valid_spy_file_name_bool(os.path.basename(file_path))]
    if bad_name_list:
        raise ValueError(f"❌ Unexpected CSV file name(s) in raw SPY folder: {', '.join(bad_name_list)}")
    return csv_path_list


# FUNCTION: READ THE RAW MINUTE BARS
def _read_raw_ohlcv_pdf(raw_path_str_in=None):
    """
    Reads every dated raw CSV file of the raw folder into one DataFrame, with New York timestamps and the session date.
    Private: a caller that wants bars uses get_complete_ohlcv_pdf, which applies the development-view guard.

    Args:
        raw_path_str_in (str | None): Raw folder (None = paths.LOCAL_OHLCV_DATA_FILE_PATH_STR)

    Returns:
        pd.DataFrame: Raw minute bars (every raw column kept), timestamp in New York time, date
    """
    # COLLECT THE DATED CSV FILES OF THE RAW FOLDER
    file_path_list = get_spy_file_path_list(raw_path_str_in)
    # READ THE FILES
    raw_ohlcv_pdf = read_pdf_from_csv_file_path_list(file_path_list)
    # DROP REPEATED COLUMN NAMES (AN EXPORTED COPY CAN CARRY TWO "date" COLUMNS)
    raw_ohlcv_pdf = raw_ohlcv_pdf.loc[:, ~raw_ohlcv_pdf.columns.duplicated()].reset_index(drop=True)
    # CONVERT THE TIMESTAMPS AND ADD THE SESSION DATE
    raw_ohlcv_pdf["timestamp"] = pd.to_datetime(raw_ohlcv_pdf["timestamp"], utc=True).dt.tz_convert(ny_tz)
    raw_ohlcv_pdf["date"] = raw_ohlcv_pdf["timestamp"].dt.date
    # RETURN THE DATAFRAME
    return raw_ohlcv_pdf

# FUNCTION: GET THE COMPLETE (FORMATTED) MINUTE BARS
def get_complete_ohlcv_pdf(raw_path_str_in=None, cutoff_date_str_in=None, enforce_holdout_bool_in=True):
    """
    Reads the raw bars and formats them for the pipeline and the simulators (timestamp, open, high, low, close, volume,
    date), sorted by timestamp. By default the development view stamp is checked, the series is cut strictly before the
    development boundary (so.core.holdout.get_replay_boundary_date) and a cutoff on or after that boundary raises.
    Pass the guard argument as false only to locate the latest session, including forward data.

    Args:
        raw_path_str_in (str | None): Raw folder (None = paths.LOCAL_OHLCV_DATA_FILE_PATH_STR)
        cutoff_date_str_in (str | None): Last session kept (inclusive)
        enforce_holdout_bool_in (bool): Cut at the development boundary and refuse a later cutoff

    Returns:
        pd.DataFrame: Complete minute bars
    """
    # A DESIGN INSIDE THE HOLDOUT RUNNER READS BARS THROUGH THE DATA CONTEXT
    from so.core.point_in_time import raise_if_direct_read_blocked
    raise_if_direct_read_blocked()
    # THE GUARDED PATH CHECKS THE VIEW STAMP AND THE BOUNDARY BEFORE ANY RAW FILE IS OPENED
    boundary_date = None
    if enforce_holdout_bool_in:
        # IMPORT THE BOUNDARY HERE (THE HOLDOUT MODULE LOADS THIS FUNCTION TO FIND THE LATEST SESSION)
        from so.core.holdout import check_development_view, get_replay_boundary_date
        # REFUSE A MISSING OR STALE DEVELOPMENT VIEW
        check_development_view()
        # COLLECT THE FIRST DATE DEVELOPMENT CODE MAY NOT READ
        boundary_date = get_replay_boundary_date(None)
        # REFUSE A CUTOFF ON OR AFTER THE BOUNDARY
        if cutoff_date_str_in is not None and pd.Timestamp(cutoff_date_str_in).date() >= boundary_date:
            raise ValueError(f"❌ cutoff {cutoff_date_str_in} is on or after the development boundary {boundary_date}.")
    # READ THE RAW BARS
    raw_ohlcv_pdf = _read_raw_ohlcv_pdf(raw_path_str_in)
    # KEEP THE SESSIONS STRICTLY BEFORE THE BOUNDARY WHEN THE GUARD IS ON
    if boundary_date is not None:
        raw_ohlcv_pdf = raw_ohlcv_pdf[raw_ohlcv_pdf["date"] < boundary_date]
    # IF A CUTOFF IS GIVEN
    if cutoff_date_str_in is not None:
        # KEEP THE SESSIONS UP TO THE CUTOFF
        raw_ohlcv_pdf = raw_ohlcv_pdf[raw_ohlcv_pdf["date"] <= pd.Timestamp(cutoff_date_str_in).date()]
    # RETURN THE FORMATTED AND SORTED BARS
    return format_ohlcv_pdf(raw_ohlcv_pdf.copy()).sort_values("timestamp").reset_index(drop=True)
