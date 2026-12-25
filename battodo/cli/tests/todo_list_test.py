from argparse import ArgumentTypeError
from unittest import TestCase
from unittest.mock import DEFAULT, MagicMock, Mock, call, patch, sentinel

from ..todo_list import (
    _create_arguments,
    _HeaderCommand,
    _list_name,
    _parked,
    _priority,
    _update_arguments,
    add,
    create,
    todo_list,
    update,
)

SRC = 'battodo.cli.todo_list'


class TodoListTests(TestCase):
    """Unit tests for battodo.cli.todo_list.todo_list."""

    @patch.multiple(
        SRC,
        autospec=True,
        Noun=DEFAULT,
        _list_name=DEFAULT,
        update=DEFAULT,
        add=DEFAULT,
    )
    # `patch.multiple` has a parameter named `create`.
    @patch(f'{SRC}.create', autospec=True)
    def test_todo_list(t, create: MagicMock, **mocks: MagicMock) -> None:
        ret = todo_list()

        t.assertIs(ret, mocks['Noun'].return_value)
        mocks['Noun'].assert_called_once_with(
            'list',
            mocks['_list_name'].return_value,
            create.return_value,
            mocks['update'].return_value,
            mocks['add'].return_value,
        )


class CreateTests(TestCase):
    """Unit tests for battodo.cli.todo_list.create."""

    @patch.multiple(
        SRC,
        autospec=True,
        _HeaderCommand=DEFAULT,
        ListCreationView=DEFAULT,
        create_list=DEFAULT,
        _create_arguments=DEFAULT,
    )
    def test_command(t, **mocks: MagicMock) -> None:
        ret = create()

        t.assertIs(ret, mocks['_HeaderCommand'].return_value)
        mocks['_HeaderCommand'].assert_called_once_with(
            'list.create',
            mocks['create_list'],
            mocks['ListCreationView'],
            mocks['_create_arguments'].return_value,
        )

    def test_arguments(t) -> None:
        cases = {
            'absent': ([], None),
            '--title': (['--title', 'A title'], 'A title'),
        }
        for name, (argv, expected) in cases.items():
            with t.subTest(name):
                parser = _create_arguments()

                ret = parser.parse_args(argv)

                t.assertEqual(vars(ret), {'title': expected})
                # argparse refuses a parent that has its own `--help`.
                t.assertIs(parser.add_help, False)


class UpdateTests(TestCase):
    """Unit tests for battodo.cli.todo_list.update."""

    @patch.multiple(
        SRC,
        autospec=True,
        _HeaderCommand=DEFAULT,
        ListUpdateView=DEFAULT,
        update_list=DEFAULT,
        _update_arguments=DEFAULT,
    )
    def test_command(t, **mocks: MagicMock) -> None:
        ret = update()

        t.assertIs(ret, mocks['_HeaderCommand'].return_value)
        mocks['_HeaderCommand'].assert_called_once_with(
            'list.update',
            mocks['update_list'],
            mocks['ListUpdateView'],
            mocks['_update_arguments'].return_value,
        )

    def test_arguments(t) -> None:
        cases: dict[str, tuple[list[str], str | None, bool | None]] = {
            'absent': ([], None, None),
            '--title': (['--title', 'A title'], 'A title', None),
            '--parked yes': (['--parked', 'yes'], None, True),
            '--parked no': (['--parked', 'no'], None, False),
        }
        for name, (argv, title, parked) in cases.items():
            with t.subTest(name):
                parser = _update_arguments()

                ret = parser.parse_args(argv)

                t.assertEqual(vars(ret), {'title': title, 'parked': parked})
                # argparse refuses a parent that has its own `--help`.
                t.assertIs(parser.add_help, False)

    def test_parked(t) -> None:
        with t.assertRaises(ArgumentTypeError) as caught:
            _parked('true')

        t.assertEqual(
            str(caught.exception),
            "unknown value 'true'; choose one of yes, no",
        )


class HeaderCommandTests(TestCase):
    """Unit tests for battodo.cli.todo_list._HeaderCommand."""

    @patch.object(_HeaderCommand, '_warn_lists', autospec=True)
    @patch.object(_HeaderCommand, '_warn', autospec=True)
    def test_output(t, warn: MagicMock, warn_lists: MagicMock) -> None:
        steps = Mock(spec=['warn', 'warn_lists', 'function', 'text_view'])
        steps.attach_mock(warn, 'warn')
        steps.attach_mock(warn_lists, 'warn_lists')
        steps.function.return_value.warnings = ()
        steps.text_view.return_value.text = 'the text to print'
        command = _HeaderCommand(
            'list.create', steps.function, steps.text_view
        )

        ret = command.output(sentinel.conf, {'list_name': 'a-list'})

        t.assertEqual(ret, 'the text to print')
        t.assertEqual(
            steps.mock_calls,
            [
                call.warn(command, sentinel.conf),
                call.warn_lists(command, sentinel.conf),
                call.function(
                    sentinel.conf, front_end='cli', list_name='a-list'
                ),
                call.text_view(steps.function.return_value),
            ],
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
        WriteCommand=DEFAULT,
        TaskReceiptView=DEFAULT,
        add_item=DEFAULT,
        _priority=DEFAULT,
        new_task=DEFAULT,
    )
    def test_command(t, **mocks: MagicMock) -> None:
        ret = add()

        t.assertIs(ret, mocks['WriteCommand'].return_value)
        mocks['WriteCommand'].assert_called_once_with(
            'list.add',
            mocks['add_item'],
            mocks['TaskReceiptView'],
            mocks['_priority'].return_value,
            mocks['new_task'].return_value,
        )
