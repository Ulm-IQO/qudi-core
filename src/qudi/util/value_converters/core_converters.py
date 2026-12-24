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

__all__ = ['ComplexConverter', 'DatetimeConverter', 'DateConverter']

from datetime import date, datetime, time
from typing import Any
from qudi.util.data_conversion import ValueConverter


class ComplexConverter(ValueConverter):
    """Keeps complex numbers native when storing; restores them from numbers or strings like '(1+2j)'."""
    target = complex

    def unstructure(self, obj: complex) -> complex:
        return obj

    def structure(self, value: Any, type_: type) -> complex:
        return complex(value)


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
        if isinstance(value, datetime):
            raise TypeError(f'Can not structure datetime {value!r} as date.')
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            return date.fromisoformat(value)
        raise TypeError(f'Can not structure {value!r} as date.')
