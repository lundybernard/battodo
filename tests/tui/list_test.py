"""End-to-end tests of the list screen, with no terminal behind it."""

from asyncio import sleep
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from rich.style import Style
from textual.events import Click

from battodo.tui.line_list import LineList
from tests.sources import source_dir, write

from .apps import action_of, cursor, shown, todo_app, toned
from .closes import unchanged
from .go_up_test import pages
from .lines import cursor_title
from .outline_test import colors

HOME = """\
A list
   3.0   3.0        One
… and 2 more"""
TITLE = 'A list — a-list'
IN_FULL = """\
   3.0   3.0        One
   2.0   2.0        Two
   1.0   1.0        Three"""


class ListScreenTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.line_pane.ListPane."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(
            t.source,
            'a-list',
            '- [ ] One [P:3]',
            '- [ ] Two [P:2]',
            '- [ ] Three [P:1]',
        )
        write(t.source, 'attic', '- [ ] A parked task [P:2]', parked=True)

    async def test_open(t) -> None:
        parked = '   2.0   2.0        A parked task'
        for label, keys, heading, lines in (
            ('Enter on a heading', ['enter'], TITLE, IN_FULL),
            ('l on a heading', ['l'], TITLE, IN_FULL),
            ('the count of the rest', ['G', 'enter'], TITLE, IN_FULL),
            (
                'a parked list',
                ['a', 'G', 'k', 'enter'],
                'Attic (parked) — attic',
                parked,
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source, top='1')

                async with app.run_test(size=(70, 24)) as pilot:
                    home = shown(app, 'LineList')
                    await pilot.press(*keys)
                    ret = (shown(app, '#heading'), shown(app, 'LineList'))

                t.assertEqual(home, HOME)
                t.assertEqual(ret, (heading, lines))

    async def test_late_task(t) -> None:
        write(
            t.source,
            'a-list',
            '- [ ] Late [P:4] [DUE:2026-08-04]',
            '- [ ] Due on the day [P:2] [DUE:2026-08-05]',
            '- [ ] Not dated [P:1]',
        )
        app = todo_app(t, t.source)

        async with app.run_test(size=(70, 24)) as pilot:
            await unchanged(pilot)
            lines = app.screen.query_one(LineList)
            home = [toned(lines, y) for y in range(1, 4)]
            await pilot.press('enter')
            await unchanged(pilot)
            lines = app.screen.query_one(LineList)
            ret = [toned(lines, y) for y in range(3)]
            grounds = colors(lines, 0)
            await pilot.press('j')
            below = toned(lines, 0)

        t.assertEqual(home, [['OVERDUE'], [], []])
        # The cursor stands on the line of the late task, then below it.
        t.assertEqual(ret, [['OVERDUE'], [], []])
        # The background of the cursor line, and that of the date.
        t.assertEqual(len(grounds), 2)
        t.assertEqual(below, ['OVERDUE'])

    async def test_open_twice(t) -> None:
        for opens, expected in (
            ((), ['home', 'list']),
            (('enter',), ['home', 'list', 'task']),
        ):
            for label, *ways in (
                ('two keys', press, press),
                ('two clicks', click, click),
                ('a click, then a key', click, press),
            ):
                with t.subTest(label, opened=expected[-1]):
                    app = todo_app(t, t.source)

                    async with app.run_test() as pilot:
                        await pilot.press(*opens)
                        lines = app.screen.query_one(LineList)
                        # Both wait in the queue of the list.
                        for way in ways:
                            way(lines)
                        await unchanged(pilot)
                        ret = pages(app)

                    t.assertEqual(ret, expected)

    async def test_lines_change(t) -> None:
        app = todo_app(t, t.source, top='1')

        async with app.run_test() as pilot:
            await pilot.press('a', 'G', 'k')
            home = app.screen
            lines = home.query_one(LineList)
            before = lines.option_count
            # Both keys arrive before the first one opens the list.
            lines.action_select()
            await app.run_action(action_of(home, 'every_list'), home)
            after = lines.option_count
            await pilot.pause()
            ret = shown(app, '#heading')

        t.assertLess(after, before)
        t.assertEqual(ret, 'Attic (parked) — attic')

    async def test_fast_keys(t) -> None:
        app = todo_app(t, t.source)
        # At the period of `todo_app`, the keys of the burst pass before the
        # first list opens, and the test ends on another page.
        t.enterContext(patch('textual.screen.UPDATE_PERIOD', 1 / 60))

        async with app.run_test() as pilot:
            # Each key arrives before the screen of the last one is complete.
            for key in ('l', 'h', 'l', 'h'):
                app.simulate_key(key)
                await sleep(0)
            await pilot.press('h', 'l')
            ret = shown(app, '#heading')

        t.assertEqual(ret, TITLE)

    async def test_back(t) -> None:
        for key in ('escape', 'h'):
            with t.subTest(key):
                app = todo_app(t, t.source, top='1')

                async with app.run_test(size=(70, 24)) as pilot:
                    await pilot.press('G', 'enter')
                    opened = len(app.screen_stack)
                    await pilot.press(key)
                    ret = (len(app.screen_stack), cursor(app))
                    await pilot.press(key)
                    depth = len(app.screen_stack)

                t.assertEqual(opened, 2)
                t.assertEqual(ret, (1, '… and 2 more'))
                t.assertEqual(depth, 1)

    async def test_keys(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('enter')
            for key, line in (
                ('G', 'Three'),
                ('g', 'One'),
                ('j', 'Two'),
                ('k', 'One'),
                ('down', 'Two'),
                ('up', 'One'),
            ):
                with t.subTest(key):
                    await pilot.press(key)
                    ret = cursor_title(app)
                    t.assertEqual(ret, line)
            await pilot.press('ctrl+q')

        t.assertEqual(app.return_code, 0)

    async def test_read_again(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(70, 24)) as pilot:
            await pilot.press('enter')
            write(t.source, 'a-list', '- [ ] Four [P:4]')
            await pilot.press('r')
            changed = shown(app, 'LineList')
            (t.source / 'a-list.md').unlink()
            await pilot.press('r')
            gone = (shown(app, '#banner'), shown(app, 'LineList'))
            await pilot.press('escape')
            home = shown(app, 'LineList')

        t.assertEqual(changed, '   4.0   4.0        Four')
        t.assertEqual(gone, ('this list is not in the source any more', ''))
        t.assertEqual(home, '')


def press(lines: LineList) -> None:
    """Open the line under the cursor, as a key does."""
    lines.call_later(lines.action_select)


def click(lines: LineList) -> None:
    """Click the first line."""
    style = Style(meta={'option': 0})
    lines.post_message(
        Click(lines, 5, 0, 0, 0, 1, False, False, False, style=style)
    )
