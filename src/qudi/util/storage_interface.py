# -*- coding: utf-8 -*-

"""
This file contains a helper class that all measurement data saving can be routed through.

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

from __future__ import annotations

import datetime
import inspect
from contextlib import contextmanager
from typing import Any, Dict, Iterable, Iterator, Mapping, Optional, Type

import qudi.util.datastorage as _datastorage
from qudi.util.mutex import RecursiveMutex
from qudi.util.data_conversion import unstructure
from qudi.util.datastorage import DataStorageBase
from qudi.util.module_finder import get_classes_in_module, is_subclass

__all__ = ['MeasurementSaver', 'get_all_storage_classes']


def _storage_key(name: str) -> str:
    """Normalize a storage class name to its lookup key: 'YamlDataStorage' -> 'yaml'."""
    name = name.lower()
    return name[:-len('datastorage')] if name.endswith('datastorage') else name


def _is_storage_class(obj) -> bool:
    return is_subclass(obj, DataStorageBase) and not inspect.isabstract(obj)


# All concrete storage classes defined in qudi.util.datastorage, keyed by normalized name
_storage_classes: Dict[str, Type[DataStorageBase]] = {
    _storage_key(cls.__name__): cls for cls in
    get_classes_in_module(_datastorage, _is_storage_class, simple_module_name=False).values()
}


def get_all_storage_classes() -> Dict[str, Type[DataStorageBase]]:
    """Return the available storage classes by name, e.g. 'text', 'csv' or 'npy'."""
    return _storage_classes.copy()


class MeasurementSaver:
    """Helper that all data saving can be routed through.

    Unstructures typed metadata via qudi.util.data_conversion and delegates to a DataStorageBase
    backend.
    Typically instantiated by a logic module in on_activate:

        self._saver = MeasurementSaver(root_dir=self.module_default_data_dir)
    """

    def __init__(self, root_dir: Optional[str] = None,
                 default_storage: str | Type[DataStorageBase] = 'text'):
        self.root_dir = root_dir
        self._default_storage = self._resolve_storage_cls(default_storage)
        self._thread_lock = RecursiveMutex()
        self._timestamp: Optional[datetime.datetime] = None
        self._session_storage: Optional[DataStorageBase] = None

    # --------------- storage --

    def _resolve_storage_cls(self, storage_cls) -> Type[DataStorageBase]:
        if storage_cls is None:
            return self._default_storage
        if isinstance(storage_cls, str):
            try:
                return _storage_classes[_storage_key(storage_cls)]
            except KeyError:
                raise ValueError(f'Unknown storage "{storage_cls}". '
                                 f'Available: {list(_storage_classes)}') from None
        return storage_cls

    def _create_storage(self, root_dir=None, storage_cls=None, **storage_options) -> DataStorageBase:
        cls = self._resolve_storage_cls(storage_cls)
        root = self.root_dir if root_dir is None else root_dir
        return cls(root_dir=root, **storage_options)

    # -------------- metadata --

    @staticmethod
    def _to_metadata_dict(metadata: Any) -> dict[str, Any]:
        if isinstance(metadata, Mapping):
            return dict(metadata)
        return unstructure(metadata)

    def to_metadata_dict(self, metadata: Any) -> Optional[dict[str, Any]]:
        """Unstructure metadata into the plain dict save_data() expects.

        Accepts a typed dataclass, a dict, None, or a sequence of those (merged
        left to right).
        """
        if metadata is None:
            return None
        items: Iterable = metadata if isinstance(metadata, (list, tuple)) else (metadata,)
        merged: dict[str, Any] = {}
        for item in items:
            if item is not None:
                merged.update(self._to_metadata_dict(item))
        return merged

    # -------------- name patching --

    @staticmethod
    def join_nametag(*parts, sep: str = '_') -> str:
        """Join parts into a nametag, skipping None/empty parts."""
        return sep.join(str(p) for p in parts if p not in (None, ''))

    @staticmethod
    def patch_filename(filename: str, *suffix_parts, sep: str = '_') -> str:
        """Insert a suffix before an explicit filename's extension."""
        stub, ext = filename.rsplit('.', 1)
        tail = sep.join(str(p) for p in suffix_parts if p not in (None, ''))
        return f'{stub}{sep}{tail}.{ext}' if tail else filename

    # --------------------- save --

    @contextmanager
    def save_session(self, *, root_dir=None, storage_cls=None,
                     **storage_options) -> Iterator['MeasurementSaver']:
        """Group several saves into one operation sharing one storage and timestamp."""
        with self._thread_lock:
            storage = self._create_storage(root_dir, storage_cls, **storage_options)
            previous = self._timestamp, self._session_storage
            self._timestamp, self._session_storage = datetime.datetime.now(), storage
            try:
                yield self
            finally:
                self._timestamp, self._session_storage = previous

    def save_data(self, data, *, metadata: Any = None, root_dir=None, storage_cls=None,
                  storage_options: Optional[dict] = None, **kwargs):
        """Unstructure metadata and delegate to the storage backend."""
        with self._thread_lock:
            storage = self._session_storage
            if storage is None:
                storage = self._create_storage(root_dir, storage_cls, **(storage_options or {}))
            kwargs.setdefault('timestamp', self._timestamp or datetime.datetime.now())
            return storage.save_data(data,
                                     metadata=self.to_metadata_dict(metadata),
                                     **kwargs)

    def save_thumbnail(self, mpl_figure, file_path, *, root_dir=None, storage_cls=None,
                       storage_options: Optional[dict] = None):
        """Save a matplotlib figure via the storage backend."""
        with self._thread_lock:
            storage = self._session_storage
            if storage is None:
                storage = self._create_storage(root_dir, storage_cls, **(storage_options or {}))
            return storage.save_thumbnail(mpl_figure, file_path)
