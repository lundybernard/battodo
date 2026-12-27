from unittest import TestCase
from unittest.mock import Mock, patch

from ..help_page import HelpPage

SRC = 'battodo.tui.help_page'


def row(does: str, *names: str) -> Mock:
    """A row of a key table."""
    return Mock(spec=['names', 'does'], names=names, does=does)


ROWS = {
    'one': row('the first action', 'a'),
    'two': row('the second action', 'b', 'long', 'c'),
    'unbound': row('an action of another page', 'd'),
}


@patch(f'{SRC}.TABLE', ROWS)
class HelpPageTests(TestCase):
    """Unit tests for battodo.tui.help_page.HelpPage."""

    def setUp(t) -> None:
        t.page = HelpPage('home', (), '<{}>'.format)

    def test_block(t) -> None:
        with t.subTest('a line for each action, in the order of the page'):
            t.page._bindings = ('two', 'one')

            ret = [(each.mark, each.text) for each in t.page.block.entries]

            t.assertEqual(
                ret,
                [
                    ('<b>/<long>/<c>  ', 'the second action'),
                    ('<a>             ', 'the first action'),
                ],
            )

        with t.subTest('one line for an action with two bindings'):
            t.page._bindings = ('one', 'two', 'one')

            ret = [(each.mark, each.text) for each in t.page.block.entries]

            t.assertEqual(
                ret,
                [
                    ('<a>             ', 'the first action'),
                    ('<b>/<long>/<c>  ', 'the second action'),
                ],
            )

        with t.subTest('no line for a binding of no row'):
            t.page._bindings = (None, 'one', 'an id of the toolkit')
            ret = [(each.mark, each.text) for each in t.page.block.entries]
            t.assertEqual(ret, [('<a>  ', 'the first action')])

        for kind, expected in (
            ('home', 'Keys of the home screen'),
            ('list', 'Keys of a list'),
            ('task', 'Keys of a task'),
            ('history', 'Keys of the history of a task'),
        ):
            with t.subTest('the heading', kind=kind):
                t.page._kind = kind
                title = t.page.block.title
                t.assertEqual(title, expected)
