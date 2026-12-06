from datetime import date, timedelta

"""
Scheduled NYSE holiday rules for exp16_near_52w_high (copied from exp15_pre_tom_exit's approach and adapted, never
imported: a design may not import from another experiment's folder).

A design-calendar session is a weekday that is not a scheduled holiday. Unscheduled closures are weekdays and not
scheduled holidays, so they count as sessions. The design reads only the decision session's date to know whether it
is the last design-calendar session of its month. No prices here.
"""

# IMPORT THE EXPERIMENT CONSTANTS
from experiments.exp16_near_52w_high import config as exp_config


# FUNCTION: EASTER SUNDAY (ANONYMOUS GREGORIAN ALGORITHM)
def get_easter_sunday_date(year_int_in):
    """
    Gregorian Easter Sunday for the given year (Meeus/Jones/Butcher anonymous algorithm).

    Args:
        year_int_in (int): Calendar year

    Returns:
        date: Easter Sunday
    """
    # ANONYMOUS GREGORIAN EASTER
    year_int = int(year_int_in)
    a_int = year_int % 19
    b_int = year_int // 100
    c_int = year_int % 100
    d_int = b_int // 4
    e_int = b_int % 4
    f_int = (b_int + 8) // 25
    g_int = (b_int - f_int + 1) // 3
    h_int = (19 * a_int + b_int - d_int - g_int + 15) % 30
    i_int = c_int // 4
    k_int = c_int % 4
    l_int = (32 + 2 * e_int + 2 * i_int - h_int - k_int) % 7
    m_int = (a_int + 11 * h_int + 22 * l_int) // 451
    month_int = (h_int + l_int - 7 * m_int + 114) // 31
    day_int = ((h_int + l_int - 7 * m_int + 114) % 31) + 1
    return date(year_int, month_int, day_int)


# FUNCTION: NTH WEEKDAY OF A MONTH
def get_nth_weekday_date(year_int_in, month_int_in, weekday_int_in, n_int_in):
    """
    The n-th weekday in a month (weekday: Monday=0 .. Sunday=6).

    Args:
        year_int_in (int): Year
        month_int_in (int): Month 1-12
        weekday_int_in (int): Target weekday
        n_int_in (int): 1-based occurrence

    Returns:
        date: That day
    """
    # WALK FROM THE FIRST OF THE MONTH
    cursor_date = date(int(year_int_in), int(month_int_in), 1)
    while cursor_date.weekday() != int(weekday_int_in):
        cursor_date += timedelta(days=1)
    return cursor_date + timedelta(weeks=int(n_int_in) - 1)


# FUNCTION: LAST WEEKDAY OF A MONTH
def get_last_weekday_date(year_int_in, month_int_in, weekday_int_in):
    """
    The last weekday in a month (weekday: Monday=0 .. Sunday=6).

    Args:
        year_int_in (int): Year
        month_int_in (int): Month 1-12
        weekday_int_in (int): Target weekday

    Returns:
        date: That day
    """
    # STEP BACK FROM THE NEXT MONTH'S FIRST DAY
    if int(month_int_in) == 12:
        cursor_date = date(int(year_int_in) + 1, 1, 1) - timedelta(days=1)
    else:
        cursor_date = date(int(year_int_in), int(month_int_in) + 1, 1) - timedelta(days=1)
    while cursor_date.weekday() != int(weekday_int_in):
        cursor_date -= timedelta(days=1)
    return cursor_date


# FUNCTION: OBSERVE A FIXED MONTH-DAY WITH WEEKEND RULES
def get_observed_fixed_date(year_int_in, month_int_in, day_int_in, saturday_to_friday_bool_in=True):
    """
    Fixed calendar holiday with weekend observance. Sunday always moves to Monday. Saturday moves to Friday when
    saturday_to_friday_bool_in is True; otherwise Saturday is not observed (NYSE New Year's rule).

    Args:
        year_int_in (int): Year
        month_int_in (int): Month
        day_int_in (int): Day of month
        saturday_to_friday_bool_in (bool): Observe Saturday on Friday

    Returns:
        date | None: Observed holiday, or None when Saturday is not observed
    """
    # THE NOMINAL DATE
    nominal_date = date(int(year_int_in), int(month_int_in), int(day_int_in))
    if nominal_date.weekday() == 6:
        return nominal_date + timedelta(days=1)
    if nominal_date.weekday() == 5:
        if saturday_to_friday_bool_in:
            return nominal_date - timedelta(days=1)
        return None
    return nominal_date


# FUNCTION: SCHEDULED NYSE HOLIDAYS IN ONE YEAR
def get_scheduled_holiday_set(year_int_in):
    """
    Every scheduled NYSE full-day holiday date in the year (observed dates).

    Args:
        year_int_in (int): Year

    Returns:
        set[date]: Holiday dates
    """
    # BUILD THE SET FROM THE PUBLISHED RULES
    year_int = int(year_int_in)
    holiday_set = set()
    new_year_date = get_observed_fixed_date(year_int, 1, 1, saturday_to_friday_bool_in=False)
    if new_year_date is not None:
        holiday_set.add(new_year_date)
    # NEW YEAR ON A SATURDAY OF YEAR+1 IS NOT OBSERVED ON DEC 31 OF YEAR (NYSE RULE)
    holiday_set.add(get_nth_weekday_date(year_int, 1, 0, 3))
    holiday_set.add(get_nth_weekday_date(year_int, 2, 0, 3))
    holiday_set.add(get_easter_sunday_date(year_int) - timedelta(days=2))
    holiday_set.add(get_last_weekday_date(year_int, 5, 0))
    if year_int >= int(exp_config.JUNETEENTH_FIRST_YEAR_INT):
        juneteenth_date = get_observed_fixed_date(year_int, 6, 19, saturday_to_friday_bool_in=True)
        if juneteenth_date is not None:
            holiday_set.add(juneteenth_date)
    july4_date = get_observed_fixed_date(year_int, 7, 4, saturday_to_friday_bool_in=True)
    if july4_date is not None:
        holiday_set.add(july4_date)
    holiday_set.add(get_nth_weekday_date(year_int, 9, 0, 1))
    holiday_set.add(get_nth_weekday_date(year_int, 11, 3, 4))
    christmas_date = get_observed_fixed_date(year_int, 12, 25, saturday_to_friday_bool_in=True)
    if christmas_date is not None:
        holiday_set.add(christmas_date)
    return holiday_set


# FUNCTION: WHETHER A DATE IS A SCHEDULED HOLIDAY
def is_scheduled_holiday_bool(day_in):
    """
    Args:
        day_in (date): Calendar day

    Returns:
        bool: True when the day is a scheduled NYSE full-day holiday
    """
    # COMPARE TO THE YEAR'S SET
    day = day_in if isinstance(day_in, date) else date(day_in.year, day_in.month, day_in.day)
    return day in get_scheduled_holiday_set(day.year)


# FUNCTION: WHETHER A DATE IS A DESIGN-CALENDAR SESSION
def is_design_session_bool(day_in):
    """
    A design session is a Monday-Friday that is not a scheduled holiday. Unscheduled closures remain sessions.

    Args:
        day_in (date): Calendar day

    Returns:
        bool: True when the day counts in the design's trading-day list
    """
    # WEEKDAY AND NOT A SCHEDULED HOLIDAY
    day = day_in if isinstance(day_in, date) else date(day_in.year, day_in.month, day_in.day)
    return day.weekday() < 5 and not is_scheduled_holiday_bool(day)


# FUNCTION: NEXT DESIGN-CALENDAR SESSION STRICTLY AFTER A DAY
def get_next_design_session_date(day_in):
    """
    Args:
        day_in (date): Starting day (not included)

    Returns:
        date: Next design-calendar session
    """
    # STEP FORWARD ONE CALENDAR DAY AT A TIME
    cursor_date = (day_in if isinstance(day_in, date) else date(day_in.year, day_in.month, day_in.day)) + timedelta(days=1)
    while not is_design_session_bool(cursor_date):
        cursor_date += timedelta(days=1)
    return cursor_date


# FUNCTION: WHETHER A DATE IS THE LAST DESIGN-CALENDAR SESSION OF ITS MONTH
def is_month_end_session_bool(day_in):
    """
    Args:
        day_in (date): Decision session date

    Returns:
        bool: True when the next design-calendar session lies in another calendar month
    """
    # THE NEXT DESIGN SESSION IS IN ANOTHER MONTH
    day = day_in if isinstance(day_in, date) else date(day_in.year, day_in.month, day_in.day)
    next_day = get_next_design_session_date(day)
    return (next_day.year, next_day.month) != (day.year, day.month)
