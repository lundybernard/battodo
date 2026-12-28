"""End-to-end tests of the keys that open a form, by their times.

Each key has a time of its own, so no test waits for one.
"""

from time import monotonic
from unittest import IsolatedAsyncioTestCase

from textual.events import Paste

from battodo.tui.app import TodoApp
from tests.sources import source_dir, write

from .apps import shown, todo_app
from .closes import after_real_keys, exact_paint_time, key_at, unchanged
from .form_fields import forms, in_field, typed
from .outline_test import TASK, THREE
from .tick_test import press_at

# Each key that opens a form from the page of a task, and whether the form
# opens in a field, and not on a line.
FORMS = {'o': True, 'n': True, 'N': True, 'e': False, 'E': False}


class OpenKeyTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the first press of a key that opens a form."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        t.start = after_real_keys()

    async def test_task(t) -> None:
        for name, edits in FORMS.items():
            for before in ('g', 'r'):
                with t.subTest(name, before=before):
                    app = todo_app(t, t.source)

                    async with app.run_test(size=(80, 24)) as pilot:
                        await pilot.press('j', 'enter', 'j')
                        await press_at(pilot, t.start, before)
                        await press_at(pilot, t.start + 0.0625, name)
                        await unchanged(pilot)
                        ret = opened(app)

                    t.assertEqual(ret, (1, edits, ''))

    async def test_lines(t) -> None:
        for label, opens in (('the home page', ()), ('a list', ('enter',))):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*opens)
                    await press_at(pilot, t.start, 'j')
                    await press_at(pilot, t.start + 0.0625, 'o')
                    await unchanged(pilot)
                    ret = opened(app)

                t.assertEqual(ret, (1, True, ''))

    async def test_unpainted(t) -> None:
        exact_paint_time(t, t.start)
        for name, edits in FORMS.items():
            with t.subTest(name):
                app = todo_app(t, t.source)
                ret = []

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j')
                    app.post_message(key_at(monotonic() - 1, 'enter'))
                    await pilot.pause()
                    # The page is painted at the time of the first press.
                    for time in (0.0, 0.0625):
                        await press_at(pilot, t.start + time, name)
                        await unchanged(pilot)
                        ret.append(opened(app))

                t.assertEqual(ret, [(0, False, ''), (1, edits, '')])

    async def test_after_paste(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter')
            app.post_message(Paste('a text'))
            await press_at(pilot, t.start, 'o')
            await unchanged(pilot)
            ret = (opened(app), typed(app)[0])

        t.assertEqual(ret, ((1, True, ''), ''))


def opened(app: TodoApp) -> tuple[int, bool, str]:
    """The count of the forms, whether an edit runs, and the message row."""
    return forms(app), in_field(app), shown(app, '#message')
