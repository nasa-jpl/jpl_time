"""
Tests for the CLI conversion helpers and the command line entry point.
"""

import pytest

from jpl_time import (ALLOWED_INPUT_TYPES, ALLOWED_OUTPUT_TYPES, JplTimeError, Time,
                      convert_jpl_time, convert_to_all_formats, create_jpl_time_object,
                      output_jpl_time_in_format)
from jpl_time._cli import main

from conftest import requires_kernels


class TestConversionHelpers:
    def test_create_time_object_utc_types(self, no_kernels):
        for input_type in ['scet', 'utc', 'isoc']:
            t = create_jpl_time_object('2022-001T00:00:00', input_type)
            assert t == Time('2022-001T00:00:00')

    def test_create_time_object_et(self, no_kernels):
        assert create_jpl_time_object('100.0', 'et').to_et() == 100.0

    def test_create_time_object_timezones(self, no_kernels):
        assert create_jpl_time_object('2022-001T00:00:00', 'pst') == Time('2022-001T08:00:00')
        assert create_jpl_time_object('2022-001T00:00:00', 'pdt') == Time('2022-001T07:00:00')

    def test_create_time_object_gps(self, no_kernels):
        assert create_jpl_time_object('2020-150T00:00:18', 'gps') == Time('2020-150T00:00:00')

    def test_invalid_input_type(self, no_kernels):
        with pytest.raises(JplTimeError):
            create_jpl_time_object('2022-001T00:00:00', 'not_a_type')

    def test_output_formats_spice_free(self, no_kernels):
        t = Time('2022-001T00:00:00')
        assert output_jpl_time_in_format(t, 'utc') == '2022-001T00:00:00.000'
        assert output_jpl_time_in_format(t, 'scet') == '2022-001T00:00:00.000'
        assert output_jpl_time_in_format(t, 'isoc') == '2022-01-01T00:00:00.000'
        assert output_jpl_time_in_format(t, 'et') == repr(t.to_et())
        assert output_jpl_time_in_format(t, 'gps') == t.to_gps()
        assert output_jpl_time_in_format(t, 'pt') == '12/31/2021 16:00:00.000'

    def test_invalid_output_type(self, no_kernels):
        with pytest.raises(JplTimeError):
            output_jpl_time_in_format(Time('2022-001T00:00:00'), 'not_a_type')

    def test_convert_jpl_time(self, no_kernels):
        assert convert_jpl_time('2022-001T00:00:00', 'utc', 'isoc') == '2022-01-01T00:00:00.000'

    def test_convert_to_all_formats_without_kernels(self, no_kernels):
        # kernel-dependent conversions come back as N/A instead of raising
        time_dict = convert_to_all_formats(Time('2022-001T00:00:00'))
        assert set(time_dict.keys()) == set(ALLOWED_OUTPUT_TYPES)
        assert time_dict['utc'] == '2022-001T00:00:00.000'
        assert time_dict['sclk'] == 'N/A'
        assert time_dict['lmst'] == 'N/A'

    @requires_kernels
    def test_convert_to_all_formats_with_kernels(self, m2020):
        time_dict = convert_to_all_formats(Time('2022-001T00:00:00'))
        assert time_dict['sclk'] == '1/0694267269-12059'
        assert time_dict['lmst'] == 'Sol-0308M02:59:38.698'
        assert time_dict['ltst'] == 'Sol-0308T03:32:42'

    def test_allowed_types_unchanged(self):
        # the CLI interface contract: these lists are part of the public API
        assert ALLOWED_INPUT_TYPES == ['scet', 'utc', 'isoc', 'ert', 'ett', 'gps', 'pt', 'pst',
                                       'pdt', 'et', 'sclk', 'sclkd', 'lmst', 'ltst']
        assert ALLOWED_OUTPUT_TYPES == ['scet', 'utc', 'ert', 'ett', 'gps', 'pt', 'pst', 'pdt',
                                        'isoc', 'et', 'sclk', 'sclkd', 'lmst', 'ltst', 'upleg',
                                        'downleg', 'rtlt']


class TestMain:
    def _run_main(self, monkeypatch, capsys, *argv):
        monkeypatch.setattr('sys.argv', ['jpl_time'] + list(argv))
        main()
        return capsys.readouterr().out

    @requires_kernels
    def test_main_single_output(self, m2020, monkeypatch, capsys):
        from conftest import M2020_CHRONOS_FILE
        out = self._run_main(monkeypatch, capsys,
                             '-t', '2022-001T00:00:00', '-o', 'lmst', '-c', M2020_CHRONOS_FILE)
        assert out.strip() == 'Sol-0308M02:59:38.698'

    @requires_kernels
    def test_main_all_outputs(self, m2020, monkeypatch, capsys):
        from conftest import M2020_CHRONOS_FILE
        out = self._run_main(monkeypatch, capsys,
                             '-t', '2022-001T00:00:00', '-c', M2020_CHRONOS_FILE)
        assert '* scet      2022-001T00:00:00.000' in out
        assert 'lmst      Sol-0308M02:59:38.698' in out

    @requires_kernels
    def test_main_add_subtract(self, m2020, monkeypatch, capsys):
        from conftest import M2020_CHRONOS_FILE
        out = self._run_main(monkeypatch, capsys,
                             '-t', '2022-001T00:00:00', '-a', '01:00:00', '-s', '00:30:00',
                             '-o', 'utc', '-c', M2020_CHRONOS_FILE)
        assert out.strip() == '2022-001T00:30:00.000'

    def test_main_requires_time_or_now(self, no_kernels, monkeypatch):
        monkeypatch.setattr('sys.argv', ['jpl_time'])
        with pytest.raises(JplTimeError):
            main()
