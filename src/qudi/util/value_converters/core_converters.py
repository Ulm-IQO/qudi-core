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

__all__ = ['FitParametersConverter']

import math
from typing import Any
import lmfit
from qudi.util.data_conversion import ValueConverter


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
