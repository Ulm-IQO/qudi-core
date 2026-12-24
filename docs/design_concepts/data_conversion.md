---
layout: default
title: qudi-core
---

[index](../index.md)

---

# Data Conversion

When qudi stores/loads data (e.g. for [`StatusVar`](../design_concepts/status_variables.md) or [`DataStorage`](../core_elements/data_storage.md)) it needs to be serialized, most commonly into a standard Python data type so the storage interface can store/load the data.
This conversion is done centrally with the [cattrs](https://catt.rs) package so each storage interface can expect only a standardized format of data.
A lot of standard datatypes are supported out of the box. Custom types are supported by adding value converters to the
`qudi.util.value_converters` namespace.

## Concepts

A value converter converts one custom type in two directions:

- `unstructure`: custom object → serializable primitive.
- `structure`: primitive → custom object.

`qudi.util.data_conversion.ValueConverter` is the base class for all value converters. Subclasses set `target` to the
type they handle and implement both methods.

`structure(value, type_)` and `unstructure(obj)` in `qudi.util.data_conversion` are the public interface. On first use, every
`ValueConverter` subclass in the `qudi.util.value_converters` namespace is discovered and registered on one shared,
private converter, which is reused afterwards. Converters are added only through the namespace.

## Writing a value converter

Place a `ValueConverter` subclass in the `qudi.util.value_converters` namespace:

```python
from __future__ import annotations
from qudi.util.data_conversion import ValueConverter

class FancyDataTypeConverter(ValueConverter):
    target = FancyDataType

    def unstructure(self, obj):
        return [obj.a, obj.b]

    def structure(self, value, type_):
        return FancyDataType(*value)
```

That is the whole registration — no manual `register(...)` call and no YAML tag.
The converter is found by scanning the namespace.

## Shipped converters

qudi-core ships these converters in `qudi.util.value_converters namespace.
Subclasses of a target type are handled by the same converter.

| Type | Stored as | Also accepted when loading |
|---|---|---|
| `numpy.generic` (numpy scalars, e.g. int, float, complex, bool) | the matching Python value (`item()`) | — |
| `numpy.ndarray` (numeric, bool, string, datetime and complex arrays) | `{'dtype', 'data'}` with a nested list. Large, complex and zero-length arrays as `.npy` file (`{'npy_file'}`) inside `npy_sidecar_dir`, otherwise as base64 (`{'npy'}`). | native `ndarray`; nested list |
| `complex` | Python `complex` (stored natively by qudi YAML and data storage) | any number, including numpy numbers; strings like `'(1+2j)'` |
| `datetime.datetime` | ISO 8601 string, e.g. `'2026-05-21T10:30:00+02:00'` | native `datetime`; `date` (as midnight) |
| `datetime.date` | ISO 8601 string, e.g. `'2026-05-21'` | native `date` |

## Using the converter
Pass the target type to `structure`, because the stored data does not contain it:

```python
import numpy as np
from qudi.util.data_conversion import structure, unstructure

plain = unstructure(np.array([1, 2, 3], dtype=np.uint16))
# {'dtype': '<u2', 'data': [1, 2, 3]}

restored = structure(plain, np.ndarray)
```

Large arrays can be stored as separate `.npy` files next to the YAML file. Use `npy_sidecar_dir` for both saving and
loading. The optional `max_inline_size` sets the number of elements up to which arrays stay inline (default 1000):

```python
from qudi.util.value_converters.numpy_converters import npy_sidecar_dir
from qudi.util.yaml import yaml_dump, yaml_load

with npy_sidecar_dir(directory, max_inline_size=50):
    yaml_dump(file_path, unstructure(data))

with npy_sidecar_dir(directory):
    data = structure(yaml_load(file_path), MyDataclass)
```

In a `StatusVar`:

```python
from qudi.util.data_conversion import structure, unstructure

_my_status_variable = StatusVar(
    default=FancyDataType(1, 2),
    constructor=lambda value: structure(value, FancyDataType),
    representer=unstructure,
)
```

---

[index](../index.md)
