# -*- coding: utf-8 -*-
"""
Value converters for numpy types.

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

__all__ = ['NumpyNumberConverter', 'NdarrayConverter', 'npy_sidecar_dir']

import os
from base64 import b64decode, b64encode
from contextlib import contextmanager
from contextvars import ContextVar
from hashlib import sha1
from io import BytesIO
from typing import Any, Iterator

import numpy as np

from qudi.util.data_conversion import ValueConverter

# context variables, so that saving from several threads at once does not mix up directories
_sidecar_dir: ContextVar[str | None] = ContextVar('_sidecar_dir', default=None)
_max_inline_size: ContextVar[float | None] = ContextVar('_max_inline_size', default=None)


@contextmanager
def npy_sidecar_dir(directory: str | None, max_inline_size: float | None = None) -> Iterator[None]:
    """Store large arrays as separate .npy files in `directory` instead of inline.

    Use it around both `unstructure` and `structure`, with the directory of the YAML file.
    Arrays with more than `max_inline_size` elements are stored as .npy; None keeps the
    current limit (by default `NdarrayConverter.max_inline_size`).
    """
    dir_token = _sidecar_dir.set(directory)
    size_token = _max_inline_size.set(
        _max_inline_size.get() if max_inline_size is None else max_inline_size
    )
    try:
        yield
    finally:
        _max_inline_size.reset(size_token)
        _sidecar_dir.reset(dir_token)


class NumpyNumberConverter(ValueConverter):
    """Stores numpy scalars (np.generic, e.g. integer, float, complex, bool) as the matching
    Python value (numpy.generic.item)."""
    target = np.generic

    def unstructure(self, obj: np.generic) -> Any:
        return obj.item()

    def structure(self, value: Any, type_: type) -> np.generic:
        return type_(value)


class NdarrayConverter(ValueConverter):
    """Converts numpy arrays to plain Python data, preserving dtype and shape.
    Small arrays are stored as nested lists. Large, complex-valued or zero-length arrays are
    stored as .npy data, in a sidecar file inside `npy_sidecar_dir` and as base64 otherwise.
    """
    target = np.ndarray
    max_inline_size = 1000

    def unstructure(self, obj: np.ndarray) -> dict[str, Any]:
        if obj.dtype.kind in 'OSVm':
            raise TypeError(f'Unable to serialize numpy array of dtype "{obj.dtype}".')
        limit = _max_inline_size.get()
        if limit is None:
            limit = self.max_inline_size
        if obj.size <= limit and obj.dtype.kind != 'c' and 0 not in obj.shape:
            return {'dtype': obj.dtype.str, 'data': obj.tolist()}
        with BytesIO() as stream:
            np.save(stream, obj, allow_pickle=False)
            return self._store_npy(stream.getvalue())

    def structure(self, value: Any, type_: type) -> np.ndarray:
        if isinstance(value, dict):
            if 'npy_file' in value:
                path = os.path.join(_sidecar_dir.get() or '', value['npy_file'])
                return np.load(path, allow_pickle=False)
            if 'npy' in value:
                with BytesIO(b64decode(value['npy'])) as stream:
                    return np.load(stream, allow_pickle=False)
            return np.asarray(value['data'], dtype=value['dtype'])
        return np.asarray(value)  # native array or plain (nested) list, e.g. from a config file

    @staticmethod
    def _store_npy(raw: bytes) -> dict[str, str]:
        directory = _sidecar_dir.get()
        if directory is None:
            return {'npy': b64encode(raw).decode('ascii')}
        if directory:
            os.makedirs(directory, exist_ok=True)
        file_name = f'array-{sha1(raw).hexdigest()[:12]}.npy'
        with open(os.path.join(directory, file_name), 'wb') as file:
            file.write(raw)
        return {'npy_file': file_name}
