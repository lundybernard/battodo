"""End-to-end tests of the keys that add no subtask, by their real times.

Each key has a time of its own, so no test waits for one.
"""

from asyncio import sleep
from time import monotonic
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.events import Paste

from tests.sources import file_texts, source_dir, write

from .add_test import ENTER_AGAIN, LOOP
from .apps import shown, todo_app
from .closes import (
    after_real_keys,
    exact_paint_time,
    key_at,
    paint_after_write,
    settled,
    unchanged,
    until,
    written,
)
from .form_fields import forms, in_field, rest, sent, typed
from .outline_test import TASK, THREE, under_cursor
from .subtask_form_test import GONE
from .tick_test import SECOND, SIZES, WAIT, a_key, press_at

WAIT_O = 'Wait 1 second without a key, then press o again.'


class SubtaskGuardTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the guard of the form on the task screen."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        t.start = after_real_keys()

    async def test_open(t) -> None:
        for label, keys, expected in (
            ('an o too soon', [(0, 'j'), (0.4375, 'o')], (0, WAIT_O)),
            ('an o after the time', [(0, 'j'), (0.5, 'o')], (1, '')),
            (
                'a second o too soon',
                [(0, 'j'), (0.25, 'o'), (1.125, 'o')],
                (0, f'{WAIT_O} 2 keys refused.'),
            ),
            ('a second o', [(0, 'j'), (0.25, 'o'), (1.25, 'o')], (1, '')),
            (
                'another key after it',
                [(0, 'j'), (0.25, 'o'), (1, 'k')],
                (0, ''),
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter')
                    for time, name in keys:
                        await press_at(pilot, t.start + time, name)
                    await unchanged(pilot)
                    ret = (forms(app), shown(app, '#message'))

                t.assertEqual(ret, expected)

        with t.subTest('an o too soon on a task that is gone'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press('j', 'enter')
                write(t.source, 'a-list')
                await press_at(pilot, t.start, 'r')
                await press_at(pilot, t.start + 0.25, 'o')
                await unchanged(pilot)
                ret = (forms(app), shown(app, '#banner'))

            t.assertEqual(ret, (0, GONE))

    async def test_changed_parent(t) -> None:
        paint_after_write(t, t.start + 8)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter')
            await press_at(pilot, t.start, 'o')
            await press_at(pilot, t.start + 1, 'a')
            write(t.source, 'a-list', TASK.replace('task', 'chore'), *THREE)
            form = app.screen
            app.post_message(key_at(t.start + 2, 'ctrl+s'))
            await until(lambda: app._session.writes)
            await until(lambda: not app._session.writes)
            for time, name in (
                (7, 'ctrl+s'),
                (8.25, 'b'),
                (8.5, 'ctrl+s'),
                (8.75, 'escape'),
                (8.875, 'ctrl+s'),
            ):
                if name == 'escape':
                    await rest(pilot)
                app.post_message(key_at(t.start + time, name))
                await pilot.pause()
                await sent(pilot, form)
            await unchanged(pilot)
            hint = shown(app, '#banner').splitlines()[-1]
            early = len(written(t.source))
            app.post_message(key_at(t.start + 10, 'ctrl+s'))
            await pilot.pause()
            await sent(pilot, form)

        # A save that comes too soon still takes the question back.
        t.assertEqual(
            hint,
            "ctrl+s again to add it to the task 'A chore' of the list 'a-list'",
        )
        t.assertEqual((early, len(written(t.source))), (0, 1))

    async def test_unpainted_page(t) -> None:
        exact_paint_time(t, t.start)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j')
            app.post_message(key_at(monotonic() - 1, 'enter'))
            await pilot.pause()
            await settled(pilot)
            painted_at = t.start
            await press_at(pilot, painted_at, 'o')
            await unchanged(pilot)
            early = (forms(app), shown(app, '#message'))
            await press_at(pilot, painted_at + 1, 'o')
            late = forms(app)

        t.assertEqual((early, late), ((0, WAIT_O), 1))

    async def test_prose(t) -> None:
        before = file_texts(t.source)
        for size in SIZES:
            for pause in (0.0, 0.125, 0.25):
                with t.subTest(size=size, pause=pause):
                    app = todo_app(t, t.source)
                    counts = []

                    async with app.run_test(size=size) as pilot:
                        await pilot.press('j', 'enter')
                        for place, name in enumerate('go to  oslo or rome\n'):
                            key = 'enter' if name == '\n' else name
                            time = t.start + place * pause
                            app.post_message(a_key(time, key))
                            await settled(pilot)
                            counts.append(forms(app))
                        await unchanged(pilot)
                        counts.append(forms(app))

                    t.assertEqual(counts, [0] * 21)
                    t.assertEqual(file_texts(t.source), before)

    async def test_slow_prose(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter')
            for place, name in enumerate('go to oslo'):
                await press_at(pilot, t.start + place * 0.625, name)
            await press_at(pilot, t.start + 6.25, 'enter')
            await unchanged(pilot)
            ret = (forms(app), typed(app)[0], in_field(app))

        # A known limit: each pause is long enough for an o to open the form.
        # The Enter of the line only ends the edit.
        t.assertEqual(ret, (1, ' to oslo', False))
        t.assertEqual(written(t.source), [])

    async def test_paste(t) -> None:
        before = file_texts(t.source)
        for text, count in (
            ('go to oslo\n', 0),
            # The first o opens the form.
            ('oslo or rome\n', 1),
            ('o\no\no\n', 1),
        ):
            for waits in (0, 1, 9):
                with t.subTest(text, waits=waits):
                    app = todo_app(t, t.source)

                    async with app.run_test(size=(40, 10)) as pilot:
                        await pilot.press('j', 'enter')
                        app.post_message(Paste(text))
                        await unchanged(pilot)
                        marked = forms(app)
                        # A terminal without bracketed paste sends keys.
                        for place, name in enumerate(text):
                            key = 'enter' if name == '\n' else name
                            time = t.start + place / 128
                            app.post_message(a_key(time, key))
                            for _ in range(waits):
                                await sleep(0)
                        # No Enter waits any more.
                        await sent(pilot, app.screen)
                        await unchanged(pilot)
                        opened = forms(app)

                    t.assertEqual((marked, opened), (0, count))
                    t.assertEqual(file_texts(t.source), before)

    async def test_paste_in_field(t) -> None:
        before = file_texts(t.source)
        for text, title in (
            ('slo or rome\n', 'slo or rome'),
            ('\no\no\n', ' o o'),
        ):
            with t.subTest(text):
                app = todo_app(t, t.source)

                async with app.run_test(size=(40, 10)) as pilot:
                    await pilot.press('j', 'enter')
                    await press_at(pilot, t.start, 'o')
                    # Only a key ends the wait of an Enter here.
                    with patch(LOOP, autospec=True):
                        for place, name in enumerate(text, 1):
                            key = 'enter' if name == '\n' else name
                            time = t.start + place / 128
                            app.post_message(a_key(time, key))
                        await unchanged(pilot)
                    ret = (typed(app)[0], in_field(app))
                    line = ' '.join(shown(app, '#message').split())

                t.assertEqual((*ret, line), (title, True, ENTER_AGAIN))
                t.assertEqual(file_texts(t.source), before)

    async def test_space_after_add(t) -> None:
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('j', 'enter')
            await press_at(pilot, t.start, 'o')
            form = app.screen
            # The form is painted by the real clock, before these times.
            for time, name in ((1.0, 'a'), (4.0, 'ctrl+s')):
                app.post_message(key_at(t.start + time, name))
                await pilot.pause()
                await sent(pilot, form)
            line = under_cursor(app)
            for time in (5.0, 5.5, 6.5):
                await press_at(pilot, t.start + time, ' ')
                await unchanged(pilot)
                hint = shown(app, '#message')
                ret.append((hint, len(written(t.source))))
            banner = shown(app, '#banner').splitlines()[0]

        t.assertEqual(line, ('[ ] a', 'painted'))
        t.assertEqual(ret, [(WAIT, 1), (WAIT, 1), ('', 2)])
        t.assertEqual(banner, "'a' is completed")

    async def test_space_after_form(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('j', 'enter')
            for time, name in ((0.0, 'o'), (1.0, 'escape'), (4.0, ' ')):
                if name == 'escape':
                    await rest(pilot)
                await press_at(pilot, t.start + time, name)
            await unchanged(pilot)
            ret = (forms(app), shown(app, '#message'))

        t.assertEqual(ret, (0, SECOND))
        t.assertEqual(written(t.source), [])

    async def test_paste_in_form(t) -> None:
        paste = Paste('some\ntext\n')
        paste.time = t.start + 1
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('j', 'enter')
            await press_at(pilot, t.start, 'o')
            app.post_message(paste)
            await unchanged(pilot)
            ret = (forms(app), typed(app))

        t.assertEqual(ret, (1, ['some text', *[''] * 5]))
        t.assertEqual(written(t.source), [])
