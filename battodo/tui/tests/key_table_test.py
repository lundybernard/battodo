from unittest import TestCase
from unittest.mock import patch

from ..key_table import Act, names, said, shown_key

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


# A key table of three rows, for the functions that read `TABLE`.
ROWS = {
    'one': Act(('a', 'b'), 'One', 'the first action', ('c',)),
    'two': Act((), 'Two', 'the second action', ('d',)),
    'three': Act(('question_mark',), 'Three', 'the third action'),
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
class SaidTests(TestCase):
    """Unit tests for battodo.tui.key_table.said."""

    def test_said(t) -> None:
        ret = said('press {one} or {three}, or {two} to go back')
        t.assertEqual(ret, 'press a or ?, or d to go back')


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
