from __future__ import annotations

from collections.abc import Mapping
from typing import Any

__all__ = ["Accessor", "A"]

_MISSING = object()


class Accessor(str):
    """
    A string describing a path from one object to another via attribute/index
    accesses. For convenience, the module also provides the alias ``A``.

    Relations are separated by ``__`` by default (configurable via ``sep``).

    To support list-of-dicts from ``QuerySet.values()``, if the context is a
    mapping and the full accessor string is a key in it, that value is
    returned right away.

    If a key lookup fails and the key contains ``--``, it is retried with
    ``--`` replaced by ``__``. This allows accessing dunder attributes (such as
    ``__class__``) or keys containing ``__`` when ``__`` is the separator.
    """

    DEFAULT_SEPARATOR = "__"

    ALTERS_DATA_ERROR_FMT = "Refusing to call {method}() because `.alters_data = True`"
    LOOKUP_ERROR_FMT = "Failed lookup for key [{key}] in {context}, when resolving the accessor {accessor}"

    sep: str
    callable_kwargs: dict[str, Any]
    ignore_callable: bool
    ignore_callable_until_end: bool

    def __new__(cls, value: str, *args: Any, **kwargs: Any) -> Accessor:
        return super().__new__(cls, value)

    def __init__(
        self,
        value: str,
        sep: str | None = None,
        callable_kwargs: dict[str, Any] | None = None,
        ignore_callable: bool | None = None,
        ignore_callable_until_end: bool | None = None,
    ) -> None:
        """
        Initialize an Accessor instance with a path value and configuration options.

        When initialized with another ``Accessor`` instance, any omitted options
        are inherited from the source accessor, while explicitly provided options
        override them.

        Args:
            value: The path value to initialize with (a ``str`` or another ``Accessor``).
            sep: The separator used to split the accessor path. Defaults to ``'__'``.
            callable_kwargs: Keyword arguments passed when calling the final callable
                during resolution.
            ignore_callable: If ``True``, callable objects are not invoked during
                resolution (unless ``ignore_callable_until_end=True`` for the final key).
            ignore_callable_until_end: If ``True``, intermediate callable objects are
                not invoked, and only the final key is invoked if callable.

        Note:
            - When ``ignore_callable`` and ``ignore_callable_until_end`` are both
              ``False``, callables are invoked at every step of the path.
            - When ``ignore_callable`` is ``True`` and ``ignore_callable_until_end``
              is ``False``, all callable invocations are skipped.
            - When ``ignore_callable_until_end`` is ``True``, intermediate callables
              are skipped and only the final key is invoked if callable.
        """
        is_accessor = isinstance(value, Accessor)
        if sep is not None:
            self.sep = sep
        elif is_accessor:
            self.sep = value.sep
        else:
            self.sep = self.DEFAULT_SEPARATOR

        if callable_kwargs is not None:
            self.callable_kwargs = dict(callable_kwargs)
        elif is_accessor:
            self.callable_kwargs = dict(value.callable_kwargs)
        else:
            self.callable_kwargs = {}

        if ignore_callable is not None:
            self.ignore_callable = ignore_callable
        elif is_accessor:
            self.ignore_callable = value.ignore_callable
        else:
            self.ignore_callable = False

        if ignore_callable_until_end is not None:
            self.ignore_callable_until_end = ignore_callable_until_end
        elif is_accessor:
            self.ignore_callable_until_end = value.ignore_callable_until_end
        else:
            self.ignore_callable_until_end = False

        super().__init__()

    @property
    def keys(self) -> tuple[str, ...]:
        if self == "":
            return ()
        return tuple(self.split(self.sep))

    @staticmethod
    def _lookup_key(obj: Any, key: str) -> Any:
        """
        Attempt to look up ``key`` on ``obj`` via subscript, attribute, or
        integer index access. Returns ``_MISSING`` if all lookups fail.
        """
        # 1. Dictionary / mapping / subscript lookup
        try:
            return obj[key]
        except (IndexError, ValueError, KeyError, TypeError):
            pass

        # 2. Attribute lookup
        attr = getattr(obj, key, _MISSING)
        if attr is not _MISSING:
            return attr

        # 3. Sequence integer index lookup
        try:
            return obj[int(key)]
        except (IndexError, ValueError, KeyError, TypeError):
            return _MISSING

    def _maybe_call(
        self,
        obj: Any,
        call_callable: bool,
        callable_kwargs: dict[str, Any] | None = None,
    ) -> Any:
        if not call_callable or not callable(obj):
            return obj
        # Django-specific check preventing reverse FK managers from being called
        if getattr(obj, "do_not_call_in_templates", False):
            return obj
        if getattr(obj, "alters_data", False):
            raise ValueError(self.ALTERS_DATA_ERROR_FMT.format(method=repr(obj)))
        return obj(**(callable_kwargs or {}))

    def _resolve_next(
        self,
        obj: Any,
        next_key: str,
        call_callable: bool = False,
        callable_kwargs: dict[str, Any] | None = None,
        quiet: bool = False,
    ) -> Any:
        """
        Resolve a single key against ``obj``, returning ``_MISSING`` when not
        found or when an error occurs and ``quiet=True``, or raising when
        ``quiet=False``.
        """
        try:
            next_obj = self._lookup_key(obj, next_key)
            resolved_key = next_key
            if next_obj is _MISSING and "--" in next_key:
                resolved_key = next_key.replace("--", "__")
                next_obj = self._lookup_key(obj, resolved_key)

            if next_obj is _MISSING:
                if not quiet:
                    raise ValueError(
                        self.LOOKUP_ERROR_FMT.format(
                            key=resolved_key, context=obj, accessor=self
                        )
                    )
                return _MISSING

            return self._maybe_call(
                next_obj,
                call_callable=call_callable,
                callable_kwargs=callable_kwargs,
            )
        except Exception:
            if quiet:
                return _MISSING
            raise

    def _get_next_object(
        self,
        obj: Any,
        next_key: str,
        call_callable: bool = False,
        callable_kwargs: dict[str, Any] | None = None,
        quiet: bool = False,
    ) -> Any:
        """
        Get the next object in the accessor chain by attempting:
        1. Subscript / mapping key access (``obj[next_key]``)
        2. Attribute access (``getattr(obj, next_key)``)
        3. Integer index access (``obj[int(next_key)]``)

        If all lookups fail and ``next_key`` contains ``--``, the lookup is
        retried with ``--`` replaced by ``__``.

        Args:
            obj: The current object to perform lookups on.
            next_key: The key/index/attribute name to look up.
            call_callable: If ``True`` and the resolved object is callable, invoke it.
            callable_kwargs: Keyword arguments to pass when calling a callable.
            quiet: If ``True``, suppress exceptions and return ``None`` on error or
                lookup failure.

        Returns:
            The resolved object, or ``None`` if an error or lookup failure occurs
            and ``quiet=True``.

        Raises:
            ValueError: When lookup fails and ``quiet=False``, or when a callable
                has ``alters_data = True`` and ``quiet=False``.
            Exception: Any exception raised during lookup or callable invocation
                when ``quiet=False``.
        """
        result = self._resolve_next(
            obj=obj,
            next_key=next_key,
            call_callable=call_callable,
            callable_kwargs=callable_kwargs,
            quiet=quiet,
        )
        if result is _MISSING:
            return None
        return result

    def resolve(self, obj: Any, quiet: bool = True, default: Any = None) -> Any:
        """
        Resolve the accessor path against the given object and return the final value.

        This method traverses the accessor path (split by the separator '__') step by step,
        applying the appropriate lookup methods for each key in the path. The traversal
        continues until all keys are processed or an error occurs.

        Keys that match the pattern ``--`` (double dash patterns) are automatically converted
        to ``__`` format before lookup. This allows for compatibility with Django's 
        QuerySet.values() which returns keys with double underscore prefixes and suffixes,
        as well as "dunder attributes" such as __class__

        Example usage:
            >>> from object_accessor import Accessor
            >>> # Simple attribute access
            >>> class Person:
            ...     def __init__(self):
            ...         self.name = "John"
            ... 
            >>> person = Person()
            >>> accessor = Accessor("name")
            >>> accessor.resolve(person)
            'John'
            
            >>> # Nested attribute access
            >>> class Address:
            ...     def __init__(self):
            ...         self.street = "123 Main St"
            ... 
            >>> class Person:
            ...     def __init__(self):
            ...         self.name = "John"
            ...         self.address = Address()
            ... 
            >>> person = Person()
            >>> accessor = Accessor("address__street")
            >>> accessor.resolve(person)
            '123 Main St'
            
            >>> # Dictionary access
            >>> data = {"user": {"name": "Jane"}}
            >>> accessor = Accessor("user__name")
            >>> accessor.resolve(data)
            'Jane'
            
            >>> # List indexing
            >>> data = {"items": ["apple", "banana", "cherry"]}
            >>> accessor = Accessor("items__1")
            >>> accessor.resolve(data)
            'banana'
            
            >>> # Callable handling (when ignore_callable=False)
            >>> def get_name():
            ...     return "Callable Name"
            >>> data = {"get_name": get_name}
            >>> accessor = Accessor("get_name")  # This will call the function
            >>> accessor.resolve(data)
            'Callable Name'
            
        Args:
            obj: The object to resolve the accessor path against.
            quiet: If ``True`` (default), suppress all exceptions during resolution
                and return ``default``. If ``False``, raise on lookup failure or
                propagate any exception raised during resolution.
            default: The default value to return if the resolved value is ``None``,
                or if resolution fails and ``quiet=True``.

        Returns:
            The resolved value from the accessor path, or ``default`` if the
            resolved value is ``None`` or if an error or lookup failure occurs
            and ``quiet=True``.

        Raises:
            ValueError: If lookup fails and ``quiet=False``, or if an invoked
                callable has ``alters_data = True`` and ``quiet=False``.
            Exception: Any exception raised during resolution when ``quiet=False``.
            
        Example:
            >>> from object_accessor import Accessor
            >>> # Create an accessor for nested data
            >>> accessor = Accessor("user__profile__name")
            >>> data = {"user": {"profile": {"name": "Alice"}}}
            >>> result = accessor.resolve(data)
            >>> print(result)
            Alice
        """
        try:
            if isinstance(obj, Mapping) and self in obj:
                call_callable = (
                    not self.ignore_callable or self.ignore_callable_until_end
                )
                result = self._maybe_call(
                    obj[self],
                    call_callable=call_callable,
                    callable_kwargs=self.callable_kwargs,
                )
                return default if result is None else result

            current = obj
            keys = self.keys
            len_keys = len(keys)
            for i, key in enumerate(keys, start=1):
                last_key = i == len_keys
                if last_key:
                    call_callable = (
                        not self.ignore_callable or self.ignore_callable_until_end
                    )
                    kwargs = self.callable_kwargs
                else:
                    call_callable = (
                        not self.ignore_callable and not self.ignore_callable_until_end
                    )
                    kwargs = None

                current = self._resolve_next(
                    obj=current,
                    next_key=key,
                    call_callable=call_callable,
                    callable_kwargs=kwargs,
                    quiet=quiet,
                )
                if current is _MISSING:
                    return default
            return default if current is None else current
        except Exception:
            if quiet:
                return default
            raise


A = Accessor
