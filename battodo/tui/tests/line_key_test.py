"""Unit tests for battodo.tui.line_key."""

from unittest import TestCase
from unittest.mock import Mock, PropertyMock, patch

from ..line_key import LineKey, Role


class LineKeyTests(TestCase):
    """Unit tests for battodo.tui.line_key.LineKey."""

    def setUp(t) -> None:
        t.line_key = LineKey(
            'a key',
            Role.PASS,
            is_text=False,
            is_paste=False,
            has_choice=False,
        )

    @patch('battodo.tui.line_key.names', autospec=True)
    def test_actions(t, names: Mock) -> None:
        # The key of a row has the name of the row, and two rows share a key.
        names.side_effect = lambda row: (
            (row, 'shared') if row in ('down', 'next_choice') else (row,)
        )
        expected: tuple[str, ...]
        for name, expected in (
            ('down', ('next_field',)),
            ('up', ('previous_field',)),
            ('next_field', ('next_field',)),
            ('previous_field', ('previous_field',)),
            ('first', ('first_line',)),
            ('last', ('last_line',)),
            ('leave', ('leave',)),
            ('leave_unchanged', ('leave_unchanged',)),
            ('undo', ('undo',)),
            ('redo', ('redo',)),
            ('command', ('command',)),
            ('help', ('help',)),
            ('next_choice', ()),
            ('previous_choice', ()),
            ('another key', ()),
        ):
            with t.subTest(name):
                line_key = t.line_key._replace(name=name)

                ret = line_key.actions

                t.assertEqual(ret, expected)

        for name, expected in (
            ('next_choice', ('next_choice',)),
            ('previous_choice', ('previous_choice',)),
            ('shared', ('next_field', 'next_choice')),
        ):
            with t.subTest('a line with a choice', key=name):
                line_key = t.line_key._replace(name=name, has_choice=True)

                ret = line_key.actions

                t.assertEqual(ret, expected)

        for role, name, expected in (
            (Role.SEND, 'another key', ('send',)),
            (Role.SEND, 'last', ('send', 'last_line')),
            (Role.START, 'another key', ('edit_line',)),
            (Role.BREAK, 'undo', ()),
        ):
            with t.subTest(role=role, key=name):
                line_key = t.line_key._replace(name=name, role=role)

                ret = line_key.actions

                t.assertEqual(ret, expected)

    @patch.object(LineKey, 'is_used', new_callable=PropertyMock)
    def test_is_idle(t, is_used: Mock) -> None:
        for name, is_text, used, role, has_choice, expected in (
            ('a letter without a use', True, False, Role.PASS, False, True),
            ('a letter with a use', True, True, Role.PASS, False, False),
            ('a key that scrolls', False, False, Role.PASS, False, False),
            ('an edit', False, True, Role.START, False, False),
            ('an edit of a choice', False, True, Role.START, True, True),
            ('a save of a choice', False, True, Role.SEND, True, False),
            ('a line break', False, True, Role.BREAK, False, True),
        ):
            with t.subTest(name):
                is_used.return_value = used
                line_key = t.line_key._replace(
                    role=role, is_text=is_text, has_choice=has_choice
                )

                ret = line_key.is_idle

                t.assertIs(ret, expected)

    @patch.object(LineKey, 'actions', new_callable=PropertyMock)
    def test_is_used(t, actions: Mock) -> None:
        for name, role, started, expected in (
            ('a key with an action', Role.PASS, ('leave',), True),
            ('a key without an action', Role.PASS, (), False),
            ('a line break waits', Role.BREAK, (), True),
        ):
            with t.subTest(name):
                actions.return_value = started
                line_key = t.line_key._replace(role=role)

                ret = line_key.is_used

                t.assertIs(ret, expected)

    def test_refusal(t) -> None:
        for name, is_paste, has_choice, expected in (
            ('a key', False, False, 'edit_first'),
            ('a paste', True, False, 'paste_refused'),
            ('a key on a choice', False, True, 'choose'),
            ('a paste on a choice', True, True, 'choose'),
        ):
            with t.subTest(name):
                line_key = t.line_key._replace(
                    is_paste=is_paste, has_choice=has_choice
                )

                ret = line_key.refusal

                t.assertEqual(ret, expected)
