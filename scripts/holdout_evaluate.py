import argparse
import importlib.util
import os
import sys
from pathlib import Path

# ADD THE WORKSPACE TO THE PATH
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# IMPORT THE ARRAY CONVERSION
from so.core.trade_execution import get_ohlcv_array_dict
from so.runner.total_return import get_total_return_bundle_dict

# THE SOURCES THE ENGINE NEEDS FOR TOTAL RETURNS (R4b), LOADED FOR EVERY DESIGN, AND THE KEY THAT CARRIES THEM
TOTAL_RETURN_SOURCE_NAME_LIST = ["SPY_DIVIDENDS", "TBILL_3M"]
TOTAL_RETURN_FRAME_KEY_STR = "_total_return_frame_tuple"
# IMPORT THE HOLDOUT EVALUATION AND THE QUARANTINE WINDOW-END LOADER
from so import paths
from so.core.data_quality import get_bar_quality_count_dict, get_bar_quality_signature_str
from so.core.holdout import (load_evaluation_source_frame_dict, get_quarantine_copy_check_dict,
                             check_evaluation_precondition_dict, get_date)
from so.core.point_in_time import (get_declared_source_name_list, get_minute_bar_available_ts, get_runner_context)
from so.runner import run_holdout_dict

"""
Holdout Evaluation (Nicolas only)

Only Nicolas may run this script. Agents must not (research-integrity.mdc, rule 1). It evaluates one frozen design
once on the active holdout window. Bars and declared sources are read from the quarantine root (SO_QUARANTINE_PATH),
not from the development view. Every result goes under SO_HOLDOUT_PATH: the run folder, the daily paths and one summary
row in holdout_evaluations.csv (the ledger). The shared trial log gets one stage "test" row with no metrics, so the
evaluation is counted without showing its outcome to agents.

The design is evaluated through the runner (run_holdout_dict), the same code path as its development run. A design
without get_candidate_design is refused.
"""

# A REMINDER ON EVERY RUN
print("Only Nicolas may run scripts/holdout_evaluate.py. Agents must not.")

# FUNCTION: LOAD A DESIGN MODULE
def load_design_module(design_folder_str_in):
    """
    Loads <folder>/design.py and copies uppercase constants from <folder>/config.py onto it when the design does not
    already define them (the trial log, the design hash, the parent and the spawned workers must read the same
    constants; audit M4-02). Preflights and guards both files like run_development.py.

    Args:
        design_folder_str_in (str): Experiment folder

    Returns:
        module: The design
    """
    # THE PREFLIGHT RUNS BEFORE ANY DESIGN CODE; THE IMPORT RUNS BEHIND THE FILE GUARD AND MAY NOT CHANGE so.*
    from so.runner.preflight import check_design_file
    from so.runner.guard import design_code_guard, get_module_snapshot_dict, check_module_snapshot
    from so.runner.run import copy_design_config_constant_list
    design_path_str = os.path.join(design_folder_str_in, "design.py")
    check_design_file(design_path_str)
    module_snapshot_dict = get_module_snapshot_dict()
    design_spec = importlib.util.spec_from_file_location("holdout_design", design_path_str)
    design_module = importlib.util.module_from_spec(design_spec)
    with design_code_guard():
        design_spec.loader.exec_module(design_module)
    # COPY MISSING CONSTANTS FROM config.py VIA THE SHARED HELPER (AUDIT M4-02)
    copy_design_config_constant_list(design_module, design_path_str)
    check_module_snapshot(module_snapshot_dict, f"while importing {design_folder_str_in}")
    # RETURN THE DESIGN
    return design_module

# FUNCTION: LOAD DECLARED SOURCES UP TO THE WINDOW END
def get_evaluation_frame_dict(design_module_in, token_file_path_str_in):
    """
    Loads each source in DATA_SOURCE_LIST, and SPY_1MIN for the bar arrays, from the quarantine root through the
    active window end. The token is checked before that root is read. Rows after the window end are not in the
    frames. A design without DATA_SOURCE_LIST loads SPY_1MIN only.

    Args:
        design_module_in (module): Design
        token_file_path_str_in (str): Token file path

    Returns:
        dict: source name -> frame stamped with available_ts
    """
    # THE DECLARED NAMES, WITH SPY ALWAYS LOADED FOR THE SIMULATOR ARRAYS
    declared_name_list = get_declared_source_name_list(design_module_in)
    load_name_list = list(dict.fromkeys(["SPY_1MIN"] + declared_name_list + TOTAL_RETURN_SOURCE_NAME_LIST))
    # THE QUARANTINE LOADER CHECKS THE TOKEN AND SO_QUARANTINE_PATH, THEN READS THROUGH THE WINDOW END
    frame_dict = load_evaluation_source_frame_dict(load_name_list, token_file_path_str_in)
    # THE TOTAL-RETURN SOURCES (R4b) ARE KEPT FOR THE ENGINE UNDER THEIR OWN KEY; THE DESIGN STILL GETS ONLY WHAT IT DECLARED
    total_return_frame_tuple = tuple(frame_dict[source_name_str] for source_name_str in TOTAL_RETURN_SOURCE_NAME_LIST)
    # RETURN ONLY WHAT THE DESIGN DECLARED, PLUS SPY WHEN IT DECLARED SPY
    returned_dict = {source_name_str: frame_dict[source_name_str] for source_name_str in load_name_list if source_name_str in declared_name_list or source_name_str == "SPY_1MIN"}
    returned_dict[TOTAL_RETURN_FRAME_KEY_STR] = total_return_frame_tuple
    return returned_dict

# FUNCTION: LOAD BARS UP TO THE WINDOW END
if __name__ == "__main__":
    # DEFINE THE ARGUMENTS
    parser = argparse.ArgumentParser(description="Evaluate one frozen design on the active holdout (Nicolas only).")
    parser.add_argument("--design", required=True, help="Experiment folder (contains design.py)")
    parser.add_argument("--token-file", required=True, help="Token file outside the workspace and the data folder")
    parser.add_argument("--accept-quality", default="", help="Exact bar-quality signature to accept non-zero counts")
    arg_dict = parser.parse_args()
    # LOAD THE DESIGN, SAY WHICH PATH WILL RUN, THEN LOAD DECLARED SOURCES THROUGH THE WINDOW END
    design_module = load_design_module(arg_dict.design)
    if not hasattr(design_module, "get_candidate_design"):
        raise SystemExit(f"{arg_dict.design} has no get_candidate_design: only runner designs are evaluated.")
    design_id_str = os.path.basename(os.path.abspath(arg_dict.design))
    frame_dict = get_evaluation_frame_dict(design_module, arg_dict.token_file)
    ohlcv_array_dict = get_ohlcv_array_dict(frame_dict["SPY_1MIN"])
    # CHECK EVALUATION PRECONDITIONS FIRST SO NOTHING ABOUT THE WINDOW IS PRINTED FOR A REFUSED DESIGN (M5-03)
    precondition_dict = check_evaluation_precondition_dict(
        design_module, design_id_str, arg_dict.token_file, design_folder_str_in=arg_dict.design,
        session_date_list_in=ohlcv_array_dict["session_date_list"])
    # CHECK THAT EVERY VIEW COPY RECORD STILL MATCHES THE QUARANTINE (AUDIT M5-04)
    copy_check_dict = get_quarantine_copy_check_dict(paths.get_data_root_str(), paths.get_quarantine_root_str())
    print(f"Quarantine copy check: copy={copy_check_dict['copy_count']}, "
          f"missing={copy_check_dict['missing_count']}, changed={copy_check_dict['changed_count']}")
    if copy_check_dict["missing_count"] != 0 or copy_check_dict["changed_count"] != 0:
        raise SystemExit(f"Quarantine copy check failed (missing={copy_check_dict['missing_count']}, "
                         f"changed={copy_check_dict['changed_count']}): development view and quarantine diverge.")
    # COUNTS-ONLY BAR QUALITY GATE OVER THE ACTIVE WINDOW'S LOADED SESSIONS (AUDIT M5-03; REPORTS ONLY, CORRECTS NOTHING)
    window_dict = precondition_dict["window_dict"]
    window_start = get_date(window_dict["start"])
    window_end = get_date(window_dict["end"])
    window_session_list = [get_date(d) for d in ohlcv_array_dict["session_date_list"] if window_start <= get_date(d) <= window_end]
    last_loaded_date = window_session_list[-1] if window_session_list else window_end
    quality_count_dict = get_bar_quality_count_dict(frame_dict["SPY_1MIN"], window_start, last_loaded_date)
    quality_sig_str = get_bar_quality_signature_str(quality_count_dict)
    print(f"Bar quality check ({window_start}..{last_loaded_date}): {quality_sig_str}")
    if any(int(value) > 0 for value in quality_count_dict.values()):
        if str(arg_dict.accept_quality or "").strip() != quality_sig_str:
            raise SystemExit(
                f"Bar quality check found non-zero counts ({quality_sig_str}). Inspect the bars and, if you accept "
                f"them as-is, rerun with --accept-quality {quality_sig_str}"
            )
    # TOTAL RETURNS (R4b): THE SCHEDULE FROM THE QUARANTINE FRAMES LOADED ABOVE, THROUGH THE WINDOW END
    ohlcv_array_dict = get_total_return_bundle_dict(ohlcv_array_dict, None, frame_tuple_in=frame_dict[TOTAL_RETURN_FRAME_KEY_STR])
    declared_name_list = get_declared_source_name_list(design_module)
    source_frame_dict = {source_name_str: frame_dict[source_name_str] for source_name_str in declared_name_list}
    limit_ts = get_minute_bar_available_ts(ohlcv_array_dict["timestamp_index"][-1])
    data_context = get_runner_context(ohlcv_array_dict, source_frame_dict, limit_ts, declared_name_list)
    # THE FROZEN V (R4d), READ BEFORE THE EVALUATION STARTS: A MISSING, BROKEN OR UNPINNED REFERENCE (D7, B9 PART 2a)
    # STOPS HERE, BEFORE ANY BUDGET
    from so.core.multiple_testing import read_pinned_v_reference_dict
    v_reference_dict = read_pinned_v_reference_dict()
    result_dict = run_holdout_dict(design_module, design_id_str, ohlcv_array_dict, arg_dict.token_file,
                                   data_context_in=data_context, design_folder_str_in=arg_dict.design,
                                   v_reference_dict_in=v_reference_dict)
    row_dict = result_dict["ledger_row_dict"]
    # PRINT THE SUMMARY
    print(f"Evaluated {row_dict['design_id']} on {row_dict['window_id']}: status {row_dict['status']}")
    if row_dict["status"] == "valid":
        print(f"total return {row_dict['total_return']} vs buy-and-hold {row_dict['buy_hold_total_return']} "
              f"(primary_pass={row_dict['primary_pass']})")
    # THE HOLDOUT LABEL (B9 PART 2b; docs/STAGE1_RESEARCH_PLAN.md SECTION 1.1 POINT 5): THE RULE, NOT THE DEVELOPMENT VERDICT
    from so.runner.verdict import get_holdout_label_line_str
    if result_dict.get("holdout_label_dict"):
        print(get_holdout_label_line_str(result_dict["holdout_label_dict"]))
