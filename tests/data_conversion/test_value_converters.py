# -*- coding: utf-8 -*-

"""
Unit tests for the value converters shipped in qudi.util.value_converters.

Copyright (c) 2021, the qudi developers. See the AUTHORS.md file at the top-level directory of this
distribution and on <https://github.com/Ulm-IQO/qudi-core/>

This file is part of qudi.

Qudi is free software: you can redistribute it and/or modify it under the terms of
the GNU Lesser General Public License as published by the Free Software Foundation,
either version 3 of the License, or (at your option) any later version.

Qudi is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY;
without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
See the GNU Lesser General Public License for more details.

You should have received a copy of the GNU Lesser General Public License along with qudi.
If not, see <https://www.gnu.org/licenses/>.
"""

import os
import tempfile
import unittest
from dataclasses import dataclass
from datetime import date, datetime, timezone

import numpy as np

from qudi.util.data_conversion import structure, unstructure
from qudi.util.value_converters.numpy_converters import npy_sidecar_dir


def round_trip(value, type_):
    return structure(unstructure(value), type_)


class TestCoreConverters(unittest.TestCase):

    def test_complex(self):
        self.assertEqual(round_trip(1 + 2j, complex), 1 + 2j)
        self.assertEqual(structure('(1+2j)', complex), 1 + 2j)

    def test_datetime(self):
        value = datetime(2026, 5, 21, 10, 30, 1, 123456, tzinfo=timezone.utc)
        self.assertEqual(unstructure(value), '2026-05-21T10:30:01.123456+00:00')
        self.assertEqual(round_trip(value, datetime), value)
        self.assertEqual(structure(value, datetime), value)
        self.assertEqual(structure(date(2026, 5, 21), datetime), datetime(2026, 5, 21))

    def test_date(self):
        value = date(2026, 5, 21)
        self.assertEqual(unstructure(value), '2026-05-21')
        self.assertEqual(round_trip(value, date), value)
        self.assertEqual(structure(value, date), value)
        with self.assertRaises(TypeError):
            structure(datetime(2026, 5, 21, 1), date)


class TestNumpyConverters(unittest.TestCase):

    def assert_same_array(self, first, second):
        self.assertEqual(first.dtype, second.dtype)
        np.testing.assert_array_equal(first, second, strict=True)

    def test_scalars(self):
        for value in (np.uint16(7), np.float32(0.1), np.complex64(1 + 2j), np.bool_(True)):
            with self.subTest(value=repr(value)):
                self.assertNotIsInstance(unstructure(value), np.generic)
                restored = round_trip(value, type(value))
                self.assertIs(type(restored), type(value))
                self.assertEqual(restored, value)

    def test_arrays(self):
        for array in (np.array([[1, 2], [3, 4]], dtype='u2'), np.array([0.1, np.nan], dtype='f4'),
                      np.array([1 + 2j]), np.array(['a', 'bc']), np.zeros((0, 3)), np.array(3.5),
                      np.arange(2000)):
            with self.subTest(dtype=array.dtype, shape=array.shape):
                self.assert_same_array(round_trip(array, np.ndarray), array)

    def test_array_from_list_or_array(self):
        array = np.array([1, 2])
        self.assert_same_array(structure([1, 2], np.ndarray), array)
        self.assert_same_array(structure(array, np.ndarray), array)

    def test_unsupported_array_raises(self):
        with self.assertRaises(TypeError):
            unstructure(np.array([None]))

    def test_sidecar_file(self):
        array = np.arange(6)
        with tempfile.TemporaryDirectory() as temp_dir:
            directory = os.path.join(temp_dir, 'new')
            with npy_sidecar_dir(directory, max_inline_size=5):
                self.assertIn('data', unstructure(array[:5]))
                stored = unstructure(array)
                self.assertEqual(os.listdir(directory), [stored['npy_file']])
                self.assert_same_array(structure(stored, np.ndarray), array)
        # outside the context: default limit and no files
        self.assertIn('data', unstructure(np.zeros(1000)))
        self.assertIn('npy', unstructure(np.zeros(1001)))


@dataclass
class _Measurement:
    start: datetime
    gain: np.float64
    traces: list[np.ndarray]


class TestDataclass(unittest.TestCase):

    def test_nested_values(self):
        original = _Measurement(datetime(2026, 1, 2), np.float64(1.5), [np.array([1, 2])])
        restored = round_trip(original, _Measurement)
        self.assertEqual(restored.start, original.start)
        self.assertIs(type(restored.gain), np.float64)
        np.testing.assert_array_equal(restored.traces, original.traces)


if __name__ == '__main__':
    unittest.main()
