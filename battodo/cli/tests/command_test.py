from argparse import ArgumentParser, Namespace
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import MagicMock, Mock, call, patch, sentinel

from ..command import Command, Noun, register

SRC = 'battodo.cli.command'


class RegisterTests(TestCase):
    """Unit tests for battodo.cli.command.register."""

    def setUp(t) -> None:
        messages = {
            'cli.commands.title': 'a title',
            'cli.commands.description': 'the commands',
            'cli.commands.metavar': '<a command>',
            'a-noun.a-command.help': 'a help line',
        }
        t.enterContext(patch.dict(f'{SRC}.MESSAGES', messages))
        own = ArgumentParser(add_help=False, description='a description')
        own.add_argument('--option')
        t.command = Mock(spec=['name', 'parser', 'attach'], parser=own)
        t.command.name = 'a-noun.a-command'
        t.command.attach.side_effect = lambda parser: parser.set_defaults(
            attached=True
        )
        t.program = ArgumentParser(prog='a-program')

    def test_parsed_line(t) -> None:
        register(t.program, [t.command])

        ret = t.program.parse_args(['a-command', '--option', 'a value'])

        t.assertEqual(ret, Namespace(attached=True, option='a value'))

    def test_program_help(t) -> None:
        register(t.program, [t.command])

        ret = t.program.format_help()

        t.assertIn('a title:\n  the commands\n\n  <a command>\n', ret)
        t.assertRegex(ret, r'a-command +a help line')

    def test_command_help(t) -> None:
        register(t.program, [t.command])
        out = StringIO()

        with redirect_stdout(out), t.assertRaises(SystemExit) as caught:
            t.program.parse_args(['a-command', '--help'])

        t.assertEqual(caught.exception.code, 0)
        t.assertIn('a description', out.getvalue())

    def test_required(t) -> None:
        with t.subTest('by default, a line needs no command'):
            register(t.program, [t.command])

            ret = t.program.parse_args([])

            t.assertEqual(ret, Namespace())

        with t.subTest('a line with no command is a usage error'):
            t.command.reset_mock()
            program = ArgumentParser(prog='a-program')
            register(program, [t.command], required=True)
            err = StringIO()

            with redirect_stderr(err), t.assertRaises(SystemExit) as caught:
                program.parse_args([])

            t.assertEqual(caught.exception.code, 2)
            t.assertIn(
                'the following arguments are required: <a command>',
                err.getvalue(),
            )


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

    def test_attach(t) -> None:
        parser = ArgumentParser()

        t.command.attach(parser)

        ret = parser.parse_args([])
        t.assertEqual(ret, Namespace(command=t.command))

    @patch(f'{SRC}.Command._warn_lists', autospec=True)
    @patch(f'{SRC}.Command._warn', autospec=True)
    @patch(f'{SRC}.current_time', autospec=True)
    def test_output(
        t,
        current_time: MagicMock,
        _warn: MagicMock,
        _warn_lists: MagicMock,
    ) -> None:
        ret = t.command.output(sentinel.conf, {'an_input': 'a value'})

        t.assertIs(ret, t.function.return_value)
        t.function.assert_called_once_with(
            sentinel.conf, current_time.return_value, an_input='a value'
        )
        current_time.assert_called_once_with(sentinel.conf)
        _warn.assert_called_once_with(t.command, sentinel.conf)
        _warn_lists.assert_called_once_with(t.command, sentinel.conf)

    @patch(f'{SRC}.get_list_warnings', autospec=True)
    def test__warn_lists(t, get_list_warnings: MagicMock) -> None:
        get_list_warnings.return_value = ['a warning', 'another warning']
        lines = 'a warning\nanother warning\n'
        cases = {
            'a command that reads no list: silent': ('task.history', [], ''),
            'a view asks for the journal warning too': (
                'view',
                [call(sentinel.conf, with_journal=True)],
                lines,
            ),
            'a write does not, because `_warn` prints it': (
                'task.add',
                [call(sentinel.conf, with_journal=False)],
                lines,
            ),
        }
        for name, (command, calls, expected) in cases.items():
            with t.subTest(name):
                get_list_warnings.reset_mock()
                t.command.name = command
                err = StringIO()

                with redirect_stderr(err):
                    t.command._warn_lists(sentinel.conf)

                t.assertEqual(err.getvalue(), expected)
                t.assertEqual(get_list_warnings.mock_calls, calls)

    @patch(f'{SRC}.get_journal_warning', autospec=True)
    def test__warn(t, get_journal_warning: MagicMock) -> None:
        read = [call(sentinel.conf)]
        cases = {
            'a command that reads no journal: silent': (
                'a-command',
                'a warning',
                [],
                '',
            ),
            'a whole journal: silent': ('task.history', None, read, ''),
            'a warning goes to stderr': (
                'task.history',
                'a warning',
                read,
                'a warning\n',
            ),
        }
        for name, (command, warning, calls, expected) in cases.items():
            with t.subTest(name):
                get_journal_warning.reset_mock()
                get_journal_warning.return_value = warning
                t.command.name = command
                err = StringIO()

                with redirect_stderr(err):
                    t.command._warn(sentinel.conf)

                t.assertEqual(err.getvalue(), expected)
                t.assertEqual(get_journal_warning.mock_calls, calls)


class NounTests(TestCase):
    """Unit tests for battodo.cli.command.Noun."""

    def setUp(t) -> None:
        t.enterContext(
            patch.dict(
                f'{SRC}.MESSAGES', {'a-noun.description': 'a description'}
            )
        )
        argument = ArgumentParser(add_help=False)
        argument.add_argument('argument')
        t.noun = Noun('a-noun', argument, sentinel.command, sentinel.another)

    def test_parser(t) -> None:
        parser = t.noun.parser

        ret = parser.parse_args(['a value'])

        t.assertEqual(ret, Namespace(argument='a value'))
        t.assertEqual(parser.description, 'a description')
        # argparse refuses a parent that has its own `--help`.
        t.assertIs(parser.add_help, False)

    @patch(f'{SRC}.register', autospec=True)
    def test_attach(t, register: MagicMock) -> None:
        t.noun.attach(sentinel.parser)

        register.assert_called_once_with(
            sentinel.parser,
            (sentinel.command, sentinel.another),
            required=True,
        )
