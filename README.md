# Object Accessor

A Python library for navigating nested data structures using simple accessor paths. The library provides a clean, intuitive way to access nested attributes, dictionary keys, and list indices through a unified interface.

## Features

- **Nested Access**: Navigate deeply nested objects using simple path notation (e.g., `user__profile__name`)
- **Flexible Separators**: Support for custom separators (default is `__`)
- **Dictionary & Attribute Access**: Automatically handles both dictionary key access and attribute access
- **List Indexing**: Supports list and tuple indexing via string indices (e.g., `items__1`)
- **Callable Handling**: Option to call functions at the end of accessor chains or ignore them entirely

## Inspiration

This library was inspired by the `Accessor` util in the  [django-tables2](https://github.com/jieter/django-tables2) project

## Installation

```bash
pip install object-accessor
```

## Quick Start

```python
from object_accessor import Accessor

# Basic usage with default separator (__)
accessor = Accessor("user__profile__name")
data = {"user": {"profile": {"name": "John"}}}
result = accessor.resolve(data)
print(result)  # Output: John

# Using custom separator (.)
accessor = Accessor("user.profile.name", sep=".")
data = {"user": {"profile": {"name": "Jane"}}}
result = accessor.resolve(data)
print(result)  # Output: Jane

# List indexing
accessor = Accessor("items__1")
data = {"items": ["apple", "banana", "cherry"]}
result = accessor.resolve(data)
print(result)  # Output: banana

# Attribute access
class Person:
    def __init__(self):
        self.name = "John"
        
class Address:
    def __init__(self):
        self.person = Person()

accessor = Accessor("person__name")
result = accessor.resolve(Address())
print(result)  # Output: John

# "Dunder" attributes that conflict with the dunder separator can be represented as double dash "--"
accessor = Accessor("person__--class--", ignore_callable=True)
result = accessor.resolve(Address())
print(result)  # Output: <class '__main__.Person'>

# Concise alias `A`
from object_accessor import A
print(A("user__profile__name").resolve(data))  # Output: John

```

## Usage Examples

### Basic Accessor Creation

```python
from object_accessor import Accessor

# Create accessors with different configurations
accessor1 = Accessor("user__profile__name")  # Default separator (__)
accessor2 = Accessor("user.profile.name", sep=".")  # Custom separator (.)
accessor3 = Accessor(accessor1)  # Copy from existing accessor
```

### Handling Callables

```python
# Callable handling - by default, functions are called
def get_user():
    return "Alice"

accessor = Accessor("get_user")
data = {"get_user": get_user}
result = accessor.resolve(data)
print(result)  # Output: Alice

# Ignore callable behavior
accessor = Accessor("get_user", ignore_callable=True)
result = accessor.resolve(data)
print(result)  # Output: <function get_user at 0x...>
```

### Error Handling

```python
# Quiet mode (returns None on failure)
accessor = Accessor("nonexistent")
data = {"user": "John"}
result = accessor.resolve(data, quiet=True)
print(result)  # Output: None

# Default value support
result = accessor.resolve(data, quiet=True, default="Not found")
print(result)  # Output: Not found

# Non-quiet mode (raises exception on failure)
try:
    accessor.resolve(data, quiet=False)
except ValueError as e:
    print(e)  # Raises exception
```

## API Reference

### Accessor Class (alias: `A`)

**`Accessor(value, sep=None, callable_kwargs=None, ignore_callable=None, ignore_callable_until_end=None)`**

Initialize an Accessor instance. When `value` is another `Accessor`, omitted options are inherited from it and explicit arguments override them.

- `value`: The path value to initialize with (string or another `Accessor`)
- `sep`: Separator string used to split the accessor path (default: `__`)
- `callable_kwargs`: Keyword arguments passed when calling the final callable during resolution
- `ignore_callable`: If `True`, callable objects are not invoked during resolution (default: `False`)
- `ignore_callable_until_end`: If `True`, intermediate callables are skipped and only the final key is invoked if callable (default: `False`)

### Methods

**`resolve(obj, quiet=True, default=None)`**

Resolve the accessor path against the given object. If `obj` is a mapping and the full accessor string is a key in `obj`, that value is returned directly.

- `obj`: The object to resolve the accessor path against
- `quiet`: If `True` (default), suppress all exceptions during resolution and return `default`. If `False`, raise `ValueError` on lookup failure or propagate any exception raised during resolution.
- `default`: Default value to return if the resolved value is `None`, or if resolution fails and `quiet=True`

**`keys`**

Property that returns the split keys of the accessor path as a tuple.

### Django Compatibility & Security Notes

- Callables with `do_not_call_in_templates = True` are not invoked.
- Callables with `alters_data = True` are never invoked (raising `ValueError` when `quiet=False`, or returning `default` when `quiet=True`).
- **Security:** Because `Accessor` supports attribute traversal (including dunder attributes via `--`) and automatic callable invocation, do not pass untrusted user input directly to `Accessor(...)`.

## License

MIT License
