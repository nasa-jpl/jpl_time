"""
Tests for creating Time objects from strings, datetimes, numbers and other
types. None of these need SPICE kernels: parsing uses the built-in leap second
table.
"""

from datetime import date, datetime

import pytest

from jpl_time import Time, TimeFormatError

from conftest import requires_kernels


class TestConstructorTypes:
    def test_from_et_number(self, no_kernels):
        assert Time(0).to_string() == '2000-001T11:58:55.816'
        assert Time(-1).to_string() == '2000-001T11:58:54.816'
        assert Time(1).to_string() == '2000-001T11:58:56.816'
        assert Time(0.5).to_string() == '2000-001T11:58:56.316'

    def test_from_none_and_empty(self, no_kernels):
        assert Time(None).to_et() == 0
        assert Time('').to_et() == 0
        assert Time('  ').to_et() == 0
        assert Time().to_et() == 0

    def test_from_time_object(self, no_kernels):
        t = Time('2020-100T12:00:00')
        assert Time(t) == t

    def test_from_datetime(self, no_kernels):
        assert Time(datetime(2019, 1, 1, 0, 0, 0)).to_utc() == '2019-001T00:00:00.000'
        assert Time(datetime(2019, 6, 15, 1, 2, 3, 456789)).to_utc(6) == '2019-166T01:02:03.456789'

    def test_from_date(self, no_kernels):
        assert Time(date(2019, 1, 1)).to_utc() == '2019-001T00:00:00.000'
        assert Time(date(2020, 2, 29)).to_utc() == '2020-060T00:00:00.000'

    def test_invalid_strings(self, no_kernels):
        for bad in ['hello world', '2019-15o0T00:00:00', 'T12:00:00X']:
            with pytest.raises(TimeFormatError):
                Time(bad)

    def test_invalid_types(self, no_kernels):
        with pytest.raises(TimeFormatError):
            Time(['2019-150T00:00:00'])


class TestUtcStrings:
    def test_isod(self, no_kernels):
        time_string = '2019-150T00:00:00.000'
        assert str(Time(time_string)) == time_string
        assert repr(Time(time_string)) == time_string
        assert Time(time_string).to_string() == time_string
        assert Time('2019-150T00:00:00').to_string() == time_string
        assert Time('2019-1T1:2:3').to_utc() == '2019-001T01:02:03.000'
        assert Time('9000-300T00:00:00.000').to_string() == '9000-300T00:00:00.000'

    def test_whitespace_stripped(self, no_kernels):
        for s in [' 2019-150T00:00:00.000', '2019-150T00:00:00.000 ',
                  '2019-150T00:00:00.000\n', '  2019-150T00:00:00.000  ']:
            assert Time(s).to_string() == '2019-150T00:00:00.000'

    def test_isoc(self, no_kernels):
        assert Time('2019-09-15T12:34:56').to_isoc() == '2019-09-15T12:34:56.000'
        assert Time('2019-09-15 12:34:56.123456').to_utc(6) == '2019-258T12:34:56.123456'
        assert Time('2019-09-15').to_utc() == '2019-258T00:00:00.000'
        assert Time('2019-09-15 12:34').to_utc() == '2019-258T12:34:00.000'

    def test_year_doy_without_time(self, no_kernels):
        assert Time('2019-150').to_utc() == '2019-150T00:00:00.000'

    def test_us_style_dates(self, no_kernels):
        assert Time('09/15/2019 12:34:56').to_isoc() == '2019-09-15T12:34:56.000'
        assert Time('09/15/2019').to_isoc() == '2019-09-15T00:00:00.000'
        assert Time('9/5/2019 1:2:3').to_isoc() == '2019-09-05T01:02:03.000'

    def test_month_name_dates(self, no_kernels):
        assert Time('2019 SEP 15 12:34:56').to_isoc() == '2019-09-15T12:34:56.000'
        assert Time('SEP 15, 2019 12:34:56').to_isoc() == '2019-09-15T12:34:56.000'
        assert Time('1 JAN 2020').to_isoc() == '2020-01-01T00:00:00.000'
        assert Time('2020 JAN 1 12:00').to_isoc() == '2020-01-01T12:00:00.000'
        assert Time('15 September 2019').to_isoc() == '2019-09-15T00:00:00.000'

    def test_am_pm(self, no_kernels):
        assert Time('JUL 4, 2003 11:00 PM').to_isoc() == '2003-07-04T23:00:00.000'
        assert Time('JUL 4, 2003 11:00:12.5 AM').to_isoc() == '2003-07-04T11:00:12.500'
        assert Time('JUL 4, 2003 12:00 AM').to_isoc() == '2003-07-04T00:00:00.000'
        assert Time('JUL 4, 2003 12:00 PM').to_isoc() == '2003-07-04T12:00:00.000'

    def test_julian_dates(self, no_kernels):
        assert Time('JD 2458850.5').to_utc() == '2020-002T00:00:00.000'
        assert Time('2458850.5 JD').to_utc() == '2020-002T00:00:00.000'

    def test_tdb_and_tdt_scales(self, no_kernels):
        assert Time('2020-001//12:00:00 TDB').to_et() == pytest.approx(631152000.0, abs=1e-9)
        assert Time('2020-001//12:00:00 TDB').to_utc() == '2020-001T11:58:50.816'
        assert Time('2460492.959134080 JD TDB').to_utc() == '2024-183T11:00:00.000'
        assert Time('2020-01-01 12:00:00 TDB').to_et() == pytest.approx(631152000.0, abs=1e-9)
        # TDT = TDB - periodic term; both are 32.184s + leap seconds ahead of UTC
        assert abs(Time('2020-01-01 12:00:00 TDT').to_et() - 631152000.0) < 0.002

    def test_leap_second_strings(self, no_kernels):
        t59 = Time('2016-366T23:59:59')
        t60 = Time('2016-366T23:59:60')
        t00 = Time('2017-001T00:00:00')
        assert t60.to_et() - t59.to_et() == pytest.approx(1.0, abs=1e-9)
        assert t00.to_et() - t60.to_et() == pytest.approx(1.0, abs=1e-9)
        assert t60.to_utc() == '2016-366T23:59:60.000'
        assert Time('2016-12-31 23:59:60.5').to_utc() == '2016-366T23:59:60.500'


class TestStrptime:
    def test_strptime(self, no_kernels):
        t = Time.strptime('2019wk43-1', '%Ywk%W-%w')
        assert t.to_utc_strftime('%Y-%m-%d') == '2019-10-28'
        assert Time.strptime('01/02/2020 03:04', '%m/%d/%Y %H:%M').to_utc() == '2020-002T03:04:00.000'


class TestIsoWeekDay:
    def test_from_iso_week_day(self, no_kernels):
        assert Time.from_iso_week_day(2023, 1, 5) == Time('2023-006T00:00:00')
        assert Time.from_iso_week_day(2019, 40, 1) == Time('2019-273T00:00:00')
        assert Time.from_iso_week_day(2022, 52, 6) == Time.from_iso_week_day(2023, 0, 6)


class TestSpiceFallback:
    @requires_kernels
    def test_exotic_format_uses_spice_when_lsk_loaded(self, lsk_only):
        # weekday prefixes are not part of the pure-Python grammar but SPICE
        # accepts them, so they still parse when a leapseconds kernel is loaded
        assert Time('Thu Jul 04 2019 12:00:00').to_isoc() == '2019-07-04T12:00:00.000'

    def test_exotic_format_fails_cleanly_without_kernels(self, no_kernels):
        with pytest.raises(TimeFormatError):
            Time('Thu Jul 04 2019 12:00:00')
