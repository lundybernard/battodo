"""End-to-end tests of the command, with no terminal behind it."""

from unittest import TestCase
from unittest.mock import MagicMock, patch

from battodo.tui.app import TodoApp
from battodo.tui.run import main
from tests.environment import SOURCE_VAR, isolate_environ
from tests.sources import empty_dir

RENAME = (
    'view.source_dir is now source_dir, and BATTODO_VIEW_SOURCE_DIR '
    'is now BATTODO_SOURCE_DIR: rename it'
)
NO_ENVIRONMENT = 'names no environment: set default_env in its table [batconf]'


@patch.object(TodoApp, 'run', autospec=True)
class MainTests(TestCase):
    """End-to-end tests for battodo.tui.run.main."""

    def setUp(t) -> None:
        t.directory = empty_dir(t)
        t.config_home = {'XDG_CONFIG_HOME': str(t.directory)}

    def test_start(t, run: MagicMock) -> None:
        values = t.config_home | {SOURCE_VAR: '/the/lists'}
        t.enterContext(isolate_environ(values))
        for label, code in (('a normal end', 0), ('a crash', 1)):
            with t.subTest(label):
                run.reset_mock()
                run.side_effect = lambda app, code=code: app.exit(
                    return_code=code
                )

                with t.assertRaises(SystemExit) as caught:
                    main()

                app = run.call_args.args[0]
                t.assertEqual(app.sub_title, '/the/lists')
                t.assertEqual(caught.exception.code, code)

    def test_empty_config_file(t, run: MagicMock) -> None:
        empty = t.directory / 'empty.toml'
        empty.touch()
        values = {'HOME': str(t.directory), 'BATTODO_CONFIG_FILE': str(empty)}
        t.enterContext(isolate_environ(t.config_home | values))
        default = t.directory.resolve() / 'todo'
        run.side_effect = lambda app: app.exit(return_code=0)

        with t.assertRaises(SystemExit) as caught:
            main()

        t.assertEqual(caught.exception.code, 0)
        app = run.call_args.args[0]
        t.assertEqual(app.sub_title, str(default))

    def test_configuration_error(t, _run: MagicMock) -> None:
        no_table = t.directory / 'no-table.toml'
        no_table.write_text('[no-batconf-table]\n')
        unsafe = t.directory / 'unsafe.toml'
        unsafe.write_text('[batconf]\ndefault_env = "a\\u001b[2J\\nb"\n')
        shown = 'Config Environment "a\ufffd[2J\ufffdb"'
        for label, name, value, text in (
            (
                'the old name of the source',
                'BATTODO_VIEW_SOURCE_DIR',
                '/the/lists',
                RENAME,
            ),
            (
                'a config file that names no environment',
                'BATTODO_CONFIG_FILE',
                str(no_table),
                f"'{no_table}' {NO_ENVIRONMENT}",
            ),
            (
                'an environment name with control characters',
                'BATTODO_CONFIG_FILE',
                str(unsafe),
                f'{shown} not found in {unsafe}',
            ),
        ):
            values = t.config_home | {name: value}
            with t.subTest(label), isolate_environ(values):
                with t.assertRaises(SystemExit) as caught:
                    main()

                t.assertEqual(caught.exception.code, f'btodo-tui: {text}')

    @patch.dict('sys.modules', {'battodo.tui.app': None})
    def test_no_textual(t, _run: MagicMock) -> None:
        with t.assertRaises(SystemExit) as caught:
            main()

        t.assertEqual(
            caught.exception.code,
            'btodo-tui: import of battodo.tui.app halted; None in '
            'sys.modules; start it from a clone (README.md, "Terminal UI"): '
            'pixi run --locked --environment tui btodo-tui',
        )
