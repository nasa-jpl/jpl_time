"""
Leap-second-aware UTC/TAI/ET conversions implemented in pure Python.

This module replicates the SPICE time system (str2et/et2utc/unitim) for the
UTC, TAI, TDT and TDB(ET) scales so that basic time operations do not require
SPICE kernels. A leap second table equivalent to the current NAIF LSK is built
in; loading a newer .tls kernel (Time.load_kernel) updates the active table.

Definitions match the NAIF leapseconds kernel:
    ET - TAI = DELTA_T_A + K*sin(E),  E = M + EB*sin(M),  M = M0 + M1*ET
TAI->ET inverts the relation by fixed-point iteration, as CSPICE UNITIM does.
"""

import math
import re

from jpl_time.jpl_time_utilities import time_globals

# J2000 epoch (2000-01-01T12:00:00) offsets
_SECONDS_PER_DAY = 86400
_NOON = 43200
_J2000_JD = 2451545.0

# DELTET constants from the NAIF leapseconds kernel
_DEFAULT_DELTA_T_A = 32.184
_DEFAULT_K = 1.657e-3
_DEFAULT_EB = 1.671e-2
_DEFAULT_M = (6.239996, 1.99096871e-7)

# (TAI-UTC, UTC date it takes effect) from naif0012.tls; the built-in default
# when no newer leapseconds kernel has been loaded
_DEFAULT_DELTA_AT = [
    (10, (1972, 1, 1)), (11, (1972, 7, 1)), (12, (1973, 1, 1)), (13, (1974, 1, 1)),
    (14, (1975, 1, 1)), (15, (1976, 1, 1)), (16, (1977, 1, 1)), (17, (1978, 1, 1)),
    (18, (1979, 1, 1)), (19, (1980, 1, 1)), (20, (1981, 7, 1)), (21, (1982, 7, 1)),
    (22, (1983, 7, 1)), (23, (1985, 7, 1)), (24, (1988, 1, 1)), (25, (1990, 1, 1)),
    (26, (1991, 1, 1)), (27, (1992, 7, 1)), (28, (1993, 7, 1)), (29, (1994, 7, 1)),
    (30, (1996, 1, 1)), (31, (1997, 7, 1)), (32, (1999, 1, 1)), (33, (2006, 1, 1)),
    (34, (2009, 1, 1)), (35, (2012, 7, 1)), (36, (2015, 7, 1)), (37, (2017, 1, 1)),
]

_MONTH_NAMES = ['JANUARY', 'FEBRUARY', 'MARCH', 'APRIL', 'MAY', 'JUNE', 'JULY',
                'AUGUST', 'SEPTEMBER', 'OCTOBER', 'NOVEMBER', 'DECEMBER']
_DAYS_IN_MONTH = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
_MONTH_ABBREVIATIONS = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL',
                        'AUG', 'SEP', 'OCT', 'NOV', 'DEC']


class LeapSecondParseError(ValueError):
    pass


def is_leap_year(year):
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def days_from_civil(year, month, day):
    """Days from 2000-01-01 to the given proleptic Gregorian date."""
    # shift so leap day is last day of the shifted year (era algorithm)
    y = year - (1 if month <= 2 else 0)
    era = (y if y >= 0 else y - 399) // 400
    yoe = y - era * 400
    doy = (153 * (month + (-3 if month > 2 else 9)) + 2) // 5 + day - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 730425  # 730425 = days from 0000-03-01 to 2000-01-01


def civil_from_days(days):
    """Inverse of days_from_civil: (year, month, day) for days from 2000-01-01."""
    z = days + 730425
    era = (z if z >= 0 else z - 146096) // 146097
    doe = z - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    y = yoe + era * 400
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    day = doy - (153 * mp + 2) // 5 + 1
    month = mp + (3 if mp < 10 else -9)
    return y + (1 if month <= 2 else 0), month, day


def day_of_year(year, month, day):
    doy = sum(_DAYS_IN_MONTH[:month - 1]) + day
    if month > 2 and is_leap_year(year):
        doy += 1
    return doy


def month_day_from_doy(year, doy):
    remaining = doy
    for month in range(1, 13):
        days_in_month = _DAYS_IN_MONTH[month - 1] + (1 if month == 2 and is_leap_year(year) else 0)
        if remaining <= days_in_month:
            return month, remaining
        remaining -= days_in_month
    raise LeapSecondParseError('Day of year {} is out of range for year {}'.format(doy, year))


class LeapSecondTable(object):
    """Leap second table plus the DELTET terms relating TAI, TDT and TDB."""

    def __init__(self, delta_at=None, delta_t_a=_DEFAULT_DELTA_T_A, k=_DEFAULT_K,
                 eb=_DEFAULT_EB, m=_DEFAULT_M):
        self.delta_t_a = delta_t_a
        self.k = k
        self.eb = eb
        self.m0, self.m1 = m
        self.delta_at = list(delta_at if delta_at is not None else _DEFAULT_DELTA_AT)

        # precompute boundaries: naive UTC seconds past J2000 and TAI seconds past J2000
        self._boundaries = []
        for dat, (year, month, day) in self.delta_at:
            naive = days_from_civil(year, month, day) * _SECONDS_PER_DAY - _NOON
            self._boundaries.append((naive, dat))

    # --- TDB(ET) <-> TDT <-> TAI ------------------------------------------

    def _periodic_term(self, et):
        m = self.m0 + self.m1 * et
        e = m + self.eb * math.sin(m)
        return self.k * math.sin(e)

    def et2tai(self, et):
        return et - self.delta_t_a - self._periodic_term(et)

    def tai2et(self, tai):
        tdt = tai + self.delta_t_a
        # fixed point iteration on ET = TDT + K*sin(E(ET)); converges to double
        # precision in 3 iterations (same approach as CSPICE UNITIM)
        et = tdt
        for _ in range(3):
            et = tdt + self._periodic_term(et)
        return et

    # --- UTC <-> TAI -------------------------------------------------------

    def _dat_for_date(self, days):
        """TAI-UTC for a UTC date given as days past 2000-01-01.
        Before the first table entry SPICE assumes one fewer leap second."""
        naive_midnight = days * _SECONDS_PER_DAY - _NOON
        dat = self._boundaries[0][1] - 1
        for naive, boundary_dat in self._boundaries:
            if naive_midnight >= naive:
                dat = boundary_dat
            else:
                break
        return dat

    def utc_to_tai(self, year, month, day, hour, minute, second):
        """UTC calendar components to TAI seconds past J2000. Accepts second >= 60
        (leap seconds) and arbitrary component overflow."""
        days = days_from_civil(year, month, day)
        naive = days * _SECONDS_PER_DAY - _NOON + hour * 3600 + minute * 60 + second
        return naive + self._dat_for_date(days)

    def naive_to_tai(self, naive):
        """Naive (leap-second-blind) UTC seconds past J2000 to TAI seconds past J2000."""
        days = (naive + _NOON) // _SECONDS_PER_DAY
        return naive + self._dat_for_date(int(days))

    def tai_to_utc_units(self, tai, precision):
        """TAI seconds past J2000 to rounded UTC components.

        Returns (days_past_2000_01_01, hour, minute, second_units) where
        second_units is an integer count of 10**-precision seconds, and can
        represent 60.xxx during a leap second.
        """
        scale = 10 ** max(precision, 0)
        units = int(math.floor(tai * scale + 0.5))  # round half up in TAI space

        # find the leap interval containing the rounded instant
        dat = self._boundaries[0][1] - 1
        leap_start_units = None  # TAI units where the pending leap second begins
        for i, (naive, boundary_dat) in enumerate(self._boundaries):
            boundary_units = (naive + boundary_dat) * scale
            if units >= boundary_units:
                dat = boundary_dat
            else:
                previous_dat = self._boundaries[i - 1][1] if i > 0 else boundary_dat - 1
                leap_start_units = (naive + previous_dat) * scale
                break

        if leap_start_units is not None and units >= leap_start_units:
            # inside a leap second: display as 23:59:60.xxx on the previous day
            naive_units = leap_start_units - dat * scale
            days = (naive_units + _NOON * scale) // (_SECONDS_PER_DAY * scale) - 1
            second_units = 60 * scale + (units - leap_start_units)
            return int(days), 23, 59, int(second_units)

        naive_units = units - dat * scale
        day_units = _SECONDS_PER_DAY * scale
        days, tod_units = divmod(naive_units + _NOON * scale, day_units)
        hours, remainder = divmod(tod_units, 3600 * scale)
        minutes, second_units = divmod(remainder, 60 * scale)
        return int(days), int(hours), int(minutes), int(second_units)

    def tai_to_naive(self, tai):
        """TAI seconds past J2000 to naive UTC seconds past J2000 (float).
        Inside a leap second the value is clamped to the day boundary, matching
        SPICE's Julian date output which does not advance during leap seconds."""
        dat = self._boundaries[0][1] - 1
        for i, (naive, boundary_dat) in enumerate(self._boundaries):
            if tai >= naive + boundary_dat:
                dat = boundary_dat
            else:
                previous_dat = self._boundaries[i - 1][1] if i > 0 else boundary_dat - 1
                if tai >= naive + previous_dat:  # inside the leap second
                    return naive
                break
        return tai - dat


# active table used by all conversions; replaced when a .tls kernel is loaded
_TABLE = LeapSecondTable()


def get_table():
    return _TABLE


def reset_table():
    """Restores the built-in default leap second table."""
    global _TABLE
    _TABLE = LeapSecondTable()


def load_lsk_file(lsk_path):
    """Parses a NAIF leapseconds kernel and makes it the active table.
    Raises LeapSecondParseError if the file has no DELTA_AT data."""
    global _TABLE
    with open(lsk_path, 'r') as f:
        contents = f.read()

    def scalar(name, default):
        match = re.search(r'DELTET/' + name + r'\s*=\s*([0-9.DEde+-]+)', contents)
        return float(match.group(1).replace('D', 'E').replace('d', 'e')) if match else default

    delta_t_a = scalar('DELTA_T_A', _DEFAULT_DELTA_T_A)
    k = scalar('K', _DEFAULT_K)
    eb = scalar('EB', _DEFAULT_EB)

    m_match = re.search(r'DELTET/M\s*=\s*\(\s*([0-9.DEde+-]+)\s+([0-9.DEde+-]+)\s*\)', contents)
    if m_match:
        m = (float(m_match.group(1).replace('D', 'E').replace('d', 'e')),
             float(m_match.group(2).replace('D', 'E').replace('d', 'e')))
    else:
        m = _DEFAULT_M

    delta_at_match = re.search(r'DELTET/DELTA_AT\s*=\s*\(([^)]*)\)', contents)
    if not delta_at_match:
        raise LeapSecondParseError('No DELTET/DELTA_AT data found in {}'.format(lsk_path))

    entries = []
    for match in re.finditer(r'(\d+)\s*,\s*@(\d{4})-([A-Za-z]+)-(\d+)', delta_at_match.group(1)):
        dat = int(match.group(1))
        year = int(match.group(2))
        month = _MONTH_ABBREVIATIONS.index(match.group(3).upper()[:3]) + 1
        day = int(match.group(4))
        entries.append((dat, (year, month, day)))

    if not entries:
        raise LeapSecondParseError('Could not parse DELTA_AT entries in {}'.format(lsk_path))

    _TABLE = LeapSecondTable(delta_at=entries, delta_t_a=delta_t_a, k=k, eb=eb, m=m)


def looks_like_lsk(path):
    """True if the file appears to be a NAIF leapseconds kernel."""
    try:
        with open(path, 'r', errors='ignore') as f:
            return 'DELTET/DELTA_AT' in f.read()
    except (IOError, OSError, UnicodeDecodeError):
        return False


# --- conversions used by the Time class -------------------------------------

def et2tai(et):
    return _TABLE.et2tai(et)


def tai2et(tai):
    return _TABLE.tai2et(tai)


# --- formatting (et2utc equivalent) ------------------------------------------

def format_et(et, format_type='ISOD', precision=3):
    """Formats ET seconds as a UTC string; equivalent to spice.et2utc.
    Supported formats: ISOD, ISOC, C (calendar), D (day of year), J (Julian date)."""
    precision = max(int(precision), 0)
    format_type = format_type.upper()
    tai = _TABLE.et2tai(et)

    if format_type == 'J':
        naive = _TABLE.tai_to_naive(tai)
        jd = _J2000_JD + naive / _SECONDS_PER_DAY
        # SPICE keeps the decimal point at precision 0 ('JD 2458851.')
        return 'JD {:.{}f}{}'.format(jd, precision, '.' if precision == 0 else '')

    days, hours, minutes, second_units = _TABLE.tai_to_utc_units(tai, precision)
    scale = 10 ** precision
    seconds, fraction = divmod(second_units, scale)

    if precision > 0:
        seconds_string = '{:02d}.{:0{}d}'.format(seconds, fraction, precision)
    else:
        seconds_string = '{:02d}'.format(seconds)

    year, month, day = civil_from_days(days)

    if format_type == 'ISOD':
        return '{:04d}-{:03d}T{:02d}:{:02d}:{}'.format(
            year, day_of_year(year, month, day), hours, minutes, seconds_string)

    elif format_type == 'ISOC':
        return '{:04d}-{:02d}-{:02d}T{:02d}:{:02d}:{}'.format(
            year, month, day, hours, minutes, seconds_string)

    elif format_type == 'C':
        return '{:04d} {} {:02d} {:02d}:{:02d}:{}'.format(
            year, _MONTH_ABBREVIATIONS[month - 1], day, hours, minutes, seconds_string)

    elif format_type == 'D':
        return '{:04d}-{:03d} // {:02d}:{:02d}:{}'.format(
            year, day_of_year(year, month, day), hours, minutes, seconds_string)

    else:
        raise LeapSecondParseError('Unsupported time format type: {}'.format(format_type))


# --- parsing (str2et equivalent) ---------------------------------------------

_TIME_REGEX = re.compile(
    r'(?P<hours>\d{1,2}):(?P<minutes>\d{1,2})(?::(?P<seconds>\d{1,2}(?:\.\d*)?))?')

_SCALES = ('UTC', 'TDB', 'TDT', 'TT', 'ET')

_TOKEN_REGEX = re.compile(r'''
    (?P<time>\d{1,2}:\d{1,2}(?::\d{1,2}(?:\.\d*)?)?)
  | (?P<number>\d+(?:\.\d*)?)
  | (?P<word>[A-Za-z.]+)
  | (?P<separator>//|[-/,])
  | (?P<space>\s+)
''', re.VERBOSE)


def _match_month(word):
    """Returns 1-12 for a month name or unambiguous abbreviation, else None."""
    word = word.upper().rstrip('.')
    if len(word) < 3:
        return None
    matches = [i + 1 for i, name in enumerate(_MONTH_NAMES) if name.startswith(word)]
    return matches[0] if len(matches) == 1 else None


def parse_utc_string(time_string):
    """Parses a UTC/TDB/TDT time string to ET seconds; equivalent to spice.str2et
    for the supported grammar.

    Supported forms include:
      2019-150T12:34:56.789            (ISO day-of-year)
      2019-09-15T12:34:56, 2019-09-15 12:34:56, 2019-09-15
      09/15/2019 12:34:56
      2019 SEP 15 12:34:56, SEP 15, 2019 12:34, 15 SEP 2019
      JUL 4, 2003 11:00 PM
      JD 2458850.5, 2458850.5 JD, 2458850.5 JD TDB
      2020-001//12:00:00 TDB, 2020-01-01 12:00:00 TDT
    Trailing UTC/TDB/TDT/TT/ET scale words select the time scale (default UTC).
    """
    tokens = _tokenize(time_string)

    scale = 'UTC'
    meridian = None
    julian = False
    time_of_day = None
    numbers = []
    month = None
    iso_doy_form = False

    # classify tokens
    filtered = []
    for kind, value in tokens:
        if kind == 'word':
            upper = value.upper().rstrip('.')
            if upper == 'T':  # ISO date/time delimiter
                continue
            if upper in _SCALES:
                scale = 'TDB' if upper in ('TDB', 'ET') else ('TDT' if upper in ('TDT', 'TT') else 'UTC')
                continue
            if upper == 'JD':
                julian = True
                continue
            if upper in ('AM', 'A.M', 'PM', 'P.M'):
                meridian = upper[0]
                continue
            month_number = _match_month(value)
            if month_number is not None and month is None:
                month = month_number
                filtered.append(('month', month_number))
                continue
            raise LeapSecondParseError('Unrecognized token {!r} in time string {!r}'.format(
                value, time_string))
        filtered.append((kind, value))

    if julian:
        if len(filtered) != 1 or filtered[0][0] != 'number':
            raise LeapSecondParseError('Could not parse Julian date string {!r}'.format(time_string))
        jd = float(filtered[0][1])
        seconds = (jd - _J2000_JD) * _SECONDS_PER_DAY
        if scale == 'UTC':
            return _TABLE.tai2et(_TABLE.naive_to_tai(seconds))
        elif scale == 'TDT':
            return _TABLE.tai2et(seconds - _TABLE.delta_t_a)
        return seconds

    # collect date/time pieces in order
    date_tokens = []
    separators = []
    for kind, value in filtered:
        if kind == 'time':
            if time_of_day is not None:
                raise LeapSecondParseError('Multiple times of day in {!r}'.format(time_string))
            time_of_day = value
        elif kind == 'number':
            date_tokens.append(('number', value))
        elif kind == 'month':
            date_tokens.append(('month', value))
        elif kind == 'separator':
            separators.append(value)

    year, month, day, doy = _interpret_date(date_tokens, separators, time_string)

    hours, minutes, seconds = 0, 0, 0.0
    if time_of_day is not None:
        time_match = _TIME_REGEX.match(time_of_day)
        hours = int(time_match.group('hours'))
        minutes = int(time_match.group('minutes'))
        seconds = float(time_match.group('seconds')) if time_match.group('seconds') else 0.0

    if meridian == 'P' and hours < 12:
        hours += 12
    elif meridian == 'A' and hours == 12:
        hours = 0

    if doy is not None:
        month, day = month_day_from_doy(year, doy)

    if scale == 'UTC':
        return _TABLE.tai2et(_TABLE.utc_to_tai(year, month, day, hours, minutes, seconds))

    naive = (days_from_civil(year, month, day) * _SECONDS_PER_DAY - _NOON
             + hours * 3600 + minutes * 60 + seconds)
    if scale == 'TDT':
        return _TABLE.tai2et(naive - _TABLE.delta_t_a)
    return naive  # TDB


def _tokenize(time_string):
    tokens = []
    position = 0
    while position < len(time_string):
        match = _TOKEN_REGEX.match(time_string, position)
        if not match:
            raise LeapSecondParseError('Could not parse time string {!r}'.format(time_string))
        position = match.end()
        for kind in ('time', 'number', 'word', 'separator'):
            if match.group(kind):
                tokens.append((kind, match.group(kind)))
                break
    return tokens


def _interpret_date(date_tokens, separators, time_string):
    """Determines (year, month, day, doy) from date tokens.

    Handles: Y-DOY, Y-M-D, M/D/Y, Y MON D, MON D Y, D MON Y.
    """
    kinds = [kind for kind, _ in date_tokens]
    values = [value for _, value in date_tokens]

    def as_int(value):
        f = float(value)
        if f != int(f):
            raise LeapSecondParseError('Unexpected fractional value {!r} in {!r}'.format(
                value, time_string))
        return int(f)

    if 'month' in kinds:
        month_index = kinds.index('month')
        numbers = [as_int(v) for k, v in date_tokens if k == 'number']
        if len(numbers) != 2:
            raise LeapSecondParseError('Could not parse date in {!r}'.format(time_string))
        month = values[month_index]
        # the year is the 4-digit (or > 31) number; the other number is the day
        if numbers[0] > 31 or (month_index == 0 and numbers[1] <= 31):
            # MON D, Y puts year second; Y MON D puts year first
            if numbers[0] > 31:
                if month_index == 0:
                    raise LeapSecondParseError('Could not parse date in {!r}'.format(time_string))
                year, day = numbers[0], numbers[1]
            else:
                year, day = numbers[1], numbers[0]
        else:
            year, day = numbers[1], numbers[0]
        return year, month, day, None

    numbers = [as_int(v) for v in values]

    if len(numbers) == 2:
        # YYYY-DOY
        year, doy = numbers
        if year <= 31:
            raise LeapSecondParseError('Could not parse date in {!r}'.format(time_string))
        return year, None, None, doy

    if len(numbers) == 3:
        if '/' in separators:
            # MM/DD/YYYY
            month, day, year = numbers
            return year, month, day, None
        year, month, day = numbers
        return year, month, day, None

    raise LeapSecondParseError('Could not parse date in {!r}'.format(time_string))
