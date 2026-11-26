# -*- coding: utf-8 -*-

"""
Unit tests for the value converters shipped in qudi.util.value_converters.core_converters.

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

import math
import unittest
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

import lmfit
import numpy as np

from qudi.util.data_conversion import structure, unstructure
from qudi.util.datafitting import FitConfiguration

_PLAIN_TYPES = (bool, int, float, complex, str)
_PARAMETER_FIELDS = ('value', 'vary', 'expr', 'min', 'max', 'brute_step', 'stderr', 'correl',
                     'init_value', 'user_data')


class ConversionTestCase(unittest.TestCase):
    """Common assertions for converting objects to plain Python data and back."""

    def assert_plain(self, value: Any) -> None:
        """Asserts that value only consists of None, bool, int, float, complex, str, list and dict."""
        if isinstance(value, dict):
            for key, item in value.items():
                self.assertIs(type(key), str)
                self.assert_plain(item)
        elif isinstance(value, list):
            for item in value:
                self.assert_plain(item)
        elif value is not None:
            self.assertIn(type(value), _PLAIN_TYPES, f'not plain data: {value!r}')

    def round_trip(self, value: Any, type_: type) -> Any:
        """Unstructures value, checks the result is plain data and structures it back as type_."""
        plain = unstructure(value)
        self.assert_plain(plain)
        return structure(plain, type_)

    def assert_same_float(self, first: Any, second: Any) -> None:
        if isinstance(first, float) and math.isnan(first):
            self.assertTrue(math.isnan(second), f'{second!r} is not nan')
        else:
            self.assertEqual(first, second)

    def assert_equal_parameters(self, first: lmfit.Parameters, second: lmfit.Parameters) -> None:
        self.assertEqual(list(first), list(second))
        for name in first:
            first_state = first[name].__getstate__()[1:]
            second_state = second[name].__getstate__()[1:]
            for field_name, a, b in zip(_PARAMETER_FIELDS, first_state, second_state):
                with self.subTest(parameter=name, field=field_name):
                    self.assert_same_float(a, b)


def _fitted_gaussian_parameters() -> lmfit.Parameters:
    x = np.linspace(-5, 5, 201)
    noise = np.random.default_rng(0).normal(0, 0.05, x.size)
    y = 3 * np.exp(-(x - 0.5) ** 2 / (2 * 1.2 ** 2)) + noise
    model = lmfit.models.GaussianModel()
    params = model.make_params(amplitude=5, center=0, sigma=1)
    params['center'].set(min=-2, max=2, brute_step=0.1)
    return model.fit(y, params, x=x).params


class TestFitParameters(ConversionTestCase):

    def test_unfitted_parameters(self):
        params = lmfit.models.GaussianModel().make_params(amplitude=1, center=0, sigma=1)
        self.assert_equal_parameters(params, self.round_trip(params, lmfit.Parameters))

    def test_fitted_parameters(self):
        params = _fitted_gaussian_parameters()
        self.assert_equal_parameters(params, self.round_trip(params, lmfit.Parameters))

    def test_expression_stays_live(self):
        restored = self.round_trip(_fitted_gaussian_parameters(), lmfit.Parameters)
        restored['sigma'].set(value=5)
        self.assertAlmostEqual(restored['fwhm'].value, 2.35482 * 5, places=4)

    def test_user_data_is_plain(self):
        params = lmfit.Parameters()
        params.add('a', value=1, user_data={'gain': np.float32(2.5), 'cal': np.array([1.0, 2.0]),
                                            'unit': 'us'})
        restored = self.round_trip(params, lmfit.Parameters)
        self.assertEqual(restored['a'].user_data, {'gain': 2.5, 'cal': [1.0, 2.0], 'unit': 'us'})

    def test_unstructure_omits_default_settings(self):
        params = lmfit.Parameters()
        params.add('a', value=1)
        self.assertEqual(unstructure(params), {'a': {'value': 1.0, 'vary': True}})


class TestFitConfiguration(ConversionTestCase):

    def setUp(self):
        params = lmfit.models.GaussianModel().make_params(amplitude=2, center=0, sigma=1)
        params['center'].set(min=-1, max=1)
        del params['fwhm'], params['height']
        self.with_parameters = FitConfiguration('gauss', 'Gaussian', 'Peak', params)
        self.without_parameters = FitConfiguration('plain', 'Gaussian')

    def assert_equal_configurations(self, first: FitConfiguration, second: FitConfiguration):
        self.assertEqual((first.name, first.model, first.estimator),
                         (second.name, second.model, second.estimator))
        if first.custom_parameters is None:
            self.assertIsNone(second.custom_parameters)
        else:
            self.assert_equal_parameters(first.custom_parameters, second.custom_parameters)

    def test_round_trip(self):
        for config in (self.with_parameters, self.without_parameters):
            with self.subTest(config=config.name):
                self.assert_equal_configurations(config, self.round_trip(config, FitConfiguration))

    def test_legacy_to_dict_format(self):
        restored = structure(self.with_parameters.to_dict(), FitConfiguration)
        self.assert_equal_configurations(self.with_parameters, restored)

    def test_list_of_configurations(self):
        configs = [self.with_parameters, self.without_parameters]
        restored = self.round_trip(configs, list[FitConfiguration])
        self.assertEqual([c.name for c in restored], ['gauss', 'plain'])

    def test_unknown_model_raises(self):
        with self.assertRaises(AssertionError):
            structure({'name': 'x', 'model': 'NoSuchModel', 'estimator': None,
                       'custom_parameters': None}, FitConfiguration)


class TestNumpyNumber(ConversionTestCase):

    def test_round_trip_keeps_numpy_type(self):
        values = [np.int8(-3), np.uint16(7), np.int64(2 ** 40), np.float32(0.1), np.float64(1.5),
                  np.float64(np.nan), np.float64(-np.inf), np.complex64(1 + 2j),
                  np.complex128(-3j)]
        for value in values:
            with self.subTest(value=repr(value)):
                restored = self.round_trip(value, type(value))
                self.assertIs(type(restored), type(value))
                self.assert_same_float(float(np.real(value)), float(np.real(restored)))
                self.assertEqual(np.imag(value), np.imag(restored))

    def test_unstructure_gives_python_number(self):
        for value, expected_type in ((np.int32(3), int), (np.float32(1.5), float),
                                     (np.complex64(1j), complex)):
            with self.subTest(value=repr(value)):
                self.assertIs(type(unstructure(value)), expected_type)


class TestNdarray(ConversionTestCase):

    def test_round_trip(self):
        arrays = {
            'float 2d': np.arange(6, dtype=float).reshape(2, 3),
            'int': np.array([1, 2, 3]),
            'bool': np.array([True, False]),
            'str': np.array(['a', 'bc']),
            'empty': np.zeros(0),
            '0-d': np.array(3.5),
            'complex128': np.array([1 + 2j, complex(np.nan, 1), complex(np.inf, -1)]),
            'complex64 2d': np.array([[1j, 2], [3, 4 + 0.5j]], dtype=np.complex64),
        }
        for name, array in arrays.items():
            with self.subTest(array=name):
                restored = self.round_trip(array, np.ndarray)
                self.assertIsInstance(restored, np.ndarray)
                self.assertEqual(restored.shape, array.shape)
                self.assertEqual(restored.dtype.kind, array.dtype.kind)
                np.testing.assert_array_equal(restored, array)

    def test_dtype_is_inferred_on_restore(self):
        restored = self.round_trip(np.array([0.5, 1.5], dtype=np.float32), np.ndarray)
        self.assertEqual(restored.dtype, np.float64)

    def test_structure_accepts_native_array(self):
        array = np.array([1.0, 2.0])
        np.testing.assert_array_equal(structure(array, np.ndarray), array)


class TestComplex(ConversionTestCase):

    def test_round_trip(self):
        for value in (1 + 2j, -0.5j, complex(math.nan, 1), complex(math.inf, -1)):
            with self.subTest(value=value):
                restored = self.round_trip(value, complex)
                self.assertIs(type(restored), complex)
                self.assert_same_float(value.real, restored.real)
                self.assertEqual(value.imag, restored.imag)

    def test_structure_from_other_inputs(self):
        for value, expected in (('(1+2j)', 1 + 2j), (2, 2 + 0j), (np.complex64(1 + 2j), 1 + 2j)):
            with self.subTest(value=repr(value)):
                self.assertEqual(structure(value, complex), expected)


class TestDatetime(ConversionTestCase):

    def test_round_trip(self):
        for value in (datetime(2026, 5, 21, 10, 30, 1, 123456),
                      datetime(2026, 5, 21, 10, 30, tzinfo=timezone(timedelta(hours=2)))):
            with self.subTest(value=value):
                self.assertEqual(self.round_trip(value, datetime), value)

    def test_unstructure_is_iso_string(self):
        self.assertEqual(unstructure(datetime(2026, 5, 21, 10, 30)), '2026-05-21T10:30:00')

    def test_structure_from_other_inputs(self):
        self.assertEqual(structure('2026-05-21T10:30:00', datetime), datetime(2026, 5, 21, 10, 30))
        self.assertEqual(structure(date(2026, 5, 21), datetime), datetime(2026, 5, 21))
        native = datetime(2026, 5, 21, 1)
        self.assertEqual(structure(native, datetime), native)


class TestDate(ConversionTestCase):

    def test_round_trip(self):
        self.assertEqual(self.round_trip(date(2026, 5, 21), date), date(2026, 5, 21))

    def test_structure_from_string(self):
        self.assertEqual(structure('2026-05-21', date), date(2026, 5, 21))

    def test_structure_rejects_datetime(self):
        with self.assertRaises(TypeError):
            structure(datetime(2026, 5, 21, 1), date)


@dataclass
class _Inner:
    when: datetime
    day: date


@dataclass
class _Outer:
    params: lmfit.Parameters
    fit: Optional[FitConfiguration]
    gain: np.float64
    trace: np.ndarray
    impedance: complex
    inner: _Inner
    history: list[_Inner] = field(default_factory=list)
    note: Optional[str] = None


class TestNestedDataclass(ConversionTestCase):

    def test_round_trip(self):
        params = lmfit.Parameters()
        params.add('a', value=1, min=0)
        inner = _Inner(datetime(2026, 1, 2, 3, 4, 5), date(2026, 1, 2))
        original = _Outer(params=params,
                          fit=FitConfiguration('gauss', 'Gaussian', 'Peak'),
                          gain=np.float64(1.5),
                          trace=np.linspace(0, 1, 3),
                          impedance=50 - 3j,
                          inner=inner,
                          history=[inner, inner])
        restored = self.round_trip(original, _Outer)

        self.assert_equal_parameters(original.params, restored.params)
        self.assertEqual(restored.fit.name, 'gauss')
        self.assertIs(type(restored.gain), np.float64)
        self.assertEqual(restored.gain, original.gain)
        np.testing.assert_array_equal(restored.trace, original.trace)
        self.assertEqual(restored.impedance, original.impedance)
        self.assertEqual(restored.inner, original.inner)
        self.assertEqual(restored.history, original.history)
        self.assertIsNone(restored.note)


if __name__ == '__main__':
    unittest.main()
