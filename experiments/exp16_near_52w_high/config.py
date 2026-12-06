# IMPORT THE SHARED CONFIGURATION
from so import config

"""
Experiment Configuration: exp16_near_52w_high (PROTOCOL.md of this folder, plan P-20261206-01)

Every constant specific to this experiment. Shared constants are READ from so.config, never copied. The trial-log
configuration hash covers both files (so.core.trial_log.get_config_hash_str).

Rule: once the first validation run exists, any change to a constant below is a new protocol version, recorded in
PROTOCOL.md.
"""

"""
Experiment
"""

# DEFINE THE EXPERIMENT NAME (TRIAL LOG AND DATA FOLDER) AND THE PROTOCOL VERSION
EXPERIMENT_NAME = "exp16_near_52w_high"
PROTOCOL_VERSION = "1.0"

"""
Candidates (plan section 4): name -> (y, whether the A condition applies)
"""

# DEFINE THE FOUR CANDIDATES IN PROTOCOL ORDER
CANDIDATE_LIST = ["X52_90_ATH", "X52_85_ATH", "X52_80_ATH", "X52_90_ANY"]
# DEFINE y: OUT WHEN N52 = P / H52 IS STRICTLY BELOW IT
CANDIDATE_NEARNESS_DICT = {"X52_90_ATH": 0.90, "X52_85_ATH": 0.85, "X52_80_ATH": 0.80, "X52_90_ANY": 0.90}
# DEFINE WHETHER THE CONDITION A >= A_MIN_FLOAT MUST ALSO HOLD (THE CONTROL HAS NONE)
CANDIDATE_ATH_CONDITION_DICT = {"X52_90_ATH": True, "X52_85_ATH": True, "X52_80_ATH": True, "X52_90_ANY": False}

"""
Rule constants (plan section 3)
"""

# DEFINE THE MINIMUM A = H52 / HMAX (THE 52-WEEK HIGH IS WITHIN 2% OF THE ALL-TIME HIGH OF OUR DATA)
A_MIN_FLOAT = 0.98
# DEFINE THE 52-WEEK WINDOW: P AND THE PREVIOUS 251 OFFICIAL CLOSES
PREVIOUS_CLOSE_COUNT_INT = 251
# DEFINE THE WARM-UP: INVESTED UNTIL THIS MANY EARLIER SESSIONS EXIST (SESSION POSITIONS 0..251 STAY AT WEIGHT 1)
WARMUP_SESSION_COUNT_INT = 252

"""
Calendar (month-end sessions; scheduled NYSE holidays only, as in exp15's approach, copied not imported)
"""

# DEFINE THE FIRST YEAR JUNETEENTH IS A SCHEDULED NYSE HOLIDAY
JUNETEENTH_FIRST_YEAR_INT = 2022

"""
Engine
"""

# DEFINE THE DEAD BAND (0/1 TARGETS; ANY CHANGE REBALANCES)
DEAD_BAND = 0.0
# DEFINE THE STARTING WEIGHT (INVESTED BY DEFAULT)
INITIAL_WEIGHT = 1.0

"""
Schedule And Selection (shared conventions)
"""

# DEFINE THE EMBARGO BETWEEN WINDOWS (SESSIONS; THE LABEL HORIZON, READ FROM THE SHARED CONFIG)
EMBARGO_TRADING_DAYS = config.LABEL_HORIZON_SESSIONS
# DEFINE THE FOLD-SCHEDULE TRAINING LENGTH (YEARS), AS IN EVERY OTHER DAILY DESIGN
FOLD_TRAIN_WINDOW_YEARS = 10
# DEFINE HOW MANY COMPLETED QUARTERS ARE POOLED WHEN A CANDIDATE IS CHOSEN
SELECTION_POOLED_QUARTER_COUNT = config.CANDIDATE_SELECTION_POOLED_QUARTERS_DEFAULT

"""
Holdout
"""

# THE DEVELOPMENT BOUNDARY IS NOT A DATE IN THIS FILE
# It is the session an embargo before the active holdout start (so.core.holdout.get_development_end_date).
# Holdout evaluation is run only by Nicolas (PROTOCOL.md, "Holdout evaluation").
