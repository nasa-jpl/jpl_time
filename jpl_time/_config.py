"""
Mission configuration helpers: loading CHRONOS config files and downloading /
checking NAIF kernels.
"""

from typing import List, Optional, Union

from jpl_time._exceptions import KernelError
from jpl_time._time import Time
from jpl_time.jpl_time_utilities import chronos_input_parsing, fetch_latest_kernels


def load_chronos_config(chronos_config_path: Optional[str] = None) -> None:
    """
    Parses a chronos config file to find and load all kernels, and sets the
    spacecraft and LMST SCLK ids. If no path is given, looks for config files
    through the CHRONOS_SETUP environment variables.

    :param chronos_config_path: path to chronos config file
    :type chronos_config_path: str
    """
    try:
        spacecraft_id, lmst_sclk_id, kernels = \
            chronos_input_parsing.get_spice_inputs_from_chronos_files(chronos_config_path)

    except ValueError as e:
        raise KernelError(e)

    Time.set_spacecraft_id(spacecraft_id)
    Time.set_lmst_sclk_id(lmst_sclk_id)
    Time.load_kernels(list(kernels))


def download_latest_kernels(spacecraft_id: Union[int, str, None] = None, progress_bar: bool = False) -> str:
    """
    Downloads the latest kernels for the input (or currently set) spacecraft id
    based on the latest chronos setup file on NAIF. Only supports missions with
    the NAIF chronos setup infrastructure. Returns the chronos setup path.

    :type spacecraft_id: int
    :type progress_bar: bool
    :rtype: str
    """
    if not Time.get_spacecraft_id() and not spacecraft_id:
        raise KernelError('Error, could not download for latest kernels because spacecraft id has not been provided'
                          'and is not set in Time class.')

    updated_spacecraft_id = spacecraft_id if spacecraft_id else Time.get_spacecraft_id()

    try:
        return fetch_latest_kernels.download_chronos_setup_and_kernels(updated_spacecraft_id, progress_bar)
    except Exception as e:
        raise KernelError(e)


def check_for_latest_kernels(spacecraft_id: Union[int, str, None] = None) -> List[str]:
    """
    Compares the loaded kernels for the input (or currently set) spacecraft id
    to the latest on NAIF. Only supports missions with the NAIF chronos setup
    infrastructure. Returns a list of any missing kernels.

    :type spacecraft_id: int
    :rtype: list
    """
    if not Time.get_spacecraft_id() and not spacecraft_id:
        raise KernelError('Error, could not check for latest kernels because spacecraft id has not been provided'
                          'and is not set in Time class.')

    updated_spacecraft_id = spacecraft_id if spacecraft_id else Time.get_spacecraft_id()

    try:
        return fetch_latest_kernels.check_if_loaded_kernels_are_latest(
            Time.get_all_loaded_kernels(), updated_spacecraft_id)

    except Exception as e:
        raise KernelError(e)
