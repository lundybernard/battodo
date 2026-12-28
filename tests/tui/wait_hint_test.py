"""End-to-end tests of what a screen says of a key.

The key came too soon, or the page shows no other sign of what it did. Each
key has a time of its own, so no test waits for one.
"""

from unittest import IsolatedAsyncioTestCase

from textual.events import ScreenResume
from textual.pilot import Pilot

from tests.sources import source_dir, write

from .apps import painted, shown, todo_app
from .closes import after_real_keys, questions, unchanged, written
from .form_fields import forms
from .home_test import empty_list, home_source
from .outline_test import TASK, THREE
from .tick_test import press_at

EDIT = 'Wait 2 seconds without a key, then press e again.'
ADD = 'Wait 1 second without a key, then press o again.'
YES = 'Wait 1 second without a key, then press y again.'
LEAVE = 'Wait 1 second without a key, then press escape again.'
TEXT = 'Wait 2 seconds without a key, then press space again.'
SECOND = 'Press space a second time, after 1 second without a key.'
NO_LINE = 'No list or task is under the cursor.'
EVERY = 'Every list shows.'
VIEW = 'The usual lists show again.'
NO_SUBTASK = 'This task has no subtask to tick.'
READ = 'The source is read again.'
NO_ID = (
    "'A task' takes no change here: it has no id. On the command line, a note "
    "gives it one: btodo task '<a part of its title>' note '<a note>'"
)
# The keys that open each page that takes `r`.
PAGES = {
    'home': (),
    'list': ('enter',),
    'task': ('j', 'enter'),
    'history': ('j', 'enter', 'i'),
}


class WaitHintTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the line of a key, on each screen."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        t.start = after_real_keys()

    async def test_edit(t) -> None:
        for label, keys, expected in (
            (
                'after a letter',
                ((0, 'r'), (1, 'e'), (1.5, 'e'), (2, 'e')),
                [
                    READ,
                    EDIT,
                    f'{EDIT} 2 keys refused.',
                    f'{EDIT} 3 keys refused.',
                ],
            ),
            (
                'another key that is refused',
                ((0, 'r'), (0.25, 'o'), (0.5, 'e')),
                [READ, ADD, f'{EDIT} 2 keys refused.'],
            ),
            (
                'a key in between that is taken',
                ((0, 'r'), (0.25, 'e'), (0.5, 'e'), (1, 'j'), (1.25, 'e')),
                [READ, EDIT, f'{EDIT} 2 keys refused.', '', EDIT],
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter')
                    ret = await t.lines(pilot, '#message', keys)
                    # Each refused `e` starts its 2 seconds again.
                    await t.press(pilot, keys[-1][0] + 2, 'e')
                    count = forms(app)

                t.assertEqual(ret, expected)
                t.assertEqual(count, 1)

    async def test_edit_after_enter(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j')
            await t.press(pilot, 0, 'enter')
            ret = await t.lines(
                pilot, '#message', ((0.25, 'e'), (2.1875, 'e'))
            )
            early = forms(app)
            await t.press(pilot, 4.1875, 'e')
            late = forms(app)

        t.assertEqual(ret, [EDIT, f'{EDIT} 2 keys refused.'])
        t.assertEqual((early, late), (0, 1))

    async def test_space_after_open(t) -> None:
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

    async def test_add_on_list(t) -> None:
        app = todo_app(t, t.source)
        keys = ((0.25, 'o'), (0.75, 'o'), (1.25, 'o'), (2, 'j'), (2.25, 'o'))
        again = f'{ADD} 2 keys refused.'

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('enter')
            await t.press(pilot, 0, 'j')
            ret = await t.lines(pilot, '#message', keys)
            await t.press(pilot, 2.5, 'o')
            # A return to the page shows it again: the line goes away.
            app.screen.post_message(ScreenResume())
            await pilot.pause()
            anew = await t.lines(pilot, '#message', ((2.75, 'o'),))
            await t.press(pilot, 3.75, 'o')
            count = forms(app)

        # The line stays below a key that moves the cursor.
        third = f'{ADD} 3 keys refused.'
        t.assertEqual(ret, [ADD, again, third, third, ADD])
        t.assertEqual(anew, [ADD])
        t.assertEqual(count, 1)

    async def test_yes(t) -> None:
        app = todo_app(t, t.source)
        keys = ((0.25, 'y'), (0.75, 'y'), (1, 'j'), (1.25, 'y'))
        again = f'{YES} 2 keys refused.'

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter')
            await t.press(pilot, 0, 'd')
            ret = await t.lines(pilot, '#message', keys)
            asked = (questions(app), len(written(t.source)))
            await t.press(pilot, 2.25, 'y')
            await unchanged(pilot)
            closed = questions(app)

        t.assertEqual(ret, [YES, again, again, YES])
        t.assertEqual((asked, closed), ((1, 0), 0))

    async def test_narrow_screen(t) -> None:
        # Each line takes one row, as wide as the screen, less its two edges.
        for label, opens, keys, selector, *expected in (
            (
                'a pause',
                ('j', 'enter'),
                ((0, 'r'), (0.25, 'e'), (0.5, 'e')),
                '#message',
                'Wait 2 seconds without a key, then pr…',
                f'{EDIT} 2 keys …',
            ),
            (
                'a second press',
                ('j', 'enter'),
                ((0, 'r'), (0.25, 'o'), (5, 'space')),
                '#message',
                'Press space a second time, after 1 se…',
                f'{SECOND} …',
            ),
            (
                'a list',
                ('enter',),
                ((0, 'j'), (0.25, 'o'), (0.5, 'o')),
                '#message',
                'Wait 1 second without a key, then pre…',
                f'{ADD} 2 keys r…',
            ),
            (
                'a question',
                ('j', 'enter', 'd'),
                ((0, 'j'), (0.25, 'y'), (0.5, 'y')),
                '#message',
                'Wait 1 second without a key, then pre…',
                f'{YES} 2 keys r…',
            ),
            (
                'a form',
                ('j', 'enter'),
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
        # This line is no wait line: it adds nothing to a count.
        again = f'{ADD} 2 keys refused.'
        for label, opens, keys, expected in (
            (
                'the page of an empty list',
                ('a', 'enter'),
                ((0.25, 'o'), (0.5, 'o'), (0.75, 'enter'), (1, 'o')),
                [ADD, again, NO_LINE, ADD],
            ),
            (
                'an empty home page',
                (),
                ((0.25, 'o'), (0.5, 'o'), (1.5, 'a'), (1.75, 'o')),
                [NO_LINE, NO_LINE, EVERY, ADD],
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
            (
                'keys that are refused',
                ((0, 'a'), (0.25, 'o'), (0.5, 'o'), (0.75, 'a'), (1, 'o')),
                [EVERY, ADD, f'{ADD} 2 keys refused.', VIEW, ADD],
            ),
            (
                'a refused key, then a list and back',
                ((0, 'a'), (0.25, 'o'), (2, 'enter'), (5, 'escape')),
                [EVERY, ADD, '', ''],
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, home_source(t))

                async with app.run_test(size=(80, 24)) as pilot:
                    ret = await t.lines(pilot, '#message', keys)

                t.assertEqual(ret, expected)

    async def test_no_subtask(t) -> None:
        for label, opens, keys, expected in (
            (
                'a space that the page takes',
                'enter',
                ((5, 'space'), (6, 'j'), (8.5, 'space'), (8.75, 'o')),
                [NO_SUBTASK, '', NO_SUBTASK, ADD],
            ),
            # The user holds the second one. No `space` counts as refused.
            (
                'a space that the guard keeps',
                'l',
                ((5, 'r'), (5.25, 'space'), (5.5, 'space'), (5.75, 'o')),
                [READ, NO_SUBTASK, NO_SUBTASK, ADD],
            ),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', TASK)
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j')
                    await t.press(pilot, 0, opens)
                    ret = await t.lines(pilot, '#message', keys)

                t.assertEqual(ret, expected)

    async def test_refusal_stays(t) -> None:
        write(t.source, 'a-list', '- [ ] A task')
        app = todo_app(t, t.source)
        keys = ((0, 'e'), (0.25, 'space'))

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('j', 'enter')
            ret = await t.lines(pilot, '#banner', keys)
            line = shown(app, '#message')

        t.assertEqual((ret, line), ([NO_ID, NO_ID], NO_SUBTASK))

    async def test_task_gone(t) -> None:
        # The top of the page says why, for a key that the page takes or not.
        app = todo_app(t, t.source)
        keys = ((0, 'r'), (0.25, 'space'), (3, 'j'), (6, 'space'))

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter')
            write(t.source, 'a-list')
            ret = await t.lines(pilot, '#message', keys)
            count = len(written(t.source))

        t.assertEqual(ret, [READ, READ, '', ''])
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
