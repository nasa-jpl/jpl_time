"""
The EpochRelativeTime class: times expressed as a named epoch plus a Duration
offset (e.g. 'LANDING+01:30:00'). Inherits from Time so it inter-operates with
absolute times; to_string() preserves the epoch name and offset.

Epochs may themselves be defined relative to other epochs, both through
add_epoch and in epoch CVF files. Removing an epoch also removes any epochs
defined relative to it.
"""

import re
from typing import Dict, Iterable, List, Optional, Tuple, Union, overload

from jpl_time._duration import Duration
from jpl_time._exceptions import EpochRelativeTimeError, EpochRelativeTimeFormatError
from jpl_time._time import Time
from jpl_time.jpl_time_utilities import time_globals

# epoch names must start with a letter so plain time strings never match
EPOCH_RELATIVE_REGEX = time_globals.EPOCH_RELATIVE_REGEX


class EpochRelativeTime(Time):
    """
    Epoch-relative times: a string epoch name plus a Duration offset from that
    epoch, resolved to an absolute time through the class-level epoch dict.
    to_string() outputs the epoch-relative form; all other output methods
    behave like the resolved absolute Time.
    """
    __epochs__: Dict[str, Time] = {}
    # epoch name -> names of epochs defined relative to it
    __parents__: Dict[str, List[str]] = {}

    @classmethod
    def _register_parent_epoch(cls, epoch_name: str, epoch_time: Time) -> None:
        """Records epoch_name as a child of its parent epoch, if the epoch
        value is itself epoch-relative."""
        if isinstance(epoch_time, EpochRelativeTime):
            parent_epoch_name = epoch_time.epoch_name
            if parent_epoch_name in cls.__parents__:
                cls.__parents__[parent_epoch_name].append(epoch_name)
            else:
                cls.__parents__[parent_epoch_name] = [epoch_name]

    @classmethod
    def add_epoch(cls, epoch_name: str, epoch_time: Time) -> None:
        """
        Adds an epoch to the epoch dict, overwriting any existing value.
        The epoch time may itself be an EpochRelativeTime.

        :type epoch_name: str
        :type epoch_time: Time
        """
        cls.__epochs__[epoch_name] = epoch_time
        cls._register_parent_epoch(epoch_name, epoch_time)

    @classmethod
    def set_epochs(cls, new_epochs: Dict[str, Time]) -> None:
        """
        Replaces the epoch dict. Keys are epoch names, values are Time objects.

        :type new_epochs: dict
        """
        cls.__epochs__ = new_epochs
        cls.__parents__ = {}
        for epoch_name, epoch_time in cls.__epochs__.items():
            cls._register_parent_epoch(epoch_name, epoch_time)

    @classmethod
    def add_all_from_epoch_cvf(cls, filepath_cvf: str) -> List[str]:
        """
        Reads an epoch CVF and adds all <epoch_name, time> pairs to the epoch
        dict. Values may be absolute times or epoch-relative times referencing
        epochs defined earlier in the file or already defined.

        :param filepath_cvf: path to the cvf
        :return: list of already-defined epochs that were modified
        """
        epoch_names_and_values = cls._read_epoch_cvf(filepath_cvf)
        modified_epochs = [name for name in epoch_names_and_values if name in cls.__epochs__]

        # add absolute epochs first, then resolve epoch-relative ones in
        # dependency order so the file may list epochs in any order
        pending = {}
        for epoch_name, epoch_value in epoch_names_and_values.items():
            if re.match(EPOCH_RELATIVE_REGEX, epoch_value.strip()):
                pending[epoch_name] = epoch_value
            else:
                cls.add_epoch(epoch_name, Time(epoch_value))

        while pending:
            resolvable = [name for name, value in pending.items()
                          if re.match(EPOCH_RELATIVE_REGEX, value.strip()).group('epoch_name') in cls.__epochs__]
            if not resolvable:
                raise EpochRelativeTimeError(
                    'Could not resolve epoch-relative epochs {} from {}. Their referenced '
                    'epochs are undefined or form a cycle.'.format(sorted(pending), filepath_cvf))
            for epoch_name in resolvable:
                cls.add_epoch(epoch_name, EpochRelativeTime(pending.pop(epoch_name)))

        return modified_epochs

    @classmethod
    def _read_epoch_cvf(cls, epoch_file_name: str) -> Dict[str, str]:
        """
        Parses an epoch CVF into a dict of epoch names to time strings.

        :param epoch_file_name: path to the cvf
        :rtype: dict
        """
        epoch_dict = {}
        epoch_name = None
        reached_key = False

        # throws IOError if unable to read
        with open(epoch_file_name, 'r') as cvf_file_object:
            for line in cvf_file_object:
                modified_line = line.strip()
                if modified_line:
                    if modified_line[0] == '/':
                        reached_key = True
                        epoch_name = modified_line[1:].strip()
                    elif modified_line[:7] == '"const"':
                        if reached_key:
                            epoch_value = modified_line[7:].strip()
                            epoch_dict[epoch_name] = epoch_value
                            reached_key = False
                        else:
                            raise IOError("Input CVF is not formatted correctly.\nEpoch name must be prefaced by / with"
                                          " a following line containing the epoch ISOD value prefaced by \"const\"")

        # epoch-relative values must reference an epoch in the file (in any
        # order) or one that is already defined; raises if not
        for epoch_value in epoch_dict.values():
            if re.match(EPOCH_RELATIVE_REGEX, epoch_value):
                EpochRelativeTime.parse_epoch_relative_string(
                    epoch_value, epoch_dict.keys() | EpochRelativeTime.__epochs__.keys())

        return epoch_dict

    @classmethod
    def write_epoch_cvf(cls, epoch_file_name: str, epoch_names_to_write_out: Optional[Iterable[str]] = None, header_in: Optional[str] = None, sort_by_time: bool = True) -> None:
        """
        Writes an epoch CVF with the given epochs, header and sort order.

        :param epoch_file_name: output filename
        :param epoch_names_to_write_out: epoch names to write (default: all)
        :param header_in: header string ending with a newline (default provided)
        :param sort_by_time: sort by time if true, by name if false
        """
        with open(epoch_file_name, 'w') as cvf_file_object:
            output_string = cls._get_epoch_cvf_string(epoch_names_to_write_out, header_in, sort_by_time)
            cvf_file_object.write(output_string)

    @classmethod
    def _get_epoch_cvf_string(cls, epoch_names_to_write_out: Optional[Iterable[str]] = None, header_in: Optional[str] = None, sort_by_time: bool = True) -> str:
        """
        Same parameters as write_epoch_cvf minus epoch_file_name, separated for
        ease of unit testing.
        """
        header = header_in if header_in is not None else 'DATA_SET_ID = CONTEXT_VARIABLE_FILE;\n'

        resolved_out_epochs = epoch_names_to_write_out if epoch_names_to_write_out is not None else cls.get_epochs().keys()
        epoch_dict_to_write_out = {out_epoch: cls.__epochs__[out_epoch] for out_epoch in resolved_out_epochs}

        if sort_by_time:
            epoch_items = sorted(epoch_dict_to_write_out.items(), key=lambda x: x[1])
        else:
            epoch_items = sorted(epoch_dict_to_write_out.items(), key=lambda x: x[0])

        output_lines = [
            'CCSD3ZF0000100000001NJPL3KS0L015$$MARK$$;\n',
            header,
            'CCSD3RE00000$$MARK$$NJPL3IF0M02300000001;\n',
            '$$EOH\n\n',
        ]

        for epoch_name, epoch_value in epoch_items:
            output_lines.append('/' + epoch_name + '\n')
            # epoch-relative epochs are written in their relative form so the
            # relationship survives a write/read round trip
            if isinstance(epoch_value, EpochRelativeTime):
                output_lines.append('"const" ' + epoch_value.to_string(6) + '\n')
            else:
                output_lines.append('"const" ' + epoch_value.to_utc(6) + '\n')
            output_lines.append('\n')

        output_lines.append('$$EOF\n\n')
        return ''.join(output_lines)

    @classmethod
    def remove_epoch(cls, epoch_name: str) -> None:
        """
        Removes an epoch from the dict of epochs, along with any epochs
        defined relative to it.

        :type epoch_name: str
        """
        # pop the children first so a (malformed) parent cycle cannot recurse forever
        for child in cls.__parents__.pop(epoch_name, []):
            cls.remove_epoch(child)
        cls.__epochs__.pop(epoch_name, None)

    @classmethod
    def is_epoch_defined(cls, epoch_name: str) -> bool:
        """
        Returns whether the epoch name is in the dict of epochs.

        :type epoch_name: str
        :rtype: bool
        """
        return epoch_name in cls.__epochs__

    @classmethod
    def get_epochs(cls) -> Dict[str, Time]:
        """
        Returns the dict of epoch name to Time object.

        :rtype: dict
        """
        return cls.__epochs__

    def __init__(self, *args: Union[str, Duration]) -> None:
        """Takes either an epoch-relative string ('EPOCH+01:00:00') or an
        epoch name and Duration offset."""
        if len(args) < 2:
            self.epoch_name, self.offset = EpochRelativeTime.parse_epoch_relative_string(
                args[0], EpochRelativeTime.__epochs__.keys())
        else:
            self.epoch_name = args[0]
            self.offset = args[1]
        # sets self.et and self.tai from the resolved absolute time
        super().__init__(time_of_unknown_type=EpochRelativeTime.__epochs__[self.epoch_name] + self.offset)

    def __repr__(self) -> str:
        return self.to_string()

    def __add__(self, duration: Duration) -> 'EpochRelativeTime':
        return EpochRelativeTime(self.epoch_name, self.offset + duration)

    @overload
    def __sub__(self, duration_or_time: Time) -> Duration: ...

    @overload
    def __sub__(self, duration_or_time: Duration) -> 'EpochRelativeTime': ...

    def __sub__(self, duration_or_time: Union[Time, Duration]) -> Union['EpochRelativeTime', Time, Duration]:
        if isinstance(duration_or_time, Duration):
            return EpochRelativeTime(self.epoch_name, self.offset - duration_or_time)
        else:
            return super().__sub__(duration_or_time)

    def to_string(self, precision: Optional[int] = None, format_type: str = '') -> str:
        """
        Returns the epoch-relative string, e.g. 'LANDING+01:00:00.000'.

        :param precision: precision for the duration portion of the string
        :type precision: int
        :param format_type: unused; present to match the Time to_string signature
        :type format_type: str
        :rtype: str
        """
        sign = '+' if self.offset >= Duration(0) else '-'
        return self.epoch_name + sign + self.offset.abs().to_string(Duration.get_duration_decimal_precision(precision))

    @classmethod
    def parse_epoch_relative_string(cls, time_string: str,
                                    known_epochs: Iterable[str]) -> Tuple[str, Duration]:
        """
        Parses 'EPOCH+offset' into an epoch name and signed Duration. Raises
        EpochRelativeTimeError if the epoch name is not in known_epochs.

        :type time_string: str
        :param known_epochs: epoch names the string may reference
        :rtype: tuple
        """
        regex_match = re.match(EPOCH_RELATIVE_REGEX, time_string.strip())
        if regex_match:
            epoch_name = regex_match.group('epoch_name')
            sign = regex_match.group('relative_sign')
            offset = Duration(regex_match.group('offset'))

            if epoch_name not in known_epochs:
                raise EpochRelativeTimeError('Could not create epoch-relative time ' + time_string + ' since epoch ' + epoch_name
                                             + ' was not found in list of defined epochs: ' + ','.join(known_epochs))

            coefficient = -1 if (sign == '-') else 1
            return epoch_name, offset * coefficient

        else:
            raise EpochRelativeTimeFormatError('Error parsing epoch-relative time string {}. String did not match'
                                               ' expected regex'.format(time_string))
