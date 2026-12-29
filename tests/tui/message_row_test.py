"""End-to-end tests of the message row, the last row of each screen."""

from unittest import IsolatedAsyncioTestCase

from textual.geometry import Region

from tests.sources import source_dir, write

from .apps import todo_app
from .closes import no_burst_time, no_quiet_time, no_text_pause
from .outline_test import TASK, THREE

SIZES = ((80, 24), (60, 15), (40, 10))
# Each kind of screen, with the keys that open it from the home page.
OPENS = {
    'home': ('HomeScreen',),
    'list': ('ListScreen', 'enter'),
    'task': ('TaskScreen', 'j', 'enter'),
    'history': ('HistoryScreen', 'j', 'enter', 'i'),
    'help': ('HelpScreen', 'question_mark'),
    'question': ('QuestionScreen', 'j', 'enter', 'G', 'space'),
    'form of a close': ('FormScreen', 'j', 'enter', 'd'),
    'form of a task': ('FormScreen', 'o'),
    'form of a subtask': ('FormScreen', 'j', 'enter', 'o'),
    'form of an edit': ('FormScreen', 'j', 'enter', 'e'),
    'form of an edit of a subtask': ('FormScreen', 'j', 'enter', 'E'),
    'form of a note': ('FormScreen', 'j', 'enter', 'n'),
    'form of a note on a subtask': ('FormScreen', 'j', 'enter', 'N'),
}


class MessageRowTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.fresh_screen.MessageRow."""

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
            for width, height in SIZES:
                with t.subTest(name, width=width):
                    app = todo_app(t, t.source)

                    async with app.run_test(size=(width, height)) as pilot:
                        await pilot.press(*keys)
                        await pilot.pause()
                        opened = type(app.screen).__name__
                        rows = app.screen.query('KeyFooter, #message')
                        ret = [row.region for row in rows]

                    expected = [
                        Region(0, height - 2, width, 1),
                        Region(0, height - 1, width, 1),
                    ]
                    t.assertEqual(opened, screen)
                    t.assertEqual(ret, expected)
