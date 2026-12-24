from shlex import split
from unittest import TestCase
from unittest.mock import MagicMock, patch

from ..todo_list import _add_arguments, add

SRC = 'battodo.cli.todo_list'


class AddTests(TestCase):
    """Unit tests for battodo.cli.todo_list.add."""

    @patch(f'{SRC}._add_arguments', autospec=True)
    @patch(f'{SRC}.add_item', autospec=True)
    @patch(f'{SRC}.Command', autospec=True)
    def test_command(
        t, command: MagicMock, add_item: MagicMock, arguments: MagicMock
    ) -> None:
        ret = add()

        t.assertIs(ret, command.return_value)
        command.assert_called_once_with(
            'add', add_item, arguments.return_value
        )


class AddArgumentsTests(TestCase):
    """Unit tests for battodo.cli.todo_list._add_arguments."""

    def test_defaults(t) -> None:
        parser = _add_arguments()

        ret = parser.parse_args(['a-list', 'a-title'])

        t.assertEqual(
            vars(ret),
            {
                'list_name': 'a-list',
                'title': 'a-title',
                'priority': None,
                'loe': None,
                'due': None,
                'repeat': None,
                'tags': None,
                'parent': None,
                'description': None,
                'attrs': None,
                'note': None,
            },
        )

    def test_every_argument(t) -> None:
        parser = _add_arguments()
        line = (
            'a-list a-title -p 4 --loe 2 --due a-day --repeat 7d --tags a,b '
            '--parent a-parent --description a-text --attrs k=v --note a-note'
        )

        ret = parser.parse_args(split(line))

        t.assertEqual(
            vars(ret),
            {
                'list_name': 'a-list',
                'title': 'a-title',
                'priority': '4',
                'loe': '2',
                'due': 'a-day',
                'repeat': '7d',
                'tags': 'a,b',
                'parent': 'a-parent',
                'description': 'a-text',
                'attrs': 'k=v',
                'note': 'a-note',
            },
        )

    def test_add_help(t) -> None:
        """argparse refuses a parent that has its own `--help`."""
        ret = _add_arguments()
        t.assertIs(ret.add_help, False)
