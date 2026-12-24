from unittest import TestCase
from unittest.mock import DEFAULT, MagicMock, patch

from ..todo_list import (
    _list_name,
    _priority,
    add,
    todo_list,
)

SRC = 'battodo.cli.todo_list'


class TodoListTests(TestCase):
    """Unit tests for battodo.cli.todo_list.todo_list."""

    @patch.multiple(
        SRC, autospec=True, Noun=DEFAULT, _list_name=DEFAULT, add=DEFAULT
    )
    def test_todo_list(t, **mocks: MagicMock) -> None:
        ret = todo_list()

        t.assertIs(ret, mocks['Noun'].return_value)
        mocks['Noun'].assert_called_once_with(
            'list', mocks['_list_name'].return_value, mocks['add'].return_value
        )


class ListNameTests(TestCase):
    """Unit tests for battodo.cli.todo_list._list_name."""

    def test_list_name(t) -> None:
        parser = _list_name()

        ret = parser.parse_args(['a-list'])

        t.assertEqual(vars(ret), {'list_name': 'a-list'})
        # argparse refuses a parent that has its own `--help`.
        t.assertIs(parser.add_help, False)


class PriorityTests(TestCase):
    """Unit tests for battodo.cli.todo_list._priority."""

    def test_priority(t) -> None:
        cases = {
            'absent': ([], None),
            '-p': (['-p', '4'], '4'),
            '--priority': (['--priority', '4'], '4'),
        }

        for name, (argv, expected) in cases.items():
            with t.subTest(name):
                parser = _priority()

                ret = parser.parse_args(argv)

                t.assertEqual(vars(ret), {'priority': expected})
                # argparse refuses a parent that has its own `--help`.
                t.assertIs(parser.add_help, False)


class AddTests(TestCase):
    """Unit tests for battodo.cli.todo_list.add."""

    @patch.multiple(
        SRC,
        autospec=True,
        Command=DEFAULT,
        add_item=DEFAULT,
        _priority=DEFAULT,
        new_task=DEFAULT,
    )
    def test_command(t, **mocks: MagicMock) -> None:
        ret = add()

        t.assertIs(ret, mocks['Command'].return_value)
        mocks['Command'].assert_called_once_with(
            'list.add',
            mocks['add_item'],
            mocks['_priority'].return_value,
            mocks['new_task'].return_value,
        )
