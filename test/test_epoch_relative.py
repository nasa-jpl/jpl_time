"""
Tests for the EpochRelativeTime class. None of these need SPICE kernels.
"""

import os

import pytest

from jpl_time import (Duration, EpochRelativeTime, EpochRelativeTimeError,
                      EpochRelativeTimeFormatError, Time)

CVF_FILE = os.path.join(os.path.dirname(__file__), 'inputs/cvf/dc075a_tf.r4.cvf')
RELATIVE_CVF_FILE = os.path.join(os.path.dirname(__file__), 'inputs/cvf/yx302_SCI.r0.cvf')


@pytest.fixture(autouse=True)
def clear_epochs():
    EpochRelativeTime.set_epochs({})
    yield
    EpochRelativeTime.set_epochs({})


class TestEpochRelativeTimes:
    def test_basic_usage(self, no_kernels):
        t0 = Time('2000-001T00:00:00')
        EpochRelativeTime.add_epoch('a', t0)
        t1 = EpochRelativeTime('a+00:05:00')
        d = Duration('00:10:00')

        t2 = t1 - d
        t3 = d + t1
        d2 = t1 - t0

        assert 'a+00:05:00' == t1.to_string(0)
        assert '2000-001T00:05:00' == t1.to_utc(0)
        assert 'a-00:05:00' == t2.to_string(0)
        assert '1999-365T23:55:00' == t2.to_utc(0)
        assert '00:05:00' == d2.to_string(0)
        assert 'a+00:15:00' == t3.to_string(0)
        assert 'a+00:15:00.000' == str(t3)

        assert t1.to_et() == pytest.approx(-42835.81608708757, abs=2e-6)

    def test_sorting_with_absolute_times(self, no_kernels):
        t0 = Time('2000-001T00:00:00')
        EpochRelativeTime.add_epoch('a', t0)
        times = [t0, EpochRelativeTime('a+00:05:00'), EpochRelativeTime('a-00:05:00')]
        sorted_times = sorted(times)
        assert 'a-00:05:00,2000-001T00:00:00,a+00:05:00' == \
            ','.join([time.to_string(0) for time in sorted_times])

    def test_name_offset_constructor(self, no_kernels):
        EpochRelativeTime.add_epoch('landing', Time('2021-050T00:00:00'))
        t = EpochRelativeTime('landing', Duration('1T00:00:00'))
        assert t.to_string() == 'landing+1T00:00:00.000'
        assert t == Time('2021-051T00:00:00')

    def test_undefined_epoch(self, no_kernels):
        with pytest.raises(EpochRelativeTimeError):
            EpochRelativeTime('nope+00:05:00')

    def test_bad_format(self, no_kernels):
        EpochRelativeTime.add_epoch('a', Time('2000-001T00:00:00'))
        with pytest.raises(EpochRelativeTimeFormatError):
            EpochRelativeTime('a~00:05:00')

    def test_epoch_management(self, no_kernels):
        EpochRelativeTime.add_epoch('a', Time('2000-001T00:00:00'))
        assert EpochRelativeTime.is_epoch_defined('a')
        assert not EpochRelativeTime.is_epoch_defined('b')

        EpochRelativeTime.remove_epoch('a')
        assert not EpochRelativeTime.is_epoch_defined('a')
        # removing a missing epoch does not raise
        EpochRelativeTime.remove_epoch('a')

        EpochRelativeTime.set_epochs({'x': Time('2020-001T00:00:00')})
        assert list(EpochRelativeTime.get_epochs().keys()) == ['x']


class TestEpochCvf:
    def test_get_epoch_cvf_string(self, no_kernels):
        EpochRelativeTime.add_epoch('test', Time('2000-001T12:00:00'))
        EpochRelativeTime.add_epoch('hello_there', Time('2020-001T00:00:00'))
        EpochRelativeTime.add_epoch('third', Time('2022-001T00:00:00'))
        EpochRelativeTime.add_epoch('gps_test', Time('2021-001T00:00:00'))

        cvf_string = EpochRelativeTime._get_epoch_cvf_string(['test', 'hello_there', 'gps_test'])
        assert '/hello_there\n"const" 2020-001T00:00:00' in cvf_string
        assert '/gps_test\n"const" 2021-001T00:00:00' in cvf_string
        assert cvf_string.index('test') < cvf_string.index('gps_test')

        cvf_string = EpochRelativeTime._get_epoch_cvf_string(header_in='MPST\n', sort_by_time=False)
        assert '/third\n' in cvf_string
        assert 'MPST\n' in cvf_string
        assert cvf_string.index('gps_test') < cvf_string.index('test')

    def test_add_all_from_epoch_cvf(self, no_kernels):
        EpochRelativeTime.add_all_from_epoch_cvf(CVF_FILE)
        assert Time('2014-231T02:44:00') == Time(EpochRelativeTime('CRU_seqbound_001', Duration(0)))
        assert Time('2014-240T18:00:11') == Time(EpochRelativeTime('CRU_tv_003', Duration(0)))
        assert Time('2014-258T10:38:04') == Time(EpochRelativeTime('CRU_comm_002', Duration(0)))
        assert Time('2014-300T08:00:00') == Time(EpochRelativeTime('CRU_coast_004', Duration(0)))

    def test_write_and_read_cvf_round_trip(self, no_kernels, tmp_path):
        EpochRelativeTime.add_epoch('one', Time('2020-001T00:00:00'))
        EpochRelativeTime.add_epoch('two', Time('2021-001T00:00:00'))
        cvf_path = str(tmp_path / 'epochs.cvf')
        EpochRelativeTime.write_epoch_cvf(cvf_path)

        EpochRelativeTime.set_epochs({})
        modified = EpochRelativeTime.add_all_from_epoch_cvf(cvf_path)
        assert modified == []
        assert EpochRelativeTime('one+00:00:00') == Time('2020-001T00:00:00')
        assert EpochRelativeTime('two+00:00:00') == Time('2021-001T00:00:00')


class TestEpochRelativeEpochs:
    """Epochs defined relative to other epochs (originally nasa-jpl/jpl_time#1)."""

    def test_add_relative_epoch(self, no_kernels):
        EpochRelativeTime.add_epoch('base', Time('2020-001T00:00:00'))
        EpochRelativeTime.add_epoch('derived', EpochRelativeTime('base+07:42:00'))
        assert Time(EpochRelativeTime('derived', Duration(0))) == Time('2020-001T07:42:00')

    def test_relative_epoch_written_in_relative_form(self, no_kernels):
        EpochRelativeTime.add_epoch('third', Time('2022-001T00:00:00'))
        EpochRelativeTime.add_epoch('relative', EpochRelativeTime('third+07:42:00'))

        cvf_string = EpochRelativeTime._get_epoch_cvf_string(['third', 'relative'])
        assert '/relative\n"const" third+07:42:00' in cvf_string

    def test_add_all_from_epoch_cvf_with_relative_epochs(self, no_kernels):
        EpochRelativeTime.add_all_from_epoch_cvf(RELATIVE_CVF_FILE)

        assert Time('2029-349T11:45:00') == Time(EpochRelativeTime('PB1_DLTERM_096', Duration(0)))
        assert Time('2029-349T10:53:25') == Time(EpochRelativeTime('SPTG_NADIR_TURN', Duration(0)))
        assert Time('2029-349T10:55:25') == Time(EpochRelativeTime('IMGA_POWER_ON', Duration(0)))
        assert Time('2029-349T14:45:00') == Time(EpochRelativeTime('IMGA_CADENCE2_START', Duration(0)))

    def test_remove_epoch_removes_relative_epochs(self, no_kernels):
        EpochRelativeTime.add_all_from_epoch_cvf(RELATIVE_CVF_FILE)

        EpochRelativeTime.remove_epoch('PB1_DLTERM_096')
        for name in ['PB1_DLTERM_096', 'SPTG_NADIR_TURN', 'IMGA_POWER_ON', 'IMGA_CADENCE2_START']:
            assert name not in EpochRelativeTime.get_epochs()
        # unrelated epochs survive
        assert 'ORBIT_B_START' in EpochRelativeTime.get_epochs()

    def test_remove_epoch_is_recursive_through_chains(self, no_kernels):
        EpochRelativeTime.add_epoch('base', Time('2020-001T00:00:00'))
        EpochRelativeTime.add_epoch('child1', EpochRelativeTime('base+01:00:00'))
        EpochRelativeTime.add_epoch('child2', EpochRelativeTime('base+02:00:00'))
        EpochRelativeTime.add_epoch('grandchild', EpochRelativeTime('child1+01:00:00'))

        EpochRelativeTime.remove_epoch('base')
        assert EpochRelativeTime.get_epochs() == {}

    def test_unresolvable_relative_epoch_in_cvf_raises(self, no_kernels, tmp_path):
        bad_cvf = tmp_path / 'bad.cvf'
        bad_cvf.write_text('$$EOH\n\n/orphan\n"const" no_such_epoch+01:00:00\n\n$$EOF\n')
        with pytest.raises(EpochRelativeTimeError):
            EpochRelativeTime.add_all_from_epoch_cvf(str(bad_cvf))

    def test_cvf_round_trip_preserves_relativity(self, no_kernels, tmp_path):
        EpochRelativeTime.add_epoch('base', Time('2020-001T00:00:00'))
        EpochRelativeTime.add_epoch('derived', EpochRelativeTime('base-00:30:00'))
        cvf_path = str(tmp_path / 'epochs.cvf')
        EpochRelativeTime.write_epoch_cvf(cvf_path)

        EpochRelativeTime.set_epochs({})
        EpochRelativeTime.add_all_from_epoch_cvf(cvf_path)

        # updating the base epoch moves the derived epoch with it
        assert isinstance(EpochRelativeTime.get_epochs()['derived'], EpochRelativeTime)
        EpochRelativeTime.add_epoch('base', Time('2021-001T00:00:00'))
        assert Time(EpochRelativeTime('derived+00:30:00')) == Time('2021-001T00:00:00')

    def test_set_epochs_resets_parents(self, no_kernels):
        EpochRelativeTime.add_epoch('base', Time('2020-001T00:00:00'))
        EpochRelativeTime.add_epoch('child', EpochRelativeTime('base+01:00:00'))

        EpochRelativeTime.set_epochs({'other': Time('2021-001T00:00:00')})
        # the old parent relationship is gone: removing a re-added 'base'
        # must not try to remove 'child'
        EpochRelativeTime.add_epoch('base', Time('2022-001T00:00:00'))
        EpochRelativeTime.remove_epoch('base')
        assert 'other' in EpochRelativeTime.get_epochs()

    def test_epoch_names_must_start_with_letter(self, no_kernels):
        EpochRelativeTime.add_epoch('a1', Time('2020-001T00:00:00'))
        assert Time(EpochRelativeTime('a1+00:00:01')) == Time('2020-001T00:00:01')
        with pytest.raises(EpochRelativeTimeFormatError):
            EpochRelativeTime('1a+00:00:01')
