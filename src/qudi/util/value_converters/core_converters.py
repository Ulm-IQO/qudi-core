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
           'NdarrayConverter', 'ComplexConverter', 'DatetimeConverter', 'DateConverter']

import math
from datetime import date, datetime, time
from typing import Any
import lmfit
import numpy as np
from qudi.util.data_conversion import ValueConverter, unstructure
from qudi.util.datafitting import FitConfiguration


def _to_float(value: Any) -> float | None:
    return None if value is None else float(value)


class FitParametersConverter(ValueConverter):
    """Stores lmfit.Parameters as a readable mapping of parameter name to its settings.

    Keeps all settings of each lmfit.Parameter. Settings equal to the lmfit defaults (infinite
    bounds, no expression, no fit results, ...) are omitted. user_data is converted to plain data;
    the types inside it are not restored. User-defined symbols of the expression interpreter
    (lmfit.Parameters usersyms) are not stored.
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
                settings['user_data'] = unstructure(param.user_data)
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
    """Stores numpy scalars (np.generic, e.g. integer, float, complex, bool) as the matching
    Python value (numpy.generic.item)."""
    target = np.generic

    def unstructure(self, obj: np.generic) -> Any:
        return obj.item()

    def structure(self, value: Any, type_: type) -> np.generic:
        return type_(value)


class ComplexConverter(ValueConverter):
    """Keeps complex numbers native when storing; restores them from numbers or strings like '(1+2j)'."""
    target = complex

    def unstructure(self, obj: complex) -> complex:
        return obj

    def structure(self, value: Any, type_: type) -> complex:
        return complex(value)


class NdarrayConverter(ValueConverter):
    """Stores a numpy.ndarray as a nested list of Python values (ndarray.tolist).

    Restored arrays get the dtype numpy infers from the list.
    """
    target = np.ndarray

    def unstructure(self, obj: np.ndarray) -> list | int | float | complex | bool | str:
        return obj.tolist()

    def structure(self, value: Any, type_: type) -> np.ndarray:
        return np.asarray(value)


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
