"""End-to-end tests of the screens, with no terminal behind them."""

from unittest import IsolatedAsyncioTestCase, TestCase

from battodo.conf import get_config
from battodo.tui.app import TodoApp
from battodo.tui.session import Session
from tests.environment import SOURCE_VAR, isolate_environ
from tests.sources import empty_dir


class TodoAppTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.app.TodoApp."""

    async def test_header(t) -> None:
        for label, source, shown in (
            ('a path', '/the/lists', '/the/lists'),
            ('a path that reads as markup', '/[b]/[/x]', '/[b]/[/x]'),
            ('a path with an escape', '/\x1b[2Jlists', '/\ufffd[2Jlists'),
            ('a path with a line feed', '/a\nb/lists', '/a\ufffdb/lists'),
        ):
            with t.subTest(label):
                app = todo_app(t, source)

                async with app.run_test():
                    ret = app.query_one('HeaderTitle').render_line(0)

                t.assertEqual(ret.text.strip(), f'battodo — {shown}')

    async def test_quit(t) -> None:
        for key in ('q', 'ctrl+c'):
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
            ret = len(app.screen_stack)

        t.assertEqual(ret, 1)


def todo_app(t: TestCase, source: str) -> TodoApp:
    """The application on the source directory `source`."""
    config_home = str(empty_dir(t))
    values = {'XDG_CONFIG_HOME': config_home, SOURCE_VAR: source}
    t.enterContext(isolate_environ(values))
    conf = get_config()
    return TodoApp(Session(conf))
