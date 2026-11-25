# -*- coding: utf-8 -*-
"""
Value converters for types used by qudi-core.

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

__all__ = ['FitParametersConverter', 'FitConfigurationConverter', 'NumpyNumberConverter',
           'NumpyBoolConverter', 'NumpyDtypeConverter', 'NdarrayConverter', 'ComplexConverter',
           'DatetimeConverter', 'DateConverter', 'TimedeltaConverter']

import math
from datetime import date, datetime, time, timedelta
from typing import Any
import lmfit
import numpy as np
from qudi.util.data_conversion import ValueConverter
from qudi.util.datafitting import FitConfiguration


def _to_float(value: Any) -> float | None:
    return None if value is None else float(value)


class FitParametersConverter(ValueConverter):
    """Stores lmfit.Parameters as a readable mapping of parameter name to its settings.

    Lossless with respect to the pickled state of lmfit.Parameter. Settings equal to the lmfit
    defaults (infinite bounds, no expression, no fit results, ...) are omitted.
    """
    target = lmfit.Parameters

    def unstructure(self, obj: lmfit.Parameters) -> dict[str, dict[str, Any]]:
        params = {}
        for name, param in obj.items():
            settings = {'value': _to_float(param.value), 'vary': bool(param.vary)}
            if param.min != -math.inf:
                settings['min'] = float(param.min)
            if param.max != math.inf:
                settings['max'] = float(param.max)
            if param.expr is not None:
                settings['expr'] = param.expr
            if param.brute_step is not None:
                settings['brute_step'] = float(param.brute_step)
            if param.user_data is not None:
                settings['user_data'] = param.user_data
            if param.stderr is not None:
                settings['stderr'] = float(param.stderr)
            if param.correl is not None:
                settings['correl'] = {other: float(c) for other, c in param.correl.items()}
            if param.init_value != param.value:
                settings['init_value'] = _to_float(param.init_value)
            params[name] = settings
        return params

    def structure(self, value: dict[str, dict[str, Any]], type_: type) -> lmfit.Parameters:
        params = lmfit.Parameters()
        for name, settings in value.items():
            params.add(name,
                        value=settings.get('value'),
                        vary=settings.get('vary', True),
                        min=settings.get('min', -math.inf),
                        max=settings.get('max', math.inf),
                        brute_step=settings.get('brute_step'),
                        user_data=settings.get('user_data'))
        # Expressions may reference parameters defined later, so they are set once all exist
        for name, settings in value.items():
            param = params[name]
            if settings.get('expr') is not None:
                param.set(expr=settings['expr'])
            param.stderr = settings.get('stderr')
            param.correl = settings.get('correl')
            if 'init_value' in settings:
                param.init_value = settings['init_value']
        return params


class FitConfigurationConverter(ValueConverter):
    """Stores a FitConfiguration as a mapping, with its custom parameters as readable settings.

    Also accepts the legacy format of FitConfiguration.to_dict, which holds custom parameters as
    a JSON string from lmfit.Parameters.dumps.
    """
    target = FitConfiguration

    _parameters_converter = FitParametersConverter()

    def unstructure(self, obj: FitConfiguration) -> dict[str, Any]:
        custom_parameters = obj.custom_parameters
        return {
            'name': obj.name,
            'model': obj.model,
            'estimator': obj.estimator,
            'custom_parameters': None if custom_parameters is None
            else self._parameters_converter.unstructure(custom_parameters),
        }

    def structure(self, value: dict[str, Any], type_: type) -> FitConfiguration:
        custom_parameters = value.get('custom_parameters')
        if isinstance(custom_parameters, str):
            custom_parameters = lmfit.Parameters().loads(custom_parameters)
        elif custom_parameters is not None:
            custom_parameters = self._parameters_converter.structure(custom_parameters,
                                                                     lmfit.Parameters)
        return type_(name=value['name'],
                     model=value['model'],
                     estimator=value.get('estimator'),
                     custom_parameters=custom_parameters)


class NumpyNumberConverter(ValueConverter):
    """Stores numpy integer, float and complex scalars as the matching Python number."""
    target = np.number

    def unstructure(self, obj: np.number) -> int | float | str:
        if isinstance(obj, np.complexfloating):
            return ComplexConverter().unstructure(obj.item())
        return obj.item()

    def structure(self, value: Any, type_: type) -> np.number:
        if issubclass(type_, np.complexfloating):
            return type_(ComplexConverter().structure(value, complex))
        return type_(value)


class NumpyBoolConverter(ValueConverter):
    """Stores numpy.bool_ as Python bool."""
    target = np.bool_

    def unstructure(self, obj: np.bool_) -> bool:
        return bool(obj)

    def structure(self, value: Any, type_: type) -> np.bool_:
        return np.bool_(value)


class NumpyDtypeConverter(ValueConverter):
    """Stores a non-structured numpy.dtype by its name, e.g. 'int32' or 'datetime64[ns]'.

    Falls back to the exact array-interface string (e.g. '>f8', '<U5') if the name alone does not
    restore the dtype.
    """
    target = np.dtype

    def unstructure(self, obj: np.dtype) -> str:
        if obj.fields is not None:
            raise TypeError(f'Structured numpy dtypes are not supported: {obj!r}')
        try:
            if np.dtype(obj.name) == obj:
                return obj.name
        except TypeError:
            pass
        return obj.str

    def structure(self, value: Any, type_: type) -> np.dtype:
        return np.dtype(value)


class ComplexConverter(ValueConverter):
    """Stores complex numbers as their Python string representation, e.g. '(1+2j)'."""
    target = complex

    def unstructure(self, obj: complex) -> str:
        return str(complex(obj))

    def structure(self, value: Any, type_: type) -> complex:
        if isinstance(value, (str, complex, int, float)) and not isinstance(value, bool):
            return complex(value)
        raise TypeError(f'Can not structure {value!r} as complex.')


class NdarrayConverter(ValueConverter):
    """Stores a numpy.ndarray as a nested list (ndarray.tolist).

    dtype is not stored: restored arrays get the dtype numpy infers from the list (e.g. float32
    comes back as float64). Complex elements are stored as strings like '(1+2j)'; a string array
    whose elements all parse as complex numbers containing 'j' is restored as complex array.
    """
    target = np.ndarray

    _complex_converter = ComplexConverter()

    def unstructure(self, obj: np.ndarray) -> list | int | float | bool | str:
        if np.iscomplexobj(obj):
            to_str = np.vectorize(self._complex_converter.unstructure, otypes=[object])
            return to_str(obj).tolist()
        return obj.tolist()

    def structure(self, value: Any, type_: type) -> np.ndarray:
        array = np.asarray(value)
        if array.dtype.kind == 'U' and array.size > 0 and all('j' in s for s in array.flat):
            try:
                return np.vectorize(complex, otypes=[complex])(array)
            except ValueError:
                pass
        return array


class DatetimeConverter(ValueConverter):
    """Stores datetime as ISO 8601 string, keeping microseconds and timezone.

    Also accepts native datetime and date (as loaded by YAML); a date becomes midnight.
    """
    target = datetime

    def unstructure(self, obj: datetime) -> str:
        return obj.isoformat()

    def structure(self, value: Any, type_: type) -> datetime:
        if isinstance(value, datetime):
            return value
        if isinstance(value, date):
            return datetime.combine(value, time())
        if isinstance(value, str):
            return datetime.fromisoformat(value)
        raise TypeError(f'Can not structure {value!r} as datetime.')


class DateConverter(ValueConverter):
    """Stores date as ISO 8601 string, e.g. '2026-05-21'. Also accepts native date (YAML)."""
    target = date

    def unstructure(self, obj: date) -> str:
        return obj.isoformat()

    def structure(self, value: Any, type_: type) -> date:
        # datetime is a subclass of date; converting it would silently drop the time
        if isinstance(value, datetime):
            raise TypeError(f'Can not structure datetime {value!r} as date.')
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            return date.fromisoformat(value)
        raise TypeError(f'Can not structure {value!r} as date.')


class TimedeltaConverter(ValueConverter):
    """Stores timedelta as float seconds."""
    target = timedelta

    def unstructure(self, obj: timedelta) -> float:
        return obj.total_seconds()

    def structure(self, value: Any, type_: type) -> timedelta:
        if isinstance(value, timedelta):
            return value
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return timedelta(seconds=value)
        raise TypeError(f'Can not structure {value!r} as timedelta.')
