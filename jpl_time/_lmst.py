"""
LMST (Local Mean Solar Time) helpers.

LMST normally comes from a mission's LMST SCLK kernel via SPICE. This module
also supports a kernel-free "linear" LMST model: LMST SCLK kernels for Mars
surface missions are a single linear segment, so given the sol-0 epoch (and
optionally a non-standard sol rate) LMST can be computed directly. The linear
model is used only when the kernel conversion is unavailable.
"""

import re

from jpl_time._exceptions import TimeConversionError, TimeFormatError
from jpl_time._duration import Duration
from jpl_time.jpl_time_utilities import time_globals

# linear LMST configuration per LMST SCLK id (None = the default/unset id):
# {lmst_sclk_id: (epoch_et, mars_time_scale)}
_LINEAR_EPOCHS = {}

# quantization of the kernel LMST tick field, used to make linear LMST match
# kernel LMST output exactly (kernels use 1e5 ticks per mars second)
_TICKS_PER_SECOND = 100000.0


def set_linear_epoch(lmst_sclk_id, epoch_et, mars_time_scale):
    _LINEAR_EPOCHS[lmst_sclk_id] = (float(epoch_et), float(mars_time_scale))


def get_linear_epoch(lmst_sclk_id):
    """Returns (epoch_et, mars_time_scale) or None if not configured."""
    return _LINEAR_EPOCHS.get(lmst_sclk_id)


def has_linear_epoch(lmst_sclk_id):
    return lmst_sclk_id in _LINEAR_EPOCHS


def clear_linear_epochs():
    _LINEAR_EPOCHS.clear()


def linear_et_to_spice_lmst(et, lmst_sclk_id):
    """ET to a SPICE-style LMST string ('1/sol:hh:mm:ss:ticks') using the
    linear model, matching the format returned by spice.sce2s."""
    epoch_et, mars_time_scale = _LINEAR_EPOCHS[lmst_sclk_id]
    mars_seconds = (et - epoch_et) / mars_time_scale

    if mars_seconds < 0:
        raise TimeConversionError('Error converting ET {} to LMST. Time is before the '
                                  'configured LMST epoch (ET {}).'.format(et, epoch_et))

    # quantize to kernel tick resolution so output matches the kernel path
    total_ticks = int(round(mars_seconds * _TICKS_PER_SECOND))
    seconds, ticks = divmod(total_ticks, int(_TICKS_PER_SECOND))
    sols, remainder = divmod(seconds, time_globals.SECONDS_PER_DAY)
    hours, remainder = divmod(remainder, time_globals.SECONDS_PER_HOUR)
    minutes, seconds = divmod(remainder, time_globals.SECONDS_PER_MINUTE)

    return '1/{:07d}:{:02d}:{:02d}:{:02d}:{:05d}'.format(
        int(sols), int(hours), int(minutes), int(seconds), int(ticks))


def linear_lmst_seconds_to_et(lmst_seconds, lmst_sclk_id):
    """Total mars seconds since sol 0 to ET using the linear model."""
    epoch_et, mars_time_scale = _LINEAR_EPOCHS[lmst_sclk_id]
    return epoch_et + lmst_seconds * mars_time_scale


def lmst_string_to_spice_sclk(lmst_string, lmst_fractional_part):
    """Standard LMST string to the SPICE SCLK form 'sol:hh:mm:ss:ticks'.
    Raises TimeFormatError if the string does not match the LMST format."""
    regex_match = re.match(time_globals.LMST_REGEX, lmst_string)
    if not regex_match:
        raise TimeFormatError('Error parsing LMST string {}. String did not match'
                              ' expected regex'.format(lmst_string))

    if regex_match.group('decimal'):
        decimal = float('0.' + regex_match.group('decimal'))
    else:
        decimal = 0.0

    # SPICE takes the decimal as a number of ticks out of the modulus
    corrected_decimal = int(round(lmst_fractional_part * decimal, 0))

    return '{}:{}:{}:{}:{}'.format(
        regex_match.group('sol'),
        regex_match.group('hours'),
        regex_match.group('minutes'),
        regex_match.group('seconds'),
        str(corrected_decimal),
    )


def lmst_string_to_mars_seconds(lmst_string):
    """Standard LMST string to total mars seconds since sol 0."""
    regex_match = re.match(time_globals.LMST_REGEX, lmst_string)
    if not regex_match:
        raise TimeFormatError('Error parsing LMST string {}. String did not match'
                              ' expected regex'.format(lmst_string))

    seconds = float(regex_match.group('seconds'))
    if regex_match.group('decimal'):
        seconds += float('0.' + regex_match.group('decimal'))

    return (int(regex_match.group('sol')) * time_globals.SECONDS_PER_DAY
            + int(regex_match.group('hours')) * time_globals.SECONDS_PER_HOUR
            + int(regex_match.group('minutes')) * time_globals.SECONDS_PER_MINUTE
            + seconds)


def reformat_spice_lmst(spice_lmst_string, precision):
    """SPICE LMST output ('1/sol:hh:mm:ss:ticks') to the standard
    'Sol-####M##:##:##.###' format at the given precision."""
    regex_match = re.match(time_globals.SPICE_LMST_REGEX_EXACT, spice_lmst_string)
    if not regex_match:
        raise TimeFormatError('Error parsing SPICE LMST string {}. String did not match'
                              ' expected regex'.format(spice_lmst_string))

    # use a Duration for the time of day so rounding to the requested
    # precision (including carry) is handled in one place
    sol_number = int(regex_match.group('sol'))
    mars_dur = Duration('{}:{}:{}.{}'.format(
        regex_match.group('hour'),
        regex_match.group('min'),
        regex_match.group('sec'),
        regex_match.group('subsec')))

    mars_dur_regex_match = re.search(time_globals.DURATION_EXACT_REGEX,
                                     mars_dur.to_string(precision))

    # rounding can carry the time of day into the next sol
    if mars_dur_regex_match.group('days'):
        sol_number += int(mars_dur_regex_match.group('days'))

    return 'Sol-{:04d}M{}'.format(sol_number, mars_dur_regex_match.group('time_of_day'))


def reformat_spice_ltst(lmst_string, ltst_hr, ltst_min, ltst_sec):
    """Adds a sol number to SPICE's LST output (hours, minutes, seconds),
    using the LMST string for the same instant. Assumes LMST is within 12
    hours of LTST."""
    offset = Duration('12:00:00')
    lmst_time_of_day = Duration(time_globals.LMST_REGEX.match(
        lmst_string).group('time_of_day'))
    ltst_time_of_day = Duration('{}:{}:{}'.format(ltst_hr, ltst_min, ltst_sec))

    lmst_sols = int(time_globals.LMST_REGEX.match(lmst_string).group('sol'))

    # LMST TOD = 23:00:00, LTST = 02:00:00 -> LTST sols = LMST sols + 1
    if lmst_time_of_day > ltst_time_of_day + offset:
        ltst_sols = lmst_sols + 1

    # LMST TOD = 05:00:00, LTST = 21:00:00 -> LTST sols = LMST sols - 1
    elif lmst_time_of_day + offset < ltst_time_of_day:
        ltst_sols = lmst_sols - 1

    else:
        ltst_sols = lmst_sols

    return 'Sol-{:04d}T{:02d}:{:02d}:{:02d}'.format(
        ltst_sols, int(ltst_hr), int(ltst_min), int(ltst_sec))
