import numpy as np
# IMPORT THE EXPERIMENT CONFIGURATION
from experiments.exp17_index_reversal import config as exp_config

"""
Runner Design: exp17_index_reversal (idea R1, step aside for H sessions after an up streak or a sharp four-session rise)

Decision: the runner's daily call at the decision bar (15:58 on a full day, the second-to-last regular bar on a half
day: the last bar minus so.config.DECISION_BAR_OFFSET_FROM_END, never before the session's first bar). At session t,
P_t is the close of that bar and C_k the official close (the last minute bar's close) of session k.

    up move of t:          P_t > C_{t-1}          (an unchanged price is not up)
    up move of s < t:      C_s > C_{s-1}
    streak S_t >= 4:       the last four sessions t-3 .. t are all up (t judged by P_t)
    rise R4_t:             P_t / C_{t-4} - 1 >= 0.03 - 1e-9
    trigger at t:          the candidate's condition (streak or rise)
    weight decided at t:   0 when some session s in t-H+1 .. t had a trigger, else 1

The plan's out_until counter (set to s + H at a trigger at s; out while t < out_until) is the same rule, computed here
without state: out_until is s + H of the latest trigger s <= t, so t < out_until exactly when a trigger fell in
t-H+1 .. t. Every earlier session s is judged by its OWN decision-bar price P_s, never by its official close, which is
what the counter saw at the time. Warm-up: weight 1 until 4 official closes exist before the session (session
position < 4), so a trigger is possible from position 4 on.

Engine: fractional, targets in {0, 1}, dead band 0, initial weight 1. Source: SPY_1MIN only (no other source, see
PROTOCOL.md section 3.1). The design reads the view's bar arrays only up to the decision bar; the closes of earlier sessions come from the
session start indexes (the last bar of session k is the bar before session k+1 starts), which exist in every view.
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


# FUNCTION: OFFICIAL CLOSES AND DECISION-BAR PRICES OF THE LAST SESSIONS BEFORE THE DECISION SESSION
def get_session_price_dict(bar_dict_in, session_idx_in, first_session_idx_in):
    """
    The last bar of session k is the bar before session k+1 starts; its decision bar is that bar minus the shared
    offset, never before the session's first bar (the runner's rule, so.features.daily_features). Only sessions
    first .. session_idx - 1 are read, through the start of the session after them, so no bar after the decision bar
    is touched.

    Args:
        bar_dict_in (dict): View bar arrays
        session_idx_in (int): Session of the decision
        first_session_idx_in (int): First earlier session wanted (at least 0)

    Returns:
        dict: "close_arr" and "decision_price_arr", one value per session first .. session_idx - 1 (empty when none)
    """
    # SESSIONS first .. session_idx - 1 ONLY
    session_idx = int(session_idx_in)
    first_idx = max(0, int(first_session_idx_in))
    if session_idx <= first_idx:
        return {"close_arr": np.zeros(0, dtype=float), "decision_price_arr": np.zeros(0, dtype=float)}
    start_arr = np.asarray(bar_dict_in["session_start_idx_arr"], dtype=float)[:session_idx + 1].astype(np.int64)
    first_bar_idx_arr = start_arr[first_idx:session_idx]
    last_bar_idx_arr = start_arr[first_idx + 1:session_idx + 1] - 1
    decision_bar_idx_arr = np.maximum(last_bar_idx_arr - int(exp_config.DECISION_BAR_OFFSET_FROM_END), first_bar_idx_arr)
    close_arr = np.asarray(bar_dict_in["close_arr"], dtype=float)
    return {"close_arr": close_arr[last_bar_idx_arr], "decision_price_arr": close_arr[decision_bar_idx_arr]}


# FUNCTION: THE STREAK TRIGGER AT ONE SESSION
def get_streak_trigger_bool(price_float_in, previous_close_arr_in):
    """
    S_t >= 4: P_t above C_{t-1} and each of the three sessions before it up on official closes.

    Args:
        price_float_in (float): P_t
        previous_close_arr_in (np.ndarray): C_{t-4}, C_{t-3}, C_{t-2}, C_{t-1} (at least these four, the last four are used)

    Returns:
        bool: Streak of at least STREAK_MIN_INT up sessions ending at t; False when a price is missing
    """
    # THE LAST (STREAK_MIN_INT) SESSIONS ARE UP: t BY P_t, THE REST BY OFFICIAL CLOSES; A NaN COMPARISON IS NOT UP
    count_int = int(exp_config.STREAK_MIN_INT)
    close_arr = np.asarray(previous_close_arr_in, dtype=float)
    if len(close_arr) < count_int:
        return False
    close_arr = close_arr[-count_int:]
    if not bool(float(price_float_in) > close_arr[-1]):
        return False
    return bool(np.all(close_arr[1:] > close_arr[:-1]))


# FUNCTION: THE RISE TRIGGER AT ONE SESSION
def get_rise_trigger_bool(price_float_in, previous_close_arr_in):
    """
    R4_t = P_t / C_{t-4} - 1 >= 0.03 - 1e-9.

    Args:
        price_float_in (float): P_t
        previous_close_arr_in (np.ndarray): Official closes before t, last value C_{t-1} (C_{t-4} is the fourth from the end)

    Returns:
        bool: Rise at or above the threshold; False when a price is missing or C_{t-4} is not positive
    """
    # THE BASE IS THE CLOSE FOUR SESSIONS BACK
    lookback_int = int(exp_config.RISE_LOOKBACK_INT)
    close_arr = np.asarray(previous_close_arr_in, dtype=float)
    if len(close_arr) < lookback_int:
        return False
    base_float = float(close_arr[-lookback_int])
    price_float = float(price_float_in)
    if not (np.isfinite(base_float) and np.isfinite(price_float)) or base_float <= 0.0:
        return False
    return bool(price_float / base_float - 1.0 >= float(exp_config.RISE_MIN_FLOAT) - float(exp_config.RISE_TOLERANCE_FLOAT))


# FUNCTION: A FRESH DESIGN OBJECT FOR ONE CANDIDATE
def get_candidate_design(candidate_in):
    """
    Args:
        candidate_in (str): Candidate name

    Returns:
        Design: Fresh object
    """
    # UNKNOWN NAMES ARE A DESIGN ERROR
    if str(candidate_in) not in exp_config.CANDIDATE_TRIGGER_DICT:
        raise ValueError(f"unknown candidate {candidate_in!r}")
    return Design(str(candidate_in))


# CLASS: ONE TRIGGER KIND AND ONE HOLDING PERIOD
class Design:
    """decide(view) returns 0.0 or 1.0 at every session. No state is kept between calls."""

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
        self.trigger_str = str(exp_config.CANDIDATE_TRIGGER_DICT[self.candidate_str])
        self.hold_int = int(exp_config.CANDIDATE_HOLD_DICT[self.candidate_str])

    # FUNCTION: WHETHER THE TRIGGER HOLDS AT ONE SESSION
    def get_trigger_bool(self, price_float_in, previous_close_arr_in):
        """
        Args:
            price_float_in (float): The session's decision-bar price
            previous_close_arr_in (np.ndarray): Official closes of the sessions before it, in date order

        Returns:
            bool: Trigger
        """
        # THE CANDIDATE'S TRIGGER KIND
        if self.trigger_str == "streak":
            return get_streak_trigger_bool(price_float_in, previous_close_arr_in)
        return get_rise_trigger_bool(price_float_in, previous_close_arr_in)

    # FUNCTION: TARGET WEIGHT AT THIS DECISION
    def decide(self, view_in):
        """
        Args:
            view_in: DecisionView

        Returns:
            float: 0.0 when a trigger fell in the last H sessions (this one included), else 1.0
        """
        # WARM-UP: INVESTED UNTIL 4 OFFICIAL CLOSES EXIST BEFORE THE SESSION
        session_idx = int(view_in.session_idx)
        warmup_int = int(exp_config.WARMUP_CLOSE_COUNT_INT)
        if session_idx < warmup_int:
            return 1.0
        # CLOSES AND DECISION PRICES OF THE SESSIONS NEEDED: t - H - 3 .. t - 1 (THE OLDEST TRIGGER SESSION s = t - H + 1 NEEDS s - 4)
        first_trigger_idx = max(warmup_int, session_idx - self.hold_int + 1)
        bar_dict = view_in.get_bar_array_dict()
        first_close_idx = first_trigger_idx - warmup_int
        price_dict = get_session_price_dict(bar_dict, session_idx, first_close_idx)
        close_arr = price_dict["close_arr"]
        decision_price_arr = price_dict["decision_price_arr"]
        # EACH SESSION s IN t-H+1 .. t IS JUDGED BY ITS OWN DECISION-BAR PRICE AND THE OFFICIAL CLOSES BEFORE IT
        for trigger_idx in range(first_trigger_idx, session_idx + 1):
            if trigger_idx == session_idx:
                price_float = float(bar_dict["close_arr"][int(view_in.decision_bar_idx)])
            else:
                price_float = float(decision_price_arr[trigger_idx - first_close_idx])
            previous_close_arr = close_arr[:trigger_idx - first_close_idx]
            if self.get_trigger_bool(price_float, previous_close_arr):
                return 0.0
        return 1.0
