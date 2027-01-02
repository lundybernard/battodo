"""End-to-end tests of the rows at the bottom of each screen."""

from unittest import IsolatedAsyncioTestCase

from textual.geometry import Region

from tests.pinned_keys import show_entries
from tests.sources import source_dir, write

from .apps import todo_app
from .closes import no_burst_time, no_quiet_time, no_text_pause
from .go_up_test import pages
from .outline_test import TASK, THREE

SIZES = ((80, 24), (60, 15), (40, 10))
# This size has room for one line of a page above the rows.
SHORT = (40, 4)
# Each kind of screen, with the keys that open it from the home page.
OPENS = {
    'home': ('home',),
    'list': ('list', 'enter'),
    'task': ('task', 'j', 'enter'),
    'history': ('history', 'j', 'enter', 'i'),
    'help': ('help', 'question_mark'),
    'question': ('question', 'j', 'enter', 'G', 'space'),
    'form of a close': ('form', 'j', 'enter', 'd'),
    'form of a task': ('form', 'o'),
    'form of a subtask': ('form', 'j', 'enter', 'o'),
    'form of an edit': ('form', 'j', 'enter', 'e'),
    'form of an edit of a subtask': ('form', 'j', 'enter', 'E'),
    'form of a note': ('form', 'j', 'enter', 'n'),
    'form of a note on a subtask': ('form', 'j', 'enter', 'N'),
}
# From the top down: the title, the line of the keys, the message row.
ROWS = '#title, KeyFooter, #message'


class MessageRowTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.fresh_screen.MessageRow.

    They also hold the place of each row that stands above it.
    """

    maxDiff = None

    def setUp(t) -> None:
        no_quiet_time(t)
        no_text_pause(t)
        no_burst_time(t)
        t.source = source_dir(t)
        *steps, last = THREE
        ticked = last.replace('[ ]', '[x]')
        write(t.source, 'a-list', TASK, *steps, ticked)

    async def test_place(t) -> None:
        for name, (screen, *keys) in OPENS.items():
            for width, height in (*SIZES, SHORT):
                with t.subTest(name, height=height):
                    app = todo_app(t, t.source)

                    async with app.run_test(size=(width, height)) as pilot:
                        await pilot.press(*keys)
                        await pilot.pause()
                        opened = pages(app)[-1]
                        rows = app.screen.query(ROWS)
                        ret = [row.region for row in rows]

                    # A question and a form have no title line.
                    count = 2 if screen in ('question', 'form') else 3
                    expected = [
                        Region(0, y, width, 1)
                        for y in range(height - count, height)
                    ]
                    t.assertEqual(opened, screen)
                    t.assertEqual(ret, expected)

    async def test_three_rows(t) -> None:
        # A page keeps a line of its own, and the title has no room.
        show_entries(t, 'help')
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 3)) as pilot:
            await pilot.press('enter')
            await pilot.pause()
            strips = app.screen._compositor.render_strips()
            ret = [strip.text.strip() for strip in strips]

        t.assertEqual(ret[:2], ['A list — a-list', '? Help'])
        t.assertNotIn('battodo —', '\n'.join(ret))
