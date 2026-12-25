from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch

from ..run import main

SRC = 'battodo.tui.run'
APP = 'battodo.tui.app'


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
