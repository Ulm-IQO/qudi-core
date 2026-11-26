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

import lmfit
import numpy as np

from qudi.util import data_conversion
from qudi.util.data_conversion import ValueConverter, registered_converters, structure, unstructure
from qudi.util.datafitting import FitConfiguration

_CORE_MODULE = 'qudi.util.value_converters.core_converters'
_LOGGER = 'qudi.util.data_conversion'


class Point:
    def __init__(self, x: float, y: float):
        self.x = x
        self.y = y


class AaPointConverter(ValueConverter):
    target = Point

    def unstructure(self, obj: Point) -> list:
        return [obj.x, obj.y]

    def structure(self, value: list, type_: type) -> Point:
        return Point(*value)


class ZzPointConverter(AaPointConverter):
    """Duplicate target; sorts after AaPointConverter."""

    def unstructure(self, obj: Point) -> str:
        return 'duplicate'


class NoTargetConverter(ValueConverter):
    def unstructure(self, obj):
        return obj

    def structure(self, value, type_):
        return value


class StringTargetConverter(NoTargetConverter):
    target = 'frozenset'


class FreshConverterTestCase(unittest.TestCase):
    """Builds a fresh shared converter for each test and restores the real one afterwards."""

    def setUp(self):
        data_conversion._build.cache_clear()

    def tearDown(self):
        data_conversion._build.cache_clear()

    @staticmethod
    def discover(*classes: type) -> mock._patch:
        """Patches discovery to find exactly the given converter classes, in the given order."""
        found = {f'{cls.__module__}.{cls.__qualname__}': cls for cls in classes}
        return mock.patch.object(data_conversion, 'get_modules_from_ns', return_value=found)


class TestPublicApi(FreshConverterTestCase):

    def test_public_names(self):
        self.assertEqual(set(data_conversion.__all__),
                         {'ValueConverter', 'structure', 'unstructure', 'registered_converters'})


class TestRegistry(FreshConverterTestCase):

    def test_core_converters_are_discovered(self):
        registry = registered_converters()
        for target in (lmfit.Parameters, FitConfiguration, np.generic, np.ndarray, complex, datetime,
                       date):
            with self.subTest(target=target.__qualname__):
                self.assertIn(target, registry)
                self.assertEqual(registry[target].__module__, _CORE_MODULE)

    def test_registry_is_read_only(self):
        registry = registered_converters()
        with self.assertRaises(TypeError):
            registry[Point] = AaPointConverter


class TestDiscoveryErrors(FreshConverterTestCase):

    def test_converter_is_registered(self):
        with self.discover(AaPointConverter):
            self.assertEqual(unstructure(Point(1, 2)), [1, 2])
            restored = structure([1, 2], Point)
        self.assertEqual((restored.x, restored.y), (1, 2))

    def test_invalid_targets_are_skipped_and_logged(self):
        with self.discover(NoTargetConverter, StringTargetConverter, AaPointConverter):
            with self.assertLogs(_LOGGER, level='ERROR') as logs:
                registry = registered_converters()
            self.assertEqual(unstructure(Point(1, 2)), [1, 2])
        self.assertEqual(dict(registry), {Point: AaPointConverter})
        self.assertEqual(len(logs.records), 2)
        self.assertTrue(any('NoTargetConverter' in message for message in logs.output))
        self.assertTrue(any('StringTargetConverter' in message for message in logs.output))

    def test_duplicate_target_first_qualified_name_wins(self):
        for order in ((AaPointConverter, ZzPointConverter), (ZzPointConverter, AaPointConverter)):
            with self.subTest(order=[cls.__name__ for cls in order]):
                data_conversion._build.cache_clear()
                with self.discover(*order):
                    with self.assertLogs(_LOGGER, level='ERROR') as logs:
                        registry = registered_converters()
                    self.assertEqual(unstructure(Point(1, 2)), [1, 2])
                self.assertIs(registry[Point], AaPointConverter)
                self.assertEqual(len(logs.records), 1)
                self.assertIn('ZzPointConverter', logs.output[0])

    def test_discovery_runs_once(self):
        with self.discover(AaPointConverter) as discovery:
            unstructure(Point(1, 2))
            structure([1, 2], Point)
            registered_converters()
        self.assertEqual(discovery.call_count, 1)


if __name__ == '__main__':
    unittest.main()
