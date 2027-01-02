"""End-to-end tests of what a screen says of a key.

The key came too soon, or the page shows no other sign of what it did. Each
key has a time of its own, so no test waits for one.
"""

from unittest import IsolatedAsyncioTestCase

from textual.events import Paste
from textual.pilot import Pilot

from tests.pinned_keys import quick_tick
from tests.sources import file_texts, source_dir, write

from .apps import painted, shown, todo_app
from .closes import (
    after_real_keys,
    no_burst_time,
    questions,
    unchanged,
    written,
)
from .home_test import empty_list, home_source
from .outline_test import TASK, THREE
from .tick_test import press_at

YES = 'Wait 1 second without a key, then press y again.'
LEAVE = 'Wait 1 second without a key, then press escape again.'
TEXT = 'Wait 2 seconds without a key, then press space again.'
SECOND = 'Press space a second time, after 1 second without a key.'
NO_LINE = 'No list or task is under the cursor.'
EVERY = 'Every list shows.'
VIEW = 'The usual lists show again.'
READ = 'The source is read again.'
NO_PASTE = 'Nothing is pasted: a page takes no text.'
TICKED = THREE[2].replace('[ ]', '[x]')
# The keys that open each page that takes `r`.
PAGES = {
    'home': (),
    'list': ('enter',),
    'task': ('j', 'l'),
    'history': ('j', 'l', 'i'),
}


class WaitHintTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the line of a key, on each screen."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        t.start = after_real_keys()

    async def test_space_after_open(t) -> None:
        quick_tick(t)
        done = "'One' is completed"
        for label, keys, expected in (
            # A longer pause before the first one does not help.
            (
                'long after the open',
                ((5, 'space'), (5.5, 'space'), (6.5, 'space')),
                [('', SECOND), ('', SECOND), (done, '')],
            ),
            (
                'soon after the open',
                ((0.75, 'space'), (2.75, 'space')),
                [('', TEXT), (done, '')],
            ),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', TASK, *THREE)
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j')
                    await t.press(pilot, 0, 'l')
                    ret = []
                    for key in keys:
                        (banner,) = await t.lines(pilot, '#banner', (key,))
                        ret.append((banner, shown(app, '#message')))
                    count = len(written(source))

                t.assertEqual(ret, expected)
                t.assertEqual(count, 1)

    async def test_refusal_goes(t) -> None:
        quick_tick(t)
        write(t.source, 'a-list', TASK, '  - [ ] One')
        app = todo_app(t, t.source)
        keys = ((0, 'E'), (0.25, 'space'))

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('j', 'l')
            ret = await t.lines(pilot, '#message', keys)
            stands = app.screen.query_one('#banner').display

        t.assertEqual((ret, stands), (['', TEXT], False))

    async def test_yes(t) -> None:
        write(t.source, 'a-list', TASK, TICKED)
        app = todo_app(t, t.source)
        keys = ((0.25, 'y'), (0.75, 'y'), (1, 'j'), (1.25, 'y'))
        again = f'{YES} 2 keys refused.'

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j')
            await t.press(pilot, -3, 'l')
            await t.press(pilot, -1, 'g')
            await t.press(pilot, 0, 'space')
            ret = await t.lines(pilot, '#message', keys)
            asked = (questions(app), len(written(t.source)))
            await t.press(pilot, 2.25, 'y')
            await unchanged(pilot)
            closed = questions(app)

        t.assertEqual(ret, [YES, again, again, YES])
        t.assertEqual((asked, closed), ((1, 0), 0))

    async def test_narrow_screen(t) -> None:
        quick_tick(t)
        no_burst_time(t)
        write(t.source, 'a-list', TASK, *THREE[:2], TICKED)
        # Each line takes one row, as wide as the screen, less its two edges.
        for label, opens, keys, selector, *expected in (
            (
                'a pause',
                ('j', 'l'),
                ((0, 'r'), (0.25, 'space'), (1.25, 'space')),
                '#message',
                'Wait 2 seconds without a key, then pr…',
                f'{TEXT} 2 k…',
            ),
            (
                'a second press',
                ('j', 'l'),
                ((0, 'r'), (5, 'space')),
                '#message',
                'Press space a second time, after 1 se…',
                SECOND,
            ),
            (
                'a question',
                ('j', 'l'),
                (
                    (-3, 'G'),
                    (-2, 'space'),
                    (0, 'j'),
                    (0.25, 'y'),
                    (0.5, 'y'),
                ),
                '#message',
                'Wait 1 second without a key, then pre…',
                f'{YES} 2 keys r…',
            ),
            (
                'a form',
                ('j', 'l'),
                (
                    (0, 'o'),
                    (1, 'a'),
                    (2, 'escape'),
                    (2.25, 'escape'),
                    (2.5, 'escape'),
                ),
                '#message',
                'Wait 1 second without a key, then pre…',
                f'{LEAVE} 2 k…',
            ),
        ):
            for width, line in zip((40, 60), expected, strict=True):
                with t.subTest(label, width=width):
                    app = todo_app(t, t.source)

                    async with app.run_test(size=(width, 10)) as pilot:
                        await pilot.press(*opens)
                        for time, name in keys:
                            await t.press(pilot, time, name)
                        await unchanged(pilot)
                        lines = painted(app, selector).splitlines()
                        ret = [line.strip() for line in lines]

                    t.assertEqual(ret, [line])

    async def test_tall_subtask(t) -> None:
        quick_tick(t)
        # The line of the first `space` takes no row of the page.
        title = ' '.join(['abcdefgh'] * 24)
        long = THREE[0].replace('One', title)
        write(t.source, 'a-list', TASK, long, *THREE[1:])
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 10)) as pilot:
            await pilot.press('j')
            await t.press(pilot, 0, 'l')
            await t.press(pilot, 5, 'space')
            await unchanged(pilot)
            early = len(written(t.source))
            row = app.screen.query_one('.cursor').size.height
            page = app.screen.query_one('#task').size.height
            await t.press(pilot, 6.5, 'space')
            await unchanged(pilot)
            late = len(written(t.source))

        t.assertEqual((early, late), (0, 1))
        t.assertEqual((row, page), (7, 7))

    async def test_no_line(t) -> None:
        for label, opens, keys, expected in (
            (
                'the page of an empty list',
                ('a', 'enter'),
                ((0.75, 'enter'), (1, 'question_mark'), (2, 'escape')),
                [NO_LINE, '', ''],
            ),
            (
                'an empty home page',
                (),
                ((0.25, 'o'), (0.5, 'question_mark'), (1, 'escape'), (2, 'a')),
                [NO_LINE, '', '', EVERY],
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, empty_list(t))

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*opens)
                    await t.press(pilot, 0, 'j')
                    ret = await t.lines(pilot, '#message', keys)

                t.assertEqual(ret, expected)

    async def test_every_list(t) -> None:
        for label, keys, expected in (
            (
                'the key again',
                ((0, 'a'), (1, 'a'), (2, 'a')),
                [EVERY, VIEW, EVERY],
            ),
            (
                'a key that moves the cursor',
                ((0, 'a'), (1, 'j'), (2, 'a')),
                [EVERY, '', VIEW],
            ),
            (
                'a key that opens a list',
                ((0, 'a'), (1, 'enter'), (2, 'escape')),
                [EVERY, '', ''],
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, home_source(t))

                async with app.run_test(size=(80, 24)) as pilot:
                    ret = await t.lines(pilot, '#message', keys)

                t.assertEqual(ret, expected)

    async def test_task_gone(t) -> None:
        # The top of the page says why. The key takes the last line away.
        app = todo_app(t, t.source)
        keys = ((0, 'r'), (0.25, 'space'), (3, 'j'), (6, 'space'))

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'l')
            write(t.source, 'a-list')
            ret = await t.lines(pilot, '#message', keys)
            count = len(written(t.source))

        t.assertEqual(ret, [READ, '', '', ''])
        t.assertEqual(count, 0)

    async def test_read_again(t) -> None:
        keys = ((0, 'r'), (1, 'r'), (2, 'j'), (3, 'r'))
        for label, opens in PAGES.items():
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*opens)
                    ret = await t.lines(pilot, '#message', keys)

                t.assertEqual(ret, [READ, READ, '', READ])

    async def test_paste(t) -> None:
        before = file_texts(t.source)
        for label, opens in {**PAGES, 'help': ('question_mark',)}.items():
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*opens)
                    page = app.screen
                    app.post_message(Paste('eon\nyou\n'))
                    await unchanged(pilot)
                    line = shown(app, '#message')
                    is_same = app.screen is page
                    ret = await t.lines(pilot, '#message', ((0, 'j'),))

                t.assertEqual((line, is_same), (NO_PASTE, True))
                t.assertEqual(ret, [''])
                t.assertEqual(file_texts(t.source), before)

    async def test_refused_source(t) -> None:
        # The refusal stays at the top, and no line says that a list shows.
        for label, opens in PAGES.items():
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', TASK, *THREE)
                app = todo_app(t, source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await pilot.press(*opens)
                    source.rename(source_dir(t) / 'gone')
                    keys = ((0, 'r'), (1, 'a'))
                    ret = await t.lines(pilot, '#message', keys)
                    banner = shown(app, '#banner')

                t.assertEqual(ret, [READ, ''])
                t.assertIn('is not a btodo source', banner)

    async def test_refused_save(t) -> None:
        # The form refuses the first save of the last open subtask. The count
        # of the refused keys then starts again. After the user takes a change
        # back, the next save is a first one again.
        write(t.source, 'a-list', TASK, THREE[0])
        app = todo_app(t, t.source)
        soon = 'Wait 1 second without a key, then press ctrl+s again.'
        ret = []

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'l', 'D')
            for time, name in (
                (0, 'ctrl+s'),
                (0.5, 'ctrl+s'),
                (2, 'l'),
                (2.5, 'h'),
                (4, 'ctrl+s'),
                (4.5, 'ctrl+s'),
            ):
                await t.press(pilot, time, name)
                await unchanged(pilot)
                ret.append(shown(app, '#message'))

        t.assertEqual(ret, ['', soon, '', '', '', soon])
        t.assertEqual(written(t.source), [])

    async def lines(
        t,
        pilot: Pilot[None],
        selector: str,
        keys: tuple[tuple[float, str], ...],
    ) -> list[str]:
        """The text of the widget `selector` after each of `keys`."""
        lines = []
        for time, name in keys:
            await t.press(pilot, time, name)
            lines.append(shown(pilot.app, selector))
        return lines

    async def press(t, pilot: Pilot[None], time: float, name: str) -> None:
        """Press a key, `time` seconds after the start of the test."""
        await press_at(pilot, t.start + time, name)
