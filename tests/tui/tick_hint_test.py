"""End-to-end tests of what the task screen says of a tick, by real times."""

from time import monotonic
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.events import Paste

from tests.pinned_keys import quick_tick
from tests.sources import source_dir, write

from .apps import shown, todo_app
from .closes import (
    CHANGED,
    after_real_keys,
    exact_paint_time,
    key_at,
    settled,
    unchanged,
    written,
)
from .go_up_test import pages
from .outline_test import TASK, THREE, under_cursor
from .tick_test import SECOND, SIZES, WAIT, WAIT_40, press_at

TALL = (
    'the screen has no room for the whole line of this subtask, so the '
    'space key does not tick it: make the window larger.'
)


class TickHintTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the hints of battodo.tui.task_pane.TaskPane."""

    maxDiff = None

    def setUp(t) -> None:
        quick_tick(t)
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        t.start = after_real_keys()

    async def test_other_screen(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'l', 'a', 'space')
            on_page = shown(app, '#message')
            await pilot.press('escape')
            ret = (len(app.screen_stack), shown(app, '#message'))

        t.assertEqual(on_page, WAIT)
        t.assertEqual(ret, (1, ''))

    async def test_last_write(t) -> None:
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'l', 'g')
            for time, name in (
                (0.0, ' '),
                (2.0, 'a'),
                (2.5, ' '),
                # A repeat of a held space keeps the hint.
                (3.0, ' '),
                (4.0, 'j'),
            ):
                await press_at(pilot, t.start + time, name)
                banner = shown(app, '#banner')
                ret.append((banner, shown(app, '#message')))

        done = ("'One' is completed", '')
        hint = ("'One' is completed", WAIT)
        t.assertEqual(ret, [done, done, hint, hint, done])

    async def test_count(t) -> None:
        # Each key that the page takes starts the count again, a tick too. A
        # repeat of a held key is no press of its own.
        app = todo_app(t, t.source)
        paste = Paste('some text')
        paste.time = t.start + 61
        ret = []

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'l')
            for time, name in (
                (0.0, 'a'),
                (0.5, ' '),
                (1.5, ' '),
                (1.625, ' '),
                (1.75, 'j'),
                (1.875, ' '),
                (60.0, ' '),
            ):
                await press_at(pilot, t.start + time, name)
                line = shown(app, '#message')
                ret.append((line, len(written(t.source))))
            # The page takes no paste, so only the tick starts the count again.
            app.post_message(paste)
            await press_at(pilot, t.start + 61.125, ' ')
            after_tick = shown(app, '#message')

        twice = f'{WAIT} 2 keys refused.'
        t.assertEqual(
            ret,
            [
                ('', 0),
                (WAIT, 0),
                (twice, 0),
                (twice, 0),
                ('', 0),
                (WAIT, 0),
                ('', 1),
            ],
        )
        t.assertEqual(after_tick, WAIT)

    async def test_moved_subtask(t) -> None:
        one, two, three = THREE
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('j', 'l', 'j')
            write(t.source, 'a-list', TASK, one, three)
            write(t.source, 'b-list', two.strip())
            await press_at(pilot, t.start, ' ')
            await unchanged(pilot)
            banner = shown(app, '#banner')
            line = under_cursor(app)

        t.assertEqual(banner, f"'Two' is not closed: {CHANGED}")
        t.assertEqual(line, ('[ ] Three', 'painted'))

    async def test_paste(t) -> None:
        app = todo_app(t, t.source)
        paste = Paste('some text')
        paste.time = t.start

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'l')
            app.post_message(paste)
            await press_at(pilot, t.start + 0.125, ' ')
            await unchanged(pilot)
            ret = shown(app, '#message')

        t.assertEqual(ret, WAIT)
        t.assertEqual(written(t.source), [])

    async def test_unpainted_page(t) -> None:
        exact_paint_time(t, t.start)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j')
            app.post_message(key_at(monotonic() - 1, 'l'))
            app.post_message(key_at(monotonic() - 1, 'g'))
            await pilot.pause()
            await settled(pilot)
            painted_at = t.start
            await press_at(pilot, painted_at, ' ')
            await unchanged(pilot)
            early = (shown(app, '#message'), len(written(t.source)))
            await press_at(pilot, painted_at + 1, ' ')
            late = (shown(app, '#banner'), len(written(t.source)))

        t.assertEqual(early, (SECOND, 0))
        t.assertEqual(late, ("'One' is completed", 1))

    async def test_unpainted(t) -> None:
        t.enterContext(
            patch('battodo.tui.fresh_screen.PaintTime.start', autospec=True)
        )
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'l', 'g')
            for time, key in enumerate((' ', *'oeEnNdxD', 'i')):
                await press_at(pilot, t.start + time * 3, key)
                ret.append(pages(app))

        t.assertEqual(ret[:-1], [['home', 'task']] * 9)
        t.assertEqual(ret[-1], ['home', 'task', 'history'])
        t.assertEqual(written(t.source), [])

    async def test_page_shown_again(t) -> None:
        # The page keeps its paint time when it shows again.
        clock = t.enterContext(
            patch('battodo.tui.fresh_screen.monotonic', autospec=True)
        )
        clock.return_value = t.start
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'l', 'i')
            clock.return_value = t.start + 60
            await pilot.press('q')
            await press_at(pilot, t.start + 1, 'e')
            ret = pages(app)

        t.assertEqual(ret, ['home', 'task', 'form'])

    async def test_tall_line(t) -> None:
        tall = f'  - [ ] {"word " * 400}[ID:ta01ab]'
        write(t.source, 'a-list', TASK, tall, *THREE)
        for size in SIZES:
            with t.subTest(size=size):
                app = todo_app(t, t.source)
                ret = []

                async with app.run_test(size=size) as pilot:
                    await pilot.press('j', 'l', 'g')
                    for time, name in ((0.0, ' '), (2.0, ' '), (3.0, 'j')):
                        await press_at(pilot, t.start + time, name)
                        ret.append(' '.join(shown(app, '#banner').split()))
                    await unchanged(pilot)

                t.assertEqual(ret, [TALL, TALL, ''])
                t.assertEqual(written(t.source), [])

    async def test_tall_line_below_a_page(t) -> None:
        # The page looks at its line after the history has opened.
        tall = f'  - [ ] {"word " * 400}[ID:ta01ab]'
        write(t.source, 'a-list', TASK, tall, *THREE)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'l', 'g')
            for time, name in ((0.0, 'space'), (3.0, 'i')):
                app.post_message(key_at(t.start + time, name))
            await pilot.pause()
            await settled(pilot)
            opened = pages(app)
            await press_at(pilot, t.start + 6, 'q')
            ret = (pages(app), shown(app, '#banner'))

        t.assertEqual(opened, ['home', 'task', 'history'])
        t.assertEqual(ret, (['home', 'task'], ''))

    async def test_line_as_tall_as_the_screen(t) -> None:
        # Each word takes one of the eight lines between title and footer.
        title = ' '.join(['x' * 30] * 8)
        write(t.source, 'a-list', TASK, f'  - [ ] {title} [ID:ta01ab]', *THREE)
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=(40, 11)) as pilot:
            await pilot.press('j', 'l')
            for time, name in ((0.0, 'a'), (0.5, ' '), (3.0, ' '), (4.0, ' ')):
                await press_at(pilot, t.start + time, name)
                await unchanged(pilot)
                banner = shown(app, '#message')
                ret.append((banner, len(written(t.source))))
            line = under_cursor(app)

        # The line of the first `space` hides no part of the subtask, so the
        # second one ticks it.
        t.assertEqual(ret[:3], [('', 0), (WAIT_40, 0), ('', 1)])
        t.assertEqual(ret[3][1], 1)
        t.assertTrue(line[0].startswith('[x] x'), line)

    async def test_line_below_the_keys(t) -> None:
        # A subtask that the line of the keys covers gets no tick.
        for label, opened, height in (('opened', 2, 2), ('shrunk', 24, 3)):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', TASK, *THREE)
                app = todo_app(t, source)

                async with app.run_test(size=(60, opened)) as pilot:
                    await pilot.press('j', 'l', 'g')
                    await pilot.resize_terminal(60, height)
                    await pilot.pause()
                    strips = app.screen._compositor.render_strips()
                    rows = [strip.text.strip() for strip in strips]
                    await press_at(pilot, t.start, ' ')
                    covered = len(written(source))
                    await pilot.resize_terminal(60, 24)
                    await pilot.pause()
                    await press_at(pilot, t.start + 3, ' ')
                    seen = len(written(source))

                t.assertNotIn('[ ] One', rows)
                t.assertEqual((covered, seen), (0, 1))
