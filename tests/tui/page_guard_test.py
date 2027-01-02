"""End-to-end tests of what the history and the help share.

No key there writes. A test of a time gives each key a time of its
own, so it does not wait.
"""

from typing import Any
from unittest import IsolatedAsyncioTestCase

from battodo.lock import SourceLock
from battodo.tui.page_screen import Banner
from tests.pinned_keys import quick_tick
from tests.sources import source_dir, write

from .apps import shown, todo_app
from .closes import (
    after_real_keys,
    close_source,
    key_at,
    no_burst_time,
    no_quiet_time,
    press_with_pause,
    unchanged,
    written,
)
from .command_line_test import TASK_PAGE, State, state
from .go_up_test import pages
from .outline_test import TASK, THREE
from .stray_save_test import ASKS
from .tick_test import press_at

# The key that opens each page from the page of a task.
OPENS = {'history': 'i', 'help': 'question_mark'}


class PageGuardTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the keys and the guards of both pages."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)

    async def test_banner(t) -> None:
        for page, opens in OPENS.items():
            with t.subTest(page):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'l', opens)
                    banner = app.screen.query_one(Banner)
                    banner.show('a line\n' * 40)
                    await unchanged(pilot)
                    ret = []
                    for key in ('J', 'J', 'K'):
                        await pilot.press(key)
                        ret.append(banner.scroll_offset.y)

                t.assertEqual(ret, [1, 2, 1])

    async def test_click(t) -> None:
        for page, opens in OPENS.items():
            with t.subTest(page):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'l', opens)
                    app.screen.set_focus(None)
                    await pilot.press(*':q')
                    await pilot.click(offset=(5, 5))
                    await unchanged(pilot)
                    ret = (app.focused, state(app))
                    await pilot.click(offset=(5, 5))
                    after = app.focused

                stands = State(None, [*TASK_PAGE, page], '', '')
                t.assertEqual(ret, (None, stands))
                t.assertIsNotNone(after)

    async def test_help_behind_command(t) -> None:
        # The help opens behind the `:`, which came to the history.
        app = todo_app(t, t.source)
        start = after_real_keys()

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'l', 'i')
            history = app.screen
            for n, key in enumerate(('question_mark', 'colon')):
                app.post_message(key_at(start + n / 1024, key))
            await unchanged(pilot)
            opened = pages(app)
            line = history.query_one('#command').display
            await press_at(pilot, start + 1, 'q')
            ret = state(app)

        t.assertEqual(opened, [*TASK_PAGE, 'history', 'help'])
        t.assertIs(line, False)
        t.assertEqual(ret, State(None, [*TASK_PAGE, 'history'], '', ''))

    async def test_save_after_page(t) -> None:
        # A save soon after a text for another window asks again.
        for page, opens in OPENS.items():
            for label, keys, expected in (
                ('no text', (), (1, '')),
                ('a letter that did nothing', ('t',), (0, ASKS)),
                ('a command', ('colon', 't', 'enter'), (0, ASKS)),
            ):
                with t.subTest(page, label=label):
                    source = close_source(t)
                    app = todo_app(t, source)
                    start = after_real_keys()

                    async with app.run_test(size=(80, 24)) as pilot:
                        await pilot.press('j', 'l')
                        steps = (opens, *keys, 'q', 'd', 'ctrl+s')
                        for n, key in enumerate(steps):
                            await press_at(pilot, start + n / 4, key)
                        await unchanged(pilot)
                        line = shown(app, '#message').strip()
                        ret = (len(written(source)), line)

                    t.assertEqual(ret, expected)

    async def test_write_end(t) -> None:
        # The help has the same test beside its other ones.
        quick_tick(t)
        no_quiet_time(t)
        no_burst_time(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(120, 24)) as pilot:
            await press_with_pause(pilot, 'j', 'l', 'g')
            with SourceLock(t.source):
                await pilot.press('space', 'i')
                opened = pages(app)
            await unchanged(pilot)
            ret = shown(app, '#banner')

        t.assertEqual(opened, [*TASK_PAGE, 'history'])
        t.assertEqual(ret, "'One' is completed")

    async def test_help_order(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(120, 24)) as pilot:
            await pilot.press('j', 'l', 'i', '?')
            _, *lines = shown(app, '#help').splitlines()
            ret = [line.split()[0] for line in lines]

        first = ['j/↓', 'k/↑', 'g/home', 'G/end', ':']
        page = ['r', 'J', 'K', 'h/←/esc/q', '?']
        t.assertEqual(ret, [*first, *page, 'pgdn', 'pgup', '^q/^c'])

    async def test_page_below(t) -> None:
        # The highest screen is the help, and the actions are of the history.
        for row in ('help', 'back'):
            with t.subTest(row):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'l', 'i')
                    history: Any = app.screen
                    await pilot.press('?')
                    await history.action_act(row)
                    await unchanged(pilot)
                    ret = pages(app)

                t.assertEqual(ret, [*TASK_PAGE, 'history', 'help'])
