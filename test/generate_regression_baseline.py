"""
Generates regression baseline data by running the CURRENT jpl_time code and
recording its outputs to JSON files in test/regression_data/.

The baseline is the compatibility contract for refactors: outputs must match
these values exactly. Regenerate only when intentionally changing behavior
(e.g. loading a newer leap second kernel).

Run from the repo root:
    python test/generate_regression_baseline.py
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from jpl_time import Time, JplTimeError  # noqa: E402

TEST_DIR = os.path.dirname(os.path.abspath(__file__))
INPUTS = os.path.join(TEST_DIR, 'inputs')
OUTPUT_DIR = os.path.join(TEST_DIR, 'regression_data')


def kernel_paths(subdir, names):
    return [os.path.join(INPUTS, subdir, n) for n in names]


M2020_KERNELS = kernel_paths('m2020_dev_kernels', [
    'm2020.tls', 'M2020_SCLKSCET.NOMNM.tsc', 'm2020_lmst_dev00_v3.tsc',
    'de430s.bsp', 'm2020_ls_dev00_iau2000_v3.bsp', 'm2020_atls_dev00_v3.bsp',
    'm2020_tp_dev00_iau2000_v3.tf',
]) + kernel_paths('common_kernels', ['pck00010.tpc', 'mar097.bsp'])

MSL_KERNELS = kernel_paths('msl_kernels_07102019', [
    'msl.tls', 'msl.tsc', 'msl_lmst_ops120808_v1.tsc', 'de425s.bsp',
    'msl_ls_ops120808_iau2000_v1.bsp', 'msl_atls_ops120808_v1.bsp',
    'msl_cruise.bsp', 'pck00008.tpc', 'msl.tf',
]) + kernel_paths('common_kernels', ['mar097.bsp'])

NSYT_KERNELS = kernel_paths('nsyt_kernels_07112019', [
    'insight.tls', 'insight.tsc', 'insight_lmst_ops181206_v1.tsc', 'de430s.bsp',
    'insight_ls_ops181206_iau2000_v1.bsp', 'insight_atls_ops181206_v1.bsp',
    'insight_nom_2016e09o_cruise_v1.bsp', 'insight_nom_2016e09o_edl_v1.bsp',
    'insight_tp_ops181206_iau2000_v1.tf', 'insight_v05.tf',
]) + kernel_paths('common_kernels', ['pck00010.tpc', 'mar097.bsp'])

PSYCHE_KERNELS = kernel_paths('psyche_kernels_20231017', [
    'naif0012.tls', 'PSYC_255_SCLKSCET.00003.tsc'])

# UTC dates immediately after each positive leap second (from naif0012 / m2020.tls)
LEAP_BOUNDARIES = [
    '1972-07-01', '1973-01-01', '1974-01-01', '1975-01-01', '1976-01-01',
    '1977-01-01', '1978-01-01', '1979-01-01', '1980-01-01', '1981-07-01',
    '1982-07-01', '1983-07-01', '1985-07-01', '1988-01-01', '1990-01-01',
    '1991-01-01', '1992-07-01', '1993-07-01', '1994-07-01', '1996-01-01',
    '1997-07-01', '1999-01-01', '2006-01-01', '2009-01-01', '2012-07-01',
    '2015-07-01', '2017-01-01',
]


def build_utc_corpus():
    """UTC strings covering leap boundaries, a wide year range, and rounding edges."""
    corpus = []

    # samples straddling every leap second, including inside the :60 second
    for boundary in LEAP_BOUNDARIES:
        year, month, day = [int(x) for x in boundary.split('-')]
        prev_year = year if month > 1 else year - 1
        prev_date = '{}-06-30'.format(year) if month == 7 else '{}-12-31'.format(prev_year)
        for tod in ['23:59:58.750', '23:59:59.000', '23:59:59.500', '23:59:59.999',
                    '23:59:60.000', '23:59:60.250', '23:59:60.900']:
            corpus.append('{}T{}'.format(prev_date, tod))
        for tod in ['00:00:00.000', '00:00:00.250', '00:00:01.000']:
            corpus.append('{}T{}'.format(boundary, tod))

    # yearly grid over a wide range, with fractional seconds to exercise rounding
    for year in range(1950, 2150):
        corpus.append('{}-032T07:11:23.123456'.format(year))
        corpus.append('{}-200T23:59:59.999600'.format(year))

    # misc edges
    corpus += [
        '2000-001T11:58:55.816',   # ET epoch
        '1980-006T00:00:00',       # GPS epoch
        '2020-366T23:59:59.999999',
        '2021-001T00:00:00.000001',
        '1969-201T20:17:40',
        '1900-001T00:00:00',
        '2299-365T12:00:00',
    ]
    return corpus


def generate_utc_et_baseline():
    """ET <-> UTC strings in each SPICE output format, plus TAI, at several precisions."""
    entries = []
    for utc in build_utc_corpus():
        t = Time(utc)
        entries.append({
            'input': utc,
            'et': t.to_et(),
            'tai': t.to_tai(),
            'isod_p0': t.to_utc(0),
            'isod_p3': t.to_utc(3),
            'isod_p6': t.to_utc(6),
            'isoc_p3': t.to_isoc(3),
            'isoc_p6': t.to_isoc(6),
            'julian_p6': t.to_julian(6),
            'calendar_p3': t.to_calendar(3),
        })
    return entries


def generate_parse_baseline():
    """Alternative input string formats accepted by the Time constructor -> ET."""
    strings = [
        # ISO DOY variants
        '2019-150T00:00:00', '2019-150T00:00:00.123', '2019-150T00:00',
        '2019-1T1:2:3', '  2019-150T00:00:00.000  ',
        # ISO calendar
        '2019-09-15T12:34:56', '2019-09-15T12:34:56.789', '2019-09-15 12:34:56.123456',
        '2019-09-15', '2019-09-15 12:34', '2016-12-31 23:59:60.5',
        # US-style and calendar-name formats
        '09/15/2019 12:34:56', '09/15/2019', '9/5/2019 1:2:3',
        '2019 SEP 15 12:34:56', '2019 SEP 15 12:34:56.789', 'SEP 15, 2019 12:34:56',
        '1 JAN 2020', '2020 JAN 1 12:00', 'JUL 4, 2003 11:00 PM', 'JUL 4, 2003 11:00:12.5 AM',
        # Julian dates
        'JD 2458850.5', '2458850.5 JD', '2460492.959134080 JD TDB',
        # TDB/TDT scales (note: SPICE rejects the "T" delimiter combined with a scale suffix)
        '2020-001//12:00:00 TDB', '2020-01-01 12:00:00 TDB', '2020-01-01 12:00:00 TDT',
        # leap second string
        '2016-366T23:59:60', '2016-366T23:59:60.999',
    ]
    entries = []
    for s in strings:
        entries.append({'input': s, 'et': Time(s).to_et()})
    return entries


def generate_misc_baseline():
    """GPS, timezones, ISO week day: SPICE-free behaviors with non-trivial logic."""
    gps_entries = []
    for utc in ['1980-006T00:00:00', '1985-100T12:34:56.789', '2005-001T00:00:00',
                '2016-366T23:59:59', '2017-001T00:00:00', '2021-150T07:08:09.123456']:
        t = Time(utc)
        gps_entries.append({
            'utc': t.to_utc(6),
            'gps': t.to_gps(),
            'gps_p6': t.to_gps(6),
            'gps_seconds': t.to_gps_seconds(),
            'from_gps_roundtrip': Time.from_gps(t.to_gps(6)).to_utc(6),
        })

    tz_entries = []
    tz_names = ['America/Los_Angeles', 'Etc/GMT+8', 'Etc/GMT+7', 'Asia/Kolkata',
                'America/Adak', 'Australia/Sydney', 'Europe/Paris']
    # includes instants around US DST transitions
    for utc in ['2020-002T00:00:00', '2021-073T09:59:59', '2021-073T10:00:01',
                '2021-311T08:59:59', '2021-311T09:00:01', '1999-200T15:30:00']:
        t = Time(utc)
        entry = {'utc': t.to_utc(3), 'pt': t.to_pt(), 'pst': t.to_pst(), 'pdt': t.to_pdt(),
                 'ist': t.to_indian_std_time()}
        entry['zones'] = {name: t.to_timezone(name) for name in tz_names}
        # from_timezone round trip
        entry['from_pt'] = Time.from_pt(t.to_pt()).to_utc(3)
        tz_entries.append(entry)

    week_entries = []
    for (y, w, d) in [(2019, 30, 4), (2019, 43, 1), (2021, 1, 1), (2020, 53, 7), (2016, 52, 5)]:
        week_entries.append({'year': y, 'week': w, 'day': d,
                             'utc': Time.from_iso_week_day(y, w, d).to_utc(3)})

    return {'gps': gps_entries, 'timezones': tz_entries, 'iso_week_day': week_entries}


def generate_mission_baseline(name, kernels, spacecraft_id, sol_range, surface_et_range,
                              owlt_utcs, has_surface=True):
    """LMST/LTST/SCLK/OWLT samples for one mission's kernel set."""
    Time.reload_kernels(kernels)
    Time.set_spacecraft_id_and_lmst_id(spacecraft_id)

    data = {'spacecraft_id': spacecraft_id, 'kernels': [os.path.relpath(k, TEST_DIR) for k in kernels]}

    if has_surface:
        lmst_entries = []
        for sol in sol_range:
            for tod in ['00:00:00', '05:04:03.210', '11:59:59.999', '12:00:00', '23:59:59']:
                lmst = 'Sol-{:04d}M{}'.format(sol, tod)
                t = Time(lmst)
                lmst_entries.append({
                    'lmst': lmst,
                    'et': t.to_et(),
                    'lmst_p3': t.to_lmst(3),
                    'lmst_p6': t.to_lmst(6),
                    'fractional_sols': t.to_fractional_sols(),
                })
        data['lmst'] = lmst_entries

        # landing-site SPKs only cover part of the mission, so skip sols outside coverage
        ltst_entries = []
        for sol in sol_range:
            t = Time('Sol-{:04d}M13:30:00'.format(sol))
            try:
                ltst_entries.append({'et': t.to_et(), 'ltst': t.to_ltst()})
            except JplTimeError:
                pass
        data['ltst'] = ltst_entries

    sclk_entries = []
    et_start, et_end = surface_et_range
    for i in range(12):
        et = et_start + (et_end - et_start) * i / 11.0
        t = Time(et)
        entry = {'et': et, 'sclk': t.to_sclk(), 'sclkd': t.to_sclkd()}
        entry['from_sclk_et'] = Time.from_sclk(entry['sclk']).to_et()
        entry['from_sclkd_et'] = Time.from_sclkd(entry['sclkd']).to_et()
        sclk_entries.append(entry)
    data['sclk'] = sclk_entries

    owlt_entries = []
    for utc in owlt_utcs:
        t = Time(utc)
        owlt_entries.append({
            'utc': utc,
            'ert': t.to_ert(),
            'ett': t.to_ett(),
            'upleg': Time.upleg(t).to_seconds(),
            'downleg': Time.downleg(t).to_seconds(),
            'rtlt': Time.rtlt(t).to_seconds(),
            'from_ert_et': Time.from_ert(utc).to_et(),
            'from_ett_et': Time.from_ett(utc).to_et(),
        })
    data['owlt'] = owlt_entries

    return data


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # SPICE-free scope: only needs the leap second kernel
    Time.reload_kernels([os.path.join(INPUTS, 'm2020_dev_kernels', 'm2020.tls')])
    baselines = {
        'utc_et.json': generate_utc_et_baseline(),
        'parse.json': generate_parse_baseline(),
        'misc.json': generate_misc_baseline(),
    }

    # mission kernel scope
    baselines['mission_m2020.json'] = generate_mission_baseline(
        'm2020', M2020_KERNELS, -168,
        sol_range=[0, 1, 10, 100, 500, 1000],
        surface_et_range=(Time('2021-060T00:00:00').to_et(), Time('2023-001T00:00:00').to_et()),
        owlt_utcs=['2021-150T00:00:00', '2022-001T12:00:00'])

    baselines['mission_msl.json'] = generate_mission_baseline(
        'msl', MSL_KERNELS, -76,
        sol_range=[0, 1, 100, 1000, 2000],
        surface_et_range=(Time('2013-001T00:00:00').to_et(), Time('2019-001T00:00:00').to_et()),
        owlt_utcs=['2015-150T00:00:00'])

    baselines['mission_nsyt.json'] = generate_mission_baseline(
        'nsyt', NSYT_KERNELS, -189,
        sol_range=[0, 1, 100, 300],
        surface_et_range=(Time('2019-001T00:00:00').to_et(), Time('2019-180T00:00:00').to_et()),
        owlt_utcs=['2019-100T00:00:00'])

    baselines['mission_psyche.json'] = generate_mission_baseline(
        'psyche', PSYCHE_KERNELS, -255,
        sol_range=[],
        surface_et_range=(Time('2023-300T00:00:00').to_et(), Time('2024-001T00:00:00').to_et()),
        owlt_utcs=[], has_surface=False)

    for filename, data in baselines.items():
        path = os.path.join(OUTPUT_DIR, filename)
        with open(path, 'w') as f:
            json.dump(data, f, indent=1)
        size_kb = os.path.getsize(path) / 1024.0
        count = len(data) if isinstance(data, list) else len(json.dumps(data))
        print('wrote {} ({:.0f} KB)'.format(path, size_kb))


if __name__ == '__main__':
    main()
