"""
All spiceypy interactions: kernel management and the SPICE calls backing
kernel-dependent conversions (SCLK, OWLT, LTST, kernel-based LMST).

Whenever the set of loaded kernels changes, the pure-Python leap second table
in _leapseconds is re-synced: the most recently loaded leapseconds kernel wins,
and with none loaded the built-in default table is used.
"""

import os

import spiceypy as spice

from jpl_time import _leapseconds
from jpl_time._exceptions import (KernelError, KernelMissingError, TimeConversionError,
                                  parse_spice_error)

# SCLK fractional parts looked up from kernels, cached per spacecraft id
SCLK_FRACTIONAL_PART_TO_SCID_DICT = {}


def _sync_leap_second_table():
    """Points the pure-Python leap second table at the last loaded LSK kernel,
    or the built-in default if none is loaded."""
    lsk = None
    for kernel in get_all_loaded_kernels('TEXT'):
        if _leapseconds.looks_like_lsk(kernel):
            lsk = kernel

    if lsk is None:
        _leapseconds.reset_table()
    else:
        try:
            _leapseconds.load_lsk_file(lsk)
        except (_leapseconds.LeapSecondParseError, IOError, OSError):
            _leapseconds.reset_table()


def load_kernel(kernel):
    """
    Loads an individual spice kernel.

    :param kernel: path to a SPICE kernel
    :type kernel: str
    """
    if isinstance(kernel, str):
        try:
            spice.furnsh(kernel)
        except spice.stypes.SpiceyError as e:
            raise KernelError(e)

        _sync_leap_second_table()

    else:
        raise KernelError('Error, expected input kernel {} to be a string.'.format(kernel))


def load_kernels(kernel_list):
    """
    Loads a list of kernels.

    :param kernel_list: paths to SPICE kernels
    :type kernel_list: list
    """
    if isinstance(kernel_list, (list, set)):
        for kernel in kernel_list:
            try:
                spice.furnsh(kernel)
            except spice.stypes.SpiceyError as e:
                raise KernelError(e)

        _sync_leap_second_table()

    else:
        raise KernelError('Error, expected input kernel list {} to be a list.'.format(kernel_list))


def reload_kernels(kernel_list):
    """
    Unloads all currently loaded kernels and loads the input kernel list.

    :param kernel_list: paths to SPICE kernels
    :type kernel_list: list
    """
    if isinstance(kernel_list, (list, set)):
        try:
            spice.kclear()
        except spice.stypes.SpiceyError as e:
            raise KernelError(e)

        SCLK_FRACTIONAL_PART_TO_SCID_DICT.clear()

        for kernel in kernel_list:
            try:
                spice.furnsh(kernel)
            except spice.stypes.SpiceyError as e:
                raise KernelError(e)

        _sync_leap_second_table()

    else:
        raise KernelError('Error, expected input kernel list {} to be a list.'.format(kernel_list))


def unload_kernel(kernel, unload_basename=True, error_if_not_found=False):
    """
    Unloads a single kernel by full path, or by file basename if unload_basename
    is set.

    :param kernel: path or filename of the kernel
    :type kernel: str
    :param unload_basename: also match loaded kernels by file basename
    :type unload_basename: bool
    :param error_if_not_found: raise KernelMissingError if the kernel is not loaded
    :type error_if_not_found: bool
    """
    if isinstance(kernel, str):
        unloaded_kernel = False
        loaded_kernel_list = get_all_loaded_kernels()

        if kernel in loaded_kernel_list:
            try:
                spice.unload(kernel)
                unloaded_kernel = True
            except spice.stypes.SpiceyError as e:
                raise KernelError(e)

        elif unload_basename:
            for loaded_kernel in loaded_kernel_list:
                if kernel == os.path.basename(loaded_kernel):
                    try:
                        spice.unload(loaded_kernel)
                        unloaded_kernel = True
                    except spice.stypes.SpiceyError as e:
                        raise KernelError(e)

        if unloaded_kernel:
            _sync_leap_second_table()

        if error_if_not_found and not unloaded_kernel:
            raise KernelMissingError('Error unloading kernel {}. Kernel was not in '
                                     'list of loaded kernels {}.'.format(kernel, loaded_kernel_list))

    else:
        raise KernelError('Error, expected input kernel {} to be a string.'.format(kernel))


def unload_kernels(kernel_list, unload_basename=True, error_if_not_found=False):
    """
    Unloads a list of kernels. See unload_kernel.

    :type kernel_list: list
    :type unload_basename: bool
    :type error_if_not_found: bool
    """
    if isinstance(kernel_list, (list, set)):
        for kernel in kernel_list:
            unload_kernel(kernel, unload_basename, error_if_not_found)

    else:
        raise KernelError('Error, expected input list of kernels {} to be a list.'.format(kernel_list))


def unload_all_kernels(type='ALL'):
    """
    Unloads all spice kernels of the input type. Default is ALL.

    :param type: kernel type: ALL, SPK, CK, PCK, EK, TEXT, or META
    :type type: str
    """
    if type.upper() == 'ALL':
        try:
            spice.kclear()
        except spice.stypes.SpiceyError as e:
            raise KernelError(e)

        SCLK_FRACTIONAL_PART_TO_SCID_DICT.clear()
        _sync_leap_second_table()

    elif type.upper() in ['SPK', 'CK', 'PCK', 'EK', 'TEXT', 'META']:
        unload_kernels(get_all_loaded_kernels(type.upper()))

    else:
        raise KernelError('Error, input kernel type {} was not in allowed list of types.'.format(type))


def get_all_loaded_kernels(type='ALL'):
    """
    Returns a list of all currently loaded kernels of the input type.

    :rtype: list
    """
    return [k['kernel'] for k in get_all_loaded_kernels_with_types(type)]


def get_all_loaded_kernels_with_types(type='ALL'):
    """
    Returns a list of dicts with the path and type of each loaded kernel.

    :rtype: list
    """
    kernels_and_types = []
    try:
        num_kernels = spice.ktotal(type)
    except spice.stypes.SpiceyError as e:
        raise KernelError(e)

    for i in range(0, num_kernels):
        try:
            kernel, kernel_type, _, _ = spice.kdata(i, type)
            kernels_and_types.append({'kernel': kernel, 'type': kernel_type})
        except spice.stypes.SpiceyError as e:
            raise KernelError(e)

    return kernels_and_types


# --- SPICE-backed conversions -------------------------------------------------

def et_to_sclk_string(sclk_id, et):
    """ET to a SCLK string via the loaded SCLK kernel for the given id."""
    try:
        return spice.sce2s(sclk_id, et, 256)
    except spice.stypes.SpiceyError as e:
        parse_spice_error(e)


def sclk_string_to_et(sclk_id, sclk_string):
    """SCLK string to ET via the loaded SCLK kernel for the given id."""
    try:
        return spice.scs2e(sclk_id, sclk_string)
    except spice.stypes.SpiceyError as e:
        parse_spice_error(e)


def get_sclk_fractional_part(spacecraft_id):
    """Number of sub-second ticks of the spacecraft clock, from the SCLK kernel."""
    if spacecraft_id in SCLK_FRACTIONAL_PART_TO_SCID_DICT:
        return SCLK_FRACTIONAL_PART_TO_SCID_DICT[spacecraft_id]

    try:
        # moduli[0] is the max seconds the clock counts, moduli[1] the sub-second ticks
        moduli = spice.gdpool('SCLK01_MODULI_' + str(abs(spacecraft_id)), 0, 2)
        sclk_fractional_part = moduli[1]
        SCLK_FRACTIONAL_PART_TO_SCID_DICT[spacecraft_id] = sclk_fractional_part
        return sclk_fractional_part

    except spice.stypes.SpiceyError as e:
        raise TimeConversionError(e)


def owlt_seconds(et, target_id, direction, observer_id):
    """One way light time in seconds between two bodies at the given ET."""
    try:
        return spice.ltime(et, target_id, direction, observer_id)[1]
    except spice.stypes.SpiceyError as e:
        parse_spice_error(e)


def mars_longitude(et, spacecraft_id, mars_naif_id):
    """Planetocentric longitude (radians) of the spacecraft on Mars at the given ET."""
    try:
        position_vector, _ = spice.spkezp(spacecraft_id, et, 'IAU_MARS', 'NONE', mars_naif_id)
        _, longitude_rad, _ = spice.reclat(position_vector)
        return longitude_rad
    except spice.stypes.SpiceyError as e:
        parse_spice_error(e)


def local_solar_time(et, mars_naif_id, longitude_rad, max_length):
    """SPICE local true solar time components (hour, minute, second)."""
    try:
        ltst_hr, ltst_min, ltst_sec, _, _ = spice.et2lst(
            et, mars_naif_id, longitude_rad, 'PLANETOCENTRIC', max_length, max_length)
        return ltst_hr, ltst_min, ltst_sec
    except spice.stypes.SpiceyError as e:
        parse_spice_error(e)


def try_str2et(time_string):
    """Fallback parser for exotic formats not covered by the pure-Python
    grammar; requires a leapseconds kernel to be loaded in SPICE."""
    try:
        return spice.str2et(time_string)
    except spice.stypes.SpiceyError as e:
        parse_spice_error(e)
