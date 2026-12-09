# IMPORT THE BAD TICK MODULE
from so.core.bad_ticks import main

"""
Command line entry of the bad tick correction (logic and documentation in so/core/bad_ticks.py).

Not run since 2026-11-29: raw data has one writer (the ingest) and is used as it is. Kept for the record.

    python scripts/fix_raw_bad_ticks.py              # dry run
    python scripts/fix_raw_bad_ticks.py --apply      # back up, correct, verify, log
"""

# RUN THE SCRIPT
if __name__ == "__main__":
    # CALL THE MAIN FUNCTION
    main()
