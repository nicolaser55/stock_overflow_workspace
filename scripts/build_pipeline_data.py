import argparse
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

# ADD THE WORKSPACE TO THE PATH SO NO PYTHONPATH IS NEEDED
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
import pandas as pd
# IMPORT THE SHARED CONFIGURATION AND THE PATHS
from so import config, paths
# IMPORT DATA LOADING, SCHEDULE, EXECUTION AND FILE HELPERS
from so.core.datetime_utils import get_date_range_market_schedule_pdf
from so.core.local_file_management import (
    generate_func_data_date_list,
    get_missing_date_list,
    write_csv_file_to_path,
)
from so.core.raw_data import get_complete_ohlcv_pdf
from so.core.trade_execution import get_ohlcv_array_dict
# IMPORT THE PIPELINE FEATURE BUILDERS (STEPS 01 TO 06)
from so.features.barrier_labels import (
    get_date_TSBAR_pdf,
    get_date_market_open_ts_dict,
    get_TSBAR_incomplete_date_list,
)
from so.features.context_features import (
    add_cum_max_col,
    get_date_TSCTX_pdf,
    get_relative_volume_reference_pdf,
    get_session_summary_pdf,
)
from so.features.daily_features import get_daily_feature_pdf
from so.features.snapshot_features import (
    generate_date_PA_tf_ohlcv_pdf,
    get_date_TSIND_pdf,
    get_date_TSSEG_pdf,
)

"""
Pipeline Data Builder (audit M5-02, M5-07)

Builds the six pipeline caches (steps 01 to 06) directly from the raw SPY minute bars, with the same calls, order
and modes as the pipeline notebooks, without samples, previews, plots or executed notebook copies.

Two modes:
    --run              Runs steps 01 to 06 on the quarantine root. Refuses unless SO_DATA_PATH and
                       SO_QUARANTINE_PATH are both set and name the same folder (never writes into the view).
    --rebuild-check N  Reads the development view only (refuses SO_QUARANTINE_PATH), rebuilds N evenly spaced
                       sessions into a temporary folder and compares steps 02 to 05 and TSDAY against the view.
"""

# THE FIVE PER-DAY CACHE PATHS REPOINTED DURING A REBUILD CHECK
CACHE_PATH_NAME_LIST = [
    "LOCAL_PA_OHLCV_DATA_FILE_PATH_STR",
    "LOCAL_TSIND_DATA_FILE_PATH_STR",
    "LOCAL_TSSEG_DATA_FILE_PATH_STR",
    "LOCAL_TSCTX_DATA_FILE_PATH_STR",
    "LOCAL_TSBAR_DATA_FILE_PATH_STR",
]


# FUNCTION: CHECK THAT SO_DATA_PATH AND SO_QUARANTINE_PATH BOTH NAME THE SAME FOLDER
def check_quarantine_build_root_str():
    """
    Requires SO_DATA_PATH and SO_QUARANTINE_PATH to be set and to resolve to the same folder, so --run can never
    write into the development view.

    Args:
        None

    Returns:
        str: Normalized absolute root path
    """
    # BOTH ENVIRONMENT VARIABLES MUST BE SET
    data_raw_str = os.environ.get("SO_DATA_PATH", "").strip()
    quarantine_raw_str = os.environ.get("SO_QUARANTINE_PATH", "").strip()
    if data_raw_str == "":
        raise RuntimeError("SO_DATA_PATH is not set. Both SO_DATA_PATH and SO_QUARANTINE_PATH must name the quarantine root.")
    if quarantine_raw_str == "":
        raise RuntimeError("SO_QUARANTINE_PATH is not set. Both SO_DATA_PATH and SO_QUARANTINE_PATH must name the quarantine root.")
    data_abs_str = os.path.normcase(os.path.abspath(data_raw_str))
    quarantine_abs_str = os.path.normcase(os.path.abspath(quarantine_raw_str))
    # REFUSE WHEN THE TWO VARIABLES NAME DIFFERENT FOLDERS
    if data_abs_str != quarantine_abs_str:
        raise RuntimeError("SO_DATA_PATH and SO_QUARANTINE_PATH must name the same folder for --run.")
    return os.path.abspath(quarantine_raw_str).replace("\\", "/").rstrip("/") + "/"


# FUNCTION: STEP 01 - BUILD PRICE ACTION SNAPSHOTS
def run_step01_pa_ohlcv(complete_ohlcv_pdf_in, date_list_in):
    """
    Generates missing step01 PA snapshot CSV files in ignore mode ('I').

    Args:
        complete_ohlcv_pdf_in (pd.DataFrame): Complete formatted minute bars
        date_list_in (list): Session dates to build

    Returns:
        None
    """
    # WRAP THE SINGLE-DATE BUILDER FOR generate_func_data_date_list
    def generate_date_PA_tf_ohlcv_data_pdf(date_str_in):
        return generate_date_PA_tf_ohlcv_pdf(complete_ohlcv_pdf_in, date_str_in)

    # WRITE MISSING DATES ONLY
    generate_func_data_date_list(
        generate_date_PA_tf_ohlcv_data_pdf,
        date_list_in,
        paths.LOCAL_PA_OHLCV_DATA_FILE_PATH_STR,
        "ohlcv_data",
        "I",
    )


# FUNCTION: STEP 02 - BUILD TIMESTAMP INDICATOR (TSIND) FILES
def run_step02_tsind(complete_ohlcv_pdf_in, date_list_in):
    """
    Generates missing step02 TSIND CSV files in ignore mode ('I').

    Args:
        complete_ohlcv_pdf_in (pd.DataFrame): Complete formatted minute bars
        date_list_in (list): Session dates to build

    Returns:
        None
    """
    # WRAP THE SINGLE-DATE BUILDER FOR generate_func_data_date_list
    def get_date_TSIND_data_pdf(date_str_in):
        return get_date_TSIND_pdf(complete_ohlcv_pdf_in, date_str_in)

    # WRITE MISSING DATES ONLY
    generate_func_data_date_list(
        get_date_TSIND_data_pdf,
        date_list_in,
        paths.LOCAL_TSIND_DATA_FILE_PATH_STR,
        "TSIND_data",
        "I",
    )


# FUNCTION: STEP 03 - BUILD TIMESTAMP SEGMENT (TSSEG) FILES
def run_step03_tsseg(complete_ohlcv_pdf_in, date_list_in):
    """
    Generates missing step03 TSSEG CSV files in ignore mode ('I'), working on a copy with cum_max added.

    Args:
        complete_ohlcv_pdf_in (pd.DataFrame): Complete formatted minute bars
        date_list_in (list): Session dates to build

    Returns:
        None
    """
    # ADD CUMULATIVE MAXIMUM HIGH ON A COPY SO PLAIN BARS STAY UNCHANGED
    work_pdf = add_cum_max_col(complete_ohlcv_pdf_in.copy())
    ts_cum_max_dict = dict(zip(work_pdf["timestamp"], work_pdf["cum_max"]))

    # WRAP THE SINGLE-DATE BUILDER FOR generate_func_data_date_list
    def get_date_TSSEG_data_pdf(date_str_in):
        return get_date_TSSEG_pdf(work_pdf, ts_cum_max_dict, date_str_in)

    # WRITE MISSING DATES ONLY
    generate_func_data_date_list(
        get_date_TSSEG_data_pdf,
        date_list_in,
        paths.LOCAL_TSSEG_DATA_FILE_PATH_STR,
        "TSSEG_data",
        "I",
    )


# FUNCTION: STEP 04 - BUILD TIMESTAMP CONTEXT (TSCTX) FILES
def run_step04_tsctx(complete_ohlcv_pdf_in, date_list_in):
    """
    Generates missing step04 TSCTX CSV files in ignore mode ('I'), working on a copy with cum_max added.

    Args:
        complete_ohlcv_pdf_in (pd.DataFrame): Complete formatted minute bars
        date_list_in (list): Session dates to build

    Returns:
        None
    """
    # BUILD THE MARKET SCHEDULE AND CONTEXT REFERENCES ON A COPY
    start_date_str = str(complete_ohlcv_pdf_in["date"].min())
    end_date_str = str(complete_ohlcv_pdf_in["date"].max())
    market_schedule_pdf = get_date_range_market_schedule_pdf(start_date_str, end_date_str)
    date_market_open_ts_dict = get_date_market_open_ts_dict(market_schedule_pdf)
    date_market_schedule_dict = dict(
        zip(
            pd.to_datetime(market_schedule_pdf["date"]).dt.date,
            zip(market_schedule_pdf["market_open_ts"], market_schedule_pdf["market_close_ts"]),
        )
    )
    work_pdf = add_cum_max_col(complete_ohlcv_pdf_in.copy())
    session_summary_pdf = get_session_summary_pdf(work_pdf)
    relative_volume_reference_pdf = get_relative_volume_reference_pdf(work_pdf, date_market_open_ts_dict)

    # WRAP THE SINGLE-DATE BUILDER FOR generate_func_data_date_list
    def get_date_TSCTX_data_pdf(date_str_in):
        return get_date_TSCTX_pdf(
            work_pdf,
            session_summary_pdf,
            relative_volume_reference_pdf,
            date_market_schedule_dict,
            date_str_in,
        )

    # WRITE MISSING DATES ONLY
    generate_func_data_date_list(
        get_date_TSCTX_data_pdf,
        date_list_in,
        paths.LOCAL_TSCTX_DATA_FILE_PATH_STR,
        "TSCTX_data",
        "I",
    )


# FUNCTION: STEP 05 - BUILD TIMESTAMP BARRIER (TSBAR) FILES
def run_step05_tsbar(complete_ohlcv_pdf_in, date_list_in, incomplete_date_list_in=None):
    """
    Regenerates incomplete TSBAR dates in overwrite mode ('W'), then generates missing dates in ignore mode ('I').

    Args:
        complete_ohlcv_pdf_in (pd.DataFrame): Complete formatted minute bars (plain bars)
        date_list_in (list): Missing session dates to build
        incomplete_date_list_in (list | None): Existing dates with incomplete holding windows to overwrite first

    Returns:
        None
    """
    # BUILD THE MARKET SCHEDULE AND ARRAY VIEW OF THE PLAIN BARS
    start_date_str = str(complete_ohlcv_pdf_in["date"].min())
    end_date_str = str(complete_ohlcv_pdf_in["date"].max())
    market_schedule_pdf = get_date_range_market_schedule_pdf(start_date_str, end_date_str)
    date_market_open_ts_dict = get_date_market_open_ts_dict(market_schedule_pdf)
    ohlcv_array_dict = get_ohlcv_array_dict(complete_ohlcv_pdf_in)

    # WRAP THE SINGLE-DATE BUILDER FOR generate_func_data_date_list
    def get_date_TSBAR_data_pdf(date_str_in):
        return get_date_TSBAR_pdf(
            ohlcv_array_dict,
            date_market_open_ts_dict,
            date_str_in,
            config.FULL_DELTA_LIST,
            config.RR_RATIO,
        )

    # OVERWRITE INCOMPLETE DATES FIRST, THEN WRITE MISSING DATES
    if incomplete_date_list_in:
        generate_func_data_date_list(
            get_date_TSBAR_data_pdf,
            incomplete_date_list_in,
            paths.LOCAL_TSBAR_DATA_FILE_PATH_STR,
            "TSBAR_data",
            "W",
        )
    generate_func_data_date_list(
        get_date_TSBAR_data_pdf,
        date_list_in,
        paths.LOCAL_TSBAR_DATA_FILE_PATH_STR,
        "TSBAR_data",
        "I",
    )


# FUNCTION: STEP 06 - BUILD THE DAILY FEATURE AND TARGET TABLE (TSDAY)
def run_step06_tsday(complete_ohlcv_pdf_in, output_path_str_in=None):
    """
    Rebuilds TSDAY_data.csv from the plain minute bars in overwrite mode ('W').

    Args:
        complete_ohlcv_pdf_in (pd.DataFrame): Complete formatted minute bars (plain bars)
        output_path_str_in (str | None): Destination CSV path (None = paths.LOCAL_TSDAY_DATA_FILE_PATH_STR + TSDAY_data.csv)

    Returns:
        pd.DataFrame: Daily feature and target table
    """
    # CONVERT TO ARRAYS, BUILD DAILY FEATURES AND SAVE
    ohlcv_array_dict = get_ohlcv_array_dict(complete_ohlcv_pdf_in)
    daily_pdf = get_daily_feature_pdf(ohlcv_array_dict)
    dest_path_str = output_path_str_in or f"{paths.LOCAL_TSDAY_DATA_FILE_PATH_STR}TSDAY_data.csv"
    write_csv_file_to_path(daily_pdf, dest_path_str, "W")
    return daily_pdf


# FUNCTION: RUN THE FULL PIPELINE BUILD ON THE QUARANTINE ROOT
def run_pipeline_build():
    """
    Refuses unless SO_DATA_PATH and SO_QUARANTINE_PATH name the same folder; reads the raw bars once without the
    holdout guard; runs steps 01 to 06 in order. Prints dates, file names, seconds and counts only.

    Args:
        None

    Returns:
        dict: Summary counts and elapsed seconds
    """
    # REFUSE UNLESS BOTH VARIABLES NAME THE SAME QUARANTINE ROOT
    root_str = check_quarantine_build_root_str()
    total_start_float = time.perf_counter()
    print(f"pipeline build root: {root_str}", flush=True)
    # READ THE COMPLETE MINUTE BARS ONCE (PIPELINE PREPARES DATA; COMPUTES NO STRATEGY RESULT)
    complete_ohlcv_pdf = get_complete_ohlcv_pdf(enforce_holdout_bool_in=False)
    start_date_str = str(complete_ohlcv_pdf["date"].min())
    end_date_str = str(complete_ohlcv_pdf["date"].max())
    session_count_int = int(complete_ohlcv_pdf["date"].nunique())
    print(f"raw bars: {len(complete_ohlcv_pdf):,} rows, {session_count_int:,} sessions ({start_date_str} to {end_date_str})", flush=True)
    step_count_dict = {}
    # STEP 01
    step_start_float = time.perf_counter()
    missing_01_list = get_missing_date_list(paths.LOCAL_PA_OHLCV_DATA_FILE_PATH_STR, start_date_str, end_date_str)
    run_step01_pa_ohlcv(complete_ohlcv_pdf, missing_01_list)
    step_count_dict["step01"] = len(missing_01_list)
    print(f"step01 done: {len(missing_01_list)} dates ({time.perf_counter() - step_start_float:.1f}s)", flush=True)
    # STEP 02
    step_start_float = time.perf_counter()
    missing_02_list = get_missing_date_list(paths.LOCAL_TSIND_DATA_FILE_PATH_STR, start_date_str, end_date_str)
    run_step02_tsind(complete_ohlcv_pdf, missing_02_list)
    step_count_dict["step02"] = len(missing_02_list)
    print(f"step02 done: {len(missing_02_list)} dates ({time.perf_counter() - step_start_float:.1f}s)", flush=True)
    # STEP 03
    step_start_float = time.perf_counter()
    missing_03_list = get_missing_date_list(paths.LOCAL_TSSEG_DATA_FILE_PATH_STR, start_date_str, end_date_str)
    run_step03_tsseg(complete_ohlcv_pdf, missing_03_list)
    step_count_dict["step03"] = len(missing_03_list)
    print(f"step03 done: {len(missing_03_list)} dates ({time.perf_counter() - step_start_float:.1f}s)", flush=True)
    # STEP 04
    step_start_float = time.perf_counter()
    missing_04_list = get_missing_date_list(paths.LOCAL_TSCTX_DATA_FILE_PATH_STR, start_date_str, end_date_str)
    run_step04_tsctx(complete_ohlcv_pdf, missing_04_list)
    step_count_dict["step04"] = len(missing_04_list)
    print(f"step04 done: {len(missing_04_list)} dates ({time.perf_counter() - step_start_float:.1f}s)", flush=True)
    # STEP 05
    step_start_float = time.perf_counter()
    incomplete_05_list = get_TSBAR_incomplete_date_list(paths.LOCAL_TSBAR_DATA_FILE_PATH_STR)
    missing_05_list = get_missing_date_list(paths.LOCAL_TSBAR_DATA_FILE_PATH_STR, start_date_str, end_date_str)
    run_step05_tsbar(complete_ohlcv_pdf, missing_05_list, incomplete_date_list_in=incomplete_05_list)
    step_count_dict["step05_incomplete"] = len(incomplete_05_list)
    step_count_dict["step05_missing"] = len(missing_05_list)
    print(
        f"step05 done: {len(incomplete_05_list)} incomplete, {len(missing_05_list)} missing ({time.perf_counter() - step_start_float:.1f}s)",
        flush=True,
    )
    # STEP 06
    step_start_float = time.perf_counter()
    daily_pdf = run_step06_tsday(complete_ohlcv_pdf)
    step_count_dict["step06_rows"] = int(len(daily_pdf))
    print(f"step06 done: {len(daily_pdf):,} rows ({time.perf_counter() - step_start_float:.1f}s)", flush=True)
    elapsed_float = time.perf_counter() - total_start_float
    print(f"pipeline build finished in {elapsed_float:.1f}s", flush=True)
    return {
        "root_str": root_str,
        "start_date_str": start_date_str,
        "end_date_str": end_date_str,
        "session_count": session_count_int,
        "step_count_dict": step_count_dict,
        "elapsed_seconds": elapsed_float,
    }


# FUNCTION: COMPARE TWO DATAFRAMES BY COLUMNS AND STRINGIFIED VALUES
def get_frame_equal_bool(view_pdf_in, rebuilt_pdf_in):
    """
    True when both DataFrames have the same column list and equal astype(str) values.

    Args:
        view_pdf_in (pd.DataFrame): DataFrame read from the development view
        rebuilt_pdf_in (pd.DataFrame): DataFrame read from the temporary rebuild

    Returns:
        bool: Equal
    """
    # RESET INDEX SO FILTERED SUBSETS COMPARE CLEANLY
    left_pdf = view_pdf_in.reset_index(drop=True)
    right_pdf = rebuilt_pdf_in.reset_index(drop=True)
    return list(left_pdf.columns) == list(right_pdf.columns) and left_pdf.astype(str).equals(right_pdf.astype(str))


# FUNCTION: PICK EVENLY SPACED SESSIONS FOR THE REBUILD CHECK
def get_rebuild_check_date_list(all_date_list_in, count_int_in):
    """
    Picks count_int_in evenly spaced sessions, leaving out the first 260 and the last 30 when enough sessions exist.

    Args:
        all_date_list_in (list): Sorted unique session dates
        count_int_in (int): Number of sessions to pick

    Returns:
        list: Selected session dates
    """
    # REQUIRE AT LEAST ONE SESSION
    if not all_date_list_in or int(count_int_in) <= 0:
        return []
    eligible_list = all_date_list_in[260:-30] if len(all_date_list_in) > 290 else list(all_date_list_in)
    if len(eligible_list) <= int(count_int_in):
        return list(eligible_list)
    if int(count_int_in) == 1:
        return [eligible_list[len(eligible_list) // 2]]
    idx_arr = np.round(np.linspace(0, len(eligible_list) - 1, int(count_int_in))).astype(int)
    seen_set = set()
    selected_list = []
    for idx in idx_arr.tolist():
        if idx not in seen_set:
            seen_set.add(idx)
            selected_list.append(eligible_list[idx])
    return selected_list


# FUNCTION: REBUILD SAMPLE SESSIONS FROM THE DEVELOPMENT VIEW AND COMPARE WITH THE VIEW
def run_rebuild_check_dict(session_date_list_in=None, count_int_in=12):
    """
    Reads the development view only (refuses SO_QUARANTINE_PATH), rebuilds steps 01 to 05 for selected dates and
    step 06 in a temporary folder, and compares steps 02 to 05 and TSDAY against the view's files.

    Args:
        session_date_list_in (list | None): Explicit session dates to check (None = pick count_int_in evenly spaced)
        count_int_in (int): Number of sessions to pick when session_date_list_in is None

    Returns:
        dict: session_date_list, step_dict, all_identical_bool
    """
    # REFUSE THE QUARANTINE ROOT AND READ BARS WITH THE HOLDOUT GUARD ON
    paths.check_quarantine_refused()
    complete_ohlcv_pdf = get_complete_ohlcv_pdf(enforce_holdout_bool_in=True)
    all_date_list = sorted(set(complete_ohlcv_pdf["date"].tolist()))
    if session_date_list_in is not None:
        selected_date_list = [pd.Timestamp(day).date() for day in session_date_list_in]
    else:
        selected_date_list = get_rebuild_check_date_list(all_date_list, count_int_in)
    # CAPTURE THE VIEW'S CACHE FOLDERS BEFORE REPOINTING so.paths
    view_folder_dict = {
        "step02_TSIND": (paths.LOCAL_TSIND_DATA_FILE_PATH_STR, "TSIND_data"),
        "step03_TSSEG": (paths.LOCAL_TSSEG_DATA_FILE_PATH_STR, "TSSEG_data"),
        "step04_TSCTX": (paths.LOCAL_TSCTX_DATA_FILE_PATH_STR, "TSCTX_data"),
        "step05_TSBAR": (paths.LOCAL_TSBAR_DATA_FILE_PATH_STR, "TSBAR_data"),
    }
    view_tsday_path_str = f"{paths.LOCAL_TSDAY_DATA_FILE_PATH_STR}TSDAY_data.csv"
    temp_root_str = tempfile.mkdtemp(prefix="so_rebuild_check_")
    saved_dict = {}
    fresh_name_list = []
    temp_folder_dict = {}
    try:
        # POINT THE FIVE CACHE PATHS AT THE TEMPORARY FOLDER
        for name_str in CACHE_PATH_NAME_LIST:
            if name_str in paths.__dict__:
                saved_dict[name_str] = paths.__dict__[name_str]
            else:
                fresh_name_list.append(name_str)
            sub_dir_str = os.path.join(temp_root_str, name_str).replace("\\", "/").rstrip("/") + "/"
            os.makedirs(sub_dir_str, exist_ok=True)
            setattr(paths, name_str, sub_dir_str)
            temp_folder_dict[name_str] = sub_dir_str
        # REBUILD STEPS 01 TO 05 FOR THE SELECTED DATES AND STEP 06 INTO THE TEMPORARY FOLDER
        run_step01_pa_ohlcv(complete_ohlcv_pdf, selected_date_list)
        run_step02_tsind(complete_ohlcv_pdf, selected_date_list)
        run_step03_tsseg(complete_ohlcv_pdf, selected_date_list)
        run_step04_tsctx(complete_ohlcv_pdf, selected_date_list)
        run_step05_tsbar(complete_ohlcv_pdf, selected_date_list)
        temp_tsday_path_str = os.path.join(temp_root_str, "TSDAY_data.csv").replace("\\", "/")
        run_step06_tsday(complete_ohlcv_pdf, output_path_str_in=temp_tsday_path_str)
        # COMPARE STEPS 02 TO 05 FILE BY FILE
        temp_step_folder_dict = {
            "step02_TSIND": temp_folder_dict["LOCAL_TSIND_DATA_FILE_PATH_STR"],
            "step03_TSSEG": temp_folder_dict["LOCAL_TSSEG_DATA_FILE_PATH_STR"],
            "step04_TSCTX": temp_folder_dict["LOCAL_TSCTX_DATA_FILE_PATH_STR"],
            "step05_TSBAR": temp_folder_dict["LOCAL_TSBAR_DATA_FILE_PATH_STR"],
        }
        step_dict = {}
        for step_name_str, (view_dir_str, prefix_str) in view_folder_dict.items():
            identical_int = 0
            differs_int = 0
            missing_int = 0
            diff_date_list = []
            for session_date in selected_date_list:
                file_name_str = f"{prefix_str}_{session_date:%Y%m%d}.csv"
                view_file_str = view_dir_str + file_name_str
                rebuilt_file_str = temp_step_folder_dict[step_name_str] + file_name_str
                if not os.path.isfile(view_file_str) or not os.path.isfile(rebuilt_file_str):
                    missing_int += 1
                    continue
                view_pdf = pd.read_csv(view_file_str)
                rebuilt_pdf = pd.read_csv(rebuilt_file_str)
                if get_frame_equal_bool(view_pdf, rebuilt_pdf):
                    identical_int += 1
                else:
                    differs_int += 1
                    diff_date_list.append(str(session_date))
            step_dict[step_name_str] = {
                "identical": identical_int,
                "differs": differs_int,
                "missing": missing_int,
                "diff_date_list": diff_date_list,
            }
        # COMPARE STEP 06 TSDAY ROWS FOR THE SELECTED DATES
        tsday_identical_int = 0
        tsday_differs_int = 0
        tsday_missing_int = 0
        tsday_diff_date_list = []
        if not os.path.isfile(view_tsday_path_str) or not os.path.isfile(temp_tsday_path_str):
            tsday_missing_int = len(selected_date_list)
        else:
            view_tsday_pdf = pd.read_csv(view_tsday_path_str)
            rebuilt_tsday_pdf = pd.read_csv(temp_tsday_path_str)
            view_date_series = view_tsday_pdf["date"].astype(str)
            rebuilt_date_series = rebuilt_tsday_pdf["date"].astype(str)
            for session_date in selected_date_list:
                date_str = str(session_date)
                view_row_pdf = view_tsday_pdf[view_date_series == date_str]
                rebuilt_row_pdf = rebuilt_tsday_pdf[rebuilt_date_series == date_str]
                if view_row_pdf.empty or rebuilt_row_pdf.empty:
                    tsday_missing_int += 1
                elif get_frame_equal_bool(view_row_pdf, rebuilt_row_pdf):
                    tsday_identical_int += 1
                else:
                    tsday_differs_int += 1
                    tsday_diff_date_list.append(date_str)
        step_dict["step06_TSDAY"] = {
            "identical": tsday_identical_int,
            "differs": tsday_differs_int,
            "missing": tsday_missing_int,
            "diff_date_list": tsday_diff_date_list,
        }
        # PRINT PER-STEP COUNTS AND DIFFERING DATES ONLY
        all_identical_bool = True
        for step_name_str, count_dict in step_dict.items():
            if count_dict["differs"] > 0 or count_dict["missing"] > 0:
                all_identical_bool = False
            diff_str = f" dates={','.join(count_dict['diff_date_list'])}" if count_dict["diff_date_list"] else ""
            print(
                f"{step_name_str}: identical={count_dict['identical']} differs={count_dict['differs']} "
                f"missing={count_dict['missing']}{diff_str}",
                flush=True,
            )
        return {
            "session_date_list": [str(day) for day in selected_date_list],
            "step_dict": step_dict,
            "all_identical_bool": all_identical_bool,
        }
    finally:
        # RESTORE so.paths EVEN WHEN AN ERROR OCCURS AND REMOVE THE TEMPORARY FOLDER
        for name_str, value in saved_dict.items():
            setattr(paths, name_str, value)
        for name_str in fresh_name_list:
            if name_str in paths.__dict__:
                delattr(paths, name_str)
        shutil.rmtree(temp_root_str, ignore_errors=True)


# IF RUN AS A SCRIPT
if __name__ == "__main__":
    # PARSE --run OR --rebuild-check N
    parser = argparse.ArgumentParser(description="Build pipeline data (steps 01-06) or run a development-view rebuild check.")
    mode_group = parser.add_mutually_exclusive_group(required=True)
    mode_group.add_argument("--run", action="store_true", help="Build steps 01-06 on the quarantine root")
    mode_group.add_argument("--rebuild-check", type=int, metavar="N", help="Rebuild N view sessions and compare with the view")
    arg_dict = parser.parse_args()
    try:
        if arg_dict.run:
            run_pipeline_build()
        else:
            result_dict = run_rebuild_check_dict(count_int_in=arg_dict.rebuild_check)
            if not result_dict["all_identical_bool"]:
                raise SystemExit(1)
    except SystemExit:
        raise
    except Exception as error:
        print(error, file=sys.stderr)
        raise SystemExit(1)
