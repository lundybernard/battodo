"""End-to-end tests of the two states of the key that ticks a subtask.

The field `at_once` of its row in the key table sets the state.
"""

from time import monotonic
from unittest import IsolatedAsyncioTestCase

from textual.events import Key

from tests.pinned_keys import quick_tick
from tests.sources import source_dir, write

from .apps import shown, todo_app
from .closes import (
    after_real_keys,
    close_source,
    exact_paint_time,
    key_at,
    keys_of,
    questions,
    settled,
    unchanged,
    written,
)
from .form_fields import forms, manage, no_burst, send, typed
from .go_up_test import pages
from .manage_test import HOME, TASK
from .managing_test import put
from .outline_test import TASK as A_TASK
from .outline_test import THREE, under_cursor
from .tick_test import MOVED, WAIT, press_at

ONE, TWO, LAST = THREE
CLOSED = TWO.replace('[ ]', '[x]')
SECOND = 'Press space a second time, after 1 second without a key.'


class TickFormTests(IsolatedAsyncioTestCase):
    """End-to-end tests for a `space` or an `enter` that opens a form."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', A_TASK, ONE, CLOSED, LAST)
        t.start = after_real_keys()

    async def test_record(t) -> None:
        no_burst(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await manage(t, pilot, 'j', 'l', 'space')
            form = (typed(app)[0], shown(app, '#target').splitlines()[1])
            await send(pilot)
            ret = (pages(app), under_cursor(app)[0], shown(app, '#banner'))

        t.assertEqual(form, ('done', 'Subtask      One'))
        t.assertEqual(ret, ([HOME, TASK], '[x] One', "'One' is completed"))
        t.assertEqual(
            written(t.source),
            [('TaskCompleted', 'task/st01ab', 'agent', 'tui')],
        )

    async def test_enter(t) -> None:
        for label, source, title in (
            ('a subtask', t.source, 'Subtask      One'),
            (
                'a task without a subtask',
                close_source(t),
                'Task         A [b]task[/b]',
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await manage(t, pilot, 'j', 'l', 'enter')
                    target = shown(app, '#target').splitlines()[1]
                    form = (pages(app)[-1], typed(app)[0], target)
                    await pilot.press('escape')
                    ret = (pages(app)[-1], shown(app, '#message'))

                t.assertEqual(form, ('form', 'open', title))
                t.assertEqual(ret, ('task', ''))
                t.assertEqual(written(source), [])

    async def test_first_press(t) -> None:
        # The guard of a tick asks for a wait after each of these keys.
        for before in ('r', 'a'):
            with t.subTest('right after another key', before=before):
                app = todo_app(t, t.source)

                async with app.run_test() as pilot:
                    await pilot.press('j', 'l')
                    for n, key in enumerate((before, 'space')):
                        await press_at(pilot, t.start + n / 1000, key)
                    await unchanged(pilot)
                    ret = (forms(app), written(t.source))

                t.assertEqual(ret, (1, []))

    async def test_click(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('j', 'l')
            app.simulate_key('space')
            await unchanged(pilot)
            ret = forms(app)

        t.assertEqual(ret, 1)

    async def test_ticked_line(t) -> None:
        # The answer to the question writes, so the key keeps its guard.
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('j', 'l', 'j')
            for time, key in ((0, 'a'), (0.25, 'space'), (2.5, 'space')):
                await press_at(pilot, t.start + time, key)
                await unchanged(pilot)
                ret.append((questions(app), forms(app)))
                if key == 'space' and len(ret) == 2:
                    hint = shown(app, '#message')

        t.assertEqual(ret, [(0, 0), (0, 0), (1, 0)])
        t.assertEqual(hint, WAIT)

    async def test_moved_cursor(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('j', 'l')
            write(t.source, 'a-list', A_TASK, LAST)
            await pilot.press('r')
            ret = []
            for time in (0, 2):
                await press_at(pilot, t.start + time, 'space')
                await unchanged(pilot)
                ret.append((forms(app), shown(app, '#banner')))

        t.assertEqual(ret, [(0, MOVED), (1, '')])

    async def test_no_save(t) -> None:
        # No letter of this text opens another page.
        prose = keys_of(' a small lamp at last\n')
        for label, keys, gap in (
            ('a typed line', prose, 0.125),
            ('a paste without a mark', prose, 0.001),
            ('a held space', ['space'] * 40, 0.03125),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test() as pilot:
                    await pilot.press('j', 'l')
                    for n, key in enumerate(keys):
                        app.post_message(key_at(t.start + n * gap, key))
                    await unchanged(pilot)
                    kind = pages(app)[-1]
                    ret = (kind, written(t.source), app.return_code)

                t.assertEqual(ret, ('form', [], None))

    async def test_early_save(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('j', 'l')
            # Both keys arrive in one turn of the event loop.
            for name, character in (('space', ' '), ('ctrl+s', None)):
                app.post_message(Key(name, character))
            await unchanged(pilot)
            ret = (forms(app), written(t.source))

        t.assertEqual(ret, (1, []))

    async def test_unpainted_page(t) -> None:
        exact_paint_time(t, t.start)
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j')
            app.post_message(key_at(monotonic() - 1, 'l'))
            await pilot.pause()
            await settled(pilot)
            for wait in (0, 0.0625):
                await press_at(pilot, t.start + wait, 'space')
                await unchanged(pilot)
                ret.append((forms(app), shown(app, '#message')))

        # The first key comes before the page shows, so it says nothing.
        t.assertEqual(ret, [(0, ''), (1, '')])


class QuickTickTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the form beside a `space` that ticks at once."""

    maxDiff = None

    def setUp(t) -> None:
        quick_tick(t)
        t.source = source_dir(t)
        write(t.source, 'a-list', A_TASK, *THREE)

    async def test_form(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await manage(t, pilot, 'j', 'l', 'D')
            ret = shown(app, '#target').splitlines()[1]

        t.assertEqual(ret, 'Subtask      One')

    async def test_tick_after_form(t) -> None:
        start = after_real_keys()
        for label, opens, keys in (
            (
                'the form of a subtask',
                ('j', 'l'),
                ('D', 'l', 'l', 'escape'),
            ),
            (
                'the form of the task',
                ('j', 'l'),
                ('d', 'l', 'l', 'escape'),
            ),
            (
                'the form of a line of the home page',
                ('j', 'space'),
                # A click is no key, so the page opens without a text.
                ('l', 'l', 'escape', 'click', 'j'),
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await pilot.press(*opens)
                    for n, key in enumerate((*keys, 'space')):
                        if key == 'click':
                            await pilot.click('LineList', offset=(5, 1))
                        else:
                            await press_at(pilot, start + n / 4, key)
                        await unchanged(pilot)
                    ret = (pages(app), shown(app, '#message'))

                t.assertEqual(ret, ([HOME, TASK], WAIT))
                t.assertEqual(written(t.source), [])

    async def test_tick_after_save(t) -> None:
        start = after_real_keys()
        for pause, hint in ((0.25, WAIT), (2.25, SECOND)):
            with t.subTest(pause=pause):
                source = source_dir(t)
                write(source, 'a-list', A_TASK, *THREE)
                app = todo_app(t, source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await manage(t, pilot, 'j', 'l', 'D')
                    await put(pilot, outcome='open', note='Later')
                    await press_at(pilot, start, 'ctrl+s')
                    await unchanged(pilot)
                    before = pages(app)
                    await press_at(pilot, start + pause, 'space')
                    await unchanged(pilot)
                    ret = (pages(app), shown(app, '#message'))

                t.assertEqual(before, [HOME, TASK])
                t.assertEqual(ret, ([HOME, TASK], hint))
                kinds = [kind for kind, *_ in written(source)]
                t.assertEqual(kinds, ['TaskAnnotated'])
