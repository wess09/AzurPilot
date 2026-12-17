import os
import unittest
from unittest.mock import patch

from module.base import blas_threads


class TestBlasThreads(unittest.TestCase):
    def test_windows_limits_default_and_is_idempotent(self):
        with patch.object(blas_threads.sys, 'platform', 'win32'), patch.dict(os.environ, {}, clear=True):
            blas_threads.configure_blas_threads()
            blas_threads.configure_blas_threads()
            self.assertEqual(os.environ['OPENBLAS_NUM_THREADS'], '1')

    def test_preserves_explicit_blas_settings(self):
        for key in ('OPENBLAS_NUM_THREADS', 'OPENBLAS_DEFAULT_NUM_THREADS',
                    'GOTO_NUM_THREADS', 'OMP_NUM_THREADS'):
            with self.subTest(key=key), patch.object(blas_threads.sys, 'platform', 'win32'), patch.dict(
                os.environ, {key: '4'}, clear=True
            ):
                blas_threads.configure_blas_threads()
                self.assertEqual(dict(os.environ), {key: '4'})

    def test_other_platforms_are_unchanged(self):
        for platform in ('linux', 'darwin'):
            with self.subTest(platform=platform), patch.object(blas_threads.sys, 'platform', platform), patch.dict(
                os.environ, {}, clear=True
            ):
                blas_threads.configure_blas_threads()
                self.assertNotIn('OPENBLAS_NUM_THREADS', os.environ)
