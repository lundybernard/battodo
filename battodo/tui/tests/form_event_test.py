"""Unit tests for battodo.tui.form_event."""

from unittest import TestCase
from unittest.mock import patch

from ..form_event import is_free_tab, is_quit, is_text, key_name
from .typed_events import Pasted, TypedKey

A_KEY, A_PASTE = TypedKey('a', 'a'), Pasted('text')


class FormEventTests(TestCase):
    """Unit tests for the functions of battodo.tui.form_event."""

    def setUp(t) -> None:
        # Each row of the key table has one key, with the name of the row.
        t.enterContext(
            patch(
                'battodo.tui.form_event.names',
                autospec=True,
                side_effect=lambda *rows: rows,
            )
        )

    def test_key_name(t) -> None:
        for label, event, expected in (
            ('a key', A_KEY, 'a'),
            ('a paste', A_PASTE, 'paste'),
        ):
            with t.subTest(label):
                ret = key_name(event)
                t.assertEqual(ret, expected)

    def test_is_quit(t) -> None:
        for label, event, expected in (
            ('a key of `quit`', TypedKey('quit', '\x03'), True),
            ('a letter of `quit`', TypedKey('quit', 'q'), False),
            ('another key', TypedKey('save', '\x13'), False),
            ('a paste', A_PASTE, False),
        ):
            with t.subTest(label):
                ret = is_quit(event)
                t.assertIs(ret, expected)

    def test_is_text(t) -> None:
        for label, event, expected in (
            ('a letter', A_KEY, True),
            ('a paste', A_PASTE, True),
            ('a control key', TypedKey('save', '\x13'), False),
        ):
            with t.subTest(label):
                ret = is_text(event)
                t.assertIs(ret, expected)

    def test_is_free_tab(t) -> None:
        for name, rows, expected in (
            ('tab', ('a row',), True),
            ('shift+tab', ('a row',), True),
            ('tab', ('a row', 'tab'), False),
            ('a', ('a row',), False),
        ):
            with t.subTest(name, rows=rows):
                ret = is_free_tab(name, rows)
                t.assertIs(ret, expected)
