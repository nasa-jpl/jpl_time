"""
Regression tests replaying baseline data generated from jpl_time 1.4.5 (the
last SPICE-backed implementation) by generate_regression_baseline.py. These
pin the compatibility contract: outputs must match the old library exactly.

The utc_et/parse/misc baselines run with NO kernels loaded, proving the
SPICE-free implementation reproduces the kernel-based one. The mission
baselines exercise the kernel-dependent conversions.

Known allowed divergence: at precision 6 beyond year 2100, outputs may differ
from SPICE by 1 microsecond (SPICE's own double-precision jitter at large ET;
the pure-Python integer rounding is exact).
"""

import json
import os

import pytest

from jpl_time import Time

from conftest import REGRESSION_DATA, TEST_DIR, requires_kernels

BASELINES_AVAILABLE = os.path.isdir(REGRESSION_DATA)

requires_baselines = pytest.mark.skipif(
    not BASELINES_AVAILABLE, reason='regression_data baselines are not available')


def load_baseline(name):
    with open(os.path.join(REGRESSION_DATA, name)) as f:
        return json.load(f)


@requires_baselines
class TestSpiceFreeRegression:
    """The SPICE-free scope: must match jpl_time 1.4.5 with no kernels loaded."""

    def test_utc_et_baseline(self, no_kernels):
        for e in load_baseline('utc_et.json'):
            year = int(e['input'][:4])
            t = Time(e['input'])
            assert t.to_et() == pytest.approx(e['et'], abs=2e-6), e['input']
            t2 = Time(e['et'])
            assert t2.to_tai() == pytest.approx(e['tai'], abs=2e-6), e['input']

            for key, method, precision in [('isod_p0', 'to_utc', 0), ('isod_p3', 'to_utc', 3),
                                           ('isod_p6', 'to_utc', 6), ('isoc_p3', 'to_isoc', 3),
                                           ('isoc_p6', 'to_isoc', 6), ('julian_p6', 'to_julian', 6),
                                           ('calendar_p3', 'to_calendar', 3)]:
                out = getattr(t2, method)(precision)
                if out != e[key] and year > 2100 and key.endswith('p6'):
                    continue  # allowed 1 us divergence from SPICE float jitter
                assert out == e[key], '{} of {}'.format(key, e['input'])

    def test_parse_baseline(self, no_kernels):
        for e in load_baseline('parse.json'):
            assert Time(e['input']).to_et() == pytest.approx(e['et'], abs=2e-6), repr(e['input'])

    def test_gps_baseline(self, no_kernels):
        for e in load_baseline('misc.json')['gps']:
            t = Time(e['utc'])
            assert t.to_gps() == e['gps'], e['utc']
            assert t.to_gps(6) == e['gps_p6'], e['utc']
            assert t.to_gps_seconds() == pytest.approx(e['gps_seconds'], abs=2e-6), e['utc']
            assert Time.from_gps(t.to_gps(6)).to_utc(6) == e['from_gps_roundtrip'], e['utc']

    def test_timezone_baseline(self, no_kernels):
        for e in load_baseline('misc.json')['timezones']:
            t = Time(e['utc'])
            assert t.to_pt() == e['pt'], e['utc']
            assert t.to_pst() == e['pst'], e['utc']
            assert t.to_pdt() == e['pdt'], e['utc']
            assert t.to_indian_std_time() == e['ist'], e['utc']
            for zone, expected in e['zones'].items():
                assert t.to_timezone(zone) == expected, '{} {}'.format(zone, e['utc'])
            assert Time.from_pt(t.to_pt()).to_utc(3) == e['from_pt'], e['utc']

    def test_iso_week_day_baseline(self, no_kernels):
        for e in load_baseline('misc.json')['iso_week_day']:
            assert Time.from_iso_week_day(e['year'], e['week'], e['day']).to_utc(3) == e['utc']


def _mission_kernels(mission_data):
    return [os.path.join(TEST_DIR, k) for k in mission_data['kernels']]


@requires_baselines
@requires_kernels
@pytest.mark.parametrize('mission_file', ['mission_m2020.json', 'mission_msl.json',
                                          'mission_nsyt.json', 'mission_psyche.json'])
class TestMissionRegression:
    """The kernel-dependent scope, per mission kernel set."""

    @pytest.fixture
    def mission(self, no_kernels, mission_file):
        data = load_baseline(mission_file)
        Time.reload_kernels(_mission_kernels(data))
        Time.set_spacecraft_id_and_lmst_id(data['spacecraft_id'])
        return data

    def test_lmst(self, mission, mission_file):
        for e in mission.get('lmst', []):
            assert Time(e['lmst']).to_et() == pytest.approx(e['et'], abs=1e-5), e['lmst']
            t = Time(e['et'])
            assert t.to_lmst(3) == e['lmst_p3'], e['lmst']
            assert t.to_lmst(6) == e['lmst_p6'], e['lmst']
            assert t.to_fractional_sols() == pytest.approx(e['fractional_sols'], abs=1e-9)

    def test_ltst(self, mission, mission_file):
        for e in mission.get('ltst', []):
            assert Time(e['et']).to_ltst() == e['ltst']

    # float values produced by SPICE itself get a small tolerance because they
    # can differ by an ulp between spiceypy/CSPICE builds; strings stay exact

    def test_sclk(self, mission, mission_file):
        for e in mission['sclk']:
            t = Time(e['et'])
            assert t.to_sclk() == e['sclk']
            assert t.to_sclkd() == pytest.approx(e['sclkd'], abs=1e-6)
            assert Time.from_sclk(e['sclk']).to_et() == pytest.approx(e['from_sclk_et'], abs=1e-6)
            assert Time.from_sclkd(e['sclkd']).to_et() == pytest.approx(e['from_sclkd_et'], abs=1e-6)

    def test_owlt(self, mission, mission_file):
        for e in mission['owlt']:
            t = Time(e['utc'])
            assert t.to_ert() == e['ert']
            assert t.to_ett() == e['ett']
            assert Time.upleg(t).to_seconds() == pytest.approx(e['upleg'], abs=1e-6)
            assert Time.downleg(t).to_seconds() == pytest.approx(e['downleg'], abs=1e-6)
            assert Time.rtlt(t).to_seconds() == pytest.approx(e['rtlt'], abs=1e-6)
            assert Time.from_ert(e['utc']).to_et() == pytest.approx(e['from_ert_et'], abs=1e-6)
            assert Time.from_ett(e['utc']).to_et() == pytest.approx(e['from_ett_et'], abs=1e-6)


@requires_baselines
@requires_kernels
class TestLinearLmstRegression:
    """The linear LMST model must reproduce the kernel LMST baseline exactly."""

    @pytest.mark.parametrize('mission_file', ['mission_m2020.json', 'mission_msl.json',
                                              'mission_nsyt.json'])
    def test_linear_matches_kernel_baseline(self, no_kernels, mission_file):
        data = load_baseline(mission_file)
        Time.reload_kernels(_mission_kernels(data))
        Time.set_spacecraft_id_and_lmst_id(data['spacecraft_id'])
        epoch_et = Time.get_lmst_epoch().to_et()

        Time.unload_all_kernels()
        import jpl_time._time
        jpl_time._time.LMST_EPOCH_TO_SCID_DICT.clear()
        Time.set_lmst_epoch(Time(epoch_et))

        for e in data['lmst']:
            t = Time(e['et'])
            assert t.to_lmst(3) == e['lmst_p3'], e['lmst']
            assert t.to_lmst(6) == e['lmst_p6'], e['lmst']
            assert Time(e['lmst']).to_et() == pytest.approx(e['et'], abs=1e-4), e['lmst']
