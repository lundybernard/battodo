from argparse import Namespace
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, Mock, call, patch, sentinel

from ..main import (
    BATCLI,
    ArgumentParser,
    NestedMoveError,
    OpenTaskError,
    RepeatingSubtaskError,
    UninitializedError,
    _command_inputs,
    _error_text,
    _set_log_level,
    argparser,
)

SRC = 'battodo.cli.main'
OUTPUT = 'battodo.cli.command.Command.output'


class BATCLITests(TestCase):
    """Unit tests for battodo.cli.main.BATCLI."""

    def setUp(t):
        # The entry point sets a level on the real logger. Patched, so
        # a run leaves the level of the test process alone.
        patches = {
            'exit': f'{SRC}.sys.exit',
            'get_config': f'{SRC}.get_config',
            'log': f'{SRC}.log',
        }
        for name, target in patches.items():
            patcher = patch(target, autospec=True)
            setattr(t, name, patcher.start())
            t.addCleanup(patcher.stop)

    @patch(OUTPUT, autospec=True)
    @patch(f'{SRC}._set_log_level', autospec=True)
    def test_set_log_level(t, set_log_level, output):
        args = [
            '--debug',
            'view',
        ]

        with redirect_stdout(StringIO()):
            BATCLI(args)

        set_log_level.assert_called_with(t.get_config.return_value)
        t.exit.assert_called_with(0)

    @patch(OUTPUT, autospec=True)
    @patch(f'{SRC}._set_log_level', autospec=True)
    def test_log_level_error(t, set_log_level, output):
        """a bad log level reports on stderr and leaves stdout clean"""
        msg = (
            "unknown log level 'bogus'; "
            'choose one of CRITICAL, FATAL, ERROR, WARN, WARNING, INFO, '
            'DEBUG, NOTSET'
        )
        set_log_level.side_effect = ValueError(msg)
        out, err = StringIO(), StringIO()

        with redirect_stdout(out), redirect_stderr(err):
            BATCLI(['view'])

        with t.subTest('the message goes to stderr'):
            t.assertEqual(err.getvalue(), f'{msg}\n')

        with t.subTest('stdout stays parseable for a consumer'):
            t.assertEqual(out.getvalue(), '')

        with t.subTest('the command does not run'):
            output.assert_not_called()

        with t.subTest('the exit code is non-zero'):
            t.assertEqual(t.exit.call_args_list[0], call(1))

    def test_missing_command(t):
        """prints help if no arguments are given"""
        parser = argparser()
        parser.print_help = Mock(wraps=parser.print_help)

        with (
            patch(f'{SRC}.argparser', autospec=True, return_value=parser),
            redirect_stdout(StringIO()),
        ):
            BATCLI([])

        parser.print_help.assert_called_with()

    def test_command_error(t):
        """a failing command reports on stderr and leaves stdout clean"""

        args = argparser().parse_args([])
        args.command = Mock(spec=['output'])
        error = Exception('boom')
        args.command.output.side_effect = error
        parser = Mock(ArgumentParser)
        parser.parse_args.return_value = args
        out, err = StringIO(), StringIO()

        with (
            patch(f'{SRC}.argparser', autospec=True, return_value=parser),
            patch(
                f'{SRC}._error_text',
                autospec=True,
                return_value='the text of the error',
            ) as error_text,
            redirect_stdout(out),
            redirect_stderr(err),
        ):
            BATCLI([])

        with t.subTest('the message goes to stderr'):
            error_text.assert_called_once_with(error)
            t.assertEqual(err.getvalue(), 'the text of the error\n')

        with t.subTest('stdout stays parseable for a consumer'):
            t.assertEqual(out.getvalue(), '')

        with t.subTest('a runtime failure is not a usage error'):
            parser.print_help.assert_not_called()

        with t.subTest('the exit code is non-zero'):
            t.assertEqual(t.exit.call_args_list[0], call(1))

    @patch(f'{SRC}._command_inputs', autospec=True)
    @patch(f'{SRC}.argparser', autospec=True)
    def test_command(t, argparser, command_inputs):
        """the command gets its inputs, and stdout gets its output"""
        args = SimpleNamespace(
            command=Mock(spec=['output']), config_file=None, config_env=None
        )
        args.command.output.return_value = 'the output'
        argparser.return_value.parse_args.return_value = args
        out = StringIO()

        with redirect_stdout(out):
            BATCLI(['a-command'])

        argparser.return_value.parse_args.assert_called_once_with(
            ['a-command']
        )
        t.get_config.assert_called_once_with(
            cli_args=args, config_file_name=None, config_env=None
        )
        command_inputs.assert_called_once_with(args)
        args.command.output.assert_called_once_with(
            t.get_config.return_value, command_inputs.return_value
        )
        t.assertEqual(out.getvalue(), 'the output\n')
        t.exit.assert_called_once_with(0)

    def test_config_arguments_reach_the_configuration(t):
        """The two global options are the ones only BATCLI can forward."""
        with (
            patch(OUTPUT, autospec=True),
            redirect_stdout(StringIO()),
        ):
            BATCLI(['-c', 'other.toml', '-e', 'prod', 'view'])

        kwargs = t.get_config.call_args[1]
        t.assertEqual(kwargs['config_file_name'], 'other.toml')
        t.assertEqual(kwargs['config_env'], 'prod')


class ArgparserTests(TestCase):
    """Unit tests for battodo.cli.main.argparser."""

    @patch(f'{SRC}.one_line', autospec=True, side_effect='shown {}'.format)
    def test_usage_error(t, one_line: MagicMock) -> None:
        for name, args in {
            'of the program': ['--unknown'],
            'of a command': ['completed', '--unknown'],
        }.items():
            with t.subTest(name):
                parser = argparser()
                err = StringIO()

                with redirect_stderr(err), t.assertRaises(SystemExit) as code:
                    parser.parse_args(args)

                t.assertEqual(code.exception.code, 2)
                t.assertIn(
                    'error: shown unrecognized arguments: --unknown\n',
                    err.getvalue(),
                )


@patch(f'{SRC}.log', autospec=True)
class SetLogLevelTests(TestCase):
    """Unit tests for battodo.cli.main._set_log_level."""

    def test_level(t, log):
        conf = SimpleNamespace(loglevel=sentinel.loglevel)
        _set_log_level(conf)
        log.setLevel.assert_called_once_with(sentinel.loglevel)

    def test_unknown_level(t, log):
        log.setLevel.side_effect = ValueError("Unknown level: 'bogus'")
        conf = SimpleNamespace(loglevel='bogus')

        with t.assertRaises(ValueError) as raised:
            _set_log_level(conf)

        expected = (
            "unknown log level 'bogus'; "
            'choose one of CRITICAL, FATAL, ERROR, WARN, WARNING, INFO, '
            'DEBUG, NOTSET'
        )
        t.assertEqual(str(raised.exception), expected)


class CommandInputsTests(TestCase):
    """Unit tests for battodo.cli.main._command_inputs."""

    def test_names(t) -> None:
        args = Namespace(
            command=sentinel.command,
            config_file='a file',
            config_env='an environment',
            an_input='a value',
            an_absent_input=None,
            **{'battodo.an_option': 'an option'},
        )

        ret = _command_inputs(args)

        t.assertEqual(ret, {'an_input': 'a value', 'an_absent_input': None})


class ErrorTextTests(TestCase):
    """Unit tests for battodo.cli.main._error_text."""

    def test_refusals(t) -> None:
        cases: dict[type[Exception], tuple[tuple[object, ...], str]] = {
            UninitializedError: (
                (Path('/a-directory'),),
                (
                    "'/a-directory' is not a btodo source: run btodo init, or "
                    'correct source_dir'
                ),
            ),
            RepeatingSubtaskError: (
                ('A task', "'A step' [ID:st01aa]", 'st01aa'),
                (
                    "'A task' has a repeating subtask, 'A step' [ID:st01aa]: "
                    'remove its repeat first with task st01aa update --repeat '
                    'None'
                ),
            ),
            NestedMoveError: (
                ('A step',),
                (
                    "'A step' is a subtask: --list moves a top-level task, "
                    'and its subtasks with it'
                ),
            ),
            OpenTaskError: (
                ('a selector',),
                (
                    "'a selector' names an open task: --with-subtasks reopens "
                    'a closed task and its subtasks'
                ),
            ),
        }
        for refusal, (values, expected) in cases.items():
            with t.subTest(refusal.__name__):
                error = refusal(*values)

                ret = _error_text(error)

                t.assertEqual(ret, expected)

    @patch(f'{SRC}.shown_lines', autospec=True)
    def test_other_error(t, shown_lines: MagicMock) -> None:
        error = Exception('a reason:\na choice')

        ret = _error_text(error)

        shown_lines.assert_called_once_with(['a reason:', 'a choice'])
        t.assertEqual(ret, shown_lines.return_value)
