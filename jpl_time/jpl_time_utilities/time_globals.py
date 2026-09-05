"""
Constants and compiled regular expressions shared by the time and duration classes.
"""

import re
from datetime import datetime

UTC_REGEX_STRING = \
    r'(?P<year>\d{4})-' \
    r'(?P<doy>\d\d?\d?)T' \
    r'(?P<hours>\d\d?):' \
    r'(?P<minutes>\d\d?):' \
    r'(?P<seconds>\d\d?)\.?' \
    r'(?P<decimal>(\d+))?'

LMST_REGEX_STRING = \
    r'(Sol|sol|SOL)?-?\s*' \
    r'(?P<sol>\d+)' \
    r'(M|\s+)' \
    r'(?P<time_of_day>' \
    r'(?P<hours>[0-1][0-9]|[2][0-3]):' \
    r'(?P<minutes>[0-5][0-9]):' \
    r'(?P<seconds>[0-5][0-9])\.?' \
    r'(?P<decimal>(\d+))?)'

DURATION_REGEX_STRING = \
    r'(?P<sign>-)?' \
    r'(?:(?P<days>\d+)?T|T?)' \
    r'(?P<time_of_day>(?P<hours>\d+):' \
    r'(?P<minutes>\d+):' \
    r'(?P<full_seconds>' \
    r'(?P<seconds>\d+)' \
    r'(?:\.(?P<decimal>\d+))?))'

MARS_DURATION_REGEX_STRING = \
    r'(?P<sign>-)?' \
    r'(?P<sols>\d+)?M' \
    r'(?P<hours>\d+):' \
    r'(?P<minutes>\d+):' \
    r'(?P<seconds>\d+)' \
    r'(?:\.(?P<decimal>\d+))?'

SPICE_LMST_REGEX_STRING = \
    r'\d\/' \
    r'(?P<sol>\d+):' \
    r'(?P<hour>\d+):' \
    r'(?P<min>\d+):' \
    r'(?P<sec>\d+):' \
    r'(?P<subsec>\d+)'

# epoch names must start with a letter so plain time strings never match
EPOCH_RELATIVE_REGEX_STRING = r'(?P<epoch_name>[a-zA-Z]+\w*)\s*(?P<relative_sign>[+-])\s*(?P<offset>' + DURATION_REGEX_STRING + ')'

SCLK_FLOAT_REGEX_STRING = r'(?P<seconds>\d+)\.(?P<subsec>\d+)'
SCLK_REGEX_STRING = r'\d\/(?P<seconds>\d+)(-|\.|:|,|\s)(?P<fraction>\d+)'


UTC_REGEX                   = re.compile(UTC_REGEX_STRING, re.VERBOSE)
UTC_EXACT_REGEX             = re.compile('^' + UTC_REGEX_STRING + '$', re.VERBOSE)

LMST_REGEX                  = re.compile(LMST_REGEX_STRING, re.VERBOSE)
LMST_EXACT_REGEX            = re.compile('^' + LMST_REGEX_STRING + '$', re.VERBOSE)

DURATION_REGEX              = re.compile(DURATION_REGEX_STRING, re.VERBOSE)
DURATION_EXACT_REGEX        = re.compile('^' + DURATION_REGEX_STRING + '$', re.VERBOSE)

MARS_DURATION_REGEX         = re.compile(MARS_DURATION_REGEX_STRING, re.VERBOSE)
MARS_DURATION_EXACT_REGEX   = re.compile('^' + MARS_DURATION_REGEX_STRING + '$', re.VERBOSE)

SPICE_LMST_REGEX            = re.compile(SPICE_LMST_REGEX_STRING, re.VERBOSE)
SPICE_LMST_REGEX_EXACT      = re.compile('^' + SPICE_LMST_REGEX_STRING + '$', re.VERBOSE)

SCLK_REGEX                  = re.compile(SCLK_REGEX_STRING, re.VERBOSE)
SCLK_REGEX_EXACT            = re.compile('^' + SCLK_REGEX_STRING + '$', re.VERBOSE)

SCLK_FLOAT_REGEX            = re.compile(SCLK_FLOAT_REGEX_STRING, re.VERBOSE)
SCLK_FLOAT_REGEX_EXACT      = re.compile('^' + SCLK_FLOAT_REGEX_STRING + '$', re.VERBOSE)

EPOCH_RELATIVE_REGEX        = re.compile(EPOCH_RELATIVE_REGEX_STRING, re.VERBOSE)
EPOCH_RELATIVE_REGEX_EXACT  = re.compile('^' + EPOCH_RELATIVE_REGEX_STRING + '$', re.VERBOSE)

# unix epoch as a datetime, kept for backward compatibility
EPOCH = datetime(1970, 1, 1)

SECONDS_PER_MINUTE      = 60
SECONDS_PER_HOUR        = 60*60
SECONDS_PER_DAY         = 60*60*24
MINUTES_PER_DAY         = 60*24
HOURS_PER_DAY           = 24
MICROSECONDS_PER_SECOND = 1000000
MARS_TIME_SCALE         = 1.02749125170  # seconds per mars second, used for Mars durations
LMST_SOL_SECONDS        = 88775.244      # Earth seconds per sol in mission LMST SCLK kernels
LMST_TIME_SCALE         = LMST_SOL_SECONDS / SECONDS_PER_DAY  # rate used by the linear LMST model
MAX_OUTPUT_LENGTH       = 35  # buffer length for SPICE string outputs

UTC_FMT_TRUNCATED       = '%Y-%jT%H:%M:%S'
UTC_FMT_FULL            = '%Y-%jT%H:%M:%S.%f'

EARTH_NAIF_ID = 399
MARS_NAIF_ID = 499
