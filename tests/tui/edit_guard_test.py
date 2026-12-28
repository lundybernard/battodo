"""End-to-end tests of the keys that change no task, by their real times.

Each key has a time of its own, so no test waits for one.
"""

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
    settled,
    unchanged,
    written,
)
from .edit_subtask_test import WAIT as WAIT_SUBTASK
from .form_fields import edit, forms, in_field, rest, sent, typed
from .outline_test import TASK, THREE
from .subtask_form_test import GONE
from .tick_test import WAIT, a_key, press_at

WAIT_E = 'Wait 2 seconds without a key, then press e again.'


class EditGuardTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the guard of an edit on the task screen."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        t.start = after_real_keys()

    async def test_open(t) -> None:
        for label, keys, expected in (
            ('too soon', ((0, 'j'), (0.4375, 'e')), (0, WAIT_E)),
            ('after half a second', ((0, 'j'), (0.5, 'e')), (1, '')),
            (
                'too soon after a letter',
                ((0, 'r'), (1.9375, 'e')),
                (0, WAIT_E),
            ),
            ('2 seconds after a letter', ((0, 'r'), (2, 'e')), (1, '')),
            (
                'too soon after a refused e',
                ((0, 'j'), (0.25, 'e'), (2.1875, 'e')),
                (0, f'{WAIT_E} 2 keys refused.'),
            ),
            (
                '2 seconds after a refused e',
                ((0, 'j'), (0.25, 'e'), (2.25, 'e')),
                (1, ''),
            ),
            (
                'too soon after a form',
                ((0, 'o'), (1, 'escape'), (2.9375, 'e')),
                (0, WAIT_E),
            ),
            (
                '2 seconds after a form',
                ((0, 'o'), (1, 'escape'), (3, 'e')),
                (1, ''),
            ),
            (
                'another key after it',
                ((0, 'j'), (0.25, 'e'), (1, 'k')),
                (0, ''),
            ),
            (
                'too soon, for a subtask',
                ((0, 'j'), (0.4375, 'E')),
                (0, WAIT_SUBTASK),
            ),
            (
                'too soon after a letter, for a subtask',
                ((0, 'r'), (1.9375, 'E')),
                (0, WAIT_SUBTASK),
            ),
            (
                '2 seconds after a letter, for a subtask',
                ((0, 'r'), (2, 'E')),
                (1, ''),
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter')
                    for time, name in keys:
                        if name == 'escape':
                            await rest(pilot)
                        await press_at(pilot, t.start + time, name)
                    await unchanged(pilot)
                    ret = (forms(app), shown(app, '#message'))

                t.assertEqual(ret, expected)

        with t.subTest('too soon on a task that is gone'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press('j', 'enter')
                write(t.source, 'a-list')
                await press_at(pilot, t.start, 'r')
                await press_at(pilot, t.start + 0.25, 'e')
                await unchanged(pilot)
                ret = (forms(app), shown(app, '#banner'))

            t.assertEqual(ret, (0, GONE))

    async def test_unpainted_page(t) -> None:
        exact_paint_time(t, t.start)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j')
            app.post_message(key_at(monotonic() - 1, 'enter'))
            await pilot.pause()
            await settled(pilot)
            painted_at = t.start
            await press_at(pilot, painted_at, 'e')
            await unchanged(pilot)
            early = (forms(app), shown(app, '#message'))
            await press_at(pilot, painted_at + 2, 'e')
            late = forms(app)

        t.assertEqual((early, late), ((0, WAIT_E), 1))

    async def test_prose(t) -> None:
        before = file_texts(t.source)
        for pause in (0.0, 0.125, 0.25, 0.625):
            with t.subTest(pause=pause):
                app = todo_app(t, t.source)
                counts = []

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter')
                    for place, name in enumerate('we were  at a cafe\n'):
                        key = 'enter' if name == '\n' else name
                        time = t.start + place * pause
                        app.post_message(a_key(time, key))
                        await settled(pilot)
                        counts.append(forms(app))
                    await unchanged(pilot)
                    counts.append(forms(app))

                t.assertEqual(counts, [0] * 20)
                t.assertEqual(file_texts(t.source), before)

    async def test_slow_prose(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter')
            for place, name in enumerate('we ate eggs'):
                await press_at(pilot, t.start + place, name)
            await press_at(pilot, t.start + 12, 'enter')
            await unchanged(pilot)
            ret = (forms(app), typed(app)[0])

        # A known limit: at one second per key, the e after a space comes two
        # seconds after the last letter, and opens the form. The letters after
        # it come to a line, so they reach no field.
        t.assertEqual(ret, (1, 'A task'))
        t.assertEqual(written(t.source), [])

    async def test_paste(t) -> None:
        before = file_texts(t.source)
        for text, expected in (
            ('we were at a cafe\n', []),
            # The first e opens the form, and the rest comes to a line.
            ('eat a pea\n', ['A task']),
            ('e\ne\ne\n', ['A task']),
        ):
            for shows_form in (False, True):
                with t.subTest(text, shows_form=shows_form):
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
                            if shows_form:
                                await pilot.pause()
                        # No Enter waits any more.
                        await sent(pilot, app.screen)
                        await unchanged(pilot)
                        title = typed(app)[:1]

                    t.assertEqual(marked, 0)
                    t.assertEqual(title, expected)
                    t.assertEqual(file_texts(t.source), before)

    async def test_paste_in_field(t) -> None:
        before = file_texts(t.source)
        for text, title in (
            ('at a pea\n', 'A taskat a pea'),
            ('\ne\ne\n', 'A task e e'),
        ):
            with t.subTest(text):
                app = todo_app(t, t.source)

                async with app.run_test(size=(40, 10)) as pilot:
                    await pilot.press('j', 'enter')
                    await press_at(pilot, t.start, 'e')
                    await edit(pilot)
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

    async def test_space_after_edit(t) -> None:
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('j', 'enter')
            await press_at(pilot, t.start, 'e')
            form = app.screen
            await edit(pilot)
            # The form is painted by the real clock, before these times.
            for time, name in ((1.0, 'a'), (4.0, 'ctrl+s')):
                app.post_message(key_at(t.start + time, name))
                await pilot.pause()
                await sent(pilot, form)
            for time in (5.0, 5.5, 6.5):
                await press_at(pilot, t.start + time, ' ')
                await unchanged(pilot)
                hint = shown(app, '#message')
                ret.append((hint, len(written(t.source))))
            banner = shown(app, '#banner').splitlines()[0]

        t.assertEqual(ret, [(WAIT, 1), (WAIT, 1), ('', 2)])
        t.assertEqual(banner, "'One' is completed")
