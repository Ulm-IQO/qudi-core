# -*- coding: utf-8 -*-
"""
Class-based value converters ( cattrs hooks) for qudi.

Every converter is a subclass of `ValueConverter` that sets `target` to the class it
handles and implements `unstructure` and `structure`. All such subclasses in the
`qudi.util.value_converters` namespace are discovered on first use and registered on one shared
converter, which is used by the module-level `structure` and `unstructure` functions.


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

__all__ = ['ValueConverter', 'structure', 'unstructure', 'registered_converters']

import functools
import logging
import threading
from abc import ABC, abstractmethod
from typing import Any, TypeVar
from types import MappingProxyType
from functools import partial
from cattrs import Converter

from qudi.util.module_finder import get_modules_from_ns, is_subclass


class ValueConverter(ABC):
    """Base cattrs hook class: set `target` and implement both directions."""

    target: type | None = None

    @abstractmethod
    def unstructure(self, obj: Any) -> Any:
        """Object -> primitives."""

    @abstractmethod
    def structure(self, value: Any, type_: type) -> Any:
        """Primitives -> object."""

    def register(self, converter: Converter) -> None:
        if not isinstance(self.target, type):
            raise TypeError(f'{type(self).__name__}.target must be a class, got {self.target!r}')
        converter.register_unstructure_hook(self.target, self.unstructure)
        converter.register_structure_hook(self.target, self.structure)


_log = logging.getLogger(__name__)
_is_converter_class = partial(is_subclass, base=ValueConverter)


@functools.cache
def _build() -> tuple[Converter, dict[type, type[ValueConverter]]]:
    """Builds the shared converter from all valid ValueConverter subclasses in the namespace.

    Invalid converters (target is not a class) and duplicate targets are logged and skipped, so one
    faulty converter does not disable conversion for all other types. For duplicate targets, the
    converter with the alphabetically first qualified name wins.

    Returns
    -------
    tuple[Converter, dict[type, type[ValueConverter]]]
        The converter and a mapping of target type to the ValueConverter class registered for it.
    """
    import qudi.util.value_converters as ns
    classes = get_modules_from_ns(ns, _is_converter_class, simple_module_name=False)

    owners: dict[type, type[ValueConverter]] = {}
    for cls in sorted(classes.values(), key=_qualified_name):
        if not isinstance(cls.target, type):
            _log.error(f'Skipping value converter {_qualified_name(cls)}: '
                       f'target must be a class, got {cls.target!r}')
            continue
        if cls.target in owners:
            _log.error(f'Skipping value converter {_qualified_name(cls)}: '
                       f'{_qualified_name(owners[cls.target])} already converts '
                       f'{cls.target.__qualname__}')
            continue
        owners[cls.target] = cls

    converter = Converter()
    for cls in owners.values():
        cls().register(converter)
    return converter, owners


def _qualified_name(cls: type) -> str:
    return f'{cls.__module__}.{cls.__qualname__}'


T = TypeVar('T')
_build_lock = threading.Lock()


def _shared() -> tuple[Converter, dict[type, type[ValueConverter]]]:
    """Returns the shared converter and its registry, building them once even under concurrent first calls."""
    with _build_lock:
        return _build()


def structure(value: Any, type_: type[T]) -> T:
    """Converts plain Python data into an object of type_ using all registered value converters.

    Parameters
    ----------
    value : Any
        Plain Python data, e.g. as loaded from a file.
    type_ : type
        Type to create, e.g. a class with a registered value converter or a dataclass.
    """
    return _shared()[0].structure(value, type_)


def unstructure(obj: Any, unstructure_as: Any = None) -> Any:
    """Converts obj into plain Python data using all registered value converters.

    Parameters
    ----------
    obj : Any
        Object to convert.
    unstructure_as : Any, optional
        Type to convert obj as instead of its own type, e.g. a declared base class or Optional.
    """
    return _shared()[0].unstructure(obj, unstructure_as=unstructure_as)


def registered_converters() -> MappingProxyType[type, type[ValueConverter]]:
    """Read-only mapping of target type to the ValueConverter class handling it."""
    return MappingProxyType(_shared()[1])

