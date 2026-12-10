import numpy as np
import pandas as pd
# IMPORT THE EXPERIMENT CONFIGURATION AND THE RULE-CODED CALENDAR
from experiments.exp18_season_opener_exit import config as exp_config
from experiments.exp18_season_opener_exit.calendar_rules import is_month_end_session_bool

"""
Runner Design: exp18_season_opener_exit (idea C6, out for the two months after a season opener when the recent openers were weak)

Decision: the runner's daily call at the decision bar (15:58 on a full day, the second-to-last regular bar on a half
day: the last bar minus so.config.DECISION_BAR_OFFSET_FROM_END, never before the session's first bar). P_t is the
close of that bar; M_m is the official close (the last minute bar's close) of the month-end session of month m.

    season openers:   January, April, July, October. r_m = M_m / M_{m-1} - 1, counted only when the data holds a
                      session in month m-1 and in month m. At the month-end decision of an opener month, M_m is P_t.
    signals:          S4 = plain sum of r over the four most recent counted openers, S1 = r of the most recent one
                      (up to and including the current month)
    weak:             X < theta - 1e-9
    weight decided at the month-end session of month d (the call returns it on every session until the next month end):
        d an opener (Jan, Apr, Jul, Oct):  0 when the signal is weak, else 1
        d the first non-opener (Feb, May, Aug, Nov):  the weight set a month earlier (the signal cannot change)
        d the last month of a quarter (Mar, Jun, Sep, Dec):  1
    warm-up:          weight 1 until the candidate's signal exists (four counted openers for S4, one for S1)

The plan states the weight as a schedule that is kept between month ends. The design keeps no state: at session t it
finds the month d of the latest month-end decision (the current month when t is the month-end session by the calendar
known in advance, else the month before it) and recomputes that decision from the bars. The weight set at the month-end
session s of an opener month uses P_s for that opener's return (the month was not finished at s) and the official
closes M for the openers before it; the weight is kept unchanged until the next month-end decision, so P_s stays in it
after the month is finished. Later openers' signals use the finished month's M. Month-end sessions of earlier months are
the last session of the month in the data (the session after it falls in another month); the current session is a
month-end session by is_month_end_session_bool, never by later data.

Engine: fractional, targets in {0, 1}, dead band 0, initial weight 1. Source: SPY_1MIN only (no other source, see
PROTOCOL.md section 3.1). The design reads the view's bar arrays only up to the decision bar; earlier sessions'
closes come from the session start indexes (the last bar of session k is the bar before session k+1 starts). It reads
the last LOOKBACK_SESSION_COUNT_INT sessions (about four years), far more than four openers need; a month at the
start of that window has no earlier month-end in it and is not counted.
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


# FUNCTION: OFFICIAL CLOSES AND DECISION-BAR PRICES OF THE SESSIONS FIRST .. SESSION - 1
def get_session_price_dict(bar_dict_in, session_idx_in, first_session_idx_in):
    """
    The close of session k is the close of its last bar, the bar before session k+1 starts; its decision bar is that bar
    minus the shared offset, never before the session's first bar (the runner's rule, so.features.daily_features). Only
    sessions before the decision session are read, through the start of the session after them, so no bar after the
    decision bar is touched.

    Args:
        bar_dict_in (dict): View bar arrays
        session_idx_in (int): Session of the decision
        first_session_idx_in (int): First earlier session wanted (at least 0)

    Returns:
        dict: "close_arr" and "decision_price_arr", one value per session first .. session_idx - 1 (empty when none)
    """
    # THE LAST BAR OF SESSION k IS THE BAR BEFORE THE FIRST BAR OF SESSION k+1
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


# FUNCTION: WHETHER A SIGNAL IS WEAK
def get_weak_bool(signal_float_in, theta_float_in):
    """
    Weak when X < theta - 1e-9, so exactly theta is not weak whatever the floating-point rounding. A missing signal is
    not weak.

    Args:
        signal_float_in (float): S4 or S1
        theta_float_in (float): The candidate's threshold

    Returns:
        bool: Weak
    """
    # NaN COMPARES FALSE
    return bool(float(signal_float_in) < float(theta_float_in) - float(exp_config.WEAK_TOLERANCE_FLOAT))


# FUNCTION: THE MONTH INDEX OF A DATE
def get_month_index_int(day_in):
    """
    Args:
        day_in (date): Calendar day

    Returns:
        int: year * 12 + month - 1 (consecutive calendar months differ by 1)
    """
    # A SINGLE INTEGER SO THAT THE MONTH BEFORE IS index - 1
    day = pd.Timestamp(day_in)
    return int(day.year) * 12 + int(day.month) - 1


# FUNCTION: THE COUNTED OPENER RETURNS UP TO AN OPENER MONTH
def get_opener_return_list(month_close_dict_in, last_opener_month_idx_in):
    """
    Args:
        month_close_dict_in (dict): month index -> M of that month (the month-end session's close; P for the opener whose
            weight is being decided, see decide)
        last_opener_month_idx_in (int): Month index of the latest opener to consider (included)

    Returns:
        list: r of each counted opener up to and including that month, oldest first. An opener counts only when the
            dict holds both its month and the month before it.
    """
    # EVERY OPENER MONTH PRESENT IN THE DATA, OLDEST FIRST
    opener_list = []
    for month_idx in sorted(month_close_dict_in):
        if month_idx > int(last_opener_month_idx_in) or (month_idx % 12) + 1 not in exp_config.OPENER_MONTH_LIST:
            continue
        previous_close_float = month_close_dict_in.get(month_idx - 1)
        if previous_close_float is None or not np.isfinite(previous_close_float) or previous_close_float <= 0.0:
            continue
        month_close_float = float(month_close_dict_in[month_idx])
        if not np.isfinite(month_close_float):
            continue
        opener_list.append(month_close_float / float(previous_close_float) - 1.0)
    return opener_list


# FUNCTION: THE SIGNAL OF ONE CANDIDATE FROM THE COUNTED OPENER RETURNS
def get_signal_float(opener_return_list_in, opener_count_int_in):
    """
    Args:
        opener_return_list_in (list): r of the counted openers, oldest first
        opener_count_int_in (int): 4 for S4 (plain sum, not compounded), 1 for S1

    Returns:
        float: The signal; NaN while fewer openers are counted than the signal needs
    """
    # A PLAIN SUM OF THE MOST RECENT OPENERS
    count_int = int(opener_count_int_in)
    if len(opener_return_list_in) < count_int:
        return float("nan")
    return float(sum(opener_return_list_in[-count_int:]))


# FUNCTION: A FRESH DESIGN OBJECT FOR ONE CANDIDATE
def get_candidate_design(candidate_in):
    """
    Args:
        candidate_in (str): Candidate name

    Returns:
        Design: Fresh object
    """
    # UNKNOWN NAMES ARE A DESIGN ERROR
    if str(candidate_in) not in exp_config.CANDIDATE_THETA_DICT:
        raise ValueError(f"unknown candidate {candidate_in!r}")
    return Design(str(candidate_in))


# CLASS: ONE SIGNAL AND ONE THRESHOLD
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
        self.opener_count_int = int(exp_config.CANDIDATE_OPENER_COUNT_DICT[self.candidate_str])
        self.theta_float = float(exp_config.CANDIDATE_THETA_DICT[self.candidate_str])

    # FUNCTION: TARGET WEIGHT AT THIS DECISION
    def decide(self, view_in):
        """
        Args:
            view_in: DecisionView

        Returns:
            float: 0.0 or 1.0 (the weight set at the latest month-end decision, this session's when it is a month end)
        """
        # THE MONTH d OF THE LATEST MONTH-END DECISION: THIS MONTH ON A MONTH-END SESSION, ELSE THE MONTH BEFORE
        session_idx = int(view_in.session_idx)
        session_date = pd.Timestamp(view_in.session_date).date()
        month_end_bool = is_month_end_session_bool(session_date)
        current_month_idx = get_month_index_int(session_date)
        decision_month_idx = current_month_idx if month_end_bool else current_month_idx - 1
        decision_month_int = decision_month_idx % 12 + 1
        # THE LAST MONTH OF A QUARTER SETS WEIGHT 1; THE FIRST NON-OPENER KEEPS THE OPENER'S WEIGHT
        if decision_month_int in exp_config.OPENER_MONTH_LIST:
            opener_month_idx = decision_month_idx
        elif (decision_month_int - 1) in exp_config.OPENER_MONTH_LIST:
            opener_month_idx = decision_month_idx - 1
        else:
            return 1.0
        # M OF EVERY FINISHED MONTH IN THE WINDOW (THE LAST SESSION OF THE MONTH IN THE DATA) AND P OF THAT SESSION
        first_idx = max(0, session_idx - int(exp_config.LOOKBACK_SESSION_COUNT_INT))
        bar_dict = view_in.get_bar_array_dict()
        price_dict = get_session_price_dict(bar_dict, session_idx, first_idx)
        month_close_dict = {}
        month_price_dict = {}
        for offset_int, close_float in enumerate(price_dict["close_arr"]):
            month_idx = get_month_index_int(bar_dict["session_date_list"][first_idx + offset_int])
            month_close_dict[month_idx] = float(close_float)
            month_price_dict[month_idx] = float(price_dict["decision_price_arr"][offset_int])
        # AT THE MONTH-END SESSION THE CURRENT MONTH IS NOT FINISHED: ITS P_t IS BOTH; ON ANY OTHER SESSION IT IS NOT A MONTH-END AT ALL
        if month_end_bool:
            month_close_dict[current_month_idx] = float(bar_dict["close_arr"][int(view_in.decision_bar_idx)])
            month_price_dict[current_month_idx] = month_close_dict[current_month_idx]
        else:
            month_close_dict.pop(current_month_idx, None)
            month_price_dict.pop(current_month_idx, None)
        # THE WEIGHT WAS SET AT THE OPENER'S MONTH-END DECISION, WHERE THAT OPENER'S RETURN USED P OF THAT SESSION; EARLIER OPENERS USE M
        if opener_month_idx in month_price_dict:
            month_close_dict[opener_month_idx] = month_price_dict[opener_month_idx]
        # WARM-UP: INVESTED UNTIL THE SIGNAL EXISTS
        opener_return_list = get_opener_return_list(month_close_dict, opener_month_idx)
        signal_float = get_signal_float(opener_return_list, self.opener_count_int)
        if get_weak_bool(signal_float, self.theta_float):
            return 0.0
        return 1.0
