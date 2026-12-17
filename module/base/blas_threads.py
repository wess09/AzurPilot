"""Set the numeric library thread budget before NumPy or SciPy loads."""

import os
import sys


# NumPy and SciPy ship separate OpenBLAS pools on Windows. Each worker
# reserves a large buffer; AP mostly uses short vectors and small solves.
_BLAS_THREAD_OVERRIDES = (
    'OPENBLAS_NUM_THREADS', 'OPENBLAS_DEFAULT_NUM_THREADS',
    'GOTO_NUM_THREADS', 'OMP_NUM_THREADS',
)


def configure_blas_threads():
    if sys.platform == 'win32' and not any(key in os.environ for key in _BLAS_THREAD_OVERRIDES):
        os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
