"""
Backward-compatibility module: the jpl_time implementation now lives in
focused internal modules (_time, _duration, _leapseconds, _spice, ...), with
the public API re-exported from the jpl_time package. This module preserves
the historical import path (from jpl_time.jpl_time import Time) and the
console script entry point.
"""

from jpl_time import *  # noqa: F401,F403
from jpl_time import __version__, SPICE_IMPORTED  # noqa: F401

if __name__ == '__main__':
    main()  # noqa: F405
