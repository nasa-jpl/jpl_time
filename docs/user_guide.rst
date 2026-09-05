User Guide
==========

Installation
------------

.. code-block:: bash

   pip3 install jpl_time

jpl_time requires Python 3.9 or later. The only dependency is ``spiceypy``,
which pip installs automatically.

What needs kernels and what doesn't
-----------------------------------

Since version 2.0, jpl_time performs most operations in pure Python with a
built-in leap second table, so no SPICE kernels are needed for:

* creating ``Time`` objects from UTC/ISO strings, datetimes, Julian dates, etc.
* all UTC output formats (``to_utc``, ``to_isoc``, ``to_julian``,
  ``to_calendar``, ``to_utc_strftime``)
* ET, TAI, and GPS conversions
* time zone conversions (``to_pt``, ``to_timezone``, ...)
* all time and duration math, comparisons and rounding
* epoch-relative times

SPICE kernels are still required for conversions that depend on mission data:

* SCLK conversions (``to_sclk``, ``to_sclkd``, ``from_sclk``, ``from_sclkd``)
* LMST conversions using an LMST SCLK kernel (see below for the kernel-free
  linear LMST option)
* LTST conversions (``to_ltst``, ``from_ltst``)
* one-way light time (``to_ert``, ``to_ett``, ``upleg``, ``downleg``, ``rtlt``)

Leap seconds
------------

A leap second table equivalent to the current NAIF leapseconds kernel
(naif0012) is built in. If a new leap second is ever announced, load the
updated kernel and jpl_time will use it for all conversions:

.. code-block:: python

   Time.load_kernel('/path/to/naif0013.tls')

Loading kernels
---------------

Kernels can be loaded from a CHRONOS setup file (automatically located through
the ``CHRONOS_SETUP`` environment variable on mission systems), an explicit
config path, or directly:

.. code-block:: python

   from jpl_time import Time, load_chronos_config

   load_chronos_config()                        # use CHRONOS_SETUP env var
   load_chronos_config('/path/to/chronos.m2020')  # explicit config file
   Time.load_kernels(['/path/to/m2020.tls', '/path/to/m2020.tsc'])

The latest mission kernels can be downloaded from NAIF (M2020, MSL, InSight):

.. code-block:: python

   from jpl_time import check_for_latest_kernels, download_latest_kernels, load_chronos_config

   if check_for_latest_kernels():  # returns a list of missing kernels
       load_chronos_config(download_latest_kernels('m2020'))

Configuring a spacecraft
------------------------

.. code-block:: python

   Time.set_spacecraft_id_and_lmst_id(-168)  # surface missions (sets -168900 for LMST)
   Time.set_spacecraft_id(-168)              # orbiters (no LMST id needed)

``load_chronos_config`` sets both automatically from the config file.

Creating Time objects
---------------------

.. code-block:: python

   from datetime import datetime
   from jpl_time import Time, Duration

   t1 = Time('2019-150T00:00:00')       # ISO day-of-year
   t2 = Time('2019-09-15T12:34:56.789') # ISO calendar
   t3 = Time('09/15/2019 12:34:56')     # US-style
   t4 = Time('2019 SEP 15 12:34:56')    # month names
   t5 = Time('JD 2458850.5')            # Julian date
   t6 = Time('Sol-0250M00:00:00')       # LMST (needs an LMST kernel or epoch)
   t7 = Time(datetime(2019, 9, 15))     # datetime or date
   t8 = Time(694267269.184)             # ET seconds past J2000

   # other input formats through static methods
   t9  = Time.from_sclk('1/0694267269-12059')
   t10 = Time.from_sclkd(694267269.1840057)
   t11 = Time.from_pt('2019-150T00:00:00')
   t12 = Time.from_gps_seconds(1293494418)
   t13 = Time.from_timezone('2019-150T09:00:00', 'Asia/Kolkata')
   t14 = Time.from_ltst('Sol-150T00:00:00')
   t15 = Time.from_iso_week_day(2019, 30, 4)
   t16 = Time.strptime('2019wk43-1', '%Ywk%W-%w')  # any datetime format

Conversions
-----------

.. code-block:: python

   t = Time('2020-002T00:00:00')

   t.to_utc()                  # '2020-002T00:00:00.000'
   t.to_isoc()                 # '2020-01-02T00:00:00.000'
   t.to_julian()               # 'JD 2458850.500'
   t.to_calendar()             # '2020 JAN 02 00:00:00.000'
   t.to_pt()                   # '2020-001T16:00:00.000'
   t.to_timezone('America/Adak')
   t.to_utc_strftime('%m/%d/%Y, %H:%M:%S')

   # mars time (kernels or a configured LMST epoch required)
   t.to_lmst()                 # 'Sol-0308M02:59:38.698'
   t.to_ltst()                 # 'Sol-0308T03:32:42'
   t.to_lmst_strftime('SOL {0:04d} {1:02d}:{2:02d}:{3:09.6f}')

   # light time (SPK kernels required)
   t.to_ert()
   t.to_ett()
   Time.upleg(t)
   Time.downleg(t)

Kernel-free LMST
----------------

Mission LMST SCLK kernels define LMST as a single linear segment: a sol-0
epoch plus a fixed rate of 88775.244 seconds per sol. If you know the sol-0
epoch you can configure LMST without any kernels:

.. code-block:: python

   Time.set_lmst_epoch('2021-049T20:16:14.822')   # M2020 sol 0 (dev example)

   Time('Sol-0100M07:08:09').to_utc()
   Time('2022-001T00:00:00').to_lmst()

A loaded LMST SCLK kernel always takes precedence over the linear model, and
the linear model reproduces kernel LMST exactly for missions whose kernel is a
single linear segment (M2020, MSL, and InSight all are).

Durations and math
------------------

.. code-block:: python

   d = Duration('02:00:00')       # earth duration
   d = Duration('1T00:00:00')     # 1 day
   d = Duration('M02:00:00')      # 2 mars hours
   d = Duration(7200)             # seconds
   d = Duration(timedelta(hours=2))

   t2 = t + Duration('1T12:00:00')
   dt = t2 - t                    # Duration between times
   d * 2, d / 2, d / Duration('00:01:00'), d % Duration('00:00:01')

   d.to_seconds(), d.to_minutes(), d.to_hours(), d.to_days()
   d.to_string()                  # '02:00:00.000'
   d.to_mars_dur()                # '1M56:47:...' style mars duration
   d.strfdelta('{1:02d}T{2:02d}:{3:02d}:{4:06.3f}')

Rounding
--------

.. code-block:: python

   t.round(Duration('01:00:00'))   # also ceil() and floor()
   t.round_lmst(Duration('M01:00:00'))

Comparisons
-----------

Times and Durations compare with a configurable precision (default 1 ms):

.. code-block:: python

   Time.set_comparison_precision(Duration('00:00:00.001'))
   Duration.set_comparison_precision(0.001)

   Time('2022-001T00:00:00') == Time('2022-001T00:00:00.0001')  # True
   min(list_of_times), max(list_of_times)

Output precision
----------------

.. code-block:: python

   Time.set_output_decimal_precision(6)   # default for all to_x methods
   t.to_utc(0)                            # or per call

Epoch-relative times
--------------------

.. code-block:: python

   from jpl_time import EpochRelativeTime

   EpochRelativeTime.add_epoch('LANDING', Time('2021-049T20:16:14'))
   t = EpochRelativeTime('LANDING+1T00:00:00')
   t.to_string()   # 'LANDING+1T00:00:00.000'
   t.to_utc()      # absolute UTC string

Epochs may themselves be defined relative to other epochs, both through
``add_epoch`` and in epoch CVF files (in any order):

.. code-block:: python

   EpochRelativeTime.add_epoch('NADIR_TURN', EpochRelativeTime('LANDING+03:00:00'))

Relative epochs keep their relative form when a CVF is written back out
(``write_epoch_cvf``), and removing an epoch with ``remove_epoch`` also
removes all epochs defined relative to it.

Command line
------------

.. code-block:: bash

   jpl_time -t 2022-001T00:00:00              # print all formats
   jpl_time -t 2022-001T00:00:00 -o lmst      # single output type
   jpl_time -t Sol-0100M00:00:00 -a 01:30:00  # add a duration
   jpl_time -n                                # current time
   jpl_time -f m2020                          # download latest kernels
   jpl_time -l                                # check for latest kernels

Without kernels the CLI still converts all Earth time formats and prints
``N/A`` for kernel-dependent ones.
