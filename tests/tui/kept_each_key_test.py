"""End-to-end tests of each key that a form does after its write."""

from unittest import IsolatedAsyncioTestCase

from textual.widget import Widget

from battodo.tui.form_box import FormBox
from battodo.tui.form_field import FormField
from tests.pinned_keys import PINNED

from .kept_fields import like
from .save_command_test import three_steps


class EachKeyTests(IsolatedAsyncioTestCase):
    """End-to-end tests for one key during the write of `:w`.

    The key does what it does after the write, and the program notes the same
    key at the same time.
    """

    maxDiff = None

    def setUp(t) -> None:
        t.source = three_steps(t)
        t.start = 0.0

    async def test_line(t) -> None:
        table = {key for keys in PINNED.values() for key in keys}
        fixed = {'enter', 'ctrl+q', 'ctrl+c', 'down', 'up', 'home', 'end'}
        for key in sorted(table | fixed | {'z', 'pagedown', 'pageup'}):
            with t.subTest(key=key):
                ret, expected = await like(t, (key,))

                t.assertEqual(ret, expected)

    async def test_field(t) -> None:
        for key in sorted(keys_in(FormField)):
            with t.subTest(key=key):
                ret, expected = await like(t, ('i', 'home', 'right', key))

                t.assertEqual(ret, expected)

    async def test_description(t) -> None:
        # The key acts between two lines of a text.
        steps = ('G', 'i', 'a', 'enter', 'b')
        # The two kinds of a field share the other keys.
        both = {'left', 'home', 'backspace', 'ctrl+w'}
        for key in sorted(both | keys_in(FormBox) - keys_in(FormField)):
            with t.subTest(key=key):
                ret, expected = await like(t, (*steps, key))

                t.assertEqual(ret, expected)


def keys_in(kind: type[Widget]) -> set[str]:
    """A letter, and each key of the program and of a field of `kind`."""
    bound = kind._merged_bindings
    keys = set(bound.key_to_bindings) if bound else set()
    return keys | {'z', 'space', 'enter', 'tab', 'ctrl+q', 'ctrl+c'}
