from argparse import ArgumentParser, Namespace
from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch, sentinel

from ..command import Command, register

SRC = 'battodo.cli.command'


class RegisterTests(TestCase):
    """Unit tests for battodo.cli.command.register."""

    def setUp(t) -> None:
        messages = {
            'cli.commands.title': 'a title',
            'cli.commands.description': 'the commands',
            'a-command.help': 'a help line',
        }
        t.enterContext(patch.dict(f'{SRC}.MESSAGES', messages))
        own = ArgumentParser(add_help=False, description='a description')
        own.add_argument('--option')
        t.command = Mock(spec=['name', 'parser'], parser=own)
        t.command.name = 'a-command'
        t.program = ArgumentParser()

    def test_parsed_line(t) -> None:
        register(t.program, [t.command])

        ret = t.program.parse_args(['a-command', '--option', 'a value'])

        t.assertEqual(ret, Namespace(command=t.command, option='a value'))

    def test_program_help(t) -> None:
        register(t.program, [t.command])

        ret = t.program.format_help()

        t.assertIn('a title:\n  the commands\n', ret)
        t.assertRegex(ret, r'a-command +a help line')

    def test_command_help(t) -> None:
        register(t.program, [t.command])
        out = StringIO()

        with redirect_stdout(out), t.assertRaises(SystemExit):
            t.program.parse_args(['a-command', '--help'])

        t.assertIn('a description', out.getvalue())


class CommandTests(TestCase):
    """Unit tests for battodo.cli.command.Command."""

    def setUp(t) -> None:
        t.enterContext(
            patch.dict(
                f'{SRC}.MESSAGES', {'a-command.description': 'a description'}
            )
        )
        t.function = Mock(spec=[])
        first = ArgumentParser(add_help=False)
        first.add_argument('first')
        second = ArgumentParser(add_help=False)
        second.add_argument('second')
        t.command = Command('a-command', t.function, first, second)

    def test_parser(t) -> None:
        parser = t.command.parser

        ret = parser.parse_args(['a value', 'another'])

        t.assertEqual(ret, Namespace(first='a value', second='another'))
        t.assertEqual(parser.description, 'a description')
        # argparse refuses a parent that has its own `--help`.
        t.assertIs(parser.add_help, False)

    @patch(f'{SRC}.current_time', autospec=True)
    def test_output(t, current_time: MagicMock) -> None:
        ret = t.command.output(sentinel.conf, {'an_input': 'a value'})

        t.assertIs(ret, t.function.return_value)
        t.function.assert_called_once_with(
            sentinel.conf, current_time.return_value, an_input='a value'
        )
        current_time.assert_called_once_with(sentinel.conf)
