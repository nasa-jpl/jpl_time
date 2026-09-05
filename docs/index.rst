jpl_time
========

jpl_time provides ``Time`` and ``Duration`` classes for spacecraft time
conversions and math. Basic operations (UTC parsing and formatting, TAI/GPS/ET
conversions, time zones, time and duration math) work out of the box with a
built-in leap second table; mission-specific conversions (SCLK, LMST from
kernels, LTST, one-way light time) use SPICE kernels.

.. toctree::
   :maxdepth: 2
   :caption: Contents:

   user_guide
   developer_guide
   api

Indices and tables
==================

* :ref:`genindex`
* :ref:`modindex`
* :ref:`search`
