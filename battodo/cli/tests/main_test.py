from argparse import Namespace, _HelpAction, _SubParsersAction
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, call, patch, sentinel

from ..main import (
    BATCLI,
    MESSAGES,
    ArgumentParser,
    _command_inputs,
    _set_log_level,
    argparser,
)

SRC = 'battodo.cli.main'
OUTPUT = 'battodo.cli.command.Command.output'


def subparsers(parser, line='btodo'):
    """Every parser reachable from `parser`, keyed by the words before it."""
    found = {line: parser}
    for action in parser._actions:
        if isinstance(action, _SubParsersAction):
            for word, child in action.choices.items():
                found.update(subparsers(child, f'{line} {word}'))
    return found


def documented(parser):
    """Each string one parser must show, labelled with what shows it.

    `-h` is argparse's own, and a subparsers action carries no help of
    its own -- the text for each subcommand lives on the pseudo-action
    standing in for it.
    """
    yield 'description', parser.description
    for action in parser._actions:
        if isinstance(action, _HelpAction):
            continue
        if isinstance(action, _SubParsersAction):
            for choice in action._choices_actions:
                yield f'{choice.dest} command', choice.help
            continue
        yield action.dest, action.help
        if not action.option_strings:
            # A positional shows its metavar, or its dest -- and the
            # dest is a dotted config path, not something to read.
            yield f'{action.dest} metavar', action.metavar


def displayed(parser):
    """Every user-facing string one parser holds, `None`s included."""
    yield parser.usage
    group = parser._subparsers
    if group is not None:
        yield group.title
        yield group.description
        yield from (action.metavar for action in group._group_actions)
    for _, text in documented(parser):
        yield text


def usage_error(t, argv):
    """The exit code and the stderr of a line that `t.parser` refuses."""
    stderr = StringIO()

    with redirect_stderr(stderr), t.assertRaises(SystemExit) as caught:
        t.parser.parse_args(argv)

    return caught.exception.code, stderr.getvalue()


class MessageCatalogTests(TestCase):
    """Unit tests for battodo.cli.main.MESSAGES.

    Every string the CLI displays is an entry in the catalog.

    Held apart from the parser so the wording can be translated, and so
    a display string is never mistaken for behaviour: the catalog is
    data, and only the lookups that reach into it are logic.
    """

    def setUp(t):
        t.parsers = subparsers(argparser())

    def test_every_screen_is_documented(t):
        for name, parser in t.parsers.items():
            for label, text in documented(parser):
                with t.subTest(f'{name} {label}'):
                    t.assertIn(text, MESSAGES.values())

    def test_no_entry_goes_unused(t):
        shown = {
            text
            for parser in t.parsers.values()
            for text in displayed(parser)
            if text is not None
        }

        t.assertEqual(set(MESSAGES.values()) - shown, set())


class ArgparserTests(TestCase):
    """Unit tests for battodo.cli.main.argparser."""

    def setUp(t):
        t.parser = argparser()

    def test_view_format(t):
        with t.subTest('None when the flag is not given'):
            # The schema default answers, below the environment and the
            # config file.
            args = t.parser.parse_args(['view'])
            t.assertIsNone(getattr(args, 'battodo.format'))

        with t.subTest('json when given json'):
            args = t.parser.parse_args(['view', '--format', 'json'])
            t.assertEqual(getattr(args, 'battodo.format'), 'json')

        with t.subTest('text when given text'):
            args = t.parser.parse_args(['view', '--format', 'text'])
            t.assertEqual(getattr(args, 'battodo.format'), 'text')

        with t.subTest('exit code 2 and the error on stderr when given xml'):
            code, error = usage_error(t, ['view', '--format', 'xml'])

            t.assertEqual(code, 2)
            t.assertIn(
                "error: argument --format: invalid choice: 'xml'", error
            )

    def test_show_format(t):
        with t.subTest('None when the flag is not given'):
            args = t.parser.parse_args(['task', 'brush pile', 'show'])
            t.assertIsNone(getattr(args, 'battodo.format'))

        with t.subTest('json when given json'):
            args = t.parser.parse_args(
                ['task', 'brush pile', 'show', '--format', 'json']
            )
            t.assertEqual(getattr(args, 'battodo.format'), 'json')

        with t.subTest('exit code 2 and the error on stderr when given xml'):
            code, error = usage_error(
                t, ['task', 'brush pile', 'show', '--format', 'xml']
            )

            t.assertEqual(code, 2)
            t.assertIn(
                "error: argument --format: invalid choice: 'xml'", error
            )

    def test_completed_format(t):
        with t.subTest('None when the flag is not given'):
            args = t.parser.parse_args(['completed'])
            t.assertIsNone(getattr(args, 'battodo.format'))

        with t.subTest('json when given json'):
            args = t.parser.parse_args(['completed', '--format', 'json'])
            t.assertEqual(getattr(args, 'battodo.format'), 'json')

        with t.subTest('exit code 2 and the error on stderr when given xml'):
            code, error = usage_error(t, ['completed', '--format', 'xml'])

            t.assertEqual(code, 2)
            t.assertIn(
                "error: argument --format: invalid choice: 'xml'", error
            )

    def test_history_format(t):
        with t.subTest('None when the flag is not given'):
            args = t.parser.parse_args(['task', 'brush pile', 'history'])
            t.assertIsNone(getattr(args, 'battodo.format'))

        with t.subTest('json when given json'):
            args = t.parser.parse_args(
                ['task', 'brush pile', 'history', '--format', 'json']
            )
            t.assertEqual(getattr(args, 'battodo.format'), 'json')

        with t.subTest('exit code 2 and the error on stderr when given xml'):
            code, error = usage_error(
                t, ['task', 'brush pile', 'history', '--format', 'xml']
            )

            t.assertEqual(code, 2)
            t.assertIn(
                "error: argument --format: invalid choice: 'xml'", error
            )

    def test_top(t):
        with t.subTest('None when the flag is not given'):
            args = t.parser.parse_args(['view'])
            t.assertIsNone(getattr(args, 'battodo.view.top'))

        with t.subTest('the string as typed when the flag is given'):
            args = t.parser.parse_args(['view', '--top', '2'])
            t.assertEqual(getattr(args, 'battodo.view.top'), '2')

        count_error = 'the item count must be a whole number of 1 or more'
        for value in ('0', '-1', 'five'):
            with t.subTest(
                f'exit code 2 and the error on stderr when given {value}'
            ):
                stderr = StringIO()

                with (
                    redirect_stderr(stderr),
                    t.assertRaises(SystemExit) as caught,
                ):
                    t.parser.parse_args(['view', '--top', value])

                t.assertEqual(caught.exception.code, 2)
                t.assertIn(
                    f'error: argument --top: {count_error}: {value}',
                    stderr.getvalue(),
                )

    def test_view_all(t):
        with t.subTest('False when the flag is not given'):
            args = t.parser.parse_args(['view'])
            t.assertFalse(args.show_all)

        with t.subTest('True when the flag is given'):
            args = t.parser.parse_args(['view', '--all'])
            t.assertTrue(args.show_all)

    def test_every_subcommand_reaches_its_command(t):
        cases = [
            (['view'], 'view'),
            (['list', 'chores', 'add', 'Water it'], 'list.add'),
            (['task', 'brush pile', 'add', 'Rent a saw'], 'task.add'),
            (['task', 'brush pile', 'show'], 'task.show'),
            (['task', 'brush pile', 'update', '-p', '3'], 'task.update'),
            (['task', 'brush pile', 'done'], 'task.done'),
            (['task', 'brush pile', 'note', 'Too wet'], 'task.note'),
            (['task', 'brush pile', 'history'], 'task.history'),
            (['backfill'], 'backfill'),
            (['completed'], 'completed'),
            (['init'], 'init'),
            (['skill'], 'skill'),
        ]
        for argv, name in cases:
            with t.subTest(f'{name} when given {" ".join(argv)}'):
                args = t.parser.parse_args(argv)
                t.assertEqual(args.command.name, name)

    def test_verbosity(t):
        cases = {
            ('view',): None,
            ('-v', 'view'): 'INFO',
            ('--verbose', 'view'): 'INFO',
            ('--debug', 'view'): 'DEBUG',
        }

        for argv, expected in cases.items():
            with t.subTest(f'{expected} when given {" ".join(argv)}'):
                args = t.parser.parse_args(list(argv))
                t.assertEqual(getattr(args, 'battodo.loglevel'), expected)

    def test_add_priority_spellings(t):
        for flag in ('-p', '--priority'):
            with t.subTest(f'4 when given {flag} 4'):
                args = t.parser.parse_args(
                    ['list', 'chores', 'add', 'X', flag, '4']
                )
                t.assertEqual(args.priority, '4')

    def test_add_priority_help(t):
        ret = dict(documented(subparsers(t.parser)['btodo list add']))
        t.assertEqual(
            ret['priority'],
            'priority multiplier, 0 and up; absent reads as the neutral 1',
        )

    def test_selector(t):
        commands = ('show', 'update', 'done', 'note', 'history')
        for command in commands:
            with t.subTest(f'the selector as typed when given {command}'):
                args = t.parser.parse_args(['task', 'brush pile', command])
                t.assertEqual(args.selector, 'brush pile')

    def test_description(t):
        for argv in (
            ['list', 'chores', 'add', 'X'],
            ['task', 'brush pile', 'update'],
        ):
            with t.subTest(f'{argv[2]} holds None when the flag is not given'):
                args = t.parser.parse_args(argv)
                t.assertIsNone(args.description)

            with t.subTest(f'{argv[2]} holds the typed text when given one'):
                args = t.parser.parse_args([*argv, '--description', 'A\nB'])
                t.assertEqual(args.description, 'A\nB')

            with t.subTest(f'{argv[2]} holds an empty text when given one'):
                args = t.parser.parse_args([*argv, '--description', ''])
                t.assertEqual(args.description, '')

    def test_update_list(t):
        with t.subTest('None when not given'):
            args = t.parser.parse_args(['task', 'brush pile', 'update'])
            t.assertIsNone(args.list_name)

        with t.subTest('the name as typed when given'):
            args = t.parser.parse_args(
                ['task', 'brush pile', 'update', '--list', 'chores'],
            )
            t.assertEqual(args.list_name, 'chores')

    def test_update_repeat(t):
        with t.subTest('None when not given'):
            args = t.parser.parse_args(['task', 'brush pile', 'update'])
            t.assertIsNone(args.repeat)

        with t.subTest('the string None when given None'):
            args = t.parser.parse_args(
                ['task', 'brush pile', 'update', '--repeat', 'None'],
            )
            t.assertEqual(args.repeat, 'None')

    def test_update_with_subtasks(t):
        with t.subTest('False when not given'):
            args = t.parser.parse_args(['task', 'brush pile', 'update'])
            t.assertFalse(args.with_subtasks)

        with t.subTest('True when given'):
            args = t.parser.parse_args(
                ['task', 'brush pile', 'update', '--with-subtasks'],
            )
            t.assertTrue(args.with_subtasks)

    def test_done_date(t):
        with t.subTest('None when not given'):
            args = t.parser.parse_args(['task', 'brush pile', 'done'])
            t.assertIsNone(args.date)

        with t.subTest('the date as typed when given'):
            args = t.parser.parse_args(
                ['task', 'brush pile', 'done', '--date', '2026-08-15'],
            )
            t.assertEqual(args.date, '2026-08-15')

    def test_done_scratch(t):
        with t.subTest('False when not given'):
            args = t.parser.parse_args(['task', 'brush pile', 'done'])
            t.assertFalse(args.scratch)

        with t.subTest('True when given'):
            args = t.parser.parse_args(
                ['task', 'brush pile', 'done', '--scratch']
            )
            t.assertTrue(args.scratch)

    def test_attributes(t):
        for argv in [
            ['task', 'brush pile', 'done'],
            ['task', 'brush pile', 'update'],
            ['list', 'chores', 'add', 'Water it'],
        ]:
            with t.subTest(f'{argv[2]}: None when not given'):
                args = t.parser.parse_args(argv)
                t.assertEqual((args.attrs, args.note), (None, None))

            with t.subTest(f'{argv[2]}: both texts when both are given'):
                given = [*argv, '--attrs', 'cost=45.00', '--note', 'a note']
                args = t.parser.parse_args(given)
                t.assertEqual(
                    (args.attrs, args.note), ('cost=45.00', 'a note')
                )

    def test_note(t):
        with t.subTest('None when neither is given'):
            args = t.parser.parse_args(['task', 'brush pile', 'note'])
            t.assertEqual((args.text, args.attrs), (None, None))

        with t.subTest('the text and the attributes when both are given'):
            given = [
                'task',
                'brush pile',
                'note',
                'Too wet',
                '--attrs',
                'cost=0',
            ]
            args = t.parser.parse_args(given)
            t.assertEqual((args.text, args.attrs), ('Too wet', 'cost=0'))

        with t.subTest(
            'exit code 2 and the error on stderr when given --note'
        ):
            stderr = StringIO()

            with redirect_stderr(stderr), t.assertRaises(SystemExit) as caught:
                t.parser.parse_args(
                    ['task', 'brush pile', 'note', '--note', 'Wet']
                )

            t.assertEqual(caught.exception.code, 2)
            t.assertIn(
                'error: unrecognized arguments: --note',
                stderr.getvalue(),
            )

    def test_completed_period(t):
        with t.subTest('the week when none is named'):
            args = t.parser.parse_args(['completed'])
            t.assertEqual(args.period, 'week')

        for period in ('today', 'week', 'month'):
            with t.subTest(f'{period} when given {period}'):
                args = t.parser.parse_args(['completed', period])
                t.assertEqual(args.period, period)

        with t.subTest(
            'exit code 2 and the error on stderr when given fortnight'
        ):
            stderr = StringIO()

            with redirect_stderr(stderr), t.assertRaises(SystemExit) as caught:
                t.parser.parse_args(['completed', 'fortnight'])

            t.assertEqual(caught.exception.code, 2)
            t.assertIn(
                "error: argument period: invalid choice: 'fortnight'",
                stderr.getvalue(),
            )

    def test_config_selection(t):
        spellings = {
            'config_file': ('-c', '--conf', '--config_file'),
            'config_env': ('-e', '--env', '--config_environment'),
        }
        for dest, flags in spellings.items():
            for flag in flags:
                with t.subTest(f'chosen when given {flag}'):
                    args = t.parser.parse_args([flag, 'chosen', 'view'])
                    t.assertEqual(getattr(args, dest), 'chosen')

        with t.subTest('None for both when neither is given'):
            args = t.parser.parse_args(['view'])
            t.assertIsNone(args.config_file)
            t.assertIsNone(args.config_env)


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
        args.command.output.side_effect = Exception('boom')
        parser = Mock(ArgumentParser)
        parser.parse_args.return_value = args
        out, err = StringIO(), StringIO()

        with (
            patch(f'{SRC}.argparser', autospec=True, return_value=parser),
            redirect_stdout(out),
            redirect_stderr(err),
        ):
            BATCLI([])

        with t.subTest('the message goes to stderr'):
            t.assertEqual(err.getvalue(), 'boom\n')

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
