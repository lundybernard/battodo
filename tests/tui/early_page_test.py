"""End-to-end tests of a key that comes before a page has its widgets.

The page is the highest screen by then, and nothing has the focus.
"""

from asyncio import sleep
from unittest import IsolatedAsyncioTestCase

from textual.widget import Widget

from tests.pinned_keys import quick_tick
from tests.sources import source_dir, write

from .apps import todo_app
from .closes import after_real_keys, key_at, unchanged, until, written
from .command_line_test import HINT, state
from .outline_test import TASK, THREE

READ = 'The source is read again.'


class EarlyPageTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the keys of the history and of the help."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)

    async def test_key(t) -> None:
        # The count of the screens after the key, and what the last row of the
        # highest one says. The page is the third screen.
        for page, opens, key, expected in (
            ('history', 'i', 'q', (2, '')),
            ('history', 'i', 'question_mark', (4, '')),
            ('history', 'i', 'r', (3, READ)),
            ('history', 'i', 'colon', (3, HINT)),
            ('history', 'i', 'J', (3, '')),
            ('help', 'question_mark', 'q', (2, '')),
            ('help', 'question_mark', 'question_mark', (2, '')),
            ('help', 'question_mark', 'r', (3, '')),
            ('help', 'question_mark', 'colon', (3, HINT)),
            ('help', 'question_mark', 'J', (3, '')),
        ):
            for turns in (0, 3):
                with t.subTest(page, key=key, turns=turns):
                    ret = await t._after(opens, key, turns)
                    t.assertEqual(ret, (None, *expected))

    async def test_key_for_task(t) -> None:
        # The user pressed the key for the task, below the new history.
        quick_tick(t)
        for key in ('space', 'e', 'E', 'n', 'd', 'D', 'i', 'I'):
            with t.subTest(key):
                ret = await t._after('i', key, 0)
                t.assertEqual(ret, (None, 3, ''))
                t.assertEqual(written(t.source), [])

    async def _after(
        t, opens: str, key: str, turns: int
    ) -> tuple[Widget | None, int, str]:
        """What stands after a `key` that comes some `turns` behind a page.

        The focus at the time of the key comes first. `opens` opens the page.
        """
        app = todo_app(t, t.source)
        start = after_real_keys()

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter')
            app.post_message(key_at(start, opens))
            await until(lambda: len(app.screen_stack) == 3)
            for _ in range(turns):
                await sleep(0)
            focused = app.screen.focused
            app.post_message(key_at(start + 1, key))
            await unchanged(pilot)
            return focused, len(app.screen_stack), state(app).message
