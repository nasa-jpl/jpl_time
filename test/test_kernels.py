"""
Tests for kernel management, chronos config loading, and the pure-Python
leap second table (including its syncing with loaded .tls kernels).
"""

import os

import pytest

from jpl_time import KernelError, KernelMissingError, Time, load_chronos_config
from jpl_time import _leapseconds

from conftest import (INSIGHT_CHRONOS_FILE, M2020_CHRONOS_FILE, M2020_KERNELS,
                      M2020_LSK, requires_kernels)


@requires_kernels
class TestKernelManagement:
    def test_load_and_unload(self, no_kernels):
        Time.load_kernels(M2020_KERNELS)
        kernel_list = Time.get_all_loaded_kernels()
        assert len(kernel_list) == len(M2020_KERNELS)

        # unloading a kernel by basename
        Time.unload_kernel('m2020.tls')
        assert len(Time.get_all_loaded_kernels()) == len(kernel_list) - 1

        Time.unload_kernels(M2020_KERNELS)
        assert len(Time.get_all_loaded_kernels()) == 0

    def test_unload_missing_kernel(self, no_kernels):
        # does not raise by default
        Time.unload_kernel('not_a_kernel')
        with pytest.raises(KernelMissingError):
            Time.unload_kernel('not_a_kernel', error_if_not_found=True)

    def test_load_nonexistent_kernel(self, no_kernels):
        with pytest.raises(KernelError):
            Time.load_kernel('/no/such/kernel.tls')

    def test_load_kernel_type_checks(self, no_kernels):
        with pytest.raises(KernelError):
            Time.load_kernel(123)
        with pytest.raises(KernelError):
            Time.load_kernels('not-a-list.tls')

    def test_reload_kernels(self, no_kernels):
        Time.load_kernel(M2020_LSK)
        Time.reload_kernels(M2020_KERNELS)
        assert len(Time.get_all_loaded_kernels()) == len(M2020_KERNELS)

    def test_get_kernels_with_types(self, no_kernels):
        Time.load_kernel(M2020_LSK)
        kernels = Time.get_all_loaded_kernels_with_types()
        assert kernels[0]['type'] == 'TEXT'
        assert kernels[0]['kernel'].endswith('m2020.tls')

    def test_unload_by_type(self, no_kernels):
        Time.load_kernels(M2020_KERNELS)
        Time.unload_all_kernels('SPK')
        assert all(k['type'] != 'SPK' for k in Time.get_all_loaded_kernels_with_types())
        Time.unload_all_kernels()
        assert Time.get_all_loaded_kernels() == []


@requires_kernels
class TestChronosConfig:
    def test_load_chronos_config(self, no_kernels):
        # relative paths in chronos files, and getting SC/LMST ids from them
        load_chronos_config(INSIGHT_CHRONOS_FILE)
        assert Time.get_spacecraft_id() == -189
        assert Time.get_lmst_sclk_id() == -189900
        assert Time('2019-352T21:01:08.972').to_lmst(3) == 'Sol-0377M06:54:27.996'

        load_chronos_config(M2020_CHRONOS_FILE)
        assert Time.get_spacecraft_id() == -168
        assert Time.get_lmst_sclk_id() == -168900
        assert Time('2022-001T00:00:00').to_lmst(3) == 'Sol-0308M02:59:38.698'

    def test_load_chronos_config_missing(self, no_kernels, monkeypatch):
        # a nonexistent explicit path surfaces the file error directly
        with pytest.raises(OSError):
            load_chronos_config('/no/such/chronos.setup')

        # with no path and no CHRONOS_SETUP variables, a KernelError is raised
        for env in [e for e in os.environ if 'CHRONOS_SETUP' in e]:
            monkeypatch.delenv(env)
        with pytest.raises(KernelError):
            load_chronos_config()


class TestLeapSecondTable:
    def test_default_table_used_without_kernels(self, no_kernels):
        table = _leapseconds.get_table()
        assert len(table.delta_at) == 28
        assert table.delta_at[-1] == (37, (2017, 1, 1))
        # conversions work with no kernels loaded
        assert Time('2020-002T00:00:00').to_utc() == '2020-002T00:00:00.000'

    @requires_kernels
    def test_lsk_load_and_unload_syncs_table(self, no_kernels):
        default_table = _leapseconds.get_table()
        Time.load_kernel(M2020_LSK)
        loaded_table = _leapseconds.get_table()
        assert loaded_table is not default_table
        assert loaded_table.delta_at == default_table.delta_at

        Time.unload_kernel('m2020.tls')
        assert len(_leapseconds.get_table().delta_at) == 28

    def test_utc_et_consistency_with_and_without_lsk(self, no_kernels):
        et_without = Time('2022-100T12:13:14.567').to_et()
        if _leapseconds.looks_like_lsk(M2020_LSK):
            Time.load_kernel(M2020_LSK)
            assert Time('2022-100T12:13:14.567').to_et() == et_without

    def test_load_lsk_file_rejects_non_lsk(self, no_kernels, tmp_path):
        bad = tmp_path / 'not_an_lsk.tls'
        bad.write_text('no leap second data here')
        with pytest.raises(_leapseconds.LeapSecondParseError):
            _leapseconds.load_lsk_file(str(bad))
