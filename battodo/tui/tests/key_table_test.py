from unittest import TestCase
from unittest.mock import patch

from ..key_table import Act, names

SRC = 'battodo.tui.key_table'


class ActTests(TestCase):
    """Unit tests for battodo.tui.key_table.Act."""

    def test_names(t) -> None:
        with t.subTest('default parameters'):
            act = Act(('shown', 'second'), 'Label', 'what it does')
            ret = act.names
            t.assertEqual(ret, ('shown', 'second'))

        with t.subTest('a fixed key comes last'):
            act = Act(('shown',), 'Label', 'what it does', ('fixed',))
            ret = act.names
            t.assertEqual(ret, ('shown', 'fixed'))


class TableTests(TestCase):
    """Unit tests for the readers of battodo.tui.key_table.TABLE."""

    def setUp(t) -> None:
        rows = {
            'one': Act(('a', 'b'), 'One', 'the first action', ('c',)),
            'two': Act((), 'Two', 'the second action', ('d',)),
        }
        t.enterContext(patch(f'{SRC}.TABLE', rows))

    def test_names(t) -> None:
        for rows, expected in (
            ((), ()),
            (('one',), ('a', 'b', 'c')),
            (('two', 'one'), ('d', 'a', 'b', 'c')),
        ):
            with t.subTest(rows):
                ret = names(*rows)
                t.assertEqual(ret, expected)
