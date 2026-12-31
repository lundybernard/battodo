"""Tests of the program, with no terminal behind it."""

from math import inf
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import Mock, PropertyMock, patch

from battodo.tui.app import QUIET, TodoApp
from battodo.tui.history_pane import HistoryPane
from battodo.tui.line_pane import HomePane, ListPane
from battodo.tui.pane_screen import PaneScreen
from battodo.tui.session import Session
from battodo.tui.task_pane import TaskPane

from .apps import todo_app
from .closes import unchanged


class TodoAppTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.app.TodoApp."""

    async def test_header(t) -> None:
        for label, source, shown in (
            ('a path', '/the/lists', '/the/lists'),
            ('a path that reads as markup', '/[b]/[/x]', '/[b]/[/x]'),
            ('a path with an escape', '/\x1b[2Jlists', '/\ufffd[2Jlists'),
            ('a path with a line feed', '/a\nb/lists', '/a\ufffdb/lists'),
            ('a path past the edge', '/' + 'x' * 99, '/' + 'x' * 68 + '…'),
        ):
            with t.subTest(label):
                app = todo_app(t, source)

                async with app.run_test():
                    ret = app.screen.query_one('#title').render_line(0)

                t.assertEqual(ret.text.strip(), f'battodo — {shown}')

    async def test_quit(t) -> None:
        for key in ('ctrl+q', 'ctrl+c'):
            with t.subTest(key):
                app = todo_app(t, '/the/lists')

                async with app.run_test() as pilot:
                    before = app.return_code
                    await pilot.press(key)
                    ret = app.return_code

                t.assertEqual((before, ret), (None, 0))

    async def test_no_command_palette(t) -> None:
        app = todo_app(t, '/the/lists')

        async with app.run_test() as pilot:
            await pilot.press('ctrl+p')
            await unchanged(pilot)
            ret = len(app.screen_stack)

        t.assertEqual(ret, 1)


SRC = 'battodo.tui.app'


class TodoAppMemberTests(TestCase):
    """Unit tests for battodo.tui.app.TodoApp."""

    @patch(f'{SRC}.monotonic', autospec=True, return_value=8.0)
    @patch(f'{SRC}.PaneScreen.refuse_keys', autospec=True)
    @patch(f'{SRC}.TodoApp._top', new_callable=PropertyMock)
    def test__refuse_keys(t, top: Mock, refuse_keys: Mock, _: Mock) -> None:
        session = Mock(spec=Session)
        for label, pane, expected in (
            ('a history takes no key for a write', HistoryPane, (-inf, 0)),
            ('a task starts the pause', TaskPane, (8.0 + QUIET, 1)),
            ('a list starts the pause', ListPane, (8.0 + QUIET, 1)),
            ('the home page starts it', HomePane, (8.0 + QUIET, 1)),
        ):
            with t.subTest(label):
                refuse_keys.reset_mock()
                app = TodoApp(session)
                holder = Mock(spec=pane, asks=pane.asks)
                top.return_value = PaneScreen(session, holder)

                app._refuse_keys()

                ret = (app._quiet_until, refuse_keys.call_count)
                t.assertEqual(ret, expected)
