from unittest import TestCase
from unittest.mock import patch

from ..key_table import (
    BOTTOM_ROWS,
    COMMANDS,
    FORM_HELP_COMMANDS,
    TABLE,
    Act,
    Command,
    command_row,
    entry_keys,
    names,
    said,
    shown_key,
)

SRC = 'battodo.tui.key_table'


class ActTests(TestCase):
    """Unit tests for battodo.tui.key_table.Act."""

    def test_help_text(t) -> None:
        with t.subTest('default parameters'):
            act = Act(('a',), 'Label', 'opens a form')
            ret = act.help_text
            t.assertEqual(ret, 'opens a form')

        for at_once, expected in ((False, 'opens a form'), (True, 'writes')):
            with t.subTest(at_once=at_once):
                act = Act(
                    ('a',),
                    'Label',
                    'opens a form',
                    at_once=at_once,
                    does_at_once='writes',
                )

                ret = act.help_text

                t.assertEqual(ret, expected)

    def test_names(t) -> None:
        with t.subTest('default parameters'):
            act = Act(('shown', 'second'), 'Label', 'what it does')
            ret = act.names
            t.assertEqual(ret, ('shown', 'second'))

        with t.subTest('a fixed key comes last'):
            act = Act(('shown',), 'Label', 'what it does', ('fixed',))
            ret = act.names
            t.assertEqual(ret, ('shown', 'fixed'))


class BottomRowsTests(TestCase):
    """Unit tests for battodo.tui.key_table.BOTTOM_ROWS."""

    def test_question(t) -> None:
        # A click that opened the question could confirm it at that place.
        ret = BOTTOM_ROWS['question']
        t.assertNotIn('yes', ret)


class CommandsTests(TestCase):
    """Unit tests for battodo.tui.key_table.COMMANDS."""

    def test_rows(t) -> None:
        ret = COMMANDS.keys() & TABLE.keys()
        t.assertEqual(ret, set())

    def test_names(t) -> None:
        # Two rows with one name: the second one would never run.
        every = [name for each in COMMANDS.values() for name in each.names]
        ret = [name for name in every if every.count(name) > 1]
        t.assertEqual(ret, [])

    def test_form_help(t) -> None:
        # The user would not see the change that the command saves or drops.
        hidden = {'save_and_stay', 'save_and_leave', 'quit_and_drop'}
        ret = hidden.intersection(FORM_HELP_COMMANDS)
        t.assertEqual(ret, set())

    def test_shipped_names(t) -> None:
        # The driven tests type pinned names, so they do not hold these.
        expected = {
            'w': 'save_and_stay',
            'x': 'save_and_leave',
            'wq': 'save_and_leave',
            'q': 'quit_all',
            'qa': 'quit_all',
            'q!': 'quit_and_drop',
            'qa!': 'quit_and_drop',
            'e': 'read_source',
            'edit': 'read_source',
            'h': 'show_help',
            'help': 'show_help',
        }

        ret = {name: command_row(name) for name in expected}

        t.assertEqual(ret, expected)


# A key table, for the functions that read `TABLE`.
ROWS = {
    'one': Act(('a', 'b'), 'One', 'the first action', ('c',)),
    'two': Act((), 'Two', 'the second action', ('d',)),
    'three': Act(('question_mark',), 'Three', 'the third action'),
    'pair': Act(('e',), 'Pair', 'shows two keys', ('f', 'g'), shown=2),
}
# A command table of two rows, for the functions that read `COMMANDS`.
COMMAND_ROWS = {
    'four': Command(('wq', 'x'), 'the fourth action'),
    'five': Command(('w',), 'the fifth action'),
}


@patch(f'{SRC}.TABLE', ROWS)
class NamesTests(TestCase):
    """Unit tests for battodo.tui.key_table.names."""

    def test_names(t) -> None:
        for rows, expected in (
            ((), ()),
            (('one',), ('a', 'b', 'c')),
            (('two', 'one'), ('d', 'a', 'b', 'c')),
        ):
            with t.subTest(rows):
                ret = names(*rows)
                t.assertEqual(ret, expected)


@patch(f'{SRC}.TABLE', ROWS)
@patch(f'{SRC}._PAIRS', {'three': 'one'})
class EntryKeysTests(TestCase):
    """Unit tests for battodo.tui.key_table.entry_keys."""

    def test_entry_keys(t) -> None:
        for label, row, expected in (
            ('the first of its keys', 'one', ('a',)),
            ('as many keys as the row shows', 'pair', ('e', 'f')),
            ('a key that never changes', 'two', ('d',)),
            (
                'the first key of a second action',
                'three',
                ('question_mark', 'a'),
            ),
        ):
            with t.subTest(label):
                ret = entry_keys(row)
                t.assertEqual(ret, expected)


@patch(f'{SRC}.COMMANDS', COMMAND_ROWS)
class CommandRowTests(TestCase):
    """Unit tests for battodo.tui.key_table.command_row."""

    def test_command_row(t) -> None:
        for typed, expected in (
            ('wq', 'four'),
            ('x', 'four'),
            ('w', 'five'),
            ('', ''),
            ('wqa', ''),
            ('q', ''),
            ('W', ''),
            (' w', ''),
            ('five', ''),
        ):
            with t.subTest(typed):
                ret = command_row(typed)
                t.assertEqual(ret, expected)


@patch(f'{SRC}.TABLE', ROWS)
@patch(f'{SRC}.COMMANDS', COMMAND_ROWS)
class SaidTests(TestCase):
    """Unit tests for battodo.tui.key_table.said."""

    def test_said(t) -> None:
        text = 'press {one} or {three}, or {two} to go back, or type {four}'
        ret = said(text)
        t.assertEqual(ret, 'press a or ?, or d to go back, or type :wq')


class ShownKeyTests(TestCase):
    """Unit tests for battodo.tui.key_table.shown_key."""

    def test_shown_key(t) -> None:
        for label, name, expected in (
            ('the name of a character', 'question_mark', '?'),
            ('a name with a hyphen in Unicode', 'less_than_sign', '<'),
            ('a name that only Textual gives', 'slash', '/'),
            ('a letter', 'a', 'a'),
            ('a key that shows no character', 'space', 'space'),
            ('a key with a modifier', 'ctrl+s', 'ctrl+s'),
        ):
            with t.subTest(label):
                ret = shown_key(name)
                t.assertEqual(ret, expected)
