---
title: qudi-core | A framework for modular measurement applications
---

[index](../index.md)

---

# Serialization Hooks

When qudi stores/loads data (e.g. for [`StatusVar`](../design_concepts/status_variables.md) or [`DataStorage`](../core_elements/data_storage.md)) it needs to be serialized, most commonly into a standard Python data type so the storage interface can store/load the data.
This conversion is done centrally with the [cattrs](https://catt.rs) package so each storage interface can expect only a standardized format of data.
A lot of standard datatypes are supported out of the box, additionally this implementation offers the ability to add unstructure/structure hooks in the qudi namespace to also add more complex custom datatype serialization.

## Concepts

A cattrs hook converts one custom type in two directions:

- `unstructure`: custom object → serializable primitive.
- `structure`: primitive → custom object.

`qudi.util.data_conversion.ValueConverter` is the base class for all custom hooks that set `target` to the type they
handle and implement both methods.

`structure(value, type_)` and `unstructure(obj)` in `qudi.util.data_conversion` are the public interface. On first use, every
`ValueConverter` subclass in the `qudi.util.value_converters` namespace is discovered and registered on one shared,
private converter, which is reused afterwards. Converters are added only through the namespace.

## Writing a hook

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
The converter object finds the hook by scanning the namespace.

## Shipped converters

qudi-core ships these converters in `qudi.util.value_converters.core_converters`.
Subclasses of a target type are handled by the same converter.

| Type | Stored as | Also accepted when loading |
|---|---|---|
| `lmfit.Parameters` | `{name: {'value', 'vary', ...}}`; only non-default settings (bounds, `expr`, `brute_step`, `user_data`, `stderr`, `correl`, `init_value`) | — |
| `qudi.util.datafitting.FitConfiguration` | `{'name', 'model', 'estimator', 'custom_parameters'}` with parameters as above | legacy `FitConfiguration.to_dict()` format |
| `numpy.number` (int, float, complex scalars) | Python `int` / `float`; complex as string `'(1+2j)'` | — |
| `numpy.bool_` | `bool` | — |
| `numpy.dtype` | name, e.g. `'int32'`; exact string like `'>f8'` or `'<U5'` if the name is ambiguous. Structured dtypes are not supported. | — |
| `numpy.ndarray` | nested list (`tolist()`); complex elements as `'(1+2j)'` strings. The dtype is not stored, e.g. float32 is restored as float64. | native `ndarray` |
| `complex` | string `'(1+2j)'` | `int`, `float`, `complex` |
| `datetime.datetime` | ISO 8601 string, e.g. `'2026-05-21T10:30:00+02:00'` | native `datetime`; `date` (as midnight) |
| `datetime.date` | ISO 8601 string, e.g. `'2026-05-21'` | native `date` |
| `datetime.timedelta` | `float` seconds | native `timedelta`, `int` |

Restored values get the type requested in `structure`, e.g. `numpy.float32` stays `numpy.float32`.

## Using the converter
qudi-core ships a converter for `lmfit.Parameters`. It stores each parameter as a readable mapping of its
settings (value, bounds, expression, fit results, ...) and restores it losslessly:

```python
import lmfit
from qudi.util.data_conversion import structure, unstructure

params = lmfit.models.GaussianModel().make_params(amplitude=1, center=0, sigma=1)
plain = unstructure(params)
# {'amplitude': {'value': 1.0, 'vary': True}, ..., 'fwhm': {'value': 2.35482, 'vary': False, 'expr': '2.3548200*sigma', ...}}

restored = structure(plain, lmfit.Parameters)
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
