Developer Guide
===============

Architecture
------------

The public API is defined in ``jpl_time/__init__.py`` and re-exported by the
legacy module path ``jpl_time.jpl_time`` (kept so that
``from jpl_time.jpl_time import Time`` continues to work). The implementation
lives in focused internal modules:

``_leapseconds.py``
    The pure-Python time core: the leap second table, the DELTET formula
    relating TAI/TDT/TDB, the UTC string parser (a ``str2et`` equivalent) and
    the UTC formatter (an ``et2utc`` equivalent). No SPICE.

``_duration.py``
    The ``Duration`` class. Stores a float number of Earth seconds. No SPICE.

``_time.py``
    The ``Time`` class. Stores ET (TDB) seconds past J2000. Uses
    ``_leapseconds`` for everything UTC/TAI-related and ``_spice`` for
    kernel-dependent conversions.

``_lmst.py``
    LMST string handling plus the linear (kernel-free) LMST model.

``_spice.py``
    Every spiceypy call in the library: kernel management and the SCLK, OWLT,
    LTST and kernel-LMST conversions. Whenever the loaded kernels change, the
    active leap second table is re-synced (see below).

``_epoch_relative.py``, ``_config.py``, ``_cli.py``, ``_exceptions.py``
    ``EpochRelativeTime``, CHRONOS config loading / NAIF kernel downloads, the
    command line interface, and the exception hierarchy.

``jpl_time_utilities/``
    Lower-level helpers kept at their historical import paths: shared
    constants and regexes (``time_globals``), CHRONOS setup parsing
    (``chronos_input_parsing``) and NAIF kernel fetching
    (``fetch_latest_kernels``).

How the SPICE-free time core works
----------------------------------

All times are stored as ET (TDB) seconds past J2000, exactly as before. The
conversion chain for a UTC string is::

    UTC calendar components -> naive UTC seconds -> (+ leap seconds) TAI -> (DELTET) ET

* **Leap seconds**: ``_leapseconds`` embeds the DELTA_AT table from the NAIF
  leapseconds kernel. Before the first table entry (1972) SPICE assumes one
  fewer leap second, and jpl_time reproduces that. Times inside a leap second
  format as ``23:59:60.xxx``.
* **DELTET**: ET - TAI = ``DELTA_T_A + K*sin(E)`` where ``E = M + EB*sin(M)``
  and ``M = M0 + M1*ET``. The TAI->ET direction inverts the relation by
  fixed-point iteration, matching CSPICE UNITIM to double precision (~3e-14 s).
* **Formatting** rounds in integer units of 10^-precision seconds on the TAI
  timeline, so rounding carries correctly across minutes/days/years and into
  leap seconds. Outputs match ``spice.et2utc`` exactly, except >100 years in
  the future at precision 6, where SPICE's own double-precision jitter can
  differ by 1 microsecond.
* **Parsing** supports the common ``str2et`` grammar (ISO day-of-year and
  calendar forms, US-style dates, month names, AM/PM, Julian dates, TDB/TDT
  scales, leap seconds). For exotic formats outside that grammar, the ``Time``
  constructor falls back to ``spice.str2et`` when a leapseconds kernel is
  loaded in SPICE.

Leap second kernel syncing
--------------------------

``Time.load_kernel``/``load_kernels``/``reload_kernels``/``unload_*`` all go
through ``_spice``, which after any change re-scans the loaded text kernels:
the most recently loaded leapseconds kernel is parsed into the active
pure-Python table, and if none is loaded the built-in default table is
restored. This keeps the pure-Python core and SPICE consistent no matter which
LSK is in use.

LMST models
-----------

``to_lmst``/``from_lmst`` first try the LMST SCLK kernel through SPICE. If the
kernel conversion fails and a linear epoch has been configured with
``Time.set_lmst_epoch``, the linear model is used: LMST seconds =
``(et - epoch_et) / rate`` with the kernel rate (88775.244 s/sol) by default.
Linear LMST is quantized to the kernel tick resolution (1e-5 mars seconds) so
its output strings match the kernel path exactly.

If a mission ever publishes an LMST kernel with multiple coefficient records
(a rate correction), the linear model will diverge from the kernel after the
correction; the kernel always takes precedence when loaded.

Adding a mission
----------------

Nothing mission-specific lives in the library: configure the NAIF ids
(``set_spacecraft_id_and_lmst_id``) and load the mission kernels. To support
``jpl_time -f <mission>`` downloads, add the mission to ``SUPPORTED_MISSIONS``
in ``jpl_time_utilities/fetch_latest_kernels.py`` (it must have a CHRONOS
setup directory on the NAIF server).

Testing
-------

.. code-block:: bash

   pip install -e .[dev]
   pytest

The suite has three layers:

* **Unit tests** (``test_duration.py``, ``test_time_*.py``, ``test_lmst.py``,
  ``test_epoch_relative.py``, ``test_cli.py``, ``test_kernels.py``): most run
  with no kernels loaded; kernel-dependent tests use the mission fixtures in
  ``conftest.py`` and skip automatically when ``test/inputs`` kernels are not
  available.
* **SPICE conversions** (``test_spice_conversions.py``): SCLK/OWLT/LTST/GST
  against the M2020/MSL/InSight/Psyche kernel sets, including regression cases
  from operational incidents.
* **Regression baselines** (``test_regression_baseline.py``): replays
  ``test/regression_data/*.json``, generated from jpl_time 1.4.5 by
  ``test/generate_regression_baseline.py``. These pin the compatibility
  contract — the SPICE-free implementation must reproduce the old SPICE-based
  outputs exactly. Regenerate the baselines only when intentionally changing
  behavior (e.g. a new leap second kernel).

State isolation: the ``no_kernels`` fixture guarantees a clean SPICE-free
state, and an autouse fixture restores the class-level defaults (comparison
precision, output precision) after every test.

Compatibility rules
-------------------

The 1.x public interface is frozen: do not remove or reorder existing
parameters, change return types, or alter output string formats. New
parameters must have defaults. ``jpl_time.jpl_time`` must keep re-exporting
the full public API.
