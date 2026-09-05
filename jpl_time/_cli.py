"""
The jpl_time command line interface and the CLI-oriented conversion helpers
(create_jpl_time_object, output_jpl_time_in_format, convert_jpl_time,
convert_to_all_formats).
"""

import argparse
import os
import re
import sys
from typing import Dict, List

import jpl_time
from jpl_time._config import (check_for_latest_kernels, download_latest_kernels,
                              load_chronos_config)
from jpl_time._duration import Duration
from jpl_time._exceptions import JplTimeError
from jpl_time._time import Time
from jpl_time.jpl_time_utilities import fetch_latest_kernels, time_globals

ALLOWED_INPUT_TYPES: List[str] = ['scet', 'utc', 'isoc', 'ert', 'ett', 'gps', 'pt', 'pst', 'pdt',
                       'et', 'sclk', 'sclkd', 'lmst', 'ltst']
ALLOWED_OUTPUT_TYPES: List[str] = ['scet', 'utc', 'ert', 'ett', 'gps', 'pt', 'pst', 'pdt', 'isoc',
                        'et', 'sclk', 'sclkd', 'lmst', 'ltst', 'upleg', 'downleg', 'rtlt']


def create_jpl_time_object(input_time: str, input_type: str) -> Time:
    """
    Creates a Time object from the input string based on the specified input
    type. Meant primarily for the CLI; static Time methods are preferred.

    :param input_time: string representation of time
    :type input_time: str
    :param input_type: one of ALLOWED_INPUT_TYPES
    :type input_type: str
    :rtype: Time
    """
    if input_type in ['scet', 'utc', 'isoc', 'lmst']:
        return Time(input_time)

    elif input_type == 'ert':
        return Time.from_ert(input_time)

    elif input_type == 'ett':
        return Time.from_ett(input_time)

    elif input_type == 'gps':
        return Time.from_gps(input_time)

    elif input_type == 'pt':
        return Time.from_pt(input_time)

    elif input_type == 'pst':
        return Time.from_pst(input_time)

    elif input_type == 'pdt':
        return Time.from_pdt(input_time)

    elif input_type == 'et':
        return Time(float(input_time))

    elif input_type == 'sclk':
        return Time.from_sclk(input_time)

    elif input_type == 'sclkd':
        return Time.from_sclkd(float(input_time))

    elif input_type == 'ltst':
        return Time.from_ltst(input_time)

    else:
        raise JplTimeError('Error in convert_jpl_time: input time type {} was not an allowed type.'.format(input_type))


def output_jpl_time_in_format(time_object: Time, output_type: str) -> str:
    """
    Converts a Time object to a string (or float) of the given output type.
    Meant primarily for the CLI.

    :type time_object: Time
    :param output_type: one of ALLOWED_OUTPUT_TYPES
    :type output_type: str
    """
    if output_type == 'scet':
        return time_object.to_scet()

    elif output_type == 'utc':
        return time_object.to_utc()

    elif output_type == 'ert':
        return time_object.to_ert()

    elif output_type == 'ett':
        return time_object.to_ett()

    elif output_type == 'gps':
        return time_object.to_gps()

    elif output_type in ('pt', 'pst', 'pdt'):
        # reformat to month/day/year hh:mm:ss.fff
        tz_string = {'pt': time_object.to_pt, 'pst': time_object.to_pst,
                     'pdt': time_object.to_pdt}[output_type]()
        dt = Time(tz_string).to_datetime()
        return dt.strftime('%m/%d/%Y %H:%M:%S.%f')[0:-3]

    elif output_type == 'isoc':
        return time_object.to_isoc()

    elif output_type == 'et':
        return repr(time_object.to_et())

    elif output_type == 'sclk':
        return time_object.to_sclk()

    elif output_type == 'sclkd':
        return repr(time_object.to_sclkd())

    elif output_type == 'lmst':
        return time_object.to_lmst()

    elif output_type == 'ltst':
        return time_object.to_ltst()

    elif output_type == 'downleg':
        return Time.downleg(time_object).to_string()

    elif output_type == 'upleg':
        return Time.upleg(time_object).to_string()

    elif output_type == 'rtlt':
        return Time.rtlt(time_object).to_string()

    else:
        raise JplTimeError('Error in output_jpl_time_in_format: output time type '
                           '{} was not an allowed type.'.format(output_type))


def convert_jpl_time(input_time: str, input_type: str, output_type: str) -> str:
    """
    Converts a time string from one time type to another.
    Meant primarily for the CLI.

    :type input_time: str
    :param input_type: one of ALLOWED_INPUT_TYPES
    :type input_type: str
    :param output_type: one of ALLOWED_OUTPUT_TYPES
    :type output_type: str
    """
    time_object = create_jpl_time_object(input_time, input_type)
    return output_jpl_time_in_format(time_object, output_type)


def convert_to_all_formats(input_time: Time) -> Dict[str, str]:
    """
    Converts a Time object to all output formats, with 'N/A' for conversions
    that fail (e.g. missing kernels). Meant primarily for the CLI.

    :type input_time: Time
    :rtype: dict
    """
    time_dict = {}
    for output_type in ALLOWED_OUTPUT_TYPES:
        try:
            time_dict[output_type] = output_jpl_time_in_format(input_time, output_type)
        except Exception:
            time_dict[output_type] = 'N/A'

    return time_dict


def _build_parser_and_parse() -> argparse.Namespace:
    """Defines and parses the CLI arguments."""
    parser = argparse.ArgumentParser()
    parser.add_argument('-v', '--version',
                        action='version',
                        version="%s %s" % ('%(prog)s', jpl_time.__version__),
                        help='print version number and exit')

    parser.add_argument('-k', '--kernels',
                        action='store_true',
                        help='print loaded kernels and exit')

    mutually_exclusive_arguments = parser.add_argument_group('Mutually Exclusive Required Arguments')
    mutually_exclusive_arguments.add_argument('-t', '--time',
                                              help='Input time to be converted',
                                              required=False)

    mutually_exclusive_arguments.add_argument('-n', '--now',
                                              action='store_true',
                                              help='Print the current time',
                                              required=False)

    optional_arguments = parser.add_argument_group('Optional Arguments')
    optional_arguments.add_argument('-i', '--inputType',
                                    choices=ALLOWED_INPUT_TYPES,
                                    help='Time type of input time. Will try to figure out automatically'
                                         'if not provided.',
                                    required=False)

    optional_arguments.add_argument('-o', '--outputType',
                                    choices=ALLOWED_OUTPUT_TYPES,
                                    help='Time type for output time. Will print all output types if not '
                                         'provided.',
                                    required=False)

    optional_arguments.add_argument('-a', '--add',
                                    help='Add an earth or mars duration. (Mars duration syntax has M instead '
                                         'of T)',
                                    required=False)

    optional_arguments.add_argument('-s', '--subtract',
                                    help='Subtract an earth or mars duration. (Mars duration syntax has M instead '
                                         'of T)',
                                    required=False)

    optional_arguments.add_argument('-c', '--config',
                                    help='Chronos config file containing paths to kernels and the spacecraft id. '
                                         'If not provided then the script will look at CHRONOS environment '
                                         'variables.',
                                    required=False)

    optional_arguments.add_argument('-f', '--fetch',
                                    help='Download the latest kernels for the input mission. Only missions which '
                                         'support the chronos setup configuration on the NAIF server are currently '
                                         'supported. Kernels will be downloaded into a directory structure in the '
                                         'current directory. This directory can be moved elsewhere if the '
                                         'CHRONOS_SETUP environment variable path is updated to reflect the new location.',
                                    required=False)

    optional_arguments.add_argument('-l', '--latest',
                                    help='Check if the latest kernels are being used. Only missions which '
                                         'support the chronos setup configuration on the NAIF server are currently '
                                         'supported.',
                                    action='store_true',
                                    required=False)

    optional_arguments.add_argument('-d', '--debug',
                                    help='Show full traceback on errors.',
                                    action='store_true',
                                    required=False)

    return parser.parse_args()


def _validate_args(args: argparse.Namespace) -> None:
    """Raises JplTimeError if the CLI arguments are invalid."""
    if args.config:
        if not os.path.isfile(args.config):
            raise JplTimeError('Error: input chronos config file {} does not exist or is not '
                               'a file.'.format(args.config))

    if args.time and args.now:
        raise JplTimeError('Error, -n and -t are mutually exclusive')

    if not args.time and not args.now and not args.kernels and not args.fetch and not args.latest:
        raise JplTimeError('Error, at least one of -t or -n must be provided')

    if args.fetch and args.latest:
        raise JplTimeError('Error, only one of -f and -l can be provided')


def _print_time_dict(time_dict: Dict[str, str], input_type: str) -> None:
    """Prints all output formats of a time, marking the input type with a *."""
    for time_type in ALLOWED_OUTPUT_TYPES:
        print('{}{:10}{}'.format(
            '* ' if input_type == time_type else '  ',
            time_type,
            time_dict[time_type]
        ))


def main() -> None:
    """
    Converts times using the Time class from the command line.
    """
    args = _build_parser_and_parse()
    _validate_args(args)

    if not args.debug:
        sys.tracebacklimit = 0

    if args.fetch:
        chronos_setup_name = download_latest_kernels(args.fetch, True)
        print(
            'Run the following command or add to your .cshrc/.bash_profile to automatically find the kernels:\n'
            'tcsh: setenv CHRONOS_SETUP "{}"\nbash:  export CHRONOS_SETUP="{}"'.format(chronos_setup_name, chronos_setup_name))
        return

    if args.latest:
        missing_kernels = check_for_latest_kernels()
        updated_mission = fetch_latest_kernels.SUPPORTED_MISSIONS[str(Time.get_spacecraft_id())]
        if missing_kernels:
            print('Latest kernels on NAIF server for {} are not being used:'.format(updated_mission.lower()))
            print('    Missing kernels: {}'.format(', '.join(missing_kernels)))
        else:
            print('Kernels are up to date with latest on NAIF server.')
        return

    # get the spice inputs and update spice; if no config can be found the
    # CLI still works for conversions that do not need kernels
    if args.config:
        load_chronos_config(args.config)
    elif not jpl_time.SPICE_IMPORTED:
        try:
            load_chronos_config()
        except JplTimeError:
            pass

    if args.kernels:
        print('Loaded Kernels:')
        for kernel in Time.get_all_loaded_kernels():
            print('    ' + kernel)
        return

    if args.time:
        input_time_string = args.time
    else:
        input_time_string = Time.now().to_utc()

    if args.inputType:
        input_type = args.inputType
    else:
        if re.search(time_globals.LMST_EXACT_REGEX, input_time_string):
            input_type = 'lmst'
        else:
            input_type = 'scet'

    input_time = create_jpl_time_object(input_time_string, input_type)

    if args.add:
        input_time += Duration(args.add)

    if args.subtract:
        input_time -= Duration(args.subtract)

    if args.outputType:
        print(output_jpl_time_in_format(input_time, args.outputType))
    else:
        time_dict = convert_to_all_formats(input_time)
        _print_time_dict(time_dict, input_type)
