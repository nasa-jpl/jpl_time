"""
Exception hierarchy for jpl_time. All exceptions derive from JplTimeError,
which derives from ValueError for backward compatibility.
"""

from typing import NoReturn


class JplTimeError(ValueError):
    pass


class DurationError(JplTimeError):
    pass


class DurationFormatError(DurationError):
    pass


class TimeError(JplTimeError):
    pass


class TimeFormatError(TimeError):
    pass


class TimeConversionError(TimeError):
    pass


class EpochRelativeTimeError(TimeError):
    pass


class EpochRelativeTimeFormatError(EpochRelativeTimeError):
    pass


class KernelError(TimeError):
    pass


class KernelMissingError(KernelError):
    pass


def parse_spice_error(spice_error: Exception) -> NoReturn:
    """Re-raises a spiceypy error as the most specific jpl_time exception."""
    if 'MISSINGTIMEINFO' in str(spice_error):
        raise KernelMissingError(spice_error)

    elif 'INVALIDTIMESTRING' in str(spice_error):
        raise TimeFormatError(spice_error)

    else:
        raise TimeConversionError(spice_error)
