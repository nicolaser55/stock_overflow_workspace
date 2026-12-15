import numpy as np
import pandas as pd
# IMPORT THE EXPERIMENT CONFIGURATION AND THE RULE-CODED CALENDAR
from experiments.exp19_yield_curve_screen import config as exp_config
from experiments.exp19_yield_curve_screen.calendar_rules import is_month_end_session_bool

"""
Runner Design: exp19_yield_curve_screen (idea M3, out for the next month when the 10-year minus 3-month spread is below a fixed screen)

Decision: the runner's daily call at the decision bar (15:58 on a full day, the second-to-last regular bar on a half
day: the last bar minus so.config.DECISION_BAR_OFFSET_FROM_END, never before the session's first bar). The design reads
no SPY price: the SPY minute bars give only the session dates, the month-end sessions and the decision bar's time.

    Y10 = the 10-year yield (TREASURY_10Y), B3 = the 3-month bill rate (TBILL_3M), both as published, in percentage
          points; B3 is not converted. A value is the latest observation known at the decision bar (the vintage known
          then, through the view) whose observation date is at most 10 calendar days before the decision session's
          date; an observation with no published value is not an observation.
    S = Y10 - B3
    weight set at the decision on a month-end session (the call returns it on every session until the next month end):
        both series count:  0 when S < theta + 1e-9 (a spread exactly at theta is out), else 1
        a series does not count:  the weight in force (the one set at the month-end decision before; 1 before any)

The plan states the weight as a schedule that is kept between month ends. The design keeps no schedule state: at
session t it finds the latest month-end decision (this session when the calendar says it is a month-end session, else
the last session of the month before it in the data) and recomputes it from the view at that session's decision bar
(`view.get` with that moment, so a later release or revision never enters). When a series does not count there, the
decision before it is used, and so on back at most LOOKBACK_SESSION_COUNT_INT sessions; with none the weight is the
initial weight. A decision is remembered per session index in the design object (a pure function of what was known
at that session's decision bar, so a remembered value is the value a recomputation would give).

Engine: fractional, targets in {0, 1}, dead band 0, initial weight 1. Sources: see config.DATA_SOURCE_LIST and the
data sources section of PROTOCOL.md.
"""

# THE RUNNER INTERFACE
EXPERIMENT_NAME = exp_config.EXPERIMENT_NAME
PROTOCOL_VERSION = exp_config.PROTOCOL_VERSION
PERIOD_RULE = {"embargo_sessions": exp_config.EMBARGO_TRADING_DAYS, "train_years": [exp_config.FOLD_TRAIN_WINDOW_YEARS]}
CANDIDATE_LIST = list(exp_config.CANDIDATE_LIST)
SELECTION_RULE = {"pooled_periods": exp_config.SELECTION_POOLED_QUARTER_COUNT, "tie_break": [("candidate", True)]}
CANDIDATE_TIE_VALUE_DICT = {}
DATA_SOURCE_LIST = list(exp_config.DATA_SOURCE_LIST)
ENGINE_NAME = "fractional"
DEAD_BAND = float(exp_config.DEAD_BAND)
INITIAL_WEIGHT = float(exp_config.INITIAL_WEIGHT)


# FUNCTION: THE LATEST COUNTING OBSERVATION OF ONE SERIES
def get_counting_value_float(rate_pdf_in, session_date_in):
    """
    Args:
        rate_pdf_in (pd.DataFrame): Rows known at the moment (one per observation date, the release known then) with
            observation_date and value_pct
        session_date_in (date): Date of the decision session

    Returns:
        float: value_pct of the latest observation (by observation date) that has a published value and is at most
            FRESHNESS_MAX_CALENDAR_DAYS_INT calendar days before the session's date (exactly that many counts); NaN
            when there is none
    """
    # NO ROWS, NO VALUE
    if rate_pdf_in is None or len(rate_pdf_in) == 0:
        return float("nan")
    observation_ns_arr = pd.to_datetime(rate_pdf_in["observation_date"]).to_numpy().astype("datetime64[ns]").astype(np.int64)
    value_arr = np.asarray(rate_pdf_in["value_pct"], dtype=float)
    # A DAY WITH NO PUBLISHED VALUE IS NOT AN OBSERVATION; AN OBSERVATION OLDER THAN THE LIMIT DOES NOT COUNT
    oldest_ns = int((pd.Timestamp(session_date_in) - pd.Timedelta(days=int(exp_config.FRESHNESS_MAX_CALENDAR_DAYS_INT))).value)
    keep_arr = np.isfinite(value_arr) & (observation_ns_arr >= oldest_ns)
    if not keep_arr.any():
        return float("nan")
    latest_idx = int(np.argmax(np.where(keep_arr, observation_ns_arr, np.iinfo(np.int64).min)))
    return float(value_arr[latest_idx])


# FUNCTION: WHETHER A SPREAD IS OUT
def get_out_bool(spread_float_in, theta_float_in):
    """
    Out when S < theta + 1e-9, so exactly theta is out whatever the floating-point rounding. A missing spread is not out.

    Args:
        spread_float_in (float): Y10 - B3 in percentage points
        theta_float_in (float): The candidate's threshold

    Returns:
        bool: Out
    """
    # NaN COMPARES FALSE
    return bool(float(spread_float_in) < float(theta_float_in) + float(exp_config.OUT_TOLERANCE_FLOAT))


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


# FUNCTION: THE FIRST SESSION OF A SESSION'S MONTH IN THE DATA
def get_month_start_idx_int(session_date_list_in, session_idx_in, floor_idx_in):
    """
    Args:
        session_date_list_in (list): Session dates in order
        session_idx_in (int): A session
        floor_idx_in (int): The earliest session to look at

    Returns:
        int: Position of the first session of that session's month, not before floor_idx
    """
    # STEP BACK WHILE THE MONTH IS THE SAME
    month_idx = get_month_index_int(session_date_list_in[int(session_idx_in)])
    start_idx = int(session_idx_in)
    while start_idx > int(floor_idx_in) and get_month_index_int(session_date_list_in[start_idx - 1]) == month_idx:
        start_idx -= 1
    return start_idx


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


# CLASS: ONE THRESHOLD
class Design:
    """decide(view) returns 0.0 or 1.0 at every session. Only a remembered month-end decision is kept between calls."""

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
        self.theta_float = float(exp_config.CANDIDATE_THETA_DICT[self.candidate_str])
        self.month_end_weight_dict = {}

    # FUNCTION: THE MOMENT OF A SESSION'S DECISION BAR
    def get_decision_moment_ts(self, view_in, bar_dict_in, session_idx_in):
        """
        Args:
            view_in: DecisionView
            bar_dict_in (dict): View bar arrays (through the decision bar of the view's session)
            session_idx_in (int): The session whose decision moment is wanted (at most the view's session)

        Returns:
            pd.Timestamp: End of that session's decision bar (the bar's label plus one minute)
        """
        # THE VIEW'S OWN SESSION: ITS MOMENT
        if int(session_idx_in) == int(view_in.session_idx):
            return pd.Timestamp(view_in.decision_ts)
        # AN EARLIER SESSION: THE LAST BAR IS THE BAR BEFORE THE NEXT SESSION STARTS; THE DECISION BAR IS THE SHARED OFFSET BEFORE IT
        start_arr = np.asarray(bar_dict_in["session_start_idx_arr"], dtype=float).astype(np.int64)
        first_bar_idx = int(start_arr[int(session_idx_in)])
        last_bar_idx = int(start_arr[int(session_idx_in) + 1]) - 1
        decision_bar_idx = max(last_bar_idx - int(exp_config.DECISION_BAR_OFFSET_FROM_END), first_bar_idx)
        label_ts = pd.Timestamp(bar_dict_in["timestamp_arr"][decision_bar_idx])
        if label_ts.tzinfo is None:
            label_ts = label_ts.tz_localize("America/New_York")
        return label_ts + pd.Timedelta(minutes=1)

    # FUNCTION: THE WEIGHT A MONTH-END DECISION SETS, OR NONE WHEN A SERIES DOES NOT COUNT
    def get_month_end_weight(self, view_in, bar_dict_in, session_idx_in):
        """
        Args:
            view_in: DecisionView
            bar_dict_in (dict): View bar arrays
            session_idx_in (int): A month-end session, at most the view's session

        Returns:
            float | None: 0.0 or 1.0; None when Y10 or B3 has no counting observation (the weight in force is kept)
        """
        # REMEMBERED: A PURE FUNCTION OF WHAT WAS KNOWN AT THAT SESSION'S DECISION BAR
        session_idx = int(session_idx_in)
        if session_idx in self.month_end_weight_dict:
            return self.month_end_weight_dict[session_idx]
        # THE VINTAGE KNOWN AT THAT MOMENT OF EACH SERIES, THEN THE LATEST COUNTING OBSERVATION
        moment_ts = self.get_decision_moment_ts(view_in, bar_dict_in, session_idx)
        session_date = pd.Timestamp(bar_dict_in["session_date_list"][session_idx]).date()
        column_list = ["observation_date", "value_pct"]
        long_float = get_counting_value_float(view_in.get(exp_config.LONG_SOURCE_STR, moment_ts, column_list), session_date)
        short_float = get_counting_value_float(view_in.get(exp_config.SHORT_SOURCE_STR, moment_ts, column_list), session_date)
        if not (np.isfinite(long_float) and np.isfinite(short_float)):
            weight = None
        else:
            weight = 0.0 if get_out_bool(long_float - short_float, self.theta_float) else 1.0
        self.month_end_weight_dict[session_idx] = weight
        return weight

    # FUNCTION: TARGET WEIGHT AT THIS DECISION
    def decide(self, view_in):
        """
        Args:
            view_in: DecisionView

        Returns:
            float: 0.0 or 1.0 (the weight set at the latest month-end decision with both series counting; this
                session's when it is a month end)
        """
        # THE LATEST MONTH-END DECISION: THIS SESSION WHEN THE CALENDAR SAYS IT IS A MONTH END, ELSE THE LAST SESSION OF THE MONTH BEFORE
        session_idx = int(view_in.session_idx)
        bar_dict = view_in.get_bar_array_dict()
        session_date_list = bar_dict["session_date_list"]
        floor_idx = max(0, session_idx - int(exp_config.LOOKBACK_SESSION_COUNT_INT))
        if is_month_end_session_bool(pd.Timestamp(view_in.session_date).date()):
            month_end_idx = session_idx
        else:
            month_end_idx = get_month_start_idx_int(session_date_list, session_idx, floor_idx) - 1
        # A SERIES THAT DOES NOT COUNT KEEPS THE WEIGHT IN FORCE: THE DECISION BEFORE, AND SO ON; NONE MEANS THE INITIAL WEIGHT
        while month_end_idx >= floor_idx:
            weight = self.get_month_end_weight(view_in, bar_dict, month_end_idx)
            if weight is not None:
                return float(weight)
            month_end_idx = get_month_start_idx_int(session_date_list, month_end_idx, floor_idx) - 1
        return float(INITIAL_WEIGHT)
