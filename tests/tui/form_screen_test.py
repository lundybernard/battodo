"""Tests of the methods of a form, without a running application."""

from typing import Any
from unittest import TestCase
from unittest.mock import Mock, call, patch, sentinel

from textual.events import Key, Paste

from battodo.tui.forms import FormPage, FormScreen, Role


def form_screen() -> FormScreen:
    """A form that no application shows. Its page has no field."""
    target = Mock(spec=['title', 'entries'], title='', entries=())
    return FormScreen(
        Mock(spec=FormPage, target=target, fields=(), replaced=''),
        session=sentinel.session,
        below=sentinel.below,
        note=sentinel.note,
    )


def form_field() -> Mock:
    """A field of one line, with the cursor behind three characters."""
    return Mock(
        spec=['has_lines', 'selection', 'put'],
        has_lines=False,
        selection=(3, 3),
    )


def a_letter() -> Key:
    """A key that a field types."""
    return Key('a', 'a')


class EndLineTests(TestCase):
    """Unit tests for battodo.tui.forms.FormScreen._end_line."""

    def setUp(t) -> None:
        t.form: Any = form_screen()
        t.field = form_field()
        t.here = (t.field, (3, 3))

    def test__end_line(t) -> None:
        # A text puts a space for the line break in front of the cursor.
        moved = (t.field, (2, 2))
        elsewhere = (form_field(), (3, 3))
        space = [call(' ')]
        for name, event, has_lines, broken, calls, expected in (
            ('a letter', a_letter(), False, t.here, space, None),
            ('a paste', Paste('text'), False, t.here, space, None),
            ('no line break waits', a_letter(), False, None, [], None),
            ('the cursor moved', a_letter(), False, moved, [], None),
            ('another field', a_letter(), False, elsewhere, [], None),
            ('a field with several lines', a_letter(), True, t.here, [], None),
            ('no text', Key('left', None), False, t.here, [], None),
            ('a tab', Key('tab', '\t'), False, t.here, [], t.here),
        ):
            with t.subTest(name):
                t.field.reset_mock()
                t.field.has_lines = has_lines
                t.form._ends = True
                t.form._broken = broken

                t.form._end_line(t.field, event, Role.PASS)

                t.assertEqual(t.field.put.mock_calls, calls)
                t.assertEqual(t.form._broken, expected)

        # A line break waits for a text.
        for name, ends, expected in (
            ('a key that can be a line break', True, t.here),
            ('a key of `save`', False, None),
        ):
            with t.subTest(name):
                t.form._ends = ends
                t.form._broken = None

                t.form._end_line(t.field, Key('enter', '\r'), Role.BREAK)

                t.assertEqual(t.form._broken, expected)


class TakeBackTests(TestCase):
    """Unit tests for battodo.tui.forms.FormScreen._take_back."""

    @patch('battodo.tui.forms.FormScreen._say', autospec=True)
    def test__take_back(t, say: Mock) -> None:
        form = form_screen()
        no_hint = [call(form, '')]
        for name, leaving, calls in (
            ('a question', True, no_hint),
            ('no question', False, []),
        ):
            with t.subTest(name):
                say.reset_mock()
                form._leaving = leaving

                form._take_back()

                t.assertIs(form._leaving, False)
                t.assertEqual(say.mock_calls, calls)
