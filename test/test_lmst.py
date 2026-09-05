"""
Tests for LMST conversions: kernel-based (requires the mission LMST SCLK
kernel), the kernel-free linear LMST model, and LMST rounding.
"""

import pytest

from jpl_time import Duration, Time, TimeConversionError, TimeFormatError

from conftest import requires_kernels

# sol-0 epoch ET of the M2020 dev LMST kernel (m2020_lmst_dev00_v3.tsc)
M2020_DEV_SOL0_ET = 666913419.014


@requires_kernels
class TestKernelLmst:
    def test_to_lmst(self, m2020):
        t = Time('2022-001T00:00:00')
        assert t.to_lmst() == 'Sol-0308M02:59:38.698'
        assert t.to_lmst(0) == 'Sol-0308M02:59:39'
        assert t.to_lmst(1) == 'Sol-0308M02:59:38.7'
        assert t.to_lmst(2) == 'Sol-0308M02:59:38.70'
        assert t.to_lmst(3) == 'Sol-0308M02:59:38.698'

    def test_to_lmst_negative_precision(self, m2020):
        t = Time('2022-001T00:00:00')
        Time.set_output_decimal_precision(-1)
        assert t.to_lmst() == 'Sol-0308M02:59:40'

    def test_from_lmst_decimal_handling(self, m2020):
        # trailing zeros must not change the value (SPICE treats the decimal
        # as an integer tick count, so this needs explicit normalization)
        lmst_str0 = 'Sol-050M00:00:00'
        lmst_str1 = 'Sol-050M00:00:00.1'

        assert Time(lmst_str0).to_utc() == '2021-100T18:41:52.028'
        for i in range(0, 10):
            assert Time(lmst_str0 + '.' + '0' * i).to_utc() == '2021-100T18:41:52.028'

        assert Time(lmst_str1).to_utc() == '2021-100T18:41:52.131'
        for i in range(0, 10):
            assert Time(lmst_str1 + '0' * i).to_utc() == '2021-100T18:41:52.131'

    def test_lmst_string_formats(self, m2020):
        expected = Time('Sol-0150M12:34:56.789')
        for s in ['sol-0150M12:34:56.789', 'SOL-0150M12:34:56.789', 'SOL 0150 12:34:56.789',
                  '150 12:34:56.789', '000150 12:34:56.789', '0150 12:34:56.789']:
            assert Time(s) == expected

    def test_to_lmst_strftime(self, m2020):
        t = Time('2022-001T00:00:00')
        assert t.to_lmst_strftime('Sol-{0:04d}M{1:02d}:{2:02d}:{3:06.3f}') == 'Sol-0308M02:59:38.698'
        assert t.to_lmst_strftime('SOL {0:04d} {1:02d}:{2:02d}:{3:09.6f}') == 'SOL 0308 02:59:38.698040'

    def test_to_lmst_am_pm(self, m2020):
        for s in ['Sol-150M11:55:00', 'Sol-150M00:00:00', 'Sol-150M11:59:59.999', 'Sol-150M05:00:00.123']:
            assert Time(s).to_lmst_am_pm() == 'AM'
        for s in ['Sol-150M23:55:00', 'Sol-150M12:00:00', 'Sol-150M23:59:59.999', 'Sol-150M17:00:00.123']:
            assert Time(s).to_lmst_am_pm() == 'PM'

    def test_to_sols(self, m2020):
        assert Time('2022-001T00:00:00').to_sols() == 308
        assert Time('Sol-050M00:01:00').to_sols() == 50

    def test_fractional_sols(self, m2020):
        assert Time('Sol-050M12:00:00').to_fractional_sols() == 50.5
        assert Time('Sol-100M06:00:00').to_fractional_sols() == 100.25
        assert Time.from_fractional_sols(50.5) == Time('Sol-050M12:00:00')
        assert Time.from_fractional_sols(240 / 24) == Time('Sol-0010M00:00:00')

    def test_before_epoch_raises(self, m2020):
        with pytest.raises(TimeConversionError):
            Time('2020-001T00:00:00').to_lmst()

    def test_get_lmst_epoch(self, m2020):
        assert Time.get_lmst_epoch().to_et() == pytest.approx(M2020_DEV_SOL0_ET, abs=1e-3)

    def test_update_spacecraft(self, m2020):
        t = Time('2021-150T00:00:00')
        assert t.get_spacecraft_id() == -168
        assert t.to_lmst() == 'Sol-0097M21:41:44.318'

    def test_switch_mission(self, msl):
        t = Time('2021-150T00:00:00')
        assert t.to_lmst() == 'Sol-3133M06:51:24.930'
        # regression for an operational MSL issue (msl_time Sol-671M10:00:00)
        assert Time('Sol-671M10:00:00').to_lmst() == 'Sol-0671M10:00:00.000'


@requires_kernels
class TestLinearVsKernelLmst:
    def test_linear_matches_kernel(self, m2020):
        """The linear model must reproduce the kernel exactly for missions with
        a single-record LMST kernel (all supported missions)."""
        samples = ['2021-150T00:00:00', '2022-001T00:00:00', '2023-200T13:14:15.678']
        kernel_results = [(Time(s).to_lmst(6), Time(s).to_fractional_sols()) for s in samples]
        epoch_et = Time.get_lmst_epoch().to_et()
        sol_100 = Time('Sol-0100M07:08:09.123456').to_et()

        Time.unload_all_kernels()
        import jpl_time._time
        jpl_time._time.LMST_EPOCH_TO_SCID_DICT.clear()
        Time.set_lmst_epoch(Time(epoch_et))

        for s, (lmst6, fsols) in zip(samples, kernel_results):
            assert Time(s).to_lmst(6) == lmst6
            assert Time(s).to_fractional_sols() == pytest.approx(fsols, abs=1e-9)
        assert Time('Sol-0100M07:08:09.123456').to_et() == pytest.approx(sol_100, abs=1e-5)


class TestLinearLmst:
    def test_lmst_without_kernels_raises_by_default(self, no_kernels):
        with pytest.raises(TimeConversionError):
            Time('Sol-0100M00:00:00')

    def test_linear_lmst_round_trip(self, no_kernels):
        Time.set_lmst_epoch('2021-049T20:16:14.822')
        t = Time('Sol-0100M07:08:09.123')
        assert t.to_lmst() == 'Sol-0100M07:08:09.123'
        assert t.to_sols() == 100
        assert Time.get_lmst_epoch().to_utc() == '2021-049T20:16:14.822'

    # sol length tolerances allow for the ET-TAI periodic term drift over a
    # sol (~3e-5 s), since Time subtraction measures elapsed TAI

    def test_linear_lmst_sol_length(self, no_kernels):
        Time.set_lmst_epoch('2021-049T20:16:14.822')
        sol0 = Time('Sol-0000M00:00:00')
        sol1 = Time('Sol-0001M00:00:00')
        assert (sol1 - sol0).to_seconds() == pytest.approx(88775.244, abs=5e-5)

    def test_linear_lmst_custom_rate(self, no_kernels):
        Time.set_lmst_epoch('2021-049T20:16:14.822', mars_time_scale=1.0)
        sol0 = Time('Sol-0000M00:00:00')
        sol1 = Time('Sol-0001M00:00:00')
        assert (sol1 - sol0).to_seconds() == pytest.approx(86400.0, abs=5e-5)

    def test_linear_lmst_before_epoch_raises(self, no_kernels):
        Time.set_lmst_epoch('2021-049T20:16:14.822')
        with pytest.raises(TimeConversionError):
            Time('2021-001T00:00:00').to_lmst()

    def test_linear_lmst_specific_id(self, no_kernels):
        Time.set_lmst_epoch('2021-049T20:16:14.822', lmst_sclk_id=-168900)
        Time.set_lmst_sclk_id(-168900)
        assert Time('Sol-0001M00:00:00').to_lmst(0) == 'Sol-0001M00:00:00'
        # a different id has no configured epoch
        with pytest.raises(TimeConversionError):
            Time('2022-001T00:00:00').to_lmst(lmst_sclk_id=-76900)

    def test_invalid_lmst_string(self, no_kernels):
        Time.set_lmst_epoch('2021-049T20:16:14.822')
        with pytest.raises(TimeFormatError):
            Time.from_lmst('Sol-100M25:00:00')


class TestLmstRounding:
    @pytest.fixture(autouse=True)
    def linear_lmst(self, no_kernels):
        # LMST rounding only needs some LMST configuration; use the linear model
        Time.set_lmst_epoch('2021-049T20:16:14.822')
        yield

    def test_round_lmst(self):
        lmst = Time('Sol-1234M12:34:56.123')
        assert lmst.round_lmst(Duration('1M00:00:00')) == Time('Sol-1235M00:00:00')
        assert lmst.round_lmst(Duration('M01:00:00')) == Time('Sol-1234M13:00:00')
        assert lmst.round_lmst(Duration('M00:01:00')) == Time('Sol-1234M12:35:00')
        assert lmst.round_lmst(Duration('M00:00:01')) == Time('Sol-1234M12:34:56')

    def test_ceil_lmst(self):
        lmst = Time('Sol-1234M12:34:56.123')
        assert lmst.ceil_lmst(Duration('1M00:00:00')) == Time('Sol-1235M00:00:00')
        assert lmst.ceil_lmst(Duration('M01:00:00')) == Time('Sol-1234M13:00:00')
        assert lmst.ceil_lmst(Duration('M00:01:00')) == Time('Sol-1234M12:35:00')
        assert lmst.ceil_lmst(Duration('M00:00:01')) == Time('Sol-1234M12:34:57')

    def test_floor_lmst(self):
        lmst = Time('Sol-1234M12:34:56.789123')
        assert lmst.floor_lmst(Duration('1M00:00:00')) == Time('Sol-1234M00:00:00')
        assert lmst.floor_lmst(Duration('M01:00:00')) == Time('Sol-1234M12:00:00')
        assert lmst.floor_lmst(Duration('M00:01:00')) == Time('Sol-1234M12:34:00')
        assert lmst.floor_lmst(Duration('M00:00:01')) == Time('Sol-1234M12:34:56')
