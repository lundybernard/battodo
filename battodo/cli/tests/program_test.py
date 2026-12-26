from argparse import ArgumentTypeError
from shlex import split
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import DEFAULT, MagicMock, Mock, patch, sentinel

from ..program import (
    _checked_count,
    _ClocklessCommand,
    _completed_arguments,
    _ConfigCommand,
    _view_arguments,
    backfill,
    completed,
    init,
    skill,
    view,
)

SRC = 'battodo.cli.program'


class ProgramCommandTests(TestCase):
    """Unit tests for the functions of battodo.cli.program that build one."""

    def setUp(t) -> None:
        mocks = t.enterContext(
            patch.multiple(
                SRC,
                autospec=True,
                WriteCommand=DEFAULT,
                ReadCommand=DEFAULT,
                BackfillReceiptView=DEFAULT,
                DigestJsonView=DEFAULT,
                DigestView=DEFAULT,
                SelectionJsonView=DEFAULT,
                View=DEFAULT,
                _ClocklessCommand=DEFAULT,
                _ConfigCommand=DEFAULT,
                backfill_items=DEFAULT,
                get_completed=DEFAULT,
                get_manual=DEFAULT,
                get_view=DEFAULT,
                init_source=DEFAULT,
                output_form=DEFAULT,
                _view_arguments=DEFAULT,
                _completed_arguments=DEFAULT,
            )
        )
        t.mocks = SimpleNamespace(**mocks)

    def test_view(t) -> None:
        ret = view()

        t.assertIs(ret, t.mocks.ReadCommand.return_value)
        t.mocks.ReadCommand.assert_called_once_with(
            'view',
            t.mocks.get_view,
            t.mocks.View,
            t.mocks.SelectionJsonView,
            t.mocks._view_arguments.return_value,
            t.mocks.output_form.return_value,
        )

    def test_backfill(t) -> None:
        ret = backfill()

        t.assertIs(ret, t.mocks.WriteCommand.return_value)
        t.mocks.WriteCommand.assert_called_once_with(
            'backfill', t.mocks.backfill_items, t.mocks.BackfillReceiptView
        )

    def test_completed(t) -> None:
        ret = completed()

        t.assertIs(ret, t.mocks.ReadCommand.return_value)
        t.mocks.ReadCommand.assert_called_once_with(
            'completed',
            t.mocks.get_completed,
            t.mocks.DigestView,
            t.mocks.DigestJsonView,
            t.mocks._completed_arguments.return_value,
            t.mocks.output_form.return_value,
        )

    def test_init(t) -> None:
        ret = init()

        t.assertIs(ret, t.mocks._ConfigCommand.return_value)
        t.mocks._ConfigCommand.assert_called_once_with(
            'init', t.mocks.init_source
        )

    def test_skill(t) -> None:
        ret = skill()

        t.assertIs(ret, t.mocks._ClocklessCommand.return_value)
        t.mocks._ClocklessCommand.assert_called_once_with(
            'skill', t.mocks.get_manual
        )


class ViewArgumentsTests(TestCase):
    """Unit tests for battodo.cli.program._view_arguments."""

    def test_defaults(t) -> None:
        parser = _view_arguments()

        ret = parser.parse_args([])

        t.assertEqual(vars(ret), {'show_all': False, 'battodo.view.top': None})

    @patch(f'{SRC}.item_count', autospec=True)
    def test_every_argument(t, item_count: MagicMock) -> None:
        parser = _view_arguments()

        ret = parser.parse_args(split('--all --top 2'))

        t.assertEqual(vars(ret), {'show_all': True, 'battodo.view.top': '2'})
        item_count.assert_called_once_with('2')

    def test_add_help(t) -> None:
        """argparse refuses a parent that has its own `--help`."""
        ret = _view_arguments()
        t.assertIs(ret.add_help, False)


@patch(f'{SRC}.item_count', autospec=True)
class CheckedCountTests(TestCase):
    """Unit tests for battodo.cli.program._checked_count."""

    def test_count(t, item_count: MagicMock) -> None:
        ret = _checked_count('2')

        t.assertEqual(ret, '2')
        item_count.assert_called_once_with('2')

    def test_no_count(t, item_count: MagicMock) -> None:
        item_count.side_effect = ValueError('a refusal')

        with t.assertRaises(ArgumentTypeError) as caught:
            _checked_count('five')

        t.assertEqual(str(caught.exception), 'a refusal')


class CompletedArgumentsTests(TestCase):
    """Unit tests for battodo.cli.program._completed_arguments."""

    def test_period(t) -> None:
        cases = {
            'the default': ([], 'week'),
            'today': (['today'], 'today'),
            'week': (['week'], 'week'),
            'month': (['month'], 'month'),
        }

        for name, (argv, expected) in cases.items():
            with t.subTest(name):
                parser = _completed_arguments()
                ret = parser.parse_args(argv)
                t.assertEqual(vars(ret), {'period': expected})

    def test_add_help(t) -> None:
        """argparse refuses a parent that has its own `--help`."""
        ret = _completed_arguments()
        t.assertIs(ret.add_help, False)


class ConfigCommandTests(TestCase):
    """Unit tests for battodo.cli.program._ConfigCommand."""

    @patch(f'{SRC}.SourceReceiptView', autospec=True)
    def test_output(t, SourceReceiptView: MagicMock) -> None:
        function = Mock(spec=[])
        command = _ConfigCommand('a-command', function)

        ret = command.output(sentinel.conf, {})

        t.assertIs(ret, SourceReceiptView.return_value.text)
        function.assert_called_once_with(sentinel.conf)
        SourceReceiptView.assert_called_once_with(function.return_value)


class ClocklessCommandTests(TestCase):
    """Unit tests for battodo.cli.program._ClocklessCommand."""

    def test_output(t) -> None:
        function = Mock(spec=[])
        command = _ClocklessCommand('a-command', function)

        ret = command.output(sentinel.conf, {})

        t.assertIs(ret, function.return_value)
        function.assert_called_once_with()
