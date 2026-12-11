import unittest

import object_accessor
from object_accessor import A, Accessor


class TestAccessor(unittest.TestCase):
    def test_alias_and_exports(self):
        """Test that A alias and __all__ are properly exposed."""
        self.assertIs(A, Accessor)
        self.assertEqual(object_accessor.__all__, ["Accessor", "A"])

    def test_basic_initialization(self):
        """Test accessor initialization with positional, keyword, and copied args."""
        accessor = Accessor("user__profile__name")
        self.assertEqual(accessor, "user__profile__name")
        self.assertEqual(accessor.sep, "__")
        self.assertEqual(accessor.callable_kwargs, {})
        self.assertFalse(accessor.ignore_callable)
        self.assertFalse(accessor.ignore_callable_until_end)

        # Custom separator (keyword and positional)
        self.assertEqual(Accessor("user.profile.name", sep=".").sep, ".")
        self.assertEqual(Accessor("user.profile.name", ".").sep, ".")

        # Copy from another accessor inherits settings
        original = Accessor(
            "user.profile.name",
            sep=".",
            callable_kwargs={"x": 1},
            ignore_callable=True,
            ignore_callable_until_end=True,
        )
        copy = Accessor(original)
        self.assertEqual(copy.sep, ".")
        self.assertEqual(copy.callable_kwargs, {"x": 1})
        self.assertIsNot(copy.callable_kwargs, original.callable_kwargs)
        self.assertTrue(copy.ignore_callable)
        self.assertTrue(copy.ignore_callable_until_end)

        # Copy with explicit overrides
        overridden = Accessor(
            original,
            sep="/",
            callable_kwargs={},
            ignore_callable=False,
            ignore_callable_until_end=False,
        )
        self.assertEqual(overridden.sep, "/")
        self.assertEqual(overridden.callable_kwargs, {})
        self.assertFalse(overridden.ignore_callable)
        self.assertFalse(overridden.ignore_callable_until_end)

    def test_keys_property(self):
        """Test the keys property returns correct split values."""
        self.assertEqual(
            Accessor("user__profile__name").keys, ("user", "profile", "name")
        )
        self.assertEqual(
            Accessor("user.profile.name", sep=".").keys, ("user", "profile", "name")
        )
        self.assertEqual(Accessor("").keys, ())

    def test_get_next_object_dict_access(self):
        """Test dictionary-style key access in _get_next_object."""
        accessor = Accessor("user__profile__name")
        data = {"user": {"profile": {"name": "John"}}}

        result = accessor._get_next_object(data, "user")
        self.assertEqual(result, {"profile": {"name": "John"}})

        result = accessor._get_next_object({"profile": {"name": "John"}}, "profile")
        self.assertEqual(result, {"name": "John"})

    def test_get_next_object_attribute_access(self):
        """Test attribute access in _get_next_object."""

        class Person:
            def __init__(self):
                self.name = "John"

        class Address:
            def __init__(self):
                self.person = Person()

        accessor = Accessor("address__person__name")
        result = accessor._get_next_object(Address(), "person")
        self.assertIsInstance(result, Person)

    def test_get_next_object_list_index_access(self):
        """Test list index access (including negative indices) in _get_next_object."""
        accessor = Accessor("items__1")
        items = ["apple", "banana", "cherry"]

        self.assertEqual(accessor._get_next_object(items, "1"), "banana")
        self.assertEqual(accessor._get_next_object(items, "-1"), "cherry")

    def test_get_next_object_failure(self):
        """Test _get_next_object failure handling."""
        accessor = Accessor("nonexistent")
        data = {"user": "John"}

        self.assertIsNone(accessor._get_next_object(data, "missing", quiet=True))

        with self.assertRaises(ValueError):
            accessor._get_next_object(data, "missing", quiet=False)

    def test_resolve_basic_and_mixed(self):
        """Test resolve with dicts, attributes, lists, custom separators, and empty paths."""
        data = {"user": {"profile": {"name": "John"}}}
        self.assertEqual(Accessor("user__profile__name").resolve(data), "John")
        self.assertEqual(Accessor("user.profile.name", sep=".").resolve(data), "John")
        self.assertEqual(Accessor("").resolve(data), data)
        self.assertEqual(Accessor("user").resolve({"user": "John"}), "John")

        class Person:
            def __init__(self):
                self.name = "John"

        class Address:
            def __init__(self):
                self.person = Person()

        self.assertEqual(Accessor("person__name").resolve(Address()), "John")
        self.assertEqual(
            Accessor("items__1").resolve({"items": ["apple", "banana", "cherry"]}),
            "banana",
        )
        self.assertEqual(
            Accessor("items__-1").resolve({"items": ["apple", "banana", "cherry"]}),
            "cherry",
        )

        class User:
            def __init__(self):
                self.profile = {"name": "Jane"}

        class Data:
            def __init__(self):
                self.users = [User(), User()]

        self.assertEqual(Accessor("users__0__profile__name").resolve(Data()), "Jane")

    def test_resolve_direct_mapping_key(self):
        """Test QuerySet.values()-style flat dict keys matching the full accessor."""
        data = {"user__profile__name": "Flat Value"}
        self.assertEqual(Accessor("user__profile__name").resolve(data), "Flat Value")

        # Direct mapping key with None value returns default
        self.assertEqual(
            Accessor("user__name").resolve({"user__name": None}, default="fallback"),
            "fallback",
        )
        self.assertIsNone(Accessor("user__name").resolve({"user__name": None}))

    def test_resolve_none_and_falsy_values(self):
        """Test None returns default while other falsy values are returned accurately."""
        # None resolves to default (both direct, nested, and from callable)
        self.assertEqual(
            Accessor("val").resolve({"val": None}, quiet=True, default="fallback"),
            "fallback",
        )
        self.assertEqual(
            Accessor("val").resolve({"val": None}, quiet=False, default="fallback"),
            "fallback",
        )
        self.assertIsNone(Accessor("val").resolve({"val": None}, quiet=False))
        self.assertEqual(
            Accessor("a__b").resolve(
                {"a": {"b": None}}, quiet=True, default="fallback"
            ),
            "fallback",
        )
        self.assertEqual(
            Accessor("fn").resolve(
                {"fn": lambda: None}, quiet=True, default="fallback"
            ),
            "fallback",
        )

        # Other falsy values are returned as-is, not replaced by default
        for value in (False, 0, "", [], {}):
            data = {"val": value}
            self.assertEqual(
                Accessor("val").resolve(data, quiet=True, default="fallback"),
                value,
            )
            self.assertEqual(Accessor("val").resolve(data, quiet=False), value)

        # Dict key colliding with dict method (e.g. "items") whose value is None
        # returns default (not dict.items)
        self.assertEqual(
            Accessor("items").resolve({"items": None}, default="fallback"),
            "fallback",
        )
        self.assertIsNone(Accessor("items").resolve({"items": None}))

        # Traversing past None fails cleanly
        self.assertEqual(
            Accessor("a__b").resolve({"a": None}, quiet=True, default="fallback"),
            "fallback",
        )
        with self.assertRaises(ValueError):
            Accessor("a__b").resolve({"a": None}, quiet=False)

    def test_resolve_custom_eq_object(self):
        """Test objects whose __eq__ raises (like NumPy arrays / Pandas DataFrames)."""

        class AmbiguousEq:
            def __eq__(self, other):
                raise ValueError("The truth value of an array is ambiguous")

        arr = AmbiguousEq()
        result = Accessor("data").resolve({"data": arr}, quiet=False)
        self.assertIs(result, arr)

    def test_resolve_missing_and_quiet_modes(self):
        """Test quiet=True/False and default values on missing keys."""
        data = {"user": "John"}
        self.assertIsNone(Accessor("nonexistent").resolve(data, quiet=True))
        self.assertEqual(
            Accessor("nonexistent").resolve(data, quiet=True, default="Not found"),
            "Not found",
        )
        with self.assertRaises(ValueError):
            Accessor("nonexistent").resolve(data, quiet=False)

    def test_resolve_dunder_and_double_dash_keys(self):
        """Test -- to __ fallback without breaking literal -- dict keys."""

        class Person:
            pass

        p = Person()
        self.assertIs(
            Accessor("--class--", ignore_callable=True).resolve(p),
            Person,
        )

        # Literal key containing "--" still works
        data = {"--primary-color": "#fff", "foo--bar": 42}
        self.assertEqual(Accessor("--primary-color").resolve(data), "#fff")
        self.assertEqual(Accessor("foo--bar").resolve(data), 42)

    def test_resolve_callables_and_flags(self):
        """Test callable invocation, ignore_callable, ignore_callable_until_end, and callable_kwargs."""

        def get_name():
            return "Callable Name"

        data = {"get_name": get_name}
        self.assertEqual(Accessor("get_name").resolve(data), "Callable Name")
        self.assertIs(
            Accessor("get_name", ignore_callable=True).resolve(data), get_name
        )

        # Chained callables with callable_kwargs passed only to final callable
        class Profile:
            def format_name(self, uppercase=False):
                return "ALICE" if uppercase else "alice"

        class User:
            def get_profile(self):
                return Profile()

        accessor = Accessor(
            "get_profile__format_name",
            callable_kwargs={"uppercase": True},
        )
        self.assertEqual(accessor.resolve(User()), "ALICE")

        # ignore_callable_until_end skips intermediate callable, calls final callable
        class CallableHolder:
            def __call__(self):
                raise AssertionError("Intermediate callable should not be called")

            def final_value(self):
                return "reached"

        holder = CallableHolder()
        self.assertEqual(
            Accessor("holder__final_value", ignore_callable_until_end=True).resolve(
                {"holder": holder}
            ),
            "reached",
        )

    def test_resolve_django_callable_guards(self):
        """Test do_not_call_in_templates and alters_data guards."""

        def func():
            return "CALLED"

        self.assertEqual(Accessor("key").resolve({"key": func}), "CALLED")

        func.do_not_call_in_templates = True
        self.assertIs(Accessor("key").resolve({"key": func}), func)

        called = False

        def delete_all():
            nonlocal called
            called = True
            return "DELETED"

        delete_all.alters_data = True
        self.assertIsNone(Accessor("key").resolve({"key": delete_all}, quiet=True))
        self.assertEqual(
            Accessor("key").resolve({"key": delete_all}, quiet=True, default="blocked"),
            "blocked",
        )
        self.assertFalse(called)
        with self.assertRaises(ValueError):
            Accessor("key").resolve({"key": delete_all}, quiet=False)
        self.assertFalse(called)

    def test_resolve_exception_handling_quiet_and_non_quiet(self):
        """Test that quiet=True suppresses all exceptions and quiet=False propagates them."""
        from collections.abc import Mapping

        # 1. User callable raising an exception (both direct mapping key and nested)
        def broken():
            raise RuntimeError("boom")

        self.assertIsNone(Accessor("fn").resolve({"fn": broken}, quiet=True))
        self.assertEqual(
            Accessor("fn").resolve({"fn": broken}, quiet=True, default="fallback"),
            "fallback",
        )
        with self.assertRaises(RuntimeError):
            Accessor("fn").resolve({"fn": broken}, quiet=False)

        self.assertEqual(
            Accessor("nested__fn").resolve(
                {"nested": {"fn": broken}}, quiet=True, default="fallback"
            ),
            "fallback",
        )
        with self.assertRaises(RuntimeError):
            Accessor("nested__fn").resolve({"nested": {"fn": broken}}, quiet=False)

        # 2. Property raising an exception
        class BrokenProp:
            @property
            def value(self):
                raise RuntimeError("property failed")

        self.assertEqual(
            Accessor("value").resolve(BrokenProp(), quiet=True, default="fallback"),
            "fallback",
        )
        with self.assertRaises(RuntimeError):
            Accessor("value").resolve(BrokenProp(), quiet=False)

        # 3. Custom __getitem__ raising a non-lookup exception
        class BrokenSubscript:
            def __getitem__(self, key):
                raise RuntimeError("subscript failed")

        self.assertEqual(
            Accessor("item").resolve(BrokenSubscript(), quiet=True, default="fallback"),
            "fallback",
        )
        with self.assertRaises(RuntimeError):
            Accessor("item").resolve(BrokenSubscript(), quiet=False)

        # 4. Custom Mapping raising during direct key lookup
        class BrokenMapping(Mapping):
            def __contains__(self, key):
                raise RuntimeError("contains failed")

            def __getitem__(self, key):
                raise RuntimeError("getitem failed")

            def __iter__(self):
                return iter(())

            def __len__(self):
                return 0

        self.assertEqual(
            Accessor("a__b").resolve(BrokenMapping(), quiet=True, default="fallback"),
            "fallback",
        )
        with self.assertRaises(RuntimeError):
            Accessor("a__b").resolve(BrokenMapping(), quiet=False)

        # 5. _get_next_object also suppresses errors when quiet=True
        self.assertIsNone(
            Accessor("fn")._get_next_object(
                {"fn": broken}, "fn", call_callable=True, quiet=True
            )
        )
        with self.assertRaises(RuntimeError):
            Accessor("fn")._get_next_object(
                {"fn": broken}, "fn", call_callable=True, quiet=False
            )


if __name__ == "__main__":
    unittest.main()
