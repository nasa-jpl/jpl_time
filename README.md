# jpl_time

jpl_time is a Python library which allows users to perform conversions and math with times and durations. The library can be imported into Python scripts or run as an executable (`jpl_time`).

Since version 2.0, most operations work **without any SPICE kernels**: a leap second table equivalent to the current NAIF leapseconds kernel is built in, and UTC parsing/formatting, TAI/GPS/ET conversions, time zones, and all time/duration math are computed in pure Python with outputs identical to the previous SPICE-based implementation. SPICE kernels are only needed for mission-specific conversions: SCLK, kernel-based LMST, LTST, and one-way light time (ERT/ETT/upleg/downleg/RTLT).

Full documentation (user guide, developer guide, API reference) is in the `docs/` directory and can be built with Sphinx (`pip install sphinx && make html` from `docs/`).

# Installing jpl_time

jpl_time requires Python 3.9 or later:

```
pip3 install jpl_time
```

The only dependency is spiceypy, which is installed automatically (on Python 3.9 and 3.10, pip selects an older spiceypy release, since spiceypy 7.0 dropped Python 3.9 and 8.1.1 dropped 3.10). To update to the latest version:

```
pip3 install -U jpl_time
```

# What needs kernels and what doesn't

No kernels needed:
- Creating `Time` objects from UTC/ISO/Julian date strings, datetimes, ET seconds, GPS, time zones
- All UTC output formats: `to_utc()`, `to_isoc()`, `to_julian()`, `to_calendar()`, `to_utc_strftime()`
- ET, TAI and GPS conversions, time zone conversions (`to_pt()`, `to_timezone()`, ...)
- Time and Duration math, comparisons, rounding, epochs (`EpochRelativeTime`)
- LMST, if you configure a sol-0 epoch (see "LMST without kernels" below)

Kernels needed:
- `to_sclk`, `to_sclkd`, `from_sclk`, `from_sclkd` (SCLK kernel)
- `to_lmst`, `from_lmst` via the mission LMST SCLK kernel
- `to_ltst`, `from_ltst` (landing site SPK + PCK)
- `to_ert`, `to_ett`, `from_ert`, `from_ett`, `upleg`, `downleg`, `rtlt` (SPK kernels)

## Leap seconds
The built-in leap second table matches the current NAIF leapseconds kernel. If a new leap second is announced, load the updated kernel and it takes precedence over the built-in table:

```python
Time.load_kernel('/path/to/naif0013.tls')
```

# Loading Kernels

SPICE kernels are files which SPICE uses to calculate positions and times. There are kernels for leap seconds, spacecraft position, spacecraft clock conversions, and several others. Kernels can be loaded directly or by having jpl_time parse a CHRONOS config file.

## Default Chronos config import
By default when importing or running jpl_time, the library checks for environment variables containing `CHRONOS_SETUP` and loads the kernels from any config files they point to, also setting the spacecraft ID and LMST SCLK ID. This works by default for M2020, MSL, InSight, and any other mission where the CHRONOS_SETUP environment variable is set correctly. If no config is found, the library still works for all non-kernel operations. To set it up locally:

```
setenv CHRONOS_SETUP <path to chronos config file>   # tcsh
export CHRONOS_SETUP=<path to chronos config file>   # bash
```

## Downloading the latest NAIF kernels from the CLI
This feature is currently only available for InSight, MSL and M2020. Running `jpl_time -f <mission>` will grab the latest kernels from NAIF and then print the command needed to set the CHRONOS_SETUP environment variable. For example:
```
jpl_time -f m2020
```
To check if you are using the latest kernels:
```
jpl_time -l
```

## Checking and downloading the latest kernels from a Python script
```python
from jpl_time import Time, Duration, load_chronos_config, download_latest_kernels, check_for_latest_kernels
if check_for_latest_kernels(): # this returns a list of missing kernels, empty is good
    chronos_setup_path = download_latest_kernels('m2020')
    load_chronos_config(chronos_setup_path)
```

## Loading a CHRONOS config file
```python
from jpl_time import load_chronos_config
load_chronos_config()                          # find config via CHRONOS_SETUP env vars
load_chronos_config('/path/to/chronos.m2020')  # or explicit path
```

## Loading SPICE kernels directly
```python
Time.load_kernels(kernel_list)   # list of kernel paths
Time.load_kernel(kernel)         # single kernel
Time.reload_kernels(kernel_list) # unload everything, then load these
```

## Creating a Chronos config file
A Chronos config file is a meta kernel which has a specific format. The important pieces of information are the kernel locations and the spacecraft NAIF ID. An example:
```
\begindata

   PATH_VALUES       = ('/path/to/kernels/')
   PATH_SYMBOLS      = ('KERNELS')
   KERNELS_TO_LOAD   = ('$KERNELS/m2020.tls',
                        '$KERNELS/m2020.tsc',
                        '$KERNELS/m2020_lmst_ops210303_v1.tsc',
                        '$KERNELS/de438s.bsp',
                        '$KERNELS/mar097.bsp',
                        '$KERNELS/pck00010.tpc'
                       )

   SPACECRAFT_ID    = -168
\begintext
```

# Configuring for a Spacecraft

## Updating the default values
### Surface missions
Set the spacecraft ID and LMST SCLK ID (the spacecraft ID followed by 900):
```python
Time.set_spacecraft_id_and_lmst_id(-168)
```
### Other missions
```python
Time.set_spacecraft_id(-168)
```
`load_chronos_config` sets both automatically from the config file. Most conversion methods also accept a `spacecraft_id` or `lmst_sclk_id` argument for multi-spacecraft scripts.

# Time Class
# Creating Time objects
Time objects can be created by passing a string, `datetime.date`, `datetime.datetime`, or number of ET seconds to the constructor, or by calling static `from_x` methods. The `strptime` method can parse any custom format.

## Using the Time constructor
```python
t1 = Time('2019-150T00:00:00')
t2 = Time('09/15/2019 12:34:56')
t3 = Time('Sol-250M00:00:00')
t4 = Time('2019 SEP 15 12:34:56')
t5 = Time('JD 2458850.5')

dt = datetime(2019, 9, 15)
t6 = Time(dt)
```
Under the hood, all times are stored as ephemeris seconds past the J2000 epoch (ET/TDB), representing the SCET time.

## Using static Time methods to create Time objects
```python
t1 = Time.from_sclk('1/0694267269-12059')
t2 = Time.from_sclkd(694267269.1840057)
t3 = Time.from_pt('2019-150T00:00:00')
t4 = Time.from_gps('2019-150T00:00:00')
t5 = Time.from_ert('2019-150T00:00:00')
t6 = Time.from_ett('2019-150T00:00:00')
t7 = Time.from_gps_seconds(1293494418)
t8 = Time.from_timezone('2019-150T09:00:00', 'Asia/Kolkata')
t9 = Time.from_ltst('Sol-150T00:00:00')
t10 = Time.from_iso_week_day(2019, 30, 4)
```

## Creating time objects using strptime
`Time.strptime` wraps `datetime.strptime`, so the same format options apply — even weird requirements such as converting `2019wk43-1` to the Monday of week 43 in 2019. See https://docs.python.org/3/library/datetime.html#strftime-strptime-behavior

# Conversions
Time objects can be converted to different formats by calling instance methods. Note that most to_x methods return either strings or floats.

## Basic Earth time conversions
```python
t = Time('2020-002T00:00:00')

t.to_string() == '2020-002T00:00:00.000'
t.to_scet() == '2020-002T00:00:00.000'
t.to_utc() == '2020-002T00:00:00.000'
t.to_isoc() == '2020-01-02T00:00:00.000'
t.to_julian() == 'JD 2458850.500'
t.to_calendar() == '2020 JAN 02 00:00:00.000'

t.to_pt() == '2020-001T16:00:00.000'
t.to_indian_std_time() == '2020-002T05:30:00.000'
t.to_timezone('America/Adak') == '2020-001T14:00:00.000'

t.to_utc_strftime('%m/%d/%Y, %H:%M:%S') == '01/02/2020, 00:00:00'
```

## OWLT conversions
```python
ert_time = Time.from_ert('2021-150T00:00:00')
ett_time = Time.from_ett('2021-150T00:00:00')

ert_time.to_scet() == '2021-149T23:41:23.208'
ert_time.to_ert() == '2021-150T00:00:00.000'

ett_time.to_scet() == '2021-150T00:18:36.728'
ett_time.to_ett() == '2021-150T00:00:00.000'

t = Time('2020-001T00:00:00')
owlt_earth_to_spacecraft = Time.upleg(t)
owlt_spacecraft_to_earth = Time.downleg(t)
```

## Mars time conversions
```python
t = Time('2022-001T00:00:00')
t.to_lmst() == 'Sol-0308M02:59:38.698'
t.to_ltst() == 'Sol-0308T03:32:42'

format_string1 = 'Sol-{0:04d}M{1:02d}:{2:02d}:{3:06.3f}'
format_string2 = 'SOL {0:04d} {1:02d}:{2:02d}:{3:09.6f}'
t.to_lmst_strftime(format_string1) == 'Sol-0308M02:59:38.698'
t.to_lmst_strftime(format_string2) == 'SOL 0308 02:59:38.698040'

Time('Sol-150M11:55:00').to_lmst_am_pm() == 'AM'
Time('Sol-150M23:55:00').to_lmst_am_pm() == 'PM'
```

## LMST without kernels
Mission LMST SCLK kernels are a single linear segment: a sol-0 epoch plus a rate of 88775.244 seconds per sol. If you configure the sol-0 epoch, all LMST conversions work with no kernels and match the kernel results exactly:
```python
Time.set_lmst_epoch('2021-049T20:16:14.822')  # SCET of Sol-0000M00:00:00

Time('Sol-0100M07:08:09').to_utc()
Time('2022-001T00:00:00').to_lmst()
```
A loaded LMST SCLK kernel always takes precedence over the configured epoch.

# Specifying number of decimal places to output
There are two ways to specify the number of decimals when outputting a string: updating the default value or passing it as an argument to the to_x() methods. Note that times are rounded, not truncated (call `floor` to truncate).

```python
t = Time('Sol-0308M02:59:38.698')

# the default is 3
t.to_lmst() == 'Sol-0308M02:59:38.698'

Time.set_output_decimal_precision(-1)
t.to_lmst() == 'Sol-0308M02:59:40'

Time.set_output_decimal_precision(0)
t.to_lmst() == 'Sol-0308M02:59:39'

Time.set_output_decimal_precision(6)
t.to_lmst() == 'Sol-0308M02:59:38.698000'

# or per call
t.to_lmst(0) == 'Sol-0308M02:59:39'
t.to_lmst(1) == 'Sol-0308M02:59:38.7'
```

# Rounding Time objects
The `round`, `ceil`, and `floor` instance methods return a new time object rounded to an input Duration resolution:
```python
t1 = Time('2020-365T12:26:49.972')

t1.round(Duration('1T00:00:00')) == Time('2020-366T00:00:00')
t1.round(Duration('01:00:00')) == Time('2020-365T12:00:00')
t1.round(Duration('00:01:00')) == Time('2020-365T12:27:00')
t1.round(Duration('00:00:01')) == Time('2020-365T12:26:50')
```

You can also round/ceil/floor LMST times. Note that the M in the duration string represents a mars duration.
```python
lmst = Time('Sol-1234M12:34:56.123')

lmst.round_lmst(Duration('1M00:00:00')) == Time('Sol-1235M00:00:00')
lmst.round_lmst(Duration('M01:00:00')) == Time('Sol-1234M13:00:00')
lmst.floor_lmst(Duration('M00:01:00')) == Time('Sol-1234M12:34:00')
lmst.ceil_lmst(Duration('M00:00:01')) == Time('Sol-1234M12:34:57')
```

# Min and Max methods
The Python min and max methods work on lists of Times or Durations, using the current comparison precision:
```python
min(time_list), max(time_list)
```

# Converting to/from hours since epoch
## Mars hours to/from Sol 0
```python
Time('Sol-0010M00:00:00').to_fractional_sols() * 24 == 240.0
Time.from_fractional_sols(240 / 24) == Time('Sol-0010M00:00:00')
```

## Earth duration from any epoch
```python
d = Time('2020-001T00:00:00') - Time('2019-001T00:00:00')
d.to_seconds() == 31536000.0
d.to_minutes() == 525600.0
d.to_hours() == 8760.0
d.to_days() == 365.0
```

# Duration Class
# Creating Duration objects
Duration objects can be created from a string, float, int, timedelta, or another Duration. All of the following represent 2 hours:
```python
d = Duration('02:00:00')
d = Duration('00:120:00')
d = Duration('00:00:7200')
d = Duration(7200)
d = Duration(datetime.timedelta(hours=2))
```
Mars durations have an M in front of the time of day:
```python
d = Duration('M02:00:00')
d = Duration('5M00:00:00')
```

## Conversions and string outputs
```python
Duration(5.5).to_string() == '00:00:05.500'
Duration(-1).to_string() == '-00:00:01.000'
Duration('5T00:00:01').to_string() == '5T00:00:01.000'
Duration('50:00:00').to_string() == '2T02:00:00.000'

Duration('M00:00:01').to_seconds() == 1.0274912517
Duration('01:00:00').to_minutes() == 60
Duration('1M00:00:00').to_mars_dur() == '1M00:00:00.000'
```

## Custom Formats
There are strfdelta and mars_strfdelta methods for custom duration formats:
```python
# {0} = sign, {1} = days/sols, {2} = hours, {3} = minutes, {4} = seconds (float)
d.strfdelta('{1:02d}T{2:02d}:{3:02d}:{4:06.3f}') == '03T04:05:06.789'
d.mars_strfdelta('{0}{1:04d}M{2:02d}:{3:02d}:{4:06.3f}') == '-003M04:05:06.789'
```

## Rounding Durations
```python
d = Duration('06:03:59.972')

d.round(Duration('01:00:00')) == Duration('06:00:00')
d.ceil(Duration('01:00:00')) == Duration('07:00:00')
d.floor(Duration('00:01:00')) == Duration('06:03:00')
```

# Math with Time and Duration objects
```python
t = Time('2019-150T00:00:00')
d = Duration('1T12:00:00')

(t + d).to_string() == '2019-151T12:00:00.000'
(t - d).to_string() == '2019-148T12:00:00.000'
d + d == Duration('3T00:00:00')
Duration(1) * 5 == Duration('00:00:05')
Duration('01:00:00') / Duration('00:01:00') == 60.0
Duration('01:00:00') / 60.0 == Duration('00:01:00')
```

# Epoch-Relative Times
Named epochs can be registered and used to create times relative to them:
```python
from jpl_time import EpochRelativeTime

EpochRelativeTime.add_epoch('LANDING', Time('2021-049T20:16:14'))
t = EpochRelativeTime('LANDING+1T00:00:00')
t.to_string()   # 'LANDING+1T00:00:00.000'
t.to_utc()      # absolute UTC string
```

Epochs may themselves be defined relative to other epochs, including in epoch CVF files (in any order):
```
/PB1_DLTERM_096
"const" 2029-349T11:45:00.000

/SPTG_NADIR_TURN
"const" PB1_DLTERM_096-00:51:35.000
```
Relative epochs keep their relative form when a CVF is written back out, and removing an epoch also removes all epochs defined relative to it.

# Comparing Times and Durations
Times and Durations can be compared with ==, !=, <, >, <=, >=. Because values are stored as floats, comparisons use a configurable "comparison precision" (default 1 millisecond):
```python
Time.set_comparison_precision(Duration('00:00:00.001'))
Duration.set_comparison_precision(0.001)

Time('2022-001T00:00:00') == Time('2022-001T00:00:00.0001')
Time('2022-001T00:00:00') != Time('2022-001T00:00:00.001')

# check if two times are within a duration of each other
Duration.abs(t1 - t2) <= Duration('1T00:00:00')
```

# Command Line Interface
```
jpl_time -t 2022-001T00:00:00              # print the time in all formats
jpl_time -t 2022-001T00:00:00 -o lmst      # print a single output type
jpl_time -t Sol-0100M00:00:00 -a 01:30:00  # add a duration
jpl_time -n                                # current time
jpl_time -k                                # print loaded kernels
jpl_time -f m2020                          # download latest kernels from NAIF
jpl_time -l                                # check for latest kernels
```
Without kernels the CLI converts all Earth time formats and prints `N/A` for kernel-dependent ones.

To run the CLI locally, install with pip3 and make sure the pip bin directory is on your PATH. Setting `CHRONOS_SETUP` (see Loading Kernels) enables the mission-specific conversions.

# Changes in 2.0
- Python 3.9+ only (Python 2.7 support removed)
- Most operations no longer require SPICE kernels; outputs are identical to 1.x
- Built-in leap second table, updated automatically when a newer .tls kernel is loaded
- New: `Time.set_lmst_epoch()` enables kernel-free LMST
- The CLI works without kernels (kernel-dependent outputs show N/A)
- `pytz` dependency replaced with the standard library `zoneinfo`; unused dependencies (numpy, six, nose, tornado) dropped
- Type hints on the public API (the package ships `py.typed`, so mypy/pyright and IDEs pick them up)
- All public interfaces from 1.x are unchanged; `from jpl_time.jpl_time import Time` still works
