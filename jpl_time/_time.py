"""
The Time class. Times are stored as ET (TDB) seconds past J2000.

UTC parsing/formatting, TAI/GPS conversions, time math and comparisons are
computed in pure Python using the leap second table in _leapseconds, so they
work with no SPICE kernels loaded. Conversions that genuinely need mission
kernels (SCLK, OWLT/ERT/ETT, LTST, kernel-based LMST) go through _spice.
"""

import re
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional, Set, Union, overload
from zoneinfo import ZoneInfo

from jpl_time import _leapseconds, _lmst, _spice
from jpl_time._duration import Duration
from jpl_time._exceptions import (JplTimeError, TimeConversionError, TimeError,
                                  TimeFormatError)
from jpl_time.jpl_time_utilities import time_globals

PACIFIC_TIME_ZONE = 'America/Los_Angeles'
PST_TIME_ZONE = 'Etc/GMT+8'
PDT_TIME_ZONE = 'Etc/GMT+7'
ISRO_TIME_ZONE = 'Asia/Kolkata'

GPST_EPOCH = '1980-006T00:00:00'
ET_EPOCH = '2000-001T11:58:55.816'
DEFAULT_REFERENCE_TIME = '2020-001T00:00:00'

# caches of per-spacecraft values (see also _spice.SCLK_FRACTIONAL_PART_TO_SCID_DICT)
SCLK_FRACTIONAL_PART_TO_SCID_DICT = _spice.SCLK_FRACTIONAL_PART_TO_SCID_DICT
LMST_EPOCH_TO_SCID_DICT: Dict[Optional[int], 'Time'] = {}

# anything the Time constructor accepts
TimeValue = Union[str, float, int, datetime, date, 'Time', None]
# kernel lists may be lists or sets of paths
KernelList = Union[List[str], Set[str]]


class Time(object):
    """Used to perform time calculations such as UTC to LMST, SCET to ERT, etc.
    and for performing operations between times and durations."""

    # default values, update with the set_x static methods
    SPACECRAFT_ID: Optional[int] = None
    LMST_SCLK_ID: Optional[int] = None
    LMST_FRACTIONAL_PART: int = 100000  # sub-second ticks of LMST SCLK kernels
    COMPARISON_PRECISION: Duration = Duration("00:00:00.000999")  # 1 ms minus float margin
    OUTPUT_DECIMAL_PRECISION: int = 3
    GST_SECONDS_PER_SOL: int = 88775

    def __init__(self, time_of_unknown_type: TimeValue = 0) -> None:
        """Takes in a time string, datetime, date, Time object, or a float/int
        number of ET seconds past J2000.

        :param time_of_unknown_type: time string, datetime, or ET seconds since J2000
        """
        self.et: float = Time.__calculate_et(time_of_unknown_type)
        self.tai: Optional[float] = None

    def __add__(self, duration: Duration) -> 'Time':
        return Time(Time.tai2et(self.to_tai() + duration.to_seconds()))

    @overload
    def __sub__(self, duration_or_time: 'Time') -> Duration: ...

    @overload
    def __sub__(self, duration_or_time: Duration) -> 'Time': ...

    def __sub__(self, duration_or_time: Union['Time', Duration]) -> Union['Time', Duration]:
        # subtracting two times gives a Duration; subtracting a duration gives a Time
        if isinstance(duration_or_time, Time):
            return Duration(self.to_tai() - duration_or_time.to_tai())
        else:
            return Time(Time.tai2et(self.to_tai() - duration_or_time.to_seconds()))

    def __eq__(self, other_time: object) -> bool:
        if other_time is not None and isinstance(other_time, Time):
            return abs(self.to_tai() - other_time.to_tai()) < Time.COMPARISON_PRECISION.seconds
        else:
            return False

    def __ne__(self, other_time: object) -> bool:
        if other_time is not None and isinstance(other_time, Time):
            return abs(self.to_tai() - other_time.to_tai()) >= Time.COMPARISON_PRECISION.seconds
        else:
            return True

    def __lt__(self, other_time: 'Time') -> bool:
        return self.to_tai() + Time.COMPARISON_PRECISION.seconds < other_time.to_tai()

    def __le__(self, other_time: 'Time') -> bool:
        return self < other_time or self == other_time

    def __gt__(self, other_time: 'Time') -> bool:
        return self.to_tai() > other_time.to_tai() + Time.COMPARISON_PRECISION.seconds

    def __ge__(self, other_time: 'Time') -> bool:
        return self > other_time or self == other_time

    def __repr__(self) -> str:
        return self.to_utc()

    def __hash__(self) -> int:
        return hash(self.to_et())

    def is_between(self, start: 'Time', end: 'Time') -> bool:
        """
        Returns true if the time is between the start and end times
        (within the comparison precision).

        :type start: Time
        :type end: Time
        :rtype: bool
        """
        if start > end:
            raise TimeError('Error calling is_between on time {}. Input start time {} '
                            'is greater than end time {}'.format(self.to_utc(), start.to_utc(), end.to_utc()))

        return start < self < end

    def round(self, resolution_duration: Duration, reference_time: Optional['Time'] = None) -> 'Time':
        """
        Returns a new time object rounded to the input resolution.
        The reference time defaults to the start of the year.

        :type resolution_duration: Duration
        :type reference_time: Time
        :rtype: Time
        """
        if not reference_time:
            reference_time = Time.__get_year_time(self)
        difference_duration = (self - reference_time).round(resolution_duration)
        return reference_time + difference_duration

    def ceil(self, resolution_duration: Duration, reference_time: Optional['Time'] = None) -> 'Time':
        """
        Returns a new time object rounded up to the input resolution.
        The reference time defaults to the start of the year.

        :type resolution_duration: Duration
        :type reference_time: Time
        :rtype: Time
        """
        if not reference_time:
            reference_time = Time.__get_year_time(self)
        return reference_time + (self - reference_time).ceil(resolution_duration)

    def floor(self, resolution_duration: Duration, reference_time: Optional['Time'] = None) -> 'Time':
        """
        Returns a new time object rounded down to the input resolution.
        The reference time defaults to the start of the year.

        :type resolution_duration: Duration
        :type reference_time: Time
        :rtype: Time
        """
        if not reference_time:
            reference_time = Time.__get_year_time(self)
        return reference_time + (self - reference_time).floor(resolution_duration)

    def round_lmst(self, resolution_mars_duration: Duration, reference_time: Optional['Time'] = None) -> 'Time':
        """
        Rounds an LMST time; behaves like round() but relative to the start of
        the current sol, so passing a mars duration (e.g. M02:00:00) rounds the
        LMST time of day.

        :type resolution_mars_duration: Duration
        :type reference_time: Time
        :rtype: Time
        """
        if not reference_time:
            reference_time = Time('Sol-{}M00:00:00'.format(self.to_sols()))
        return self.round(resolution_mars_duration, reference_time)

    def ceil_lmst(self, resolution_mars_duration: Duration, reference_time: Optional['Time'] = None) -> 'Time':
        """
        Ceils an LMST time; behaves like ceil() but on the LMST time. See round_lmst.

        :type resolution_mars_duration: Duration
        :type reference_time: Time
        :rtype: Time
        """
        if not reference_time:
            reference_time = Time('Sol-{}M00:00:00'.format(self.to_sols()))
        return self.ceil(resolution_mars_duration, reference_time)

    def floor_lmst(self, resolution_mars_duration: Duration, reference_time: Optional['Time'] = None) -> 'Time':
        """
        Floors an LMST time; behaves like floor() but on the LMST time. See round_lmst.

        :type resolution_mars_duration: Duration
        :type reference_time: Time
        :rtype: Time
        """
        if not reference_time:
            reference_time = Time('Sol-{}M00:00:00'.format(self.to_sols()))
        return self.floor(resolution_mars_duration, reference_time)

    def to_string(self, precision: Optional[int] = None, format_type: str = 'ISOD') -> str:
        return self.__to_utc_format__(precision, format_type)

    def __to_utc_format__(self, precision: Optional[int] = None, format_type: str = 'ISOD') -> str:
        """
        Returns the UTC time string in the given format
        (ISOD, ISOC, C, D, or J) and decimal precision.

        :type precision: int
        :type format_type: str
        :rtype: str
        """
        try:
            return _leapseconds.format_et(self.et,
                                          format_type,
                                          Time.get_time_output_precision(precision))
        except _leapseconds.LeapSecondParseError as e:
            raise TimeFormatError(e)

    def to_utc(self, precision: Optional[int] = None) -> str:
        """
        Returns the time as a UTC string in ISOD format (YYYY-DDDTHH:MM:SS.fff).

        :type precision: int
        :rtype: str
        """
        return self.__to_utc_format__(Time.get_time_output_precision(precision), 'ISOD')

    def to_isoc(self, precision: Optional[int] = None) -> str:
        """
        Returns the time as a UTC string in ISOC format (YYYY-MM-DDTHH:MM:SS.fff).

        :type precision: int
        :rtype: str
        """
        return self.__to_utc_format__(Time.get_time_output_precision(precision), 'ISOC')

    def to_julian(self, precision: Optional[int] = None) -> str:
        """
        Returns the time as a Julian date string (JD DDDDDDD.fff).

        :type precision: int
        :rtype: str
        """
        return self.__to_utc_format__(Time.get_time_output_precision(precision), 'J')

    def to_calendar(self, precision: Optional[int] = None) -> str:
        """
        Returns the time as a calendar string (YYYY MON DD HH:MM:SS.fff).

        :type precision: int
        :rtype: str
        """
        return self.__to_utc_format__(Time.get_time_output_precision(precision), 'C')

    def to_lmst(self, precision: Optional[int] = None, lmst_sclk_id: Optional[int] = None) -> str:
        """
        Converts the time object to an LMST string (Sol-####M##:##:##.###).
        Uses the loaded LMST SCLK kernel, or the linear LMST model if one has
        been configured with set_lmst_epoch and no kernel is available.

        :param precision: number of decimals for the output string
        :type precision: int
        :param lmst_sclk_id: ID of SCLK kernel for LMST conversion
        :type lmst_sclk_id: int
        :rtype: str
        """
        updated_lmst_sclk_id = Time.get_lmst_sclk_id(lmst_sclk_id)
        try:
            if updated_lmst_sclk_id is None:
                raise TimeConversionError('LMST SCLK ID has not been set.')
            spice_lmst = _spice.et_to_sclk_string(updated_lmst_sclk_id, self.et)

        except JplTimeError as e:
            if _lmst.has_linear_epoch(updated_lmst_sclk_id):
                spice_lmst = _lmst.linear_et_to_spice_lmst(self.et, updated_lmst_sclk_id)
            else:
                # give a specific error if the time is before the LMST epoch
                sol_0_time = Time.get_lmst_epoch(updated_lmst_sclk_id)
                if self < sol_0_time:
                    raise TimeConversionError('Error converting {} to LMST. Time is before the LMST '
                                              'epoch: {}'.format(self.to_utc(), sol_0_time.to_utc()))
                else:
                    raise TimeConversionError(e)

        return _lmst.reformat_spice_lmst(spice_lmst, Time.get_time_output_precision(precision))

    def to_lmst_am_pm(self, lmst_sclk_id: Optional[int] = None) -> str:
        """
        Returns 'PM' if the LMST time of day is >= 12:00:00 and 'AM' otherwise.

        :param lmst_sclk_id: sclk id for LMST (spacecraft id followed by 900 usually)
        :type lmst_sclk_id: int
        :rtype: str
        """
        lmst_hours = int(self.to_lmst_strftime('{1}', lmst_sclk_id))
        if lmst_hours >= 12:
            return 'PM'
        else:
            return 'AM'

    def to_ltst(self, spacecraft_id: Optional[int] = None) -> str:
        """
        Converts the time object to an LTST string (Sol-####T##:##:##).
        Requires kernels: calculates the spacecraft's Mars longitude using the
        loaded SPK and uses SPICE local solar time.

        :param spacecraft_id: spacecraft NAIF ID
        :type spacecraft_id: int
        :rtype: str
        """
        longitude_rad = _spice.mars_longitude(
            self.et, Time.get_spacecraft_id(spacecraft_id), time_globals.MARS_NAIF_ID)

        ltst_hr, ltst_min, ltst_sec = _spice.local_solar_time(
            self.et, time_globals.MARS_NAIF_ID, longitude_rad, time_globals.MAX_OUTPUT_LENGTH)

        return _lmst.reformat_spice_ltst(self.to_lmst(), ltst_hr, ltst_min, ltst_sec)

    def to_sclk(self, spacecraft_id: Optional[int] = None) -> str:
        """
        Returns the time as a SCLK string for the input spacecraft.
        Requires the mission SCLK kernel.

        :param spacecraft_id: naif id of spacecraft
        :type spacecraft_id: int
        :rtype: str
        """
        return _spice.et_to_sclk_string(Time.get_spacecraft_id(spacecraft_id), self.et)

    def to_sclkd(self, spacecraft_id: Optional[int] = None) -> float:
        """
        Returns the time as a decimal SCLK float.
        Requires the mission SCLK kernel.

        :param spacecraft_id: naif id of spacecraft
        :type spacecraft_id: int
        :rtype: float
        """
        sclk_string = self.to_sclk(spacecraft_id)

        regex_match = re.search(time_globals.SCLK_REGEX_EXACT, sclk_string)
        if regex_match:
            subseconds = int(regex_match.group('fraction')) / float(Time.get_sclk_fractional_part(spacecraft_id))
            return int(regex_match.group('seconds')) + subseconds
        else:
            raise TimeConversionError('Error converting {} into SCLKD value.'.format(self.to_utc()))

    def to_gst(self, last_local_midnight_time: 'Time', spacecraft_id: Optional[int] = None) -> int:
        """
        Converts the time object to a GST (generic sol time) integer: the
        difference in SCLK seconds from the last local midnight, mod 88775.

        :param last_local_midnight_time: Time of the last local midnight parameter update
        :type last_local_midnight_time: Time
        :type spacecraft_id: int
        :rtype: int
        """
        return int(round((self.to_sclkd(spacecraft_id=spacecraft_id)
                          - last_local_midnight_time.to_sclkd(spacecraft_id=spacecraft_id))
                         % Time.GST_SECONDS_PER_SOL))

    def to_sols(self) -> int:
        """
        Returns the current LMST sol number.

        :rtype: int
        """
        return int(time_globals.LMST_REGEX.match(self.to_lmst()).group('sol'))

    def to_fractional_sols(self) -> float:
        """
        Returns the sol number as a float whose decimal is the LMST time of day
        as a fraction of a Mars day.

        :rtype: float
        """
        lmst_time_of_day = time_globals.LMST_REGEX.match(
            self.to_lmst()).group('time_of_day')

        return self.to_sols() + Time.__time_of_day_to_fractional_day(
            Duration(lmst_time_of_day))

    def to_et(self) -> float:
        """
        Returns the Ephemeris Time (TDB) seconds past J2000.

        :rtype: float
        """
        return self.et

    def to_tai(self) -> float:
        """
        Returns TAI seconds past J2000 as a float.

        :rtype: float
        """
        if self.tai is None:
            self.tai = Time.et2tai(self.et)

        return self.tai

    def to_gps(self, precision: Optional[int] = None) -> str:
        """
        Returns the GPS time as a string in the UTC format. GPS time has epoch
        1980-006T00:00:00 and does not include leap seconds, so it is computed
        from TAI and formatted through datetime (which is also leap-second-blind).

        :type precision: int
        :rtype: str
        """
        gps_timedelta = timedelta(seconds=self.to_gps_seconds())
        gps_epoch_dt = datetime(1980, 1, 6)

        return Time(gps_epoch_dt + gps_timedelta).__to_utc_format__(precision)

    def to_gps_seconds(self) -> float:
        """
        Returns GPS seconds (seconds past the GPS epoch, without leap seconds).

        :rtype: float
        """
        tai_at_gps_epoch = Time(GPST_EPOCH).to_tai()  # a large negative number
        return self.to_tai() - tai_at_gps_epoch

    def to_scet(self, precision: Optional[int] = None) -> str:
        """
        Returns the SCET time as a UTC formatted string.

        :type precision: int
        :rtype: str
        """
        return self.to_utc(precision=precision)

    def to_ert(self, spacecraft_id: Optional[int] = None, body_id: int = time_globals.EARTH_NAIF_ID) -> str:
        """
        Returns the time converted to Earth received time as a UTC string
        (SCET + downleg). Requires spacecraft SPK kernels.

        :param spacecraft_id: id of spacecraft for OWLT calculation
        :type spacecraft_id: int
        :param body_id: id of body for OWLT calculation
        :type body_id: int
        :rtype: str
        """
        return (self + Time.downleg(self, 'SCET', spacecraft_id, body_id)).to_utc()

    def to_ett(self, spacecraft_id: Optional[int] = None, body_id: int = time_globals.EARTH_NAIF_ID) -> str:
        """
        Returns the time converted to Earth transmit time as a UTC string
        (SCET - upleg). Requires spacecraft SPK kernels.

        :param spacecraft_id: id of spacecraft for OWLT calculation
        :type spacecraft_id: int
        :param body_id: id of body for OWLT calculation
        :type body_id: int
        :rtype: str
        """
        return (self - Time.upleg(self, 'SCET', spacecraft_id, body_id)).to_utc()

    def to_datetime(self) -> datetime:
        """
        Returns a datetime object representing the UTC time. If the time falls
        on a leap second the returned datetime is 1 second before it (datetime
        cannot represent :60).

        :rtype: datetime
        """
        try:
            return Time.__utc_to_datetime(self.to_utc())
        except ValueError:
            return Time.__utc_to_datetime((self - Duration(1)).to_utc())

    def to_date(self) -> date:
        """
        Returns the time as a datetime.date object.

        :rtype: date
        """
        return self.to_datetime().date()

    def to_pt(self) -> str:
        """
        Returns the time string in the America/Los_Angeles time zone.

        :rtype: str
        """
        return self.to_timezone(PACIFIC_TIME_ZONE)

    def to_pst(self) -> str:
        """
        Returns the time string in the GMT-8 time zone.

        :rtype: str
        """
        return self.to_timezone(PST_TIME_ZONE)

    def to_pdt(self) -> str:
        """
        Returns the time string in the GMT-7 time zone.

        :rtype: str
        """
        return self.to_timezone(PDT_TIME_ZONE)

    def to_indian_std_time(self) -> str:
        """
        Returns the time string in the Asia/Kolkata time zone.

        :rtype: str
        """
        return self.to_timezone(ISRO_TIME_ZONE)

    def to_timezone(self, timezone_name: str) -> str:
        """
        Returns the time string in the input time zone.

        :param timezone_name: IANA time zone name (e.g. 'America/Los_Angeles')
        :type timezone_name: str
        :rtype: str
        """
        offset = Time.__get_timezone_offset(self, timezone_name)
        return (self + offset).__to_utc_format__()

    def to_utc_strftime(self, time_format_string: str) -> str:
        """
        Returns the UTC time formatted with a datetime strftime format string.

        :type time_format_string: str
        :rtype: str
        """
        return self.to_datetime().strftime(time_format_string)

    def to_lmst_strftime(self, time_format_string: str, lmst_sclk_id: Optional[int] = None) -> str:
        """
        Returns the LMST time formatted based on the input format string.
        Input format string should match the standard python {} .format, with
        {0} = sol number
        {1} = hours
        {2} = minutes
        {3} = seconds (float)
        Example:
        t.to_lmst_strftime('Sol-{0:04d}M{1:02d}:{2:02d}:{3:06.3f}') = Sol-0003M04:05:06.789

        :param time_format_string: python .format string
        :type time_format_string: str
        :rtype: str
        """
        regex_match = re.search(time_globals.LMST_EXACT_REGEX, self.to_lmst(6, lmst_sclk_id))
        sol_number = int(regex_match.group('sol'))
        hours = int(regex_match.group('hours'))
        minutes = int(regex_match.group('minutes'))
        seconds = float(regex_match.group('seconds') + '.' + regex_match.group('decimal'))

        return time_format_string.format(sol_number, hours, minutes, seconds)

    @staticmethod
    def set_spacecraft_id(spacecraft_id: int) -> None:
        """
        Updates the default SPACECRAFT_ID.

        :param spacecraft_id: NAIF ID of spacecraft
        :type spacecraft_id: int
        """
        Time.SPACECRAFT_ID = spacecraft_id

    @staticmethod
    def set_lmst_sclk_id(lmst_sclk_id: int) -> None:
        """
        Updates the default LMST_SCLK_ID used for LMST conversions.

        :param lmst_sclk_id: NAIF LMST SCLK ID for spacecraft
        :type lmst_sclk_id: int
        """
        Time.LMST_SCLK_ID = lmst_sclk_id

    @staticmethod
    def set_spacecraft_id_and_lmst_id(spacecraft_id: int) -> None:
        """
        Sets the spacecraft ID and sets the LMST SCLK ID to the spacecraft id
        followed by 900.

        :param spacecraft_id: NAIF ID of spacecraft
        :type spacecraft_id: int
        """
        Time.SPACECRAFT_ID = spacecraft_id
        Time.LMST_SCLK_ID = int(str(spacecraft_id) + '900')

    @staticmethod
    def set_lmst_epoch(epoch_time: TimeValue, lmst_sclk_id: Optional[int] = None, mars_time_scale: Optional[float] = None) -> None:
        """
        Configures the linear LMST model so LMST conversions work without an
        LMST SCLK kernel: LMST is computed as elapsed time since the sol-0
        epoch divided by the Mars time scale. Applies to the given LMST SCLK id
        (default: the current default id). A loaded LMST kernel takes precedence.

        :param epoch_time: SCET of Sol-0000M00:00:00 (Time object or time string)
        :param lmst_sclk_id: LMST SCLK id the epoch applies to
        :type lmst_sclk_id: int
        :param mars_time_scale: seconds per mars second (default 88775.244/86400,
            the rate used by mission LMST SCLK kernels)
        :type mars_time_scale: float
        """
        resolved_id = Time.get_lmst_sclk_id(lmst_sclk_id)
        scale = mars_time_scale if mars_time_scale else time_globals.LMST_TIME_SCALE
        _lmst.set_linear_epoch(resolved_id, Time(epoch_time).to_et(), scale)
        LMST_EPOCH_TO_SCID_DICT.pop(resolved_id, None)

    @staticmethod
    def set_comparison_precision(precision: Duration) -> None:
        """
        Updates the default time precision used for comparisons.

        :param precision: duration precision to use
        :type precision: Duration
        """
        # subtract off a small amount to account for floating point error
        Time.COMPARISON_PRECISION = precision - min([precision / 1000, Duration(1)])

    @staticmethod
    def set_output_decimal_precision(precision: int) -> None:
        """
        Sets the default number of decimals for output strings (can be negative).

        :type precision: int
        """
        Time.OUTPUT_DECIMAL_PRECISION = precision

    @staticmethod
    def set_lmst_fractional_part(lmst_fractional_part: int) -> None:
        """
        Sets the integer count of sub-second ticks used when converting LMST
        strings to SCLK form.

        :type lmst_fractional_part: int
        """
        Time.LMST_FRACTIONAL_PART = lmst_fractional_part

    @staticmethod
    def owlt(et: float, target_id: int, direction: str, observer_id: int) -> Duration:
        """
        Returns the OWLT between the target and observer at the given ET.
        Requires SPK kernels.

        :param et: ephemeris time seconds since J2000
        :type et: float
        :param target_id: naif id of target spacecraft or body
        :type target_id: int
        :param direction: either '->' or '<-' for the ltime spice call
        :type direction: str
        :param observer_id: naif id of observer spacecraft or body
        :type observer_id: int
        :rtype: Duration
        """
        return Duration(_spice.owlt_seconds(et, target_id, direction, observer_id))

    @staticmethod
    def rtlt(time: 'Time', time_reference: str = 'SCET', spacecraft_id: Optional[int] = None, body_id: int = time_globals.EARTH_NAIF_ID) -> Duration:
        """
        Returns the round trip light time from the spacecraft to the body.
        Requires SPK kernels.

        :type time: Time
        :param time_reference: SCET, ERT or ETT
        :type time_reference: str
        :type spacecraft_id: int
        :type body_id: int
        :rtype: Duration
        """
        downleg = Time.downleg(time, time_reference, spacecraft_id, body_id)
        down_time = time + downleg
        upleg = Time.upleg(down_time, time_reference, spacecraft_id, body_id)
        return downleg + upleg

    @staticmethod
    def downleg(time: 'Time', time_reference: str = 'SCET', spacecraft_id: Optional[int] = None, body_id: int = time_globals.EARTH_NAIF_ID) -> Duration:
        """
        Returns the OWLT from the spacecraft to the body. Requires SPK kernels.

        :type time: Time
        :param time_reference: SCET, ERT or ETT
        :type time_reference: str
        :type spacecraft_id: int
        :type body_id: int
        :rtype: Duration
        """
        return Time.__downleg_et(time.to_et(), time_reference, Time.get_spacecraft_id(spacecraft_id), body_id)

    @staticmethod
    def upleg(time: 'Time', time_reference: str = 'SCET', spacecraft_id: Optional[int] = None, body_id: int = time_globals.EARTH_NAIF_ID) -> Duration:
        """
        Returns the OWLT from the body to the spacecraft. Requires SPK kernels.

        :type time: Time
        :param time_reference: SCET, ERT or ETT
        :type time_reference: str
        :type spacecraft_id: int
        :type body_id: int
        :rtype: Duration
        """
        return Time.__upleg_et(time.to_et(), time_reference, Time.get_spacecraft_id(spacecraft_id), body_id)

    @staticmethod
    def from_ert(time_of_unknown_type: TimeValue, spacecraft_id: Optional[int] = None, body_id: int = time_globals.EARTH_NAIF_ID) -> 'Time':
        """
        Converts an ERT time to a Time object representing SCET.
        Requires SPK kernels.

        :param time_of_unknown_type: time string, Time object, etc.
        :type spacecraft_id: int
        :type body_id: int
        :rtype: Time
        """
        t = Time(time_of_unknown_type)
        return t - Time.downleg(t, 'ERT', spacecraft_id, body_id)

    @staticmethod
    def from_ett(time_of_unknown_type: TimeValue, spacecraft_id: Optional[int] = None, body_id: int = time_globals.EARTH_NAIF_ID) -> 'Time':
        """
        Converts an ETT time to a Time object representing SCET.
        Requires SPK kernels.

        :param time_of_unknown_type: time string, Time object, etc.
        :type spacecraft_id: int
        :type body_id: int
        :rtype: Time
        """
        t = Time(time_of_unknown_type)
        return t + Time.upleg(t, 'ETT', spacecraft_id, body_id)

    @staticmethod
    def from_fractional_sols(fractional_sols: float) -> 'Time':
        """
        Converts a fractional number of sols since the landing epoch to a Time.

        :type fractional_sols: float
        :rtype: Time
        """
        sols = int(fractional_sols)
        decimal = fractional_sols - sols
        lmst_time_of_day = Duration(decimal * time_globals.SECONDS_PER_DAY)
        lmst_string = 'Sol-{:04d}M{}'.format(sols, lmst_time_of_day.to_string())

        return Time(lmst_string)

    @staticmethod
    def from_tai(tai: float) -> 'Time':
        """
        Converts TAI seconds past J2000 to a Time object.

        :type tai: float
        :rtype: Time
        """
        return Time(Time.tai2et(tai))

    @staticmethod
    def from_gps(gps: str) -> 'Time':
        """
        Converts a GPST string into a Time object.

        :type gps: str
        :rtype: Time
        """
        dt_at_gps_epoch = Time(GPST_EPOCH).to_datetime()
        dt_at_input_time = Time(gps).to_datetime()
        tai_seconds_offset = (dt_at_input_time - dt_at_gps_epoch).total_seconds()
        return Time(GPST_EPOCH) + Duration(tai_seconds_offset)

    @staticmethod
    def from_gps_seconds(gps_seconds: float) -> 'Time':
        """
        Converts GPS seconds to a Time object.

        :type gps_seconds: float
        :rtype: Time
        """
        tai_at_gps_epoch = Time(GPST_EPOCH).to_tai()  # a large negative number
        return Time.from_tai(gps_seconds + tai_at_gps_epoch)

    @staticmethod
    def from_sclkd(sclkd: float, spacecraft_id: Optional[int] = None) -> 'Time':
        """
        Converts a decimal SCLK float to a Time object.
        Requires the mission SCLK kernel.

        :param sclkd: decimal SCLK value
        :param spacecraft_id: naif id of spacecraft
        :type spacecraft_id: int
        :rtype: Time
        """
        if isinstance(sclkd, (float, int)):
            regex_match = re.search(time_globals.SCLK_FLOAT_REGEX_EXACT, str(float(sclkd)))
            seconds = int(regex_match.group('seconds'))
            subseconds = float('0.' + regex_match.group('subsec'))
            corrected_subseconds = int(round(subseconds * Time.get_sclk_fractional_part(spacecraft_id)))
            sclk_string = '1/{}-{}'.format(seconds, corrected_subseconds)

            return Time.from_sclk(sclk_string, spacecraft_id)

        else:
            raise TimeFormatError('Error parsing SCLKD value {}. Value needed to be a float.'.format(sclkd))

    @staticmethod
    def from_sclk(sclk: str, spacecraft_id: Optional[int] = None) -> 'Time':
        """
        Converts a SCLK string to a Time object.
        Requires the mission SCLK kernel.

        :param sclk: SCLK string of format SSSSSSSSSS-FFFFF
        :type sclk: str
        :param spacecraft_id: naif id of spacecraft
        :type spacecraft_id: int
        :rtype: Time
        """
        return Time(_spice.sclk_string_to_et(Time.get_spacecraft_id(spacecraft_id), sclk))

    @staticmethod
    def from_lmst(lmst_string: str, lmst_sclk_id: Optional[int] = None) -> 'Time':
        """
        Converts an LMST string into a Time object.
        Uses the loaded LMST SCLK kernel, or the linear LMST model if one has
        been configured with set_lmst_epoch and no kernel is available.

        :param lmst_string: Mars time string of format Sol-####M##:##:##.###
        :type lmst_string: str
        :param lmst_sclk_id: SCLK ID of LMST file, usually spacecraft id followed by 900
        :type lmst_sclk_id: int
        :rtype: Time
        """
        spice_lmst_string = _lmst.lmst_string_to_spice_sclk(lmst_string, Time.LMST_FRACTIONAL_PART)
        updated_lmst_sclk_id = Time.get_lmst_sclk_id(lmst_sclk_id)

        try:
            if updated_lmst_sclk_id is None:
                raise TimeConversionError('LMST SCLK ID has not been set.')
            return Time(_spice.sclk_string_to_et(updated_lmst_sclk_id, spice_lmst_string))

        except JplTimeError:
            if _lmst.has_linear_epoch(updated_lmst_sclk_id):
                mars_seconds = _lmst.lmst_string_to_mars_seconds(lmst_string)
                return Time(_lmst.linear_lmst_seconds_to_et(mars_seconds, updated_lmst_sclk_id))
            raise

    @staticmethod
    def from_ltst(ltst: str, spacecraft_id: Optional[int] = None, lmst_sclk_id: Optional[int] = None) -> 'Time':
        """
        Converts an LTST string to a Time object with ~1 second accuracy.
        Requires kernels (LTST depends on the spacecraft's Mars longitude).
        If a specific spacecraft id is given then the lmst sclk id is also needed,
        otherwise spacecraft id + 900 will be used (which is usually correct).

        The algorithm interpolates the mars-second rate between LTST at +/- 12
        LMST hours around the input time.

        :param ltst: LTST string
        :type ltst: str
        :param spacecraft_id: spacecraft ID
        :type spacecraft_id: int
        :param lmst_sclk_id: sclk id for LMST conversion
        :type lmst_sclk_id: int
        :rtype: Time
        """
        if lmst_sclk_id:
            updated_lmst_sclk_id = lmst_sclk_id

        elif Time.get_lmst_sclk_id(lmst_sclk_id):
            updated_lmst_sclk_id = Time.get_lmst_sclk_id(lmst_sclk_id)

        elif Time.get_spacecraft_id(spacecraft_id):
            updated_lmst_sclk_id = int(str(Time.get_spacecraft_id(spacecraft_id)) + '900')

        else:
            raise TimeConversionError('Error converting from LTST. Spacecraft ID has not been set.')

        lmst_epoch = Time.get_lmst_epoch(updated_lmst_sclk_id)

        # 1. assume the LTST time is LMST and convert to SCET
        lmst1 = Time.from_lmst(ltst.replace('T', 'M'), updated_lmst_sclk_id)

        # conversions within 12 hours of the epoch are unreliable because the
        # algorithm needs LMST times 12 hours on either side
        if lmst1 - lmst_epoch < Duration('12:00:00'):
            raise TimeConversionError('Error converting from LTST. Any LTST conversion within 12 hours '
                                      'of the LMST epoch is unreliable.')

        # 2. convert from that SCET time to LTST
        ltst2 = lmst1.to_ltst(spacecraft_id).replace('T', 'M')

        # 3. convert LTST at +/- 12 LMST hours to measure the local rate
        lmst_pre = lmst1 - Duration("M12:00:00")
        lmst_post = lmst1 + Duration("M12:00:00")

        ltst_pre = lmst_pre.to_ltst(spacecraft_id).replace('T', 'M')
        ltst_post = lmst_post.to_ltst(spacecraft_id).replace('T', 'M')

        # 4. average mars second over the interval
        lmst_diff = lmst_post - lmst_pre
        ltst_diff = Time.from_lmst(ltst_post, updated_lmst_sclk_id) - Time.from_lmst(ltst_pre, updated_lmst_sclk_id)
        avg_mars_sec = lmst_diff / ltst_diff

        # 5-6. scale the LTST error by the average mars second
        input_ltst_diff = (Time(ltst2) - lmst1)

        return lmst1 - (input_ltst_diff * avg_mars_sec)

    @staticmethod
    def from_gst(gst_seconds: int, sol: int, last_local_midnight_time: 'Time', last_local_midnight_sol: int, spacecraft_id: Optional[int] = None) -> 'Time':
        """
        Converts a GST (Generic Sol Time) number of seconds to a Time object.

        :type gst_seconds: int
        :param gst_seconds: number of SCLK seconds since local midnight
        :type sol: int
        :param sol: sol number associated with this GST value
        :type last_local_midnight_time: Time
        :param last_local_midnight_time: value of the lcl_mdnt DP as a Time object
        :type last_local_midnight_sol: int
        :param last_local_midnight_sol: value of lcl_mdnt_sol DP
        :rtype: Time
        """
        return Time.from_sclkd(
            last_local_midnight_time.to_sclkd(spacecraft_id=spacecraft_id)
            + (sol - last_local_midnight_sol) * Time.GST_SECONDS_PER_SOL + gst_seconds,
            spacecraft_id=spacecraft_id)

    @staticmethod
    def from_timezone(time_of_unknown_type: TimeValue, timezone_name: str) -> 'Time':
        """
        Converts a time in the input timezone to a UTC Time object.

        :param time_of_unknown_type: time string, Time object, etc.
        :param timezone_name: IANA time zone name
        :type timezone_name: str
        :rtype: Time
        """
        time_object = Time(time_of_unknown_type)
        offset = Time.__get_timezone_offset(time_object, timezone_name)
        return time_object - offset

    @staticmethod
    def from_pt(time_of_unknown_type: TimeValue) -> 'Time':
        """
        Converts a time in the America/Los_Angeles time zone to a UTC Time object.

        :param time_of_unknown_type: time string, Time object, etc.
        :rtype: Time
        """
        return Time.from_timezone(time_of_unknown_type, PACIFIC_TIME_ZONE)

    @staticmethod
    def from_pst(time_of_unknown_type: TimeValue) -> 'Time':
        """
        Converts a time in the GMT-8 time zone to a UTC Time object.

        :param time_of_unknown_type: time string, Time object, etc.
        :rtype: Time
        """
        return Time.from_timezone(time_of_unknown_type, PST_TIME_ZONE)

    @staticmethod
    def from_pdt(time_of_unknown_type: TimeValue) -> 'Time':
        """
        Converts a time in the GMT-7 time zone to a UTC Time object.

        :param time_of_unknown_type: time string, Time object, etc.
        :rtype: Time
        """
        return Time.from_timezone(time_of_unknown_type, PDT_TIME_ZONE)

    @staticmethod
    def from_iso_week_day(year: int, week_num: int, day_num: int) -> 'Time':
        """
        Converts an ISO year, week number (first week is 1) and day number
        (Monday is 1) to a Time object.

        :type year: int
        :type week_num: int
        :type day_num: int
        :rtype: Time
        """
        d = date(year, 1, 4)  # ISO: the first week must contain January 4
        return Time(d + timedelta(weeks=week_num - 1, days=day_num - d.weekday() - 1))

    @staticmethod
    def load_kernel(kernel: str) -> None:
        """
        Loads an individual spice kernel. Loading a leapseconds kernel also
        updates the pure-Python leap second table.

        :param kernel: path to a SPICE kernel
        :type kernel: str
        """
        _spice.load_kernel(kernel)

    @staticmethod
    def load_kernels(kernel_list: KernelList) -> None:
        """
        Loads a list of kernels. See load_kernel.

        :type kernel_list: list
        """
        _spice.load_kernels(kernel_list)

    @staticmethod
    def reload_kernels(kernel_list: KernelList) -> None:
        """
        Unloads all kernels and loads the input kernel list.

        :type kernel_list: list
        """
        _spice.reload_kernels(kernel_list)

    @staticmethod
    def unload_kernel(kernel: str, unload_basename: bool = True, error_if_not_found: bool = False) -> None:
        """
        Unloads a single kernel by path, or by file basename if unload_basename
        is set. Unloading the active leapseconds kernel reverts the pure-Python
        leap second table to the built-in default.

        :type kernel: str
        :type unload_basename: bool
        :param error_if_not_found: raise KernelMissingError if kernel is not found
        :type error_if_not_found: bool
        """
        _spice.unload_kernel(kernel, unload_basename, error_if_not_found)

    @staticmethod
    def unload_kernels(kernel_list: KernelList, unload_basename: bool = True, error_if_not_found: bool = False) -> None:
        """
        Unloads a list of kernels. See unload_kernel.

        :type kernel_list: list
        :type unload_basename: bool
        :type error_if_not_found: bool
        """
        _spice.unload_kernels(kernel_list, unload_basename, error_if_not_found)

    @staticmethod
    def unload_all_kernels(type: str = 'ALL') -> None:
        """
        Unloads all spice kernels of the input type. Default is ALL.

        :param type: kernel type: ALL, SPK, CK, PCK, EK, TEXT, or META
        :type type: str
        """
        _spice.unload_all_kernels(type)

    @staticmethod
    def get_all_loaded_kernels(type: str = 'ALL') -> List[str]:
        """
        Returns a list of all currently loaded kernels.

        :rtype: list
        """
        return _spice.get_all_loaded_kernels(type)

    @staticmethod
    def get_all_loaded_kernels_with_types(type: str = 'ALL') -> List[Dict[str, str]]:
        """
        Returns a list of dicts with the path and type of each loaded kernel.

        :rtype: list
        """
        return _spice.get_all_loaded_kernels_with_types(type)

    @staticmethod
    def get_spacecraft_id(override_spacecraft_id: Optional[int] = None) -> Optional[int]:
        """
        Returns the default spacecraft ID, or the input value if one is given.

        :type override_spacecraft_id: int
        :rtype: int
        """
        if isinstance(override_spacecraft_id, int):
            return override_spacecraft_id

        return Time.SPACECRAFT_ID

    @staticmethod
    def get_lmst_sclk_id(override_lmst_sclk_id: Optional[int] = None) -> Optional[int]:
        """
        Returns the default LMST SCLK ID, or the input value if one is given.

        :type override_lmst_sclk_id: int
        :rtype: int
        """
        if isinstance(override_lmst_sclk_id, int):
            return override_lmst_sclk_id

        return Time.LMST_SCLK_ID

    @staticmethod
    def get_time_output_precision(override_time_decimal_precision: Optional[int] = None) -> int:
        """
        Returns the default output decimal precision, or the input value if one
        is given.

        :type override_time_decimal_precision: int
        :rtype: int
        """
        if isinstance(override_time_decimal_precision, int):
            return override_time_decimal_precision

        return Time.OUTPUT_DECIMAL_PRECISION

    @staticmethod
    def get_sclk_fractional_part(spacecraft_id: Optional[int] = None) -> float:
        """
        Returns the SCLK fractional part (sub-second ticks) from the SCLK kernel.

        :param spacecraft_id: NAIF spacecraft id
        :type spacecraft_id: int
        """
        return _spice.get_sclk_fractional_part(Time.get_spacecraft_id(spacecraft_id))

    @staticmethod
    def get_lmst_epoch(lmst_sclk_id: Optional[int] = None) -> 'Time':
        """
        Returns a Time object representing Sol-0000M00:00:00.

        :type lmst_sclk_id: int
        :rtype: Time
        """
        updated_lmst_sclk_id = Time.get_lmst_sclk_id(lmst_sclk_id)
        if updated_lmst_sclk_id not in LMST_EPOCH_TO_SCID_DICT:
            LMST_EPOCH_TO_SCID_DICT[updated_lmst_sclk_id] = Time.from_lmst('Sol-0000M00:00:00', updated_lmst_sclk_id)

        return LMST_EPOCH_TO_SCID_DICT[updated_lmst_sclk_id]

    @staticmethod
    def et2tai(et: float) -> float:
        """
        Converts ET (TDB) seconds past J2000 to TAI seconds past J2000.

        :type et: float
        :rtype: float
        """
        return _leapseconds.et2tai(et)

    @staticmethod
    def tai2et(tai: float) -> float:
        """
        Converts TAI seconds past J2000 to ET (TDB) seconds past J2000.

        :type tai: float
        :rtype: float
        """
        return _leapseconds.tai2et(tai)

    @staticmethod
    def now() -> 'Time':
        """
        Returns the current time as a Time object.

        :rtype: Time
        """
        return Time(datetime.now(timezone.utc).replace(tzinfo=None))

    @staticmethod
    def strptime(time_string: str, time_format_string: str) -> 'Time':
        """
        Parses a time string with a datetime.strptime format string.

        :type time_string: str
        :type time_format_string: str
        :rtype: Time
        """
        return Time(datetime.strptime(time_string, time_format_string))

    @staticmethod
    def __calculate_et(time_of_unknown_type: TimeValue) -> float:
        """Converts the constructor input (string, datetime, date, number, Time,
        or None) to ET seconds past J2000."""
        if isinstance(time_of_unknown_type, str):
            scrubbed_string = time_of_unknown_type.strip()

            if scrubbed_string == '':
                return 0
            elif re.match(time_globals.LMST_REGEX, scrubbed_string):
                return Time.from_lmst(scrubbed_string).to_et()
            else:
                return Time.__parse_utc_string(scrubbed_string)

        elif isinstance(time_of_unknown_type, datetime):
            dt = time_of_unknown_type
            table = _leapseconds.get_table()
            return table.tai2et(table.utc_to_tai(
                dt.year, dt.month, dt.day, dt.hour, dt.minute,
                dt.second + dt.microsecond / 10**6))

        elif isinstance(time_of_unknown_type, date):
            d = time_of_unknown_type
            table = _leapseconds.get_table()
            return table.tai2et(table.utc_to_tai(d.year, d.month, d.day, 0, 0, 0.0))

        # ints and floats are ET seconds since J2000
        elif isinstance(time_of_unknown_type, (float, int)):
            return float(time_of_unknown_type)

        elif isinstance(time_of_unknown_type, Time):
            return time_of_unknown_type.to_et()

        elif time_of_unknown_type is None:
            return 0

        else:
            # last resort: try the string representation of the object
            try:
                return Time.__calculate_et(str(time_of_unknown_type))
            except JplTimeError:
                raise TimeFormatError(
                    "Value passed to Time constructor must be datetime, UTC string, LMST string, "
                    "int or float number of seconds, int sol number or float fractional sol number, "
                    "but was:\n{}".format(time_of_unknown_type))

    @staticmethod
    def __parse_utc_string(time_string: str) -> float:
        """Parses a UTC/TDB/TDT string to ET with the pure-Python parser,
        falling back to spice.str2et (if a leapseconds kernel is loaded in
        SPICE) for exotic formats outside the supported grammar."""
        try:
            return _leapseconds.parse_utc_string(time_string)

        except _leapseconds.LeapSecondParseError as pure_parser_error:
            try:
                return _spice.try_str2et(time_string)
            except JplTimeError:
                raise TimeFormatError(pure_parser_error)

    @staticmethod
    def __time_of_day_to_fractional_day(time_of_day: Duration) -> float:
        """Converts a time of day duration to a fraction of a day."""
        return time_of_day.to_seconds() / time_globals.SECONDS_PER_DAY

    @staticmethod
    def __get_timezone_offset(time: 'Time', timezone_name: str) -> Duration:
        """Returns the UTC offset of the input time zone at the input time.

        :type time: Time
        :param timezone_name: IANA time zone name
        :rtype: Duration
        """
        try:
            tz = ZoneInfo(timezone_name)
        except (KeyError, ValueError) as e:
            raise TimeError('Unknown timezone {}: {}'.format(timezone_name, e))

        aware_utc = time.to_datetime().replace(tzinfo=timezone.utc)
        return Duration(aware_utc.astimezone(tz).utcoffset().total_seconds())

    @staticmethod
    def __downleg_et(et: float, time_reference: str = 'SCET', spacecraft_id: Optional[int] = None, body_id: int = time_globals.EARTH_NAIF_ID) -> Duration:
        """OWLT from the spacecraft to the body; the direction of the SPICE
        call depends on whether the ET represents SCET or ERT/ETT."""
        updated_spacecraft_id = Time.get_spacecraft_id(spacecraft_id)

        if time_reference == 'SCET':
            return Time.owlt(et, updated_spacecraft_id, '->', body_id)

        elif time_reference == 'ERT' or time_reference == 'ETT':
            return Time.owlt(et, body_id, '<-', updated_spacecraft_id)

        else:
            raise TimeConversionError('Error calculating downleg with input time_reference {}. This value must be either'
                                      'SCET, ERT, or ETT.'.format(time_reference))

    @staticmethod
    def __upleg_et(et: float, time_reference: str = 'SCET', spacecraft_id: Optional[int] = None, body_id: int = time_globals.EARTH_NAIF_ID) -> Duration:
        """OWLT from the body to the spacecraft; the direction of the SPICE
        call depends on whether the ET represents SCET or ERT/ETT."""
        updated_spacecraft_id = Time.get_spacecraft_id(spacecraft_id)

        if time_reference == 'SCET':
            return Time.owlt(et, updated_spacecraft_id, '<-', body_id)

        elif time_reference == 'ERT' or time_reference == 'ETT':
            return Time.owlt(et, body_id, '->', updated_spacecraft_id)

        else:
            raise TimeConversionError('Error calculating upleg with input time_reference {}. This value must be either'
                                      'SCET, ERT, or ETT.'.format(time_reference))

    @staticmethod
    def __utc_to_datetime(utc: str) -> datetime:
        """Converts a UTC ISOD string to a datetime object."""
        try:
            return datetime.strptime(utc, time_globals.UTC_FMT_FULL)
        except ValueError:
            return datetime.strptime(utc, time_globals.UTC_FMT_TRUNCATED)

    @staticmethod
    def __get_year_time(input_time: 'Time') -> 'Time':
        """Returns the start of the input time's year as a Time object."""
        regex_match = re.search(time_globals.UTC_EXACT_REGEX, input_time.to_utc())
        return Time('{}-001T00:00:00'.format(regex_match.group('year')))
