from unittest import TestCase

from ..key_table import Act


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
