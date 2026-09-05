"""
jpl_time: Time and Duration classes for time conversions and math.

Basic operations (UTC parsing/formatting, TAI/GPS/ET conversions, time zone
conversions, time and duration math) work out of the box with a built-in leap
second table. Mission-specific conversions (SCLK, LMST from kernels, LTST,
OWLT/ERT/ETT) require SPICE kernels, loaded directly or through a CHRONOS
config file.

On import, jpl_time attempts to load kernels from the CHRONOS_SETUP
environment variable; if none is found the library still works for all
non-kernel operations.
"""

__version__ = '2.0.0'

from jpl_time._exceptions import (JplTimeError, DurationError, DurationFormatError,
                                  TimeError, TimeFormatError, TimeConversionError,
                                  EpochRelativeTimeError, EpochRelativeTimeFormatError,
                                  KernelError, KernelMissingError, parse_spice_error)
from jpl_time._duration import Duration
from jpl_time._time import (Time, PACIFIC_TIME_ZONE, PST_TIME_ZONE, PDT_TIME_ZONE,
                            ISRO_TIME_ZONE, GPST_EPOCH, ET_EPOCH, DEFAULT_REFERENCE_TIME,
                            SCLK_FRACTIONAL_PART_TO_SCID_DICT, LMST_EPOCH_TO_SCID_DICT)
from jpl_time._epoch_relative import EpochRelativeTime
from jpl_time._config import (load_chronos_config, download_latest_kernels,
                              check_for_latest_kernels)
from jpl_time._cli import (ALLOWED_INPUT_TYPES, ALLOWED_OUTPUT_TYPES,
                           create_jpl_time_object, output_jpl_time_in_format,
                           convert_jpl_time, convert_to_all_formats, main)

# kept importable for backward compatibility (from jpl_time import time_globals)
from jpl_time.jpl_time_utilities import (time_globals, chronos_input_parsing,
                                         fetch_latest_kernels)

__all__ = [
    'Time', 'Duration', 'EpochRelativeTime',
    'JplTimeError', 'DurationError', 'DurationFormatError',
    'TimeError', 'TimeFormatError', 'TimeConversionError',
    'EpochRelativeTimeError', 'EpochRelativeTimeFormatError',
    'KernelError', 'KernelMissingError', 'parse_spice_error',
    'load_chronos_config', 'download_latest_kernels', 'check_for_latest_kernels',
    'create_jpl_time_object', 'output_jpl_time_in_format',
    'convert_jpl_time', 'convert_to_all_formats', 'main',
    'ALLOWED_INPUT_TYPES', 'ALLOWED_OUTPUT_TYPES',
    'PACIFIC_TIME_ZONE', 'PST_TIME_ZONE', 'PDT_TIME_ZONE', 'ISRO_TIME_ZONE',
    'GPST_EPOCH', 'ET_EPOCH', 'DEFAULT_REFERENCE_TIME',
    'SCLK_FRACTIONAL_PART_TO_SCID_DICT', 'LMST_EPOCH_TO_SCID_DICT',
    'SPICE_IMPORTED',
    'time_globals', 'chronos_input_parsing', 'fetch_latest_kernels',
]

# attempt to load kernels from the CHRONOS_SETUP environment variables;
# all non-kernel operations work regardless
try:
    load_chronos_config()
    SPICE_IMPORTED = True
except ValueError:
    SPICE_IMPORTED = False
