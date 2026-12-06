import numpy as np
import pandas as pd
# IMPORT THE EXPERIMENT CONFIGURATION AND THE RULE-CODED CALENDAR
from experiments.exp16_near_52w_high import config as exp_config
from experiments.exp16_near_52w_high.calendar_rules import is_month_end_session_bool

"""
Runner Design: exp16_near_52w_high (idea X1, month-end exit far below a 52-week high that is also the all-time high)

Decision: the runner's 15:58 call, acted on only on the last design-calendar session of each month. On every other
session decide returns NaN (keep the weight). At a month-end decision, with P the close of the decision bar:

    H52  = max(P, official closes of the previous 251 sessions)
    HMAX = max(P, every official close from the first session of the view through the previous session)
    N52  = P / H52          A = H52 / HMAX
    weight 0 when N52 < y and (A >= 0.98 unless the candidate has no A condition); otherwise 1.

An official close is the last minute bar's close of a session. Warm-up: weight 1 while fewer than 252 earlier
sessions exist. Prices are SPY price levels as stored (no dividend adjustment). HMAX is the running maximum of the
data, not the true all-time high (the data start in 2005; stated in PROTOCOL.md).

Engine: fractional, targets in {0, 1}. Source: SPY_1MIN only (no TSDAY: the closes come from the same bars). The
design reads the view's bar arrays only up to the decision bar, and the date of the decision session.
"""

# THE RUNNER INTERFACE
EXPERIMENT_NAME = exp_config.EXPERIMENT_NAME
PROTOCOL_VERSION = exp_config.PROTOCOL_VERSION
PERIOD_RULE = {"embargo_sessions": exp_config.EMBARGO_TRADING_DAYS, "train_years": [exp_config.FOLD_TRAIN_WINDOW_YEARS]}
CANDIDATE_LIST = list(exp_config.CANDIDATE_LIST)
SELECTION_RULE = {"pooled_periods": exp_config.SELECTION_POOLED_QUARTER_COUNT, "tie_break": [("candidate", True)]}
CANDIDATE_TIE_VALUE_DICT = {}
DATA_SOURCE_LIST = ["SPY_1MIN"]
ENGINE_NAME = "fractional"
DEAD_BAND = float(exp_config.DEAD_BAND)
INITIAL_WEIGHT = float(exp_config.INITIAL_WEIGHT)


# FUNCTION: OFFICIAL CLOSES OF EVERY SESSION BEFORE THE DECISION SESSION
def get_previous_close_arr(bar_dict_in, session_idx_in):
    """
    The close of session k is the close of its last bar, the bar before session k+1 starts. Only sessions before the
    decision session are read, and only through the start of the session after them, so no bar after the decision
    bar is touched.

    Args:
        bar_dict_in (dict): View bar arrays
        session_idx_in (int): Session of the decision

    Returns:
        np.ndarray: Closes of sessions 0 .. session_idx - 1 (empty for the first session)
    """
    # THE LAST BAR OF SESSION k IS THE BAR BEFORE THE FIRST BAR OF SESSION k+1
    session_idx = int(session_idx_in)
    if session_idx < 1:
        return np.zeros(0, dtype=float)
    start_arr = np.asarray(bar_dict_in["session_start_idx_arr"], dtype=float)[:session_idx + 1]
    last_bar_idx_arr = start_arr[1:session_idx + 1].astype(np.int64) - 1
    return np.asarray(bar_dict_in["close_arr"], dtype=float)[last_bar_idx_arr]


# FUNCTION: THE TWO NEARNESS RATIOS AT A DECISION, OR NaN WHEN A PRICE IS MISSING
def get_nearness_tuple(price_float_in, previous_close_arr_in):
    """
    Args:
        price_float_in (float): P, the last minute price at or before the decision time
        previous_close_arr_in (np.ndarray): Official closes of every earlier session, in date order

    Returns:
        tuple[float, float]: (N52, A); NaN when P or any close used is not a positive finite number
    """
    # THE 52-WEEK WINDOW IS P AND THE PREVIOUS 251 CLOSES; THE ALL-TIME WINDOW IS P AND EVERY EARLIER CLOSE
    close_arr = np.asarray(previous_close_arr_in, dtype=float)
    price_float = float(price_float_in)
    window_arr = close_arr[-int(exp_config.PREVIOUS_CLOSE_COUNT_INT):]
    if not np.isfinite(price_float) or price_float <= 0.0 or not np.all(np.isfinite(close_arr)) or np.any(close_arr <= 0.0):
        return np.nan, np.nan
    high52_float = max(price_float, float(window_arr.max()))
    high_max_float = max(price_float, float(close_arr.max()))
    return price_float / high52_float, high52_float / high_max_float


# FUNCTION: WHETHER THE OUT CONDITION HOLDS
def get_out_bool(nearness_float_in, ath_float_in, threshold_float_in, ath_condition_bool_in):
    """
    Strict below y on N52; A at or above the minimum when the candidate has the A condition. NaN is never out.

    Args:
        nearness_float_in (float): N52
        ath_float_in (float): A
        threshold_float_in (float): y
        ath_condition_bool_in (bool): Whether A >= A_MIN applies

    Returns:
        bool: Out
    """
    # A MISSING VALUE KEEPS THE POSITION INVESTED
    if not np.isfinite(nearness_float_in) or not np.isfinite(ath_float_in):
        return False
    if not float(nearness_float_in) < float(threshold_float_in):
        return False
    if ath_condition_bool_in and not float(ath_float_in) >= float(exp_config.A_MIN_FLOAT):
        return False
    return True


# FUNCTION: A FRESH DESIGN OBJECT FOR ONE CANDIDATE
def get_candidate_design(candidate_in):
    """
    Args:
        candidate_in (str): Candidate name

    Returns:
        Design: Fresh object
    """
    # UNKNOWN NAMES ARE A DESIGN ERROR
    if str(candidate_in) not in exp_config.CANDIDATE_NEARNESS_DICT:
        raise ValueError(f"unknown candidate {candidate_in!r}")
    return Design(str(candidate_in))


# CLASS: ONE NEARNESS THRESHOLD AND ONE A CONDITION
class Design:
    """decide(view) returns 0.0 or 1.0 at a month-end decision and NaN (keep) on every other session."""

    DATA_SOURCE_LIST = DATA_SOURCE_LIST
    ENGINE_NAME = ENGINE_NAME

    # FUNCTION: STORE THE CANDIDATE
    def __init__(self, candidate_str_in):
        """
        Args:
            candidate_str_in (str): Candidate name
        """
        # THE RULE IS FIXED FOR THE STREAM
        self.candidate_str = str(candidate_str_in)
        self.threshold_float = float(exp_config.CANDIDATE_NEARNESS_DICT[self.candidate_str])
        self.ath_condition_bool = bool(exp_config.CANDIDATE_ATH_CONDITION_DICT[self.candidate_str])

    # FUNCTION: TARGET WEIGHT AT THIS DECISION
    def decide(self, view_in):
        """
        Args:
            view_in: DecisionView

        Returns:
            float: 0.0 or 1.0 at a month-end decision; NaN (keep) otherwise
        """
        # ONLY THE LAST SESSION OF THE MONTH DECIDES
        if not is_month_end_session_bool(pd.Timestamp(view_in.session_date).date()):
            return float("nan")
        # WARM-UP: INVESTED UNTIL 252 EARLIER SESSIONS EXIST
        session_idx = int(view_in.session_idx)
        if session_idx < int(exp_config.WARMUP_SESSION_COUNT_INT):
            return 1.0
        # P IS THE CLOSE OF THE DECISION BAR; EARLIER CLOSES ARE EARLIER SESSIONS' LAST BARS
        bar_dict = view_in.get_bar_array_dict()
        price_float = float(bar_dict["close_arr"][int(view_in.decision_bar_idx)])
        nearness_float, ath_float = get_nearness_tuple(price_float, get_previous_close_arr(bar_dict, session_idx))
        if get_out_bool(nearness_float, ath_float, self.threshold_float, self.ath_condition_bool):
            return 0.0
        return 1.0
