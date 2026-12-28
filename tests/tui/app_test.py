"""End-to-end tests of the program, with no terminal behind it."""

from unittest import IsolatedAsyncioTestCase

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
