"""
Tests for Time math, comparisons and rounding. None of these need SPICE kernels.
"""

import pytest

from jpl_time import Duration, Time, TimeError


class TestAddSubtract:
    def test_add(self, no_kernels):
        t = Time('2020-001T00:00:00')
        d1 = Duration('05:00:00')
        assert t + d1 == Time('2020-001T05:00:00')
        assert d1 + t == Time('2020-001T05:00:00')
        assert t + d1 * -1 == Time('2019-365T19:00:00')

    def test_subtract_duration(self, no_kernels):
        t = Time('2020-001T00:00:00')
        d1 = Duration('05:00:00')
        assert t - d1 == Time('2019-365T19:00:00')
        assert t - d1 * -1 == Time('2020-001T05:00:00')

    def test_subtract_times(self, no_kernels):
        t1 = Time('2020-001T00:00:00')
        t2 = Time('2019-001T00:00:00')
        d = t1 - t2
        assert d.to_seconds() == 31536000.0
        assert d.to_minutes() == 525600.0
        assert d.to_hours() == 8760.0
        assert d.to_days() == 365.0

    def test_math_across_leap_second(self, no_kernels):
        # 2016-12-31 had a leap second: the day was 86401 SI seconds long
        t1 = Time('2016-366T00:00:00')
        t2 = Time('2017-001T00:00:00')
        assert (t2 - t1).to_seconds() == pytest.approx(86401.0, abs=1e-6)
        assert t1 + Duration(86401) == t2
        assert (t1 + Duration(86400)).to_utc() == '2016-366T23:59:60.000'


class TestComparisons:
    def test_equals(self, no_kernels):
        t1 = Time('2020-001T00:00:00')
        t2 = Time('2020-001T00:00:00.00004')
        t3 = Time('2020-002T00:00:00')

        assert not t1 == None  # noqa: E711
        assert t1 != None  # noqa: E711
        assert t1 == t1
        assert t1 == t2
        assert not t1 == t3
        assert t1 != t3

    def test_ordering(self, no_kernels):
        t1 = Time('2020-001T00:00:00')
        t2 = Time('2020-001T00:00:00.00004')
        t3 = Time('2020-002T00:00:00')

        assert not t1 < t2
        assert t1 < t3
        assert not t1 > t2
        assert t3 > t1
        assert t1 <= t2
        assert t1 <= t3
        assert not t3 <= t1
        assert t1 >= t2
        assert t3 >= t1
        assert not t1 >= t3

    def test_min_max(self, no_kernels):
        t1 = Time('2022-001T00:00:00')
        t2 = Time('2022-001T00:00:00.0004')
        t3 = Time('2022-001T00:00:01')
        t4 = Time('2022-002T00:00:00')

        assert min([t1, t2]) == t1
        assert min([t1, t2]) == t2
        assert not min([t1, t3]) == t3
        assert min([t4, t3, t2, t1]) == t1
        assert max([t1, t3]) == t3
        assert max([t4, t3, t2, t1]) == t4

    def test_comparison_precision(self, no_kernels):
        t = Time('2022-001T00:00:00')
        t2 = Time('2022-001T00:00:01')
        t3 = Time('2022-001T00:00:00.1')
        t4 = Time('2022-001T00:00:00.01')
        t5 = Time('2022-001T00:00:00.001')
        t6 = Time('2022-001T00:00:00.0001')

        # default precision is 1 ms
        assert t != t5
        assert t == t6

        Time.set_comparison_precision(Duration(10))
        assert t == t2

        Time.set_comparison_precision(Duration(1))
        assert t != t2
        assert t == t3

        Time.set_comparison_precision(Duration(.1))
        assert t != t3
        assert t == t4

        Time.set_comparison_precision(Duration(.01))
        assert t != t4
        assert t == t5

    def test_is_between(self, no_kernels):
        t1 = Time('2020-001T00:00:00')
        t2 = Time('2020-002T00:00:00')
        t3 = Time('2020-003T00:00:00')

        assert not t1.is_between(t2, t3)
        assert t2.is_between(t1, t3)
        assert not t3.is_between(t1, t2)

    def test_is_between_bad_window(self, no_kernels):
        t1 = Time('2020-001T00:00:00')
        t2 = Time('2020-002T00:00:00')
        with pytest.raises(TimeError):
            t1.is_between(t2, t1)

    def test_hash(self, no_kernels):
        t1 = Time('2020-001T00:00:00')
        t2 = Time(t1.to_et())
        assert hash(t1) == hash(t2)
        assert len({t1, t2}) == 1

    def test_within_duration(self, no_kernels):
        t1 = Time('2020-001T00:00:00')
        t2 = Time('2020-002T00:00:00')
        assert Duration.abs(t1 - t2) <= Duration('1T00:00:00')


class TestRounding:
    def test_round(self, no_kernels):
        t1 = Time('2020-365T12:26:49.972')
        t2 = Time('2020-366T12:30:00')

        assert t1.round(Duration('1T00:00:00')) == Time('2020-366T00:00:00')
        assert t1.round(Duration('01:00:00')) == Time('2020-365T12:00:00')
        assert t1.round(Duration('00:01:00')) == Time('2020-365T12:27:00')
        assert t1.round(Duration('00:00:01')) == Time('2020-365T12:26:50')
        assert t2.round(Duration('1T00:00:00')) == Time('2021-001T00:00:00')

    def test_ceil(self, no_kernels):
        t1 = Time('2020-365T12:26:49.972')
        assert t1.ceil(Duration('1T00:00:00')) == Time('2020-366T00:00:00')
        assert t1.ceil(Duration('01:00:00')) == Time('2020-365T13:00:00')
        assert t1.ceil(Duration('00:01:00')) == Time('2020-365T12:27:00')
        assert t1.ceil(Duration('00:00:01')) == Time('2020-365T12:26:50')

    def test_floor(self, no_kernels):
        t1 = Time('2020-365T12:26:49.972')
        assert t1.floor(Duration('1T00:00:00')) == Time('2020-365T00:00:00')
        assert t1.floor(Duration('01:00:00')) == Time('2020-365T12:00:00')
        assert t1.floor(Duration('00:01:00')) == Time('2020-365T12:26:00')
        assert t1.floor(Duration('00:00:01')) == Time('2020-365T12:26:49')

    def test_round_with_reference(self, no_kernels):
        t = Time('2020-001T00:00:07')
        reference = Time('2020-001T00:00:01')
        assert t.round(Duration('00:00:10'), reference) == Time('2020-001T00:00:11')
        assert t.floor(Duration('00:00:10'), reference) == Time('2020-001T00:00:01')
        assert t.ceil(Duration('00:00:10'), reference) == Time('2020-001T00:00:11')
