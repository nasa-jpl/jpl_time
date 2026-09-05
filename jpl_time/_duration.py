"""
The Duration class: duration math, Earth/Mars duration conversions, and
formatting. Durations are stored as a float number of Earth seconds and
require no SPICE data.
"""

import math
import re
from datetime import timedelta
from typing import TYPE_CHECKING, Optional, Union, overload

from jpl_time._exceptions import DurationError, DurationFormatError
from jpl_time.jpl_time_utilities import time_globals

if TYPE_CHECKING:
    from jpl_time._time import Time

# anything the Duration constructor accepts
DurationValue = Union[str, int, float, timedelta, 'Duration', None]


class Duration(object):
    """Used to perform duration math, format durations, convert from Earth
    to Mars durations, and perform math with Time objects."""

    # precision for methods comparing durations and for output
    # duration epsilon is what is actually used for any comparisons, and
    # is slightly less than the precision because of floating point error
    DURATION_DECIMAL_PRECISION: int = 3
    DURATION_EPSILON: float = .000999

    def __init__(self, duration_of_unknown_type: DurationValue = 0) -> None:
        """
        :param duration_of_unknown_type: duration string, int, float, timedelta, or Duration
        """
        self.seconds: float = Duration.__convert_object_to_seconds(duration_of_unknown_type)

    @overload
    def __add__(self, duration_or_time: 'Time') -> 'Time': ...

    @overload
    def __add__(self, duration_or_time: DurationValue) -> 'Duration': ...

    def __add__(self, duration_or_time: Union['Time', DurationValue]) -> Union['Time', 'Duration']:
        # local import to avoid a circular dependency with _time
        from jpl_time._time import Time
        if isinstance(duration_or_time, Time):
            return duration_or_time + self
        else:
            return Duration(self.seconds + Duration(duration_or_time).seconds)

    def __sub__(self, other_duration: 'Duration') -> 'Duration':
        return Duration(self.seconds - other_duration.seconds)

    def __mul__(self, coeff: float) -> 'Duration':
        # we should only be multiplying by floats or ints
        return Duration(self.seconds * coeff)

    @overload
    def __truediv__(self, coeff: Union[int, float]) -> 'Duration': ...

    @overload
    def __truediv__(self, coeff: Union[str, timedelta, 'Duration']) -> float: ...

    def __truediv__(self, coeff: Union[int, float, str, timedelta, 'Duration']) -> Union['Duration', float]:
        # dividing by a number returns a Duration; dividing by anything
        # representing a duration returns a float ratio
        if isinstance(coeff, (int, float)):
            return Duration(self.seconds / coeff)
        else:
            return self.seconds / Duration(coeff).to_seconds()

    def __eq__(self, other_duration: object) -> bool:
        if other_duration is not None and isinstance(other_duration, Duration):
            return abs(self.seconds - other_duration.seconds) < Duration.DURATION_EPSILON
        else:
            return False

    def __ne__(self, other_duration: object) -> bool:
        if other_duration is not None and isinstance(other_duration, Duration):
            return abs(self.seconds - other_duration.seconds) >= Duration.DURATION_EPSILON
        else:
            return True

    def __lt__(self, other_duration: 'Duration') -> bool:
        return self.seconds + Duration.DURATION_EPSILON < other_duration.seconds

    def __le__(self, other_duration: 'Duration') -> bool:
        return self < other_duration or self == other_duration

    def __gt__(self, other_duration: 'Duration') -> bool:
        return self.seconds > other_duration.seconds + Duration.DURATION_EPSILON

    def __ge__(self, other_duration: 'Duration') -> bool:
        return self > other_duration or self == other_duration

    def __mod__(self, duration_int_or_float: 'Duration') -> 'Duration':
        if isinstance(duration_int_or_float, Duration):
            # operate on integer microseconds (the min supported precision)
            # to get intuitive results despite floating point representation
            microseconds = int(round(self.to_seconds() * 10**6))
            input_microseconds = int(round(duration_int_or_float.to_seconds() * 10**6))
            return Duration((microseconds % input_microseconds) / 10**6)
        else:
            raise DurationError('Error, can only call % with a Duration and another Duration')

    def __repr__(self) -> str:
        return self.to_string()

    def __hash__(self) -> int:
        return hash(self.to_seconds())

    def __abs__(self) -> 'Duration':
        return self.abs()

    def to_timedelta(self) -> timedelta:
        """
        :return: timedelta representing duration
        :rtype: timedelta
        """
        return timedelta(seconds=self.seconds)

    def to_string(self, num_decimals: Optional[int] = None) -> str:
        """
        Returns the duration formatted as [-][D]THH:MM:SS.fff.

        :param num_decimals: number of decimals to output (default DURATION_DECIMAL_PRECISION)
        :type num_decimals: int
        :rtype: str
        """
        updated_num_decimals = Duration.get_duration_decimal_precision(num_decimals)
        total_seconds = round(self.seconds, updated_num_decimals)

        days, remainder = divmod(abs(total_seconds), time_globals.SECONDS_PER_DAY)
        hours, remainder = divmod(remainder, time_globals.SECONDS_PER_HOUR)
        minutes, seconds = divmod(remainder, time_globals.SECONDS_PER_MINUTE)

        sign = '-' if total_seconds < 0 else ''
        day_timestamp = '{:1.0f}T'.format(days) if days > 0 else ''

        if updated_num_decimals > 0:
            seconds_length = 3 + updated_num_decimals
            return '{}{}{:02.0f}:{:02.0f}:{:0{}.{}f}'.format(
                sign, day_timestamp, hours, minutes, seconds, seconds_length, updated_num_decimals)
        else:
            return '{}{}{:02.0f}:{:02.0f}:{:02.0f}'.format(
                sign, day_timestamp, hours, minutes, seconds)

    def to_seconds(self) -> float:
        """
        :return: total number of seconds
        :rtype: float
        """
        return self.seconds

    def to_minutes(self) -> float:
        """
        :return: total number of minutes
        :rtype: float
        """
        return self.seconds / 60

    def to_hours(self) -> float:
        """
        :return: total number of hours
        :rtype: float
        """
        return self.seconds / (60 * 60)

    def to_days(self) -> float:
        """
        :return: total number of days
        :rtype: float
        """
        return self.seconds / (60 * 60 * 24)

    def to_mars_dur(self, num_decimals: Optional[int] = None) -> str:
        """
        Returns the duration formatted as a Mars duration, [-][S]MHH:MM:SS.fff.

        :param num_decimals: number of decimals to output (default DURATION_DECIMAL_PRECISION)
        :type num_decimals: int
        :rtype: str
        """
        updated_num_decimals = Duration.get_duration_decimal_precision(num_decimals)
        lmst_total_seconds = round(abs(self.seconds / time_globals.MARS_TIME_SCALE), updated_num_decimals)

        sols, remainder = divmod(lmst_total_seconds, time_globals.SECONDS_PER_DAY)
        hours, remainder = divmod(remainder, time_globals.SECONDS_PER_HOUR)
        minutes, seconds = divmod(remainder, time_globals.SECONDS_PER_MINUTE)

        sign = '-' if self.seconds < 0 else ''

        if sols > 0:
            pre_seconds_string = '{}{:1.0f}M{:02.0f}:{:02.0f}:'.format(sign, sols, hours, minutes)
        else:
            pre_seconds_string = '{}M{:02.0f}:{:02.0f}:'.format(sign, hours, minutes)

        if updated_num_decimals > 0:
            seconds_length = 3 + updated_num_decimals
            return pre_seconds_string + '{:0{}.{}f}'.format(seconds, seconds_length, updated_num_decimals)
        else:
            return pre_seconds_string + '{:02.0f}'.format(seconds)

    def strfdelta(self, format_string: str) -> str:
        """
        Returns the Duration formatted based on the input format string.
        Input format string should match the standard python {} .format, with
        {0} = sign
        {1} = days
        {2} = hours
        {3} = minutes
        {4} = seconds (float)
        Example:
        d.strfdelta('{1:02d}T{2:02d}:{3:02d}:{4:06.3f}') = 03T04:05:06.789

        :param format_string: python .format string
        :type format_string: str
        :rtype: str
        """
        regex_match = re.search(time_globals.DURATION_EXACT_REGEX, self.to_string(6))

        sign = regex_match.group('sign') if regex_match.group('sign') else ''
        days = int(regex_match.group('days')) if regex_match.group('days') else 0
        hours = int(regex_match.group('hours'))
        minutes = int(regex_match.group('minutes'))
        seconds = float(regex_match.group('seconds') + '.' + regex_match.group('decimal'))

        return format_string.format(sign, days, hours, minutes, seconds)

    def mars_strfdelta(self, format_string: str) -> str:
        """
        Returns the Duration formatted as a Mars duration based on the input format string.
        Input format string should match the standard python {} .format, with
        {0} = sign
        {1} = sols
        {2} = mars hours
        {3} = mars minutes
        {4} = mars seconds (float)
        Example:
        d.mars_strfdelta('{0}{1:04d}M{2:02d}:{3:02d}:{4:06.3f}') = -003M04:05:06.789

        :param format_string: python .format string
        :type format_string: str
        :rtype: str
        """
        regex_match = re.search(time_globals.MARS_DURATION_EXACT_REGEX, self.to_mars_dur(6))

        sign = regex_match.group('sign') if regex_match.group('sign') else ''
        sol_number = int(regex_match.group('sols')) if regex_match.group('sols') else 0
        hours = int(regex_match.group('hours'))
        minutes = int(regex_match.group('minutes'))
        seconds = float(regex_match.group('seconds') + '.' + regex_match.group('decimal'))

        return format_string.format(sign, sol_number, hours, minutes, seconds)

    def abs(self) -> 'Duration':
        """
        :return: absolute value of the duration
        :rtype: Duration
        """
        return Duration(abs(self.seconds))

    def round(self, resolution_duration: 'Duration') -> 'Duration':
        """
        Returns the duration rounded to the input resolution.

        :type resolution_duration: Duration
        :rtype: Duration
        """
        scale = round(self.seconds / resolution_duration.seconds)
        return Duration(scale * resolution_duration.seconds)

    def ceil(self, resolution_duration: 'Duration') -> 'Duration':
        """
        Returns the duration rounded up to the input resolution.

        :type resolution_duration: Duration
        :rtype: Duration
        """
        scale = math.ceil(self.seconds / resolution_duration.seconds)
        return Duration(scale * resolution_duration.seconds)

    def floor(self, resolution_duration: 'Duration') -> 'Duration':
        """
        Returns the duration rounded down to the input resolution.

        :type resolution_duration: Duration
        :rtype: Duration
        """
        scale = math.floor(self.seconds / resolution_duration.seconds)
        return Duration(scale * resolution_duration.seconds)

    @staticmethod
    def set_comparison_precision(seconds: float) -> None:
        """
        Updates the default DURATION_EPSILON used for comparing durations.
        Default comparison precision is .001 seconds (1 ms).

        :param seconds: precision as seconds or fractions of a second
        :type seconds: float
        """
        # subtract off a small amount to account for floating point error
        Duration.DURATION_EPSILON = seconds - min(seconds / 1000, 1)

    @staticmethod
    def set_output_decimal_precision(precision: int) -> None:
        """
        Updates the default DURATION_DECIMAL_PRECISION used for output strings.

        :type precision: int
        """
        Duration.DURATION_DECIMAL_PRECISION = precision

    @staticmethod
    def get_duration_decimal_precision(override_duration_decimal_precision: Optional[int] = None) -> int:
        """
        Returns the default output decimal precision, or the input value if one
        is given (used by output methods which take an optional precision).

        :type override_duration_decimal_precision: int
        :rtype: int
        """
        if isinstance(override_duration_decimal_precision, int):
            return override_duration_decimal_precision

        return Duration.DURATION_DECIMAL_PRECISION

    @staticmethod
    def __convert_object_to_seconds(duration_of_unknown_type: DurationValue) -> float:
        """Converts a timedelta, Duration, number, or Earth/Mars duration string
        to a float number of Earth seconds."""
        if isinstance(duration_of_unknown_type, timedelta):
            return duration_of_unknown_type.total_seconds()

        elif isinstance(duration_of_unknown_type, str):
            scrubbed_string = duration_of_unknown_type.strip()

            if scrubbed_string == '':
                return 0

            if time_globals.DURATION_EXACT_REGEX.match(scrubbed_string):
                return Duration.__earth_dur_string_to_seconds(scrubbed_string)

            elif time_globals.MARS_DURATION_EXACT_REGEX.match(scrubbed_string):
                return Duration.__mars_dur_string_to_seconds(scrubbed_string)

            else:
                raise DurationFormatError('String value passed to Duration constructor must match either '
                                          'the earth or mars duration regex, or be an empty string, but the '
                                          'input value was {}.'.format(str(duration_of_unknown_type)))

        elif isinstance(duration_of_unknown_type, (int, float)):
            return float(duration_of_unknown_type)

        elif isinstance(duration_of_unknown_type, Duration):
            return duration_of_unknown_type.to_seconds()

        elif duration_of_unknown_type is None:
            return 0

        else:
            # last resort: try the string representation of the object
            try:
                return Duration.__convert_object_to_seconds(str(duration_of_unknown_type))
            except (DurationFormatError, TypeError):
                raise DurationFormatError("Value passed to Duration constructor must be a "
                                          "timedelta object, Earth or Mars duration string, "
                                          "or a number of earth seconds. Received: {}".format(
                                              duration_of_unknown_type))

    @staticmethod
    def __mars_dur_string_to_seconds(mars_dur: str) -> float:
        """Converts a Mars duration string to Earth seconds by parsing it as an
        Earth duration and scaling by the Mars time scale."""
        regex_match = time_globals.MARS_DURATION_REGEX.match(mars_dur)

        if regex_match:
            mars_seconds = Duration.__earth_dur_string_to_seconds(mars_dur.replace('M', 'T'))
            return mars_seconds * time_globals.MARS_TIME_SCALE

        else:
            raise DurationFormatError("Mars duration {} as passed to mars_dur_string_to_seconds "
                                      "is not valid".format(mars_dur))

    @staticmethod
    def __earth_dur_string_to_seconds(earth_dur: str) -> float:
        """Converts an Earth duration string ([-][D]THH:MM:SS.fff) to seconds."""
        regex_match = re.search(time_globals.DURATION_REGEX, earth_dur)
        if regex_match:
            days = int(regex_match.group('days')) if regex_match.group('days') else 0
            hours = int(regex_match.group('hours'))
            minutes = int(regex_match.group('minutes'))
            seconds = float(regex_match.group('full_seconds'))  # includes decimal

            total_seconds = days * time_globals.SECONDS_PER_DAY + \
                hours * time_globals.SECONDS_PER_HOUR + \
                minutes * time_globals.SECONDS_PER_MINUTE + \
                seconds

            if regex_match.group('sign'):
                total_seconds = total_seconds * -1

            return float(total_seconds)

        else:
            raise DurationFormatError("Error - malformed Earth duration {} given to "
                                      "earth_dur_string_to_seconds. ".format(earth_dur))
