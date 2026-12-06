import numpy as np
# IMPORT THE EXPERIMENT CONFIGURATION AND THE SHARED RULE DESIGN
from experiments.exp91_bakeoff_trend_reentry import config as exp_config
from so.features.rule_design import RuleDesign, get_value_float

"""
Runner Design: exp91_bakeoff_trend_reentry (bake-off, synthetic, never queued)

Invested by default. Sell at 15:59 after the 15:58 close has been more than x below the 200-session average for n
consecutive decisions (counted on the data, whatever the position), as exp04. In cash after a sale, buy back when the
distance to the 50-session average is above 0 and the cash decisions so far (this one included) are at least k. A
missing distance never re-enters. Trailing-stop engine without a stop.
"""

# THE 3 CANDIDATES: BUFFER x, CONFIRMATION n, MINIMUM CASH DECISIONS k
_CANDIDATE_DICT_LIST = [{"buffer": float(buffer), "confirmation": int(confirmation), "min_cash": int(min_cash),
                         "name": f"{float(buffer):.2f}|{int(confirmation)}|{int(min_cash)}"}
                        for buffer, confirmation, min_cash in exp_config.CANDIDATE_PARAM_LIST]
_CANDIDATE_BY_NAME_DICT = {candidate_dict["name"]: candidate_dict for candidate_dict in _CANDIDATE_DICT_LIST}

# THE RUNNER INTERFACE
EXPERIMENT_NAME = exp_config.EXPERIMENT_NAME
PROTOCOL_VERSION = exp_config.PROTOCOL_VERSION
PERIOD_RULE = {"embargo_sessions": exp_config.EMBARGO_TRADING_DAYS, "train_years": [exp_config.FIXED_TRAIN_WINDOW_YEARS]}
CANDIDATE_LIST = [candidate_dict["name"] for candidate_dict in _CANDIDATE_DICT_LIST]
# TIES: LARGER BUFFER, THEN LARGER CONFIRMATION, THEN LARGER MINIMUM CASH DECISIONS
SELECTION_RULE = {"pooled_periods": exp_config.SELECTION_POOLED_QUARTER_COUNT,
                  "tie_break": [("buffer", False), ("confirmation", False), ("min_cash", False)]}
CANDIDATE_TIE_VALUE_DICT = {key_str: {name: _CANDIDATE_BY_NAME_DICT[name][key_str] for name in CANDIDATE_LIST}
                            for key_str in ("buffer", "confirmation", "min_cash")}
DATA_SOURCE_LIST = ["SPY_1MIN", "TSDAY"]
ENGINE_NAME = "trailing_stop"
INITIAL_WEIGHT = 1.0
MAX_CASH_SESSIONS = exp_config.MAX_CASH_SESSIONS


# FUNCTION: A FRESH DESIGN OBJECT FOR ONE CANDIDATE
def get_candidate_design(candidate_in):
    """
    Args:
        candidate_in (str): Candidate name

    Returns:
        Design: Fresh object
    """
    # UNKNOWN NAMES ARE A DESIGN ERROR
    if str(candidate_in) not in _CANDIDATE_BY_NAME_DICT:
        raise ValueError(f"unknown candidate {candidate_in!r}")
    return Design(str(candidate_in), _CANDIDATE_BY_NAME_DICT[str(candidate_in)])


# CLASS: ONE BUFFER, ONE CONFIRMATION AND ONE MINIMUM CASH STAY
class Design(RuleDesign):
    """Exit after n decisions below -x; buy back above the 50-session average after k cash decisions."""

    DATA_SOURCE_LIST = DATA_SOURCE_LIST
    ENGINE_NAME = ENGINE_NAME
    COLUMN_LIST = ["ma200_dist_pct", "ma50_dist_pct"]

    # FUNCTION: THE LAST n DISTANCES BELOW -x
    def get_exit_bool(self, row_in, view_in):
        """
        Args:
            row_in (dict): Today's row
            view_in: DecisionView

        Returns:
            bool: Exit signal
        """
        # THE HISTORY ENDS WITH TODAY; A MISSING DISTANCE COUNTS AS 0 (NOT BELOW)
        n_int = int(self.candidate_dict["confirmation"])
        dist_arr = np.nan_to_num(self.history.value_arr("ma200_dist_pct")[-n_int:], nan=0.0)
        return len(dist_arr) == n_int and bool((dist_arr < -self.candidate_dict["buffer"]).all())

    # FUNCTION: ABOVE THE 50-SESSION AVERAGE AFTER AT LEAST k CASH DECISIONS
    def get_reentry_dict(self, row_in, view_in, state_dict_in):
        """
        Args:
            row_in (dict): Today's row
            view_in: DecisionView
            state_dict_in (dict): Engine snapshot

        Returns:
            dict: reentry_bool
        """
        # A MISSING ma50 DISTANCE NEVER RE-ENTERS (NaN IS NEUTRAL 0.0, NOT ABOVE); THE CASH COUNT INCLUDES THIS DECISION
        above_bool = get_value_float(row_in, "ma50_dist_pct", 0.0) > 0.0
        waited_bool = int(state_dict_in["cash_session_count"]) >= int(self.candidate_dict["min_cash"])
        return {"reentry_bool": bool(above_bool and waited_bool), "reentry_reason": "rule"}
