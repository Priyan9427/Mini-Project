"""
Process-wide reentrant synchronization lock for C-level netCDF4 / HDF5 I/O.

The underlying C libraries (`libnetcdf` / `libhdf5`) are not reliably thread-safe
when FastAPI worker threads or background tests concurrently open, read, or write
`.nc` files inside the same Python process.
"""

import threading

NETCDF_IO_LOCK = threading.RLock()
