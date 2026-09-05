"""
Shared fixtures for the jpl_time test suite.

Tests that need SPICE kernels use the kernel sets under test/inputs and are
marked to skip when those files are not available. All tests get automatic
cleanup of the mutable class-level defaults (comparison precision, output
precision, spacecraft ids) so tests cannot leak state into each other.
"""

import os

import pytest
import spiceypy as spice

from jpl_time import Duration, Time
from jpl_time import _lmst
import jpl_time._time

TEST_DIR = os.path.dirname(os.path.abspath(__file__))
INPUTS = os.path.join(TEST_DIR, 'inputs')
REGRESSION_DATA = os.path.join(TEST_DIR, 'regression_data')


def kernel_paths(subdir, names):
    return [os.path.join(INPUTS, subdir, n) for n in names]


M2020_KERNELS = kernel_paths('m2020_dev_kernels', [
    'm2020.tls', 'M2020_SCLKSCET.NOMNM.tsc', 'm2020_lmst_dev00_v3.tsc',
    'de430s.bsp', 'm2020_ls_dev00_iau2000_v3.bsp', 'm2020_atls_dev00_v3.bsp',
    'm2020_tp_dev00_iau2000_v3.tf',
]) + kernel_paths('common_kernels', ['pck00010.tpc', 'mar097.bsp'])

M2020_GST_KERNELS = kernel_paths('m2020_kernels_jez_v3', [
    'de438s.bsp', 'm2020.tf', 'm2020.tls', 'm2020.tsc', 'm2020_atls_jez_v3.bsp',
    'm2020_FMAresponse_JEZ_20200717_P000.cruise.bsp',
    'm2020_FMAresponse_JEZ_20200717_P000.edl.bsp', 'm2020_lmst_jez_v3.tsc',
    'm2020_ls_jez_iau2000_v3.bsp', 'm2020_tp_jez_iau2000_v3.tf',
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

M2020_LSK = os.path.join(INPUTS, 'm2020_dev_kernels', 'm2020.tls')

M2020_CHRONOS_FILE = os.path.join(INPUTS, 'chronos_config_files', 'chronos.m2020_multiple_paths')
INSIGHT_CHRONOS_FILE = os.path.join(INPUTS, 'chronos_config_files', 'chronos.insight_test')

def _is_lfs_pointer(path):
    """The kernels are stored in git-lfs; without 'git lfs pull' a checkout
    contains small pointer text files instead of the real kernels."""
    try:
        return os.path.getsize(path) < 512 and open(path, 'rb').read(12) == b'version http'
    except OSError:
        return False


_ALL_KERNELS = M2020_KERNELS + M2020_GST_KERNELS + MSL_KERNELS + NSYT_KERNELS + PSYCHE_KERNELS
KERNELS_AVAILABLE = all(os.path.isfile(k) and not _is_lfs_pointer(k) for k in _ALL_KERNELS)

# marker for tests that need the SPICE kernels in test/inputs
requires_kernels = pytest.mark.skipif(
    not KERNELS_AVAILABLE, reason='SPICE kernels in test/inputs are not available (git lfs pull needed?)')


def _reset_mission_state():
    """Unloads all kernels and clears all mission configuration."""
    Time.unload_all_kernels()
    Time.SPACECRAFT_ID = None
    Time.LMST_SCLK_ID = None
    Time.LMST_FRACTIONAL_PART = 100000
    _lmst.clear_linear_epochs()
    jpl_time._time.LMST_EPOCH_TO_SCID_DICT.clear()
    jpl_time._spice.SCLK_FRACTIONAL_PART_TO_SCID_DICT.clear()


@pytest.fixture(autouse=True)
def reset_class_defaults():
    """Restores the mutable Time/Duration class defaults after every test."""
    yield
    Time.COMPARISON_PRECISION = Duration('00:00:00.000999')
    Time.OUTPUT_DECIMAL_PRECISION = 3
    Duration.DURATION_EPSILON = .000999
    Duration.DURATION_DECIMAL_PRECISION = 3


def _snapshot_mission_state():
    """Records the loaded kernels and mission ids so they can be put back."""
    kernels = [spice.kdata(i, 'ALL')[0] for i in range(spice.ktotal('ALL'))]
    return kernels, Time.SPACECRAFT_ID, Time.LMST_SCLK_ID, Time.LMST_FRACTIONAL_PART


def _restore_mission_state(snapshot):
    kernels, spacecraft_id, lmst_sclk_id, lmst_fractional_part = snapshot
    Time.reload_kernels(kernels)
    Time.SPACECRAFT_ID = spacecraft_id
    Time.LMST_SCLK_ID = lmst_sclk_id
    Time.LMST_FRACTIONAL_PART = lmst_fractional_part


@pytest.fixture
def no_kernels():
    """Guarantees a SPICE-free state (no kernels, no ids), then puts back
    whatever was loaded before: the legacy time_test module loads its kernels
    at import time and expects them for the rest of the session."""
    snapshot = _snapshot_mission_state()
    _reset_mission_state()
    yield
    _restore_mission_state(snapshot)


@pytest.fixture
def m2020(no_kernels):
    """Loads the M2020 dev kernel set and sets the M2020 ids."""
    Time.reload_kernels(M2020_KERNELS)
    Time.set_spacecraft_id_and_lmst_id(-168)
    yield


@pytest.fixture
def m2020_gst(no_kernels):
    """Loads the M2020 jezero v3 kernel set (used by the GST tests)."""
    Time.reload_kernels(M2020_GST_KERNELS)
    Time.set_spacecraft_id_and_lmst_id(-168)
    yield


@pytest.fixture
def msl(no_kernels):
    """Loads the MSL kernel set and sets the MSL ids."""
    Time.reload_kernels(MSL_KERNELS)
    Time.set_spacecraft_id_and_lmst_id(-76)
    yield


@pytest.fixture
def nsyt(no_kernels):
    """Loads the InSight kernel set and sets the InSight ids."""
    Time.reload_kernels(NSYT_KERNELS)
    Time.set_spacecraft_id_and_lmst_id(-189)
    yield


@pytest.fixture
def psyche(no_kernels):
    """Loads the Psyche kernel set (SCLK only, no surface kernels)."""
    Time.reload_kernels(PSYCHE_KERNELS)
    Time.set_spacecraft_id(-255)
    yield


@pytest.fixture
def lsk_only(no_kernels):
    """Loads only a leapseconds kernel (enables the spice str2et fallback)."""
    Time.load_kernel(M2020_LSK)
    yield
