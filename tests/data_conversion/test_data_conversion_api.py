# -*- coding: utf-8 -*-

"""
Unit tests for the public API and the value converter discovery of qudi.util.data_conversion.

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

import unittest
from datetime import date, datetime
from unittest import mock

import numpy as np

from qudi.util import data_conversion
from qudi.util.data_conversion import ValueConverter, registered_converters, structure, unstructure


class Point:
    def __init__(self, x, y):
        self.x = x
        self.y = y


class PointConverter(ValueConverter):
    target = Point

    def unstructure(self, obj):
        return [obj.x, obj.y]

    def structure(self, value, type_):
        return Point(*value)


class SecondPointConverter(PointConverter):
    """Duplicate target; sorts after PointConverter."""


class InvalidTargetConverter(PointConverter):
    target = 'Point'


class TestShippedConverters(unittest.TestCase):

    def test_registry(self):
        registry = registered_converters()
        self.assertLessEqual({complex, datetime, date, np.generic, np.ndarray}, set(registry))
        with self.assertRaises(TypeError):
            registry[Point] = PointConverter


class TestDiscovery(unittest.TestCase):
    """Replaces the shipped converters by the ones defined above."""

    def discover(self, *classes):
        found = {cls.__name__: cls for cls in classes}
        patch = mock.patch.object(data_conversion, 'get_modules_from_ns', return_value=found)
        self.addCleanup(data_conversion._build.cache_clear)
        self.addCleanup(patch.stop)
        data_conversion._build.cache_clear()
        return patch.start()

    def test_conversion(self):
        discovery = self.discover(PointConverter)
        self.assertEqual(unstructure(Point(1, 2)), [1, 2])
        self.assertEqual(structure([1, 2], Point).y, 2)
        discovery.assert_called_once()

    def test_faulty_converters_are_logged_and_skipped(self):
        for faulty in (SecondPointConverter, InvalidTargetConverter):
            with self.subTest(faulty=faulty.__name__):
                self.discover(faulty, PointConverter)
                with self.assertLogs('qudi.util.data_conversion', level='ERROR') as logs:
                    self.assertEqual(registered_converters(), {Point: PointConverter})
                self.assertIn(faulty.__name__, logs.output[0])


if __name__ == '__main__':
    unittest.main()
