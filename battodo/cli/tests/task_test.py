from shlex import split
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import DEFAULT, MagicMock, patch

from ..task import (
    _done_arguments,
    _note_arguments,
    _selector,
    _update_arguments,
    add,
    done,
    history,
    note,
    show,
    task,
    update,
)

SRC = 'battodo.cli.task'


class TaskTests(TestCase):
    """Unit tests for battodo.cli.task.task."""

    @patch.multiple(
        SRC,
        autospec=True,
        Noun=DEFAULT,
        _selector=DEFAULT,
        show=DEFAULT,
        history=DEFAULT,
        update=DEFAULT,
        done=DEFAULT,
        note=DEFAULT,
        add=DEFAULT,
    )
    def test_task(t, **mocks: MagicMock) -> None:
        ret = task()

        t.assertIs(ret, mocks['Noun'].return_value)
        # The help lists the commands in this order.
        mocks['Noun'].assert_called_once_with(
            'task',
            mocks['_selector'].return_value,
            mocks['show'].return_value,
            mocks['history'].return_value,
            mocks['update'].return_value,
            mocks['done'].return_value,
            mocks['note'].return_value,
            mocks['add'].return_value,
        )


class TaskCommandTests(TestCase):
    """Unit tests for the functions of battodo.cli.task that build a command."""

    def setUp(t) -> None:
        mocks = t.enterContext(
            patch.multiple(
                SRC,
                autospec=True,
                WriteCommand=DEFAULT,
                ReadCommand=DEFAULT,
                CloseReceiptView=DEFAULT,
                HistoryJsonView=DEFAULT,
                HistoryView=DEFAULT,
                ItemJsonView=DEFAULT,
                ItemView=DEFAULT,
                TaskReceiptView=DEFAULT,
                add_subtask=DEFAULT,
                annotate_item=DEFAULT,
                complete_item=DEFAULT,
                get_history=DEFAULT,
                get_item=DEFAULT,
                update_item=DEFAULT,
                new_task=DEFAULT,
                output_form=DEFAULT,
                _update_arguments=DEFAULT,
                _done_arguments=DEFAULT,
                _note_arguments=DEFAULT,
            )
        )
        t.mocks = SimpleNamespace(**mocks)

    def test_show(t) -> None:
        ret = show()

        t.assertIs(ret, t.mocks.ReadCommand.return_value)
        t.mocks.ReadCommand.assert_called_once_with(
            'task.show',
            t.mocks.get_item,
            t.mocks.ItemView,
            t.mocks.ItemJsonView,
            t.mocks.output_form.return_value,
        )

    def test_history(t) -> None:
        ret = history()

        t.assertIs(ret, t.mocks.ReadCommand.return_value)
        t.mocks.ReadCommand.assert_called_once_with(
            'task.history',
            t.mocks.get_history,
            t.mocks.HistoryView,
            t.mocks.HistoryJsonView,
            t.mocks.output_form.return_value,
        )

    def test_update(t) -> None:
        ret = update()

        t.assertIs(ret, t.mocks.WriteCommand.return_value)
        t.mocks.WriteCommand.assert_called_once_with(
            'task.update',
            t.mocks.update_item,
            t.mocks.TaskReceiptView,
            t.mocks._update_arguments.return_value,
        )

    def test_done(t) -> None:
        ret = done()

        t.assertIs(ret, t.mocks.WriteCommand.return_value)
        t.mocks.WriteCommand.assert_called_once_with(
            'task.done',
            t.mocks.complete_item,
            t.mocks.CloseReceiptView,
            t.mocks._done_arguments.return_value,
        )

    def test_note(t) -> None:
        ret = note()

        t.assertIs(ret, t.mocks.WriteCommand.return_value)
        t.mocks.WriteCommand.assert_called_once_with(
            'task.note',
            t.mocks.annotate_item,
            t.mocks.TaskReceiptView,
            t.mocks._note_arguments.return_value,
        )

    def test_add(t) -> None:
        ret = add()

        t.assertIs(ret, t.mocks.WriteCommand.return_value)
        t.mocks.WriteCommand.assert_called_once_with(
            'task.add',
            t.mocks.add_subtask,
            t.mocks.TaskReceiptView,
            t.mocks.new_task.return_value,
        )


class SelectorTests(TestCase):
    """Unit tests for battodo.cli.task._selector."""

    def test_selector(t) -> None:
        parser = _selector()

        ret = parser.parse_args(['a-selector'])

        t.assertEqual(vars(ret), {'selector': 'a-selector'})

    def test_add_help(t) -> None:
        """argparse refuses a parent that has its own `--help`."""
        ret = _selector()
        t.assertIs(ret.add_help, False)


class UpdateArgumentsTests(TestCase):
    """Unit tests for battodo.cli.task._update_arguments."""

    def test_defaults(t) -> None:
        parser = _update_arguments()

        ret = parser.parse_args([])

        t.assertEqual(
            vars(ret),
            {
                'priority': None,
                'loe': None,
                'due': None,
                'repeat': None,
                'tags': None,
                'title': None,
                'description': None,
                'attrs': None,
                'note': None,
                'date': None,
                'list_name': None,
                'with_subtasks': False,
            },
        )

    def test_every_argument(t) -> None:
        parser = _update_arguments()
        line = (
            '-p 4 --loe 2 --due a-day --repeat 7d --tags a,b --title a-title '
            '--description a-text --attrs k=v --note a-note '
            '--date a-day --list a-list --with-subtasks'
        )

        ret = parser.parse_args(split(line))

        t.assertEqual(
            vars(ret),
            {
                'priority': '4',
                'loe': '2',
                'due': 'a-day',
                'repeat': '7d',
                'tags': 'a,b',
                'title': 'a-title',
                'description': 'a-text',
                'attrs': 'k=v',
                'note': 'a-note',
                'date': 'a-day',
                'list_name': 'a-list',
                'with_subtasks': True,
            },
        )

    def test_add_help(t) -> None:
        """argparse refuses a parent that has its own `--help`."""
        ret = _update_arguments()
        t.assertIs(ret.add_help, False)


class DoneArgumentsTests(TestCase):
    """Unit tests for battodo.cli.task._done_arguments."""

    def test_defaults(t) -> None:
        parser = _done_arguments()

        ret = parser.parse_args([])

        t.assertEqual(
            vars(ret),
            {'date': None, 'scratch': False, 'attrs': None, 'note': None},
        )

    def test_every_argument(t) -> None:
        parser = _done_arguments()
        line = '--date a-day --scratch --attrs k=v --note a-note'

        ret = parser.parse_args(split(line))

        t.assertEqual(
            vars(ret),
            {
                'date': 'a-day',
                'scratch': True,
                'attrs': 'k=v',
                'note': 'a-note',
            },
        )

    def test_add_help(t) -> None:
        """argparse refuses a parent that has its own `--help`."""
        ret = _done_arguments()
        t.assertIs(ret.add_help, False)


class NoteArgumentsTests(TestCase):
    """Unit tests for battodo.cli.task._note_arguments."""

    def test_defaults(t) -> None:
        parser = _note_arguments()

        ret = parser.parse_args([])

        t.assertEqual(vars(ret), {'text': None, 'attrs': None, 'date': None})

    def test_every_argument(t) -> None:
        parser = _note_arguments()
        line = 'a-note --attrs k=v --date a-day'

        ret = parser.parse_args(split(line))

        t.assertEqual(
            vars(ret),
            {'text': 'a-note', 'attrs': 'k=v', 'date': 'a-day'},
        )

    def test_add_help(t) -> None:
        """argparse refuses a parent that has its own `--help`."""
        ret = _note_arguments()
        t.assertIs(ret.add_help, False)
