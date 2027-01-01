from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from os import environ
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch

from ..run import main

SRC = 'battodo.tui.run'
APP = 'battodo.tui.app'
KEYS = 'battodo.tui.key_table.TABLE'
HELP_KEY = Mock(spec=['names'], names=('slash',))
# argparse reads the width from COLUMNS, and it colors the help on a host
# that forces color.
TERMINAL = {'COLUMNS': '80', 'PYTHON_COLORS': '0'}
HELP = """\
usage: btodo-tui [-h]

btodo-tui shows the lists in a terminal UI, and adds, changes and closes tasks.

options:
  -h, --help  show this help message and exit

BATTODO_SOURCE_DIR names the directory the lists are read from. Without it,
source_dir in the config file names the directory, and the default is ~/todo.
BATTODO_CONFIG_FILE names the config file. Without it, ./battodo.toml and then
the XDG user config file are searched.

In the UI, press / to show the keys of the page.
"""


class MainTests(TestCase):
    """Unit tests for battodo.tui.run.main."""

    Session: MagicMock
    get_config: MagicMock
    one_line: MagicMock

    def setUp(t) -> None:
        for target in ('Session', 'get_config', 'one_line'):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        # The unit suite runs without Textual, so a double takes the place
        # of the module that imports it.
        t.app = Mock(spec=['TodoApp'])
        t.app.TodoApp.return_value = Mock(
            spec=['run', 'return_code'], return_code=3
        )
        t.enterContext(patch.dict('sys.modules', {APP: t.app}))
        t.enterContext(patch('sys.argv', ['btodo-tui']))

    def test_start(t) -> None:
        with t.assertRaises(SystemExit) as caught:
            main()

        t.get_config.assert_called_once_with()
        t.Session.assert_called_once_with(t.get_config.return_value)
        t.app.TodoApp.assert_called_once_with(t.Session.return_value)
        t.app.TodoApp.return_value.run.assert_called_once_with()
        t.assertEqual(caught.exception.code, 3)

    @patch.dict('sys.modules', {APP: None})
    def test_no_textual(t) -> None:
        with t.assertRaises(SystemExit) as caught:
            main()

        t.assertEqual(
            caught.exception.code,
            'btodo-tui: import of battodo.tui.app halted; None in '
            'sys.modules; start it from a clone (README.md, "Terminal UI"): '
            'pixi run --locked --environment tui btodo-tui',
        )

    def test_configuration_error(t) -> None:
        t.app.TodoApp.side_effect = Exception('why')

        with t.assertRaises(SystemExit) as caught:
            main()

        t.one_line.assert_called_once_with('btodo-tui: why')
        t.assertEqual(caught.exception.code, t.one_line.return_value)

    @patch.dict(environ, TERMINAL)
    @patch.dict('sys.modules', {APP: None})
    @patch.dict(KEYS, {'help': HELP_KEY})
    def test_help(t) -> None:
        t.one_line.side_effect = str
        for option in ('--help', '-h'):
            out = StringIO()
            with t.subTest(option), patch('sys.argv', ['argv0', option]):
                with redirect_stdout(out), t.assertRaises(SystemExit) as code:
                    main()

                t.assertEqual(code.exception.code, 0)
                t.assertEqual(out.getvalue(), HELP)

        t.get_config.assert_not_called()

    @patch.dict(environ, TERMINAL)
    def test_usage_error(t) -> None:
        t.one_line.side_effect = 'shown {}'.format
        for label, argument in (
            ('an unknown option', '--nope'),
            ('a positional argument', 'chores'),
        ):
            err = StringIO()
            with t.subTest(label), patch('sys.argv', ['argv0', argument]):
                with redirect_stderr(err), t.assertRaises(SystemExit) as code:
                    main()

                t.assertEqual(code.exception.code, 2)
                t.assertEqual(
                    err.getvalue(),
                    'usage: btodo-tui [-h]\n'
                    'btodo-tui: error: unrecognized arguments: '
                    f'shown {argument}\n',
                )

        t.app.TodoApp.assert_not_called()
