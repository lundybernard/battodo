from unittest import TestCase
from unittest.mock import Mock, patch

from ..help_page import CommandList, FormHelpPage, HelpPage
from ..key_table import COMMANDS

SRC = 'battodo.tui.help_page'


def row(does: str, *keys: str, fixed: tuple[str, ...] = ()) -> Mock:
    """A row of a key table."""
    return Mock(
        spec=['keys', 'names', 'help_text'],
        keys=keys,
        names=(*keys, *fixed),
        help_text=does,
    )


ROWS = {
    'one': row('the first action', 'a'),
    'two': row('the second action', 'b', 'long', 'c'),
    'unbound': row('an action of another page', 'd'),
    'fixed': row('the third action', fixed=('e',)),
    'also fixed': row('the fourth action', fixed=('f',)),
}


def command(does: str, *names: str) -> Mock:
    """A row of a command table."""
    return Mock(spec=['names', 'does'], names=names, does=does)


COMMAND_ROWS = {
    'one': command('the first text', 'a'),
    'two': command('the second text', 'b', 'long'),
    'three': command('the third text', 'c'),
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

        with t.subTest('last, those without a key that can change'):
            t.page._bindings = ('also fixed', 'fixed', 'one')

            ret = [(each.mark, each.text) for each in t.page.block.entries]

            t.assertEqual(
                ret,
                [
                    ('<a>  ', 'the first action'),
                    ('<e>  ', 'the third action'),
                    ('<f>  ', 'the fourth action'),
                ],
            )

        with t.subTest('no line for a binding of no row'):
            t.page._bindings = (None, 'one', 'an id of the toolkit')
            ret = [(each.mark, each.text) for each in t.page.block.entries]
            t.assertEqual(ret, [('<a>  ', 'the first action')])

        for kind, expected in (
            ('home', 'Help: home screen'),
            ('list', 'Help: list'),
            ('task', 'Help: task'),
            ('history', 'Help: task history'),
            ('form', 'Help: a form'),
            ('field', 'In a field'),
        ):
            with t.subTest('the heading', kind=kind):
                t.page._kind = kind
                title = t.page.block.title
                t.assertEqual(title, expected)

    @patch(f'{SRC}._LAST', ('one', 'other'))
    def test_last_rows(t) -> None:
        t.page._bindings = ('fixed', 'one', 'two')

        ret = [line.text for line in t.page.block.entries]

        # A row without a key that can change stands behind them all.
        expected = [
            'the second action',
            'the first action',
            'the third action',
        ]
        t.assertEqual(ret, expected)

    @patch(f'{SRC}._FIRST', ('fixed', 'two', 'other'))
    def test_leading_rows(t) -> None:
        t.page._bindings = ('one', 'two', 'fixed')

        ret = [line.text for line in t.page.block.entries]

        expected = [
            'the third action',
            'the second action',
            'the first action',
        ]
        t.assertEqual(ret, expected)


@patch(f'{SRC}.TABLE', ROWS)
class FormHelpPageTests(TestCase):
    """Unit tests for battodo.tui.help_page.FormHelpPage."""

    def setUp(t) -> None:
        t.page = FormHelpPage((), (), '<{}>'.format)

    def test_blocks(t) -> None:
        t.page._line = ('one', 'fixed', None)
        t.page._field = ('two', 'one', 'two')

        ret = [
            (each.title, [(line.mark, line.text) for line in each.entries])
            for each in t.page.blocks
        ]

        # A key that also acts on the line has its one entry there.
        line = [('<a>  ', 'the first action'), ('<e>  ', 'the third action')]
        field = [('<b>/<long>/<c>  ', 'the second action')]
        t.assertEqual(ret, [('Help: a form', line), ('In a field', field)])


@patch.dict(COMMANDS, COMMAND_ROWS, clear=True)
class CommandListTests(TestCase):
    """Unit tests for battodo.tui.help_page.CommandList."""

    def setUp(t) -> None:
        t.command_list = CommandList({})

    def test_block(t) -> None:
        for label, commands, expected in (
            (
                'a line for each command, in the order of the table',
                {'two': 'an action', 'one': 'another action'},
                [
                    (':a        ', 'the first text'),
                    (':b/:long  ', 'the second text'),
                ],
            ),
            (
                'one line for an action, with the text of its first command',
                {'three': 'an action', 'one': 'an action'},
                [(':a/:c  ', 'the first text')],
            ),
            (
                'no line for a command that the screen does not run',
                {'three': 'an action'},
                [(':c  ', 'the third text')],
            ),
        ):
            with t.subTest(label):
                t.command_list._commands = commands
                entries = t.command_list.block.entries
                ret = [(each.mark, each.text) for each in entries]
                t.assertEqual(ret, expected)

        t.command_list._commands = {'one': 'an action'}
        with t.subTest('default parameters'):
            title = t.command_list.block.title
            t.assertEqual(title, 'Commands')

        with t.subTest('another heading'):
            t.command_list._kind = 'help_commands'
            title = t.command_list.block.title
            t.assertEqual(title, 'Commands in this help')
