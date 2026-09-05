"""
Tests for Time output formats: UTC variants, precision handling, GPS,
time zones, datetime conversions. None of these need SPICE kernels.
"""

from datetime import date, datetime

import pytest

from jpl_time import Time, Duration, GPST_EPOCH


class TestUtcFormats:
    def test_to_time_formats(self, no_kernels):
        t = Time('2020-002T00:00:00')
        assert t.to_utc() == '2020-002T00:00:00.000'
        assert t.to_scet() == '2020-002T00:00:00.000'
        assert t.to_string() == '2020-002T00:00:00.000'
        assert t.to_isoc() == '2020-01-02T00:00:00.000'
        assert t.to_julian() == 'JD 2458850.500'
        assert t.to_calendar() == '2020 JAN 02 00:00:00.000'
        assert t.to_utc_strftime('%m/%d/%Y, %H:%M:%S') == '01/02/2020, 00:00:00'

    def test_to_string_format_types(self, no_kernels):
        t = Time('2020-002T03:04:05.678')
        assert t.to_string(3, 'ISOD') == '2020-002T03:04:05.678'
        assert t.to_string(3, 'ISOC') == '2020-01-02T03:04:05.678'
        assert t.to_string(3, 'C') == '2020 JAN 02 03:04:05.678'
        assert t.to_string(3, 'D') == '2020-002 // 03:04:05.678'
        assert t.to_string(0, 'J') == 'JD 2458851.'

    def test_precision(self, no_kernels):
        t = Time('2020-002T03:04:05.678912')
        assert t.to_utc(0) == '2020-002T03:04:06'
        assert t.to_utc(1) == '2020-002T03:04:05.7'
        assert t.to_utc(3) == '2020-002T03:04:05.679'
        assert t.to_utc(6) == '2020-002T03:04:05.678912'
        # negative precision behaves like 0 (matching SPICE et2utc)
        assert t.to_utc(-1) == '2020-002T03:04:06'

    def test_precision_carry(self, no_kernels):
        # rounding must carry through minutes/hours/days/years
        assert Time('2020-366T23:59:59.9996').to_utc(3) == '2021-001T00:00:00.000'
        assert Time('2019-100T12:59:59.95').to_utc(1) == '2019-100T13:00:00.0'

    def test_default_output_precision(self, no_kernels):
        t = Time('2020-002T03:04:05.678912')
        Time.set_output_decimal_precision(6)
        assert t.to_utc() == '2020-002T03:04:05.678912'
        Time.set_output_decimal_precision(0)
        assert t.to_utc() == '2020-002T03:04:06'
        Time.set_output_decimal_precision(3)
        assert t.to_utc() == '2020-002T03:04:05.679'

    def test_leap_second_output(self, no_kernels):
        t = Time('2016-366T23:59:59.5') + Duration(1)
        assert t.to_utc() == '2016-366T23:59:60.500'
        assert t.to_isoc() == '2016-12-31T23:59:60.500'
        assert (t + Duration(0.5)).to_utc() == '2017-001T00:00:00.000'


class TestEtTai:
    def test_to_et_roundtrip(self, no_kernels):
        t1 = Time('2022-001T00:00:00')
        assert t1.to_et() == pytest.approx(694267269.1839212, abs=2e-6)
        assert Time(t1.to_et()) == t1

    def test_to_from_tai(self, no_kernels):
        t1 = Time()
        t2 = Time('2020-001T00:00:00')
        assert t1.to_tai() == Time.from_tai(t1.to_tai()).to_tai()
        assert t2.to_tai() == Time.from_tai(t2.to_tai()).to_tai()

    def test_et2tai_tai2et_inverse(self, no_kernels):
        for et in [-5e8, 0.0, 1e9, 7e8]:
            assert Time.tai2et(Time.et2tai(et)) == pytest.approx(et, abs=1e-9)

    def test_et_epoch(self, no_kernels):
        # TAI-UTC was 32s in 2000, and ET-TAI is 32.184s
        assert Time('2000-001T12:00:00').to_et() == pytest.approx(64.184, abs=0.002)


class TestGps:
    def test_to_gps(self, no_kernels):
        assert Time('1980-006T00:00:00').to_gps_seconds() == 0
        assert Time('2020-150T00:00:00').to_gps() == '2020-150T00:00:18.000'
        # reference value from https://www.andrews.edu/~tzs/timeconv/timedisplay.php
        assert Time('2021-001T00:00:00').to_gps_seconds() == 1293494418

    def test_from_gps(self, no_kernels):
        assert Time.from_gps_seconds(0).to_string() == Time(GPST_EPOCH).to_string()
        assert Time.from_gps('2020-150T00:00:18.000').to_string() == '2020-150T00:00:00.000'
        assert Time.from_gps_seconds(1293494418).to_string() == '2021-001T00:00:00.000'

    def test_gps_roundtrip(self, no_kernels):
        for utc in ['1985-100T12:34:56.789', '2005-001T00:00:00', '2021-150T07:08:09.123']:
            t = Time(utc)
            assert Time.from_gps(t.to_gps(6)) == t
            assert Time.from_gps_seconds(t.to_gps_seconds()) == t


class TestTimezones:
    def test_to_timezones(self, no_kernels):
        t = Time('2020-002T00:00:00')
        assert t.to_pt() == '2020-001T16:00:00.000'
        assert t.to_indian_std_time() == '2020-002T05:30:00.000'
        assert t.to_timezone('America/Adak') == '2020-001T14:00:00.000'

    def test_pst_pdt_fixed_offsets(self, no_kernels):
        # PST/PDT are fixed offsets regardless of the date
        summer = Time('2021-200T12:00:00')
        winter = Time('2021-020T12:00:00')
        for t in [summer, winter]:
            assert t.to_pst() == (t - Duration('08:00:00')).to_utc()
            assert t.to_pdt() == (t - Duration('07:00:00')).to_utc()

    def test_pt_follows_dst(self, no_kernels):
        # PT switches between PST and PDT across the DST transition
        assert Time('2021-073T09:59:59').to_pt() == '2021-073T01:59:59.000'
        assert Time('2021-073T10:00:01').to_pt() == '2021-073T03:00:01.000'

    def test_from_timezone_roundtrip(self, no_kernels):
        for utc in ['2020-002T00:00:00', '2021-073T09:59:59', '1999-200T15:30:00']:
            t = Time(utc)
            assert Time.from_pt(t.to_pt()) == t
            assert Time.from_pst(t.to_pst()) == t
            assert Time.from_pdt(t.to_pdt()) == t
            assert Time.from_timezone(t.to_timezone('Australia/Sydney'), 'Australia/Sydney') == t

    def test_unknown_timezone(self, no_kernels):
        from jpl_time import TimeError
        with pytest.raises(TimeError):
            Time('2020-002T00:00:00').to_timezone('Not/AZone')


class TestDatetimeOutput:
    def test_to_datetime(self, no_kernels):
        assert Time('2019-001T00:00:00.000').to_datetime() == datetime(2019, 1, 1, 0, 0, 0)
        assert Time('2019-001T00:00:00.000').to_date() == date(2019, 1, 1)

    def test_to_datetime_on_leap_second(self, no_kernels):
        # datetime cannot represent :60, so the previous second is returned
        assert Time('2016-366T23:59:60').to_datetime() == datetime(2016, 12, 31, 23, 59, 59)
        assert Time('2016-366T23:59:60').to_date() == date(2016, 12, 31)

    def test_now(self, no_kernels):
        from datetime import timezone
        now_dt = datetime.now(timezone.utc).replace(tzinfo=None)
        now_time = Time.now()
        Time.set_comparison_precision(Duration('00:00:01'))
        assert Time(now_dt) == now_time
