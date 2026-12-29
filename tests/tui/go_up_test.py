"""End-to-end tests of the `q` that goes up one page, and ends no program."""

from asyncio import sleep
from collections.abc import Sequence
from pathlib import Path
from time import monotonic
from unittest import IsolatedAsyncioTestCase

from battodo.lock import SourceLock
from battodo.tui.app import TodoApp
from battodo.tui.screens import LineList
from tests.pinned_keys import PINNED, pin_keys, quick_tick
from tests.sources import source_dir, write

from .apps import footer, painted, shown, table_app, todo_app
from .closes import (
    after_real_keys,
    key_at,
    no_burst_time,
    no_quiet_time,
    settled,
    unchanged,
    written,
)
from .look_test import page
from .outline_test import TASK, THREE

HINT = 'Press ctrl+q to quit, or type :qa.'


class GoUpTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the `q` of battodo.tui.key_table.TABLE."""

    maxDiff = None

    async def asyncSetUp(t) -> None:
        t.source = source_dir(t)
        one, two, three = THREE
        steps = (one, two.replace('[ ]', '[x]'), three)
        write(t.source, 'a-list', TASK, *steps, '- [ ] Another task')
        no_quiet_time(t)
        no_burst_time(t)

    async def test_pages(t) -> None:
        home, a_list, task = 'HomeScreen', 'ListScreen', 'TaskScreen'
        for label, steps, below in (
            ('a list', ['enter', 'j'], [home]),
            ('a task of the home page', ['j', 'enter', 'j'], [home]),
            ('a task of a list', ['enter', 'j', 'enter'], [home, a_list]),
            ('a history', ['j', 'enter', 'j', 'i'], [home, task]),
            ('the help of the home page', ['j', '?'], [home]),
            ('the help of a task', ['j', 'enter', 'j', '?'], [home, task]),
            ('a question', ['j', 'enter', 'j', 'space'], [home, task]),
            ('the form of a close', ['j', 'enter', 'j', 'd'], [home, task]),
        ):
            with t.subTest(label):
                ret = await t._after(*steps, 'q')
                expected = await t._after(*steps, 'escape')

                t.assertEqual(ret[:3], (None, below, []))
                t.assertEqual(ret, expected)

    async def _after(
        t, *keys: str
    ) -> tuple[int | None, list[str], list[tuple[str, str, str, str]], str]:
        """What stands after `keys`: the exit code, the pages, the journal.

        The painted screen comes last.
        """
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*keys)
            await unchanged(pilot)
            return app.return_code, pages(app), written(t.source), page(app)

    async def test_home(t) -> None:
        for label, key, hint in (
            ('q names the key that quits', 'q', HINT),
            ('another key that goes back does nothing', 'h', ''),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(key)
                    await unchanged(pilot)
                    code = app.return_code
                    ret = shown(app, '#message').strip()
                    await pilot.press('r')
                    after = shown(app, '#message')

                t.assertEqual((code, ret), (None, hint))
                t.assertEqual(after, 'The source is read again.')

    async def test_other_key(t) -> None:
        pin_keys(t, {**PINNED, 'quit': ('f10',)})
        app = table_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('q')
            ret = shown(app, '#message').strip()

        t.assertEqual(ret, 'Press f10 to quit, or type :qa.')

    async def test_footer(t) -> None:
        for label, steps, expected in (
            ('the home page names the key that quits', [], ['^q Quit']),
            ('a list', ['enter'], []),
            ('a task', ['j', 'enter'], []),
            ('a history', ['j', 'enter', 'i'], []),
            ('a help', ['?'], []),
            ('a question', ['j', 'enter', 'j', 'space'], []),
            ('a form', ['o'], []),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*steps)
                    keys = await footer(pilot)

                ret = [key for key in keys if key.endswith('Quit')]
                t.assertEqual(ret, expected)

    async def test_fast_keys(t) -> None:
        start = after_real_keys()
        for label, steps in (
            ('from a history', ['enter', 'j', 'enter', 'i']),
            ('from a question', ['enter', 'enter', 'j', 'space']),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*steps)
                    for n in range(8):
                        app.post_message(key_at(start + n / 64, 'q'))
                    await unchanged(pilot)
                    # The hint is the last row of the screen.
                    hint = page(app).splitlines()[-1].strip()
                    ret = (app.return_code, pages(app), hint)

                t.assertEqual(ret, (None, ['HomeScreen'], HINT))
                t.assertEqual(written(t.source), [])

    async def test_unbuilt_page(t) -> None:
        start, home, a_list = after_real_keys(), 'HomeScreen', 'ListScreen'
        rets = []
        # One of these counts closes the task before it has its widgets.
        for turns in range(8):
            with t.subTest('the program goes on', turns=turns):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('enter')
                    app.post_message(key_at(start, 'enter'))
                    for _ in range(turns):
                        await sleep(0)
                    app.post_message(key_at(start + 1, 'q'))
                    await unchanged(pilot)
                    ret = (app.return_code, pages(app))

                # The second key closes the list if the task is not open yet.
                t.assertIn(ret, ((None, [home]), (None, [home, a_list])))
                rets.append(ret[1])

        # The counts span the moment that the task opens.
        t.assertEqual((rets[0], rets[-1]), ([home], [home, a_list]))

    async def test_cursor(t) -> None:
        source = long_source(t)
        refused = ['j', 'enter', 'd', 'escape', 'G']
        for size in ((80, 24), (60, 15), (40, 10)):
            for label, steps in (
                ('the first line', ['g']),
                ('a line in the middle', ['G', *['k'] * 15]),
                ('the last line', ['G']),
                ('below a long message', refused),
            ):
                with t.subTest(label, size=size):
                    app = todo_app(t, source, top='50')

                    async with app.run_test(size=size) as pilot:
                        await pilot.press(*steps)
                        await unchanged(pilot)
                        before = under_cursor(app)
                        await pilot.press('q')
                        await unchanged(pilot)
                        line = shown(app, '#message').strip()
                        ret = (line, under_cursor(app))

                    t.assertNotEqual(before, '')
                    t.assertEqual(ret, (HINT, before))

    async def test_early_key(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter', 'j', 'space')
            app.post_message(key_at(monotonic() - 60, 'q'))
            await unchanged(pilot)
            ret = pages(app)

        t.assertEqual(ret, ['HomeScreen', 'TaskScreen', 'QuestionScreen'])

    async def test_write(t) -> None:
        quick_tick(t)
        for keys, below in (
            (['q'], ['HomeScreen', 'ListScreen']),
            (['escape'], ['HomeScreen', 'ListScreen']),
            (['q'] * 3, ['HomeScreen']),
        ):
            with t.subTest(keys=keys):
                source = source_dir(t)
                write(source, 'a-list', TASK, THREE[0], '- [ ] Another task')
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('enter', 'enter', 'space')
                    await settled(pilot)
                    with SourceLock(source):
                        await pilot.press('y', *keys)
                        during = (app.return_code, pages(app))
                    await unchanged(pilot)
                    after = (app.return_code, pages(app))

                t.assertEqual((during, after), ((None, below), (None, below)))
                t.assertEqual(len(written(source)), 2)


def pages(app: TodoApp) -> list[str]:
    """The name of each screen, from the home page up."""
    return [type(each).__name__ for each in app.screen_stack]


def long_source(t: IsolatedAsyncioTestCase) -> Path:
    """A list with more tasks than a screen has rows. No task has an id."""
    source = source_dir(t)
    write(source, 'a-list', *(f'- [ ] T{n} [P:{n}]' for n in range(40)))
    return source


def under_cursor(app: TodoApp) -> str:
    """What the screen paints of the line under the cursor, or ''."""
    lines = app.screen.query_one(LineList)
    rows: Sequence[str] = painted(app, 'LineList').splitlines()
    y = (lines.highlighted or 0) - lines.scroll_offset.y
    # The scrollbar stands at the end of the row.
    return rows[y][:-2].strip() if 0 <= y < len(rows) else ''
