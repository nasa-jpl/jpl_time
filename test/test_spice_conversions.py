"""
Tests for conversions that genuinely require SPICE kernels: SCLK, OWLT
(ERT/ETT/upleg/downleg/rtlt), LTST and GST.
"""

import pytest

from jpl_time import Duration, Time, TimeFormatError

from conftest import requires_kernels


@requires_kernels
class TestSclk:
    def test_to_sclk(self, m2020):
        assert Time('2022-001T00:00:00').to_sclk() == '1/0694267269-12059'

    def test_to_sclkd(self, m2020):
        assert Time('2022-001T00:00:00').to_sclkd() == 694267269.1840057

    def test_from_sclk_separators(self, m2020):
        expected = Time('2025-050T00:00:00.000')
        for sep in ['-', ':', ' ', ',', '.']:
            assert Time.from_sclk('1/0793195269{}12059'.format(sep)) == expected

    def test_from_sclkd(self, m2020):
        t = Time('2022-001T00:00:00')
        assert Time.from_sclkd(t.to_sclkd()) == t

    def test_from_sclkd_requires_number(self, m2020):
        with pytest.raises(TimeFormatError):
            Time.from_sclkd('1/0793195269-12059')

    def test_sclkd_precision(self, msl):
        # regression for an MSL operational issue: values that differ by less
        # than one tick must map to the same time
        t1 = Time.from_sclkd(428432592.48402)
        t2 = Time.from_sclkd(428432592.48404)
        t3 = Time.from_sclkd(428432592.484024434)
        t4 = Time.from_sclkd(428432592.48403)
        assert t1.to_utc() == t2.to_utc() == t3.to_utc() == t4.to_utc()

        t5 = Time.from_sclk('1/0428432592-48402')
        t6 = Time.from_sclk('1/0428432592-48403')
        assert t5.to_utc() == t6.to_utc()

    def test_psyche_sclkd(self, psyche):
        from jpl_time import convert_to_all_formats
        mydict = convert_to_all_formats(Time('2023-10-17T20:37:00'))
        assert mydict['sclkd'] == '750847089.1840057'

    def test_sclk_without_kernels(self, no_kernels):
        Time.set_spacecraft_id(-168)
        with pytest.raises(Exception):
            Time('2022-001T00:00:00').to_sclk()


@requires_kernels
class TestOwlt:
    def test_ert_ett_to_scet(self, m2020):
        time_string = '2021-150T00:00:00'
        assert Time.from_ert(time_string) == Time('2021-149T23:41:23.208')
        assert Time.from_ett(time_string) == Time('2021-150T00:18:36.728')

    def test_scet_to_ert_ett(self, m2020):
        assert Time('2021-149T23:41:23.208').to_ert() == '2021-150T00:00:00.000'
        assert Time('2021-150T00:18:36.728').to_ett() == '2021-150T00:00:00.000'

    def test_ert_ett_consistent_with_legs(self, m2020):
        t1 = Time('2022-001T00:00:00')
        assert t1.to_ert() == (t1 + Time.downleg(t1)).to_utc()
        assert t1.to_ett() == (t1 - Time.upleg(t1)).to_utc()

    def test_rtlt(self, m2020):
        t1 = Time('2022-001T00:00:00')
        rtlt = Time.rtlt(t1)
        downleg = Time.downleg(t1)
        upleg = Time.upleg(t1 + downleg)
        assert rtlt == downleg + upleg

    def test_msl_downleg(self, msl):
        # regression for an operational MSL issue (OWLT disagreement)
        t = Time('2011-353T23:59:59')
        assert round(Time.downleg(t).to_seconds(), 3) == 22.725


@requires_kernels
class TestLtst:
    def test_to_ltst(self, m2020):
        assert Time('2022-001T00:00:00').to_ltst() == 'Sol-0308T03:32:42'

    def test_from_ltst_round_trip(self, m2020):
        # from_ltst is documented as accurate to about a second
        Time.set_comparison_precision(Duration(1.1))
        for i in range(0, 500):
            t = Time('2021-150T00:00:00') + Duration('T06:00:00') * i
            assert Time.from_ltst(t.to_ltst()) == t


@requires_kernels
class TestGst:
    def test_to_gst(self, m2020_gst):
        local_midnight = Time('Sol-0000M00:00:00')

        # from SFP windows CEDL defaults 20191023
        assert Time('Sol-000M02:15:00').to_gst(local_midnight) == 8323
        assert Time('Sol-000M08:30:00').to_gst(local_midnight) == 31441
        assert Time('Sol-000M09:00:00').to_gst(local_midnight) == 33291
        assert Time('Sol-000M09:30:00').to_gst(local_midnight) == 35140
        assert Time('Sol-000M14:15:00').to_gst(local_midnight) == 52710
        assert Time('Sol-000M19:41:00').to_gst(local_midnight) == 72808

        # GST drifts by the difference between a sol and 88775 integer seconds
        expected_offset_per_sol = 0.24414688000979368
        for i in range(0, 2000):
            assert (Time('Sol-0M00:00:00') + Duration('1M00:00:00') * i).to_gst(local_midnight) == \
                int(round(expected_offset_per_sol * i))

    def test_from_gst(self, m2020_gst):
        local_midnight = Time('Sol-0000M00:00:00')

        assert Time.from_gst(8323, 0, local_midnight, 0) == Time('Sol-0000M02:15:00.312')
        assert Time.from_gst(31441, 0, local_midnight, 0) == Time('Sol-0000M08:29:59.774')
        assert Time.from_gst(33291, 0, local_midnight, 0) == Time('Sol-0000M09:00:00.276')
        assert Time.from_gst(35140, 0, local_midnight, 0) == Time('Sol-0000M09:29:59.805')
        assert Time.from_gst(52710, 0, local_midnight, 0) == Time('Sol-0000M14:14:59.707')
        assert Time.from_gst(72808, 0, local_midnight, 0) == Time('Sol-0000M19:40:59.971')

        Time.set_comparison_precision(Duration('M00:00:00.5'))
        expected_offset_per_sol = 0.24414688000979368
        for i in range(0, 2000):
            assert (Time('Sol-0M00:00:00') + Duration('1M00:00:00') * i) == \
                Time.from_gst(int(round(expected_offset_per_sol * i)), i, local_midnight, 0)
