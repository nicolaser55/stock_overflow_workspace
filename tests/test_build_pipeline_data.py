"""
Workspace Tests: pipeline data builder (scripts/build_pipeline_data.py; audit M5-02, M5-07)

Run from the workspace root:   python tests/test_build_pipeline_data.py   (or python tests/run_all_tests.py)
(Plain asserts, no test framework required.)

Synthetic data in temporary folders only. records/holdout_windows.csv is not written.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

# POINT THE DATA ROOT AT AN EMPTY TEMPORARY FOLDER BEFORE so.paths IS IMPORTED
TEMP_ROOT_STR = tempfile.mkdtemp(prefix="so_build_pipeline_")
os.environ["SO_DATA_PATH"] = TEMP_ROOT_STR
os.environ.pop("SO_QUARANTINE_PATH", None)
os.environ.pop("SO_HOLDOUT_PATH", None)
os.environ.pop("SO_HOLDOUT_EVALUATION_TOKEN", None)
# ADD THE WORKSPACE, SCRIPTS AND TESTS FOLDERS TO THE PATH
WORKSPACE_PATH_STR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WORKSPACE_PATH_STR)
sys.path.insert(0, os.path.join(WORKSPACE_PATH_STR, "scripts"))
sys.path.insert(0, os.path.join(WORKSPACE_PATH_STR, "tests"))
# THE DATA ROOT MUST BE INSIDE A TEMPORARY FOLDER
from temporary_data_root import assert_temporary_data_root
assert_temporary_data_root()
# IMPORT THE SHARED MODULES AND THE BUILDER SCRIPT
import pandas as pd
from so import paths
from so.core.datetime_utils import get_date_range_market_schedule_pdf, ny_tz
from so.core.holdout import open_holdout_window_dict
from build_pipeline_data import (
    CACHE_PATH_NAME_LIST,
    check_quarantine_build_root_str,
    run_rebuild_check_dict,
)

# KEEP THE REAL REGISTRY UNCHANGED
REAL_WINDOWS_PATH_STR = paths.HOLDOUT_WINDOWS_FILE_PATH_STR
REAL_WINDOWS_EXISTS_BOOL = os.path.isfile(REAL_WINDOWS_PATH_STR)
REAL_WINDOWS_SIZE_INT = os.path.getsize(REAL_WINDOWS_PATH_STR) if REAL_WINDOWS_EXISTS_BOOL else None
REGISTRY_PATH_STR = os.path.join(TEMP_ROOT_STR, "holdout_windows.csv")
paths.HOLDOUT_WINDOWS_FILE_PATH_STR = REGISTRY_PATH_STR
BUILDER_SCRIPT_STR = os.path.join(WORKSPACE_PATH_STR, "scripts", "build_pipeline_data.py")
PRICE_MARKER_STR = "777"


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


# FUNCTION: WRITE SIX SYNTHETIC SESSIONS OF 45 MINUTE BARS AT A RECOGNISABLE PRICE
def write_synthetic_raw_sessions_list(root_str_in):
    """
    Writes 6 consecutive NYSE sessions of 45 one-minute bars (09:30..10:14 NY time) around price 777.25.

    Args:
        root_str_in (str): Temporary data root

    Returns:
        list[datetime.date]: Session dates written
    """
    # SIX CONSECUTIVE NYSE WEEKDAYS IN JUNE 2024 (NO HOLIDAYS)
    schedule_pdf = get_date_range_market_schedule_pdf("2024-06-03", "2024-06-10")
    session_date_list = list(pd.to_datetime(schedule_pdf["market_open_ts"]).dt.tz_convert(ny_tz).dt.date)
    assert len(session_date_list) == 6
    spy_dir_str = os.path.join(root_str_in, "store01_rawzone", "ibkr_spy_1min")
    os.makedirs(spy_dir_str, exist_ok=True)
    row_dict_list = []
    for day_idx, session_date in enumerate(session_date_list):
        base_ts = pd.Timestamp(year=session_date.year, month=session_date.month, day=session_date.day,
                               hour=9, minute=30, tz=ny_tz)
        for bar_idx in range(45):
            bar_ts = (base_ts + pd.Timedelta(minutes=bar_idx)).tz_convert("UTC")
            open_float = 777.25 + 0.10 * day_idx + 0.04 * ((bar_idx % 5) - 2)
            close_float = open_float + (0.03 if bar_idx % 2 == 0 else -0.02)
            high_float = max(open_float, close_float) + 0.08
            low_float = min(open_float, close_float) - 0.08
            row_dict_list.append({
                "timestamp": bar_ts.strftime("%Y-%m-%d %H:%M:%S+00:00"),
                "open": round(open_float, 4),
                "high": round(high_float, 4),
                "low": round(low_float, 4),
                "close": round(close_float, 4),
                "volume": 1000 + 10 * bar_idx,
            })
    pd.DataFrame(row_dict_list).to_csv(os.path.join(spy_dir_str, "ohlcv_data_2024.csv"), index=False)
    return session_date_list


# FUNCTION: TEST --run AS A SUBPROCESS OUTSIDE THE REPO WITH NO PYTHONPATH
def test_subprocess_run_and_idempotency():
    """
    Runs scripts/build_pipeline_data.py --run from a working directory outside the repository with PYTHONPATH unset,
    verifies all six step outputs and that stdout/stderr hold no bar price, then runs a second time and verifies
    step 01-04 file mtimes are unchanged.

    Returns:
        list[datetime.date]: Session dates built
    """
    # WRITE THE SYNTHETIC RAW SESSIONS
    session_date_list = write_synthetic_raw_sessions_list(TEMP_ROOT_STR)
    outside_cwd_str = tempfile.mkdtemp(prefix="so_outside_cwd_")
    try:
        child_env_dict = {**os.environ, "SO_DATA_PATH": TEMP_ROOT_STR, "SO_QUARANTINE_PATH": TEMP_ROOT_STR, "PYTHONIOENCODING": "utf-8"}
        child_env_dict.pop("PYTHONPATH", None)
        first_res = subprocess.run(
            [sys.executable, BUILDER_SCRIPT_STR, "--run"],
            cwd=outside_cwd_str,
            env=child_env_dict,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        assert first_res.returncode == 0, f"stdout:\n{first_res.stdout}\nstderr:\n{first_res.stderr}"
        # OUTPUT MUST HOLD NO BAR PRICE
        assert PRICE_MARKER_STR not in first_res.stdout, first_res.stdout
        assert PRICE_MARKER_STR not in first_res.stderr, first_res.stderr
        # ONE FILE PER SESSION FOR STEPS 01 TO 05, PLUS TSDAY
        step_spec_list = [
            ("store02_workzone/step01_PA_ohlcv_data", "ohlcv_data"),
            ("store02_workzone/step02_TSIND_data", "TSIND_data"),
            ("store02_workzone/step03_TSSEG_data", "TSSEG_data"),
            ("store02_workzone/step04_TSCTX_data", "TSCTX_data"),
            ("store03_goldzone/step05_TSBAR_data", "TSBAR_data"),
        ]
        mtime_before_dict = {}
        for rel_dir_str, prefix_str in step_spec_list:
            for session_date in session_date_list:
                file_path_str = os.path.join(TEMP_ROOT_STR, *rel_dir_str.split("/"), f"{prefix_str}_{session_date:%Y%m%d}.csv")
                assert os.path.isfile(file_path_str), f"missing {file_path_str}"
                if not rel_dir_str.startswith("store03_goldzone"):
                    mtime_before_dict[file_path_str] = os.stat(file_path_str).st_mtime_ns
        tsday_path_str = os.path.join(TEMP_ROOT_STR, "store02_workzone", "step06_TSDAY_data", "TSDAY_data.csv")
        assert os.path.isfile(tsday_path_str), f"missing {tsday_path_str}"
        # SECOND --run LEAVES STEP 01-04 MTIMES UNCHANGED
        second_res = subprocess.run(
            [sys.executable, BUILDER_SCRIPT_STR, "--run"],
            cwd=outside_cwd_str,
            env=child_env_dict,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        assert second_res.returncode == 0, f"stdout:\n{second_res.stdout}\nstderr:\n{second_res.stderr}"
        for file_path_str, before_ns in mtime_before_dict.items():
            assert os.stat(file_path_str).st_mtime_ns == before_ns, f"mtime changed: {file_path_str}"
    finally:
        shutil.rmtree(outside_cwd_str, ignore_errors=True)
    passed("subprocess --run outside repo without PYTHONPATH builds steps 01-06, leaks no price, and second run keeps 01-04 mtimes")
    return session_date_list


# FUNCTION: TEST --run REFUSES DIFFERENT OR UNSET ROOTS
def test_run_refuses_wrong_roots():
    """
    check_quarantine_build_root_str refuses when SO_DATA_PATH or SO_QUARANTINE_PATH is unset, or when they name
    different folders.

    Returns:
        None
    """
    # SAVE CURRENT ENVIRONMENT
    saved_data_str = os.environ.get("SO_DATA_PATH")
    saved_quar_str = os.environ.get("SO_QUARANTINE_PATH")
    other_dir_str = tempfile.mkdtemp(prefix="so_other_root_")
    try:
        # DIFFERENT ROOTS
        os.environ["SO_DATA_PATH"] = TEMP_ROOT_STR
        os.environ["SO_QUARANTINE_PATH"] = other_dir_str
        try:
            check_quarantine_build_root_str()
            raise AssertionError("different roots were accepted")
        except RuntimeError as error:
            assert "same folder" in str(error)
        # UNSET SO_QUARANTINE_PATH
        os.environ.pop("SO_QUARANTINE_PATH", None)
        try:
            check_quarantine_build_root_str()
            raise AssertionError("unset SO_QUARANTINE_PATH was accepted")
        except RuntimeError as error:
            assert "SO_QUARANTINE_PATH" in str(error)
        # UNSET SO_DATA_PATH
        os.environ["SO_QUARANTINE_PATH"] = TEMP_ROOT_STR
        os.environ.pop("SO_DATA_PATH", None)
        try:
            check_quarantine_build_root_str()
            raise AssertionError("unset SO_DATA_PATH was accepted")
        except RuntimeError as error:
            assert "SO_DATA_PATH" in str(error)
    finally:
        shutil.rmtree(other_dir_str, ignore_errors=True)
        if saved_data_str is None:
            os.environ.pop("SO_DATA_PATH", None)
        else:
            os.environ["SO_DATA_PATH"] = saved_data_str
        if saved_quar_str is None:
            os.environ.pop("SO_QUARANTINE_PATH", None)
        else:
            os.environ["SO_QUARANTINE_PATH"] = saved_quar_str
    passed("--run refuses different roots and either root unset")


# FUNCTION: TEST run_rebuild_check_dict ON THE BUILT TREE USED AS A VIEW
def test_rebuild_check(session_date_list_in):
    """
    Uses the built tree as a development view (with its own VIEW.json and registry), checks all steps are identical,
    then edits one value in one TSIND file and verifies exactly one differs and so.paths is restored.

    Args:
        session_date_list_in (list[datetime.date]): Built sessions

    Returns:
        None
    """
    # OPEN A WINDOW STRICTLY AFTER THE BUILT SESSIONS AND STAMP VIEW.json
    os.environ.pop("SO_QUARANTINE_PATH", None)
    schedule_pdf = get_date_range_market_schedule_pdf("2024-06-03", "2025-07-01")
    window_session_list = list(pd.to_datetime(schedule_pdf["market_open_ts"]).dt.tz_convert(ny_tz).dt.date)
    from so.core.holdout import compute_holdout_window_dict
    window_dict = compute_holdout_window_dict(window_session_list)
    assert window_dict["start"] > session_date_list_in[-1]
    open_holdout_window_dict(window_session_list, f"OPEN {window_dict['start']} {window_dict['end']}", file_path_str_in=REGISTRY_PATH_STR)
    with open(os.path.join(TEMP_ROOT_STR, "VIEW.json"), "w", encoding="utf-8") as view_file:
        json.dump({"window_start": str(window_dict["start"])}, view_file)
    # RECORD THE CACHE PATHS BEFORE THE CHECK
    before_dict_keys = set(name_str for name_str in CACHE_PATH_NAME_LIST if name_str in paths.__dict__)
    before_values_dict = {name_str: getattr(paths, name_str) for name_str in CACHE_PATH_NAME_LIST}
    # ALL IDENTICAL ON THE CLEAN VIEW
    clean_result_dict = run_rebuild_check_dict(session_date_list_in=session_date_list_in)
    assert clean_result_dict["all_identical_bool"] is True, clean_result_dict
    for step_name_str, count_dict in clean_result_dict["step_dict"].items():
        assert count_dict["identical"] == len(session_date_list_in), (step_name_str, count_dict)
        assert count_dict["differs"] == 0 and count_dict["missing"] == 0, (step_name_str, count_dict)
    # SO.PATHS RESTORED
    after_dict_keys = set(name_str for name_str in CACHE_PATH_NAME_LIST if name_str in paths.__dict__)
    assert after_dict_keys == before_dict_keys
    for name_str, expected_str in before_values_dict.items():
        assert getattr(paths, name_str) == expected_str
    # EDIT ONE VALUE IN ONE TSIND FILE -> EXACTLY ONE DIFFERS
    target_date = session_date_list_in[2]
    tsind_path_str = os.path.join(TEMP_ROOT_STR, "store02_workzone", "step02_TSIND_data", f"TSIND_data_{target_date:%Y%m%d}.csv")
    tsind_pdf = pd.read_csv(tsind_path_str)
    tsind_pdf.loc[0, "close"] = float(tsind_pdf.loc[0, "close"]) + 1.0
    tsind_pdf.to_csv(tsind_path_str, index=False)
    dirty_result_dict = run_rebuild_check_dict(session_date_list_in=session_date_list_in)
    assert dirty_result_dict["all_identical_bool"] is False
    assert dirty_result_dict["step_dict"]["step02_TSIND"]["differs"] == 1
    assert dirty_result_dict["step_dict"]["step02_TSIND"]["diff_date_list"] == [str(target_date)]
    for step_name_str, count_dict in dirty_result_dict["step_dict"].items():
        if step_name_str != "step02_TSIND":
            assert count_dict["differs"] == 0 and count_dict["missing"] == 0, (step_name_str, count_dict)
    # SO.PATHS STILL RESTORED
    for name_str, expected_str in before_values_dict.items():
        assert getattr(paths, name_str) == expected_str
    passed("rebuild check: clean view all identical, 1 edited TSIND file gives 1 differs, so.paths restored")


# RUN THE SUITE
if __name__ == "__main__":
    # RUN EVERY CHECK, THEN REMOVE THE TEMPORARY FOLDER
    try:
        session_date_list = test_subprocess_run_and_idempotency()
        test_run_refuses_wrong_roots()
        test_rebuild_check(session_date_list)
        # THE REAL REGISTRY IS UNCHANGED
        assert os.path.isfile(REAL_WINDOWS_PATH_STR) == REAL_WINDOWS_EXISTS_BOOL
        if REAL_WINDOWS_EXISTS_BOOL:
            assert os.path.getsize(REAL_WINDOWS_PATH_STR) == REAL_WINDOWS_SIZE_INT
        print("\nAll pipeline data builder tests passed ✅")
    finally:
        shutil.rmtree(TEMP_ROOT_STR, ignore_errors=True)
        os.environ.pop("SO_QUARANTINE_PATH", None)
