from datetime import date, datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, Mock, call, patch, sentinel
from zoneinfo import ZoneInfo

from ..run import (
    ArgumentTypeError,
    Refusal,
    argparser,
    directory,
    main,
    todo_app,
)

SRC = 'battodo.tui.run'
TZ = ZoneInfo('America/Los_Angeles')
MISSING = (
    'import of battodo.tui.app halted; None in sys.modules; '
    'the screens need Textual, an optional dependency of battodo'
)


class MainTests(TestCase):
    """Unit tests for battodo.tui.run.main."""

    DemoLists: MagicMock
    Session: MagicMock
    datetime: MagicMock
    displayable: MagicMock
    get_config: MagicMock
    time_zone: MagicMock
    todo_app: MagicMock

    def setUp(t) -> None:
        for target in (
            'DemoLists',
            'Session',
            'datetime',
            'displayable',
            'get_config',
            'time_zone',
            'todo_app',
        ):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        view = Mock(spec=['source_dir'], source_dir='~/the-lists')
        t.get_config.return_value = Mock(spec=['view'], view=view)
        t.time_zone.return_value = TZ
        t.displayable.side_effect = '<{}>'.format
        t.datetime.now.return_value = datetime(2026, 8, 5, 23, 0, tzinfo=TZ)

    def test_start(t) -> None:
        main(['the-lists', '--conf', 'the.toml', '--env', 'the-env'])

        kwargs = t.get_config.call_args.kwargs
        options = kwargs['cli_args']
        t.assertEqual(
            kwargs,
            {
                'cli_args': options,
                'config_file_name': 'the.toml',
                'config_env': 'the-env',
            },
        )
        t.assertEqual(getattr(options, 'battodo.view.source_dir'), 'the-lists')
        t.Session.assert_called_once_with(t.get_config.return_value)
        t.Session.return_value.ranking.assert_called_once_with(show_all=False)
        t.todo_app.assert_called_once_with(t.Session.return_value)
        t.todo_app.return_value.run.assert_called_once_with()
        t.DemoLists.assert_not_called()

    def test_demo(t) -> None:
        main(['the-lists', '--demo'])

        t.assertEqual(
            t.DemoLists.mock_calls,
            [
                call(Path('~/the-lists').expanduser(), date(2026, 8, 5)),
                call().write(),
            ],
        )
        t.time_zone.assert_called_once_with(t.get_config.return_value)
        t.datetime.now.assert_called_once_with(TZ)
        t.todo_app.return_value.run.assert_called_once_with()

    def test_refusals(t) -> None:
        run = t.todo_app.return_value.run
        for label, target, error in (
            ('no Textual', t.todo_app, ModuleNotFoundError('why')),
            (
                'a demo in an old directory',
                t.DemoLists,
                FileExistsError('why'),
            ),
            ('an unknown zone', t.time_zone, ValueError('why')),
            (
                'a directory with no list',
                t.Session.return_value.ranking,
                Refusal('why'),
            ),
            (
                'a configuration that does not read',
                t.get_config,
                FileNotFoundError('why'),
            ),
        ):
            with t.subTest(label):
                target.side_effect = error

                with t.assertRaises(SystemExit) as caught:
                    main(['the-lists', '--demo'])
                target.side_effect = None

                t.assertEqual(caught.exception.code, '<btodo-tui: why>')
                run.assert_not_called()


class ArgparserTests(TestCase):
    """Unit tests for battodo.tui.run.argparser."""

    def test_defaults(t) -> None:
        ret = vars(argparser().parse_args(['the-lists']))
        t.assertEqual(
            ret,
            {
                'battodo.view.source_dir': 'the-lists',
                'battodo.format': 'json',
                'config_file': None,
                'config_env': None,
                'demo': False,
            },
        )

    def test_help(t) -> None:
        parser = argparser()

        ret = [(part.metavar, part.help) for part in parser._actions[1:]]

        t.assertEqual(
            (parser.prog, parser.description),
            (
                'btodo-tui',
                'Work the todo lists of one directory on the screen.',
            ),
        )
        t.assertEqual(
            ret,
            [
                ('DIRECTORY', 'the directory that holds the lists'),
                (None, 'make DIRECTORY first, with demo lists in it'),
                ('FILE', 'the configuration file'),
                (
                    'NAME',
                    'the environment to read from the configuration file',
                ),
            ],
        )

    @patch('sys.stderr', autospec=True)
    def test_directory(t, stderr: MagicMock) -> None:
        for label, args in (('none', []), ('an empty one', [''])):
            with t.subTest(label):
                stderr.reset_mock()

                with t.assertRaises(SystemExit) as caught:
                    argparser().parse_args(args)

                t.assertEqual(caught.exception.code, 2)
                t.assertIn('DIRECTORY', str(stderr.write.mock_calls))


class DirectoryTests(TestCase):
    """Unit tests for battodo.tui.run.directory."""

    def test_name(t) -> None:
        ret = directory('the-lists')
        t.assertEqual(ret, 'the-lists')

    def test_empty(t) -> None:
        with t.assertRaises(ArgumentTypeError) as caught:
            directory(' ')

        t.assertEqual(str(caught.exception), 'the directory has no name')


class TodoAppTests(TestCase):
    """Unit tests for battodo.tui.run.todo_app."""

    def test_app(t) -> None:
        screens = Mock(spec=['TodoApp'])

        with patch.dict('sys.modules', {'battodo.tui.app': screens}):
            ret = todo_app(sentinel.session)

        t.assertIs(ret, screens.TodoApp.return_value)
        screens.TodoApp.assert_called_once_with(sentinel.session)

    @patch.dict('sys.modules', {'battodo.tui.app': None})
    def test_no_textual(t) -> None:
        with t.assertRaises(ModuleNotFoundError) as caught:
            todo_app(sentinel.session)

        t.assertEqual(str(caught.exception), MISSING)
