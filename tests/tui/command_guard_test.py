"""End-to-end tests of what can come between the keys of a command.

That is a paste, a click, and the end of a write. A test of a time gives each
key a time of its own, so it does not wait.
"""

from pathlib import Path
from time import monotonic
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.events import MouseDown, MouseUp, Paste
from textual.widget import Widget

from battodo.lock import SourceLock
from battodo.tui.app import TodoApp
from battodo.tui.key_table import COMMANDS, Command
from battodo.tui.line_list import LineList
from tests.pinned_keys import quick_tick, show_entries
from tests.sources import source_dir, write

from .apps import todo_app
from .closes import (
    after_real_keys,
    key_at,
    keys_of,
    no_quiet_time,
    press_with_pause,
    settled,
    unchanged,
    written,
)
from .command_line_test import (
    HINT,
    HOME,
    STEPS,
    TASK_PAGE,
    State,
    command,
    state,
)
from .form_fields import no_burst
from .go_up_test import pages
from .outline_test import TASK, THREE, under_cursor
from .tick_test import press_at

LIST_PAGE = ['home', 'list']
FORM = [*TASK_PAGE, 'form']
AGAIN = 'Press enter again to run it.'
PASTED = 'Nothing is pasted: type the command.'


class CommandGuardTests(IsolatedAsyncioTestCase):
    """End-to-end tests for an open battodo.tui.command_line.CommandLine."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE, '- [ ] Another task')

    async def test_paste(t) -> None:
        for page, steps in STEPS.items():
            with t.subTest(page):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*steps, *':q')
                    before = pages(app)
                    app.post_message(Paste('\n:q\nd'))
                    await unchanged(pilot)
                    ret = state(app)
                    await pilot.press('j')
                    after = state(app)

                t.assertEqual(ret, State(None, before, '', PASTED))
                t.assertEqual(after, State(None, before, '', ''))

    async def test_click(t) -> None:
        show_entries(t, 'add')
        # The first click closes the command line, and the second one acts.
        for label, page, y, expected in (
            ('a key of the footer', 'task', None, FORM),
            ('a line of the page', 'home', 1, TASK_PAGE),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*STEPS[page])
                    before = pages(app)
                    if y is None:
                        widget, place = footer_key(app, 'o'), (0, 0)
                    else:
                        widget, place = app.screen.query_one(LineList), (5, y)
                    await pilot.press(*':q')
                    await pilot.click(widget, offset=place)
                    await unchanged(pilot)
                    ret = state(app)
                    await pilot.click(widget, offset=place)
                    await unchanged(pilot)
                    after = pages(app)

                t.assertEqual(ret, State(None, before, '', ''))
                t.assertEqual(after, expected)

        with t.subTest('a subtask'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*STEPS['task'], ':')
                row = app.screen.query('SubtaskRow')[2]
                await pilot.click(row)
                ret = state(app)
                first, _ = under_cursor(app)
                await pilot.click(row)
                second, _ = under_cursor(app)

            t.assertEqual(ret, State(None, TASK_PAGE, '', ''))
            t.assertEqual((first, second), ('[ ] One', '[ ] Three'))

    async def test_click_after_keys(t) -> None:
        show_entries(t, 'add')
        # The program handles the letter after the click arrives.
        for by_mouse in (False, True):
            with t.subTest(by_mouse=by_mouse):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*STEPS['task'], ':')
                    app.post_message(key_at(monotonic(), 'd'))
                    if by_mouse:
                        x, y = footer_key(app, 'o').region.offset
                        for event in (MouseDown, MouseUp):
                            app.post_message(
                                event(None, x, y, 0, 0, 1, False, False, False)
                            )
                    else:
                        app.simulate_key('o')
                    await unchanged(pilot)
                    ret = state(app)

                t.assertEqual(ret, State(None, TASK_PAGE, '', ''))

    async def test_click_on_quit(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(':')
            app.simulate_key('ctrl+q')
            await unchanged(pilot)
            ret = app.return_code

        t.assertIsNone(ret)

    async def test_write_end(t) -> None:
        # The write closes the page of the task. The keys that follow go on in
        # the command line of the list below.
        quick_tick(t)
        no_quiet_time(t)
        no_burst(t)
        for label, before, after, expected in (
            ('letters', ':q', 'jd', (LIST_PAGE, ':qjd')),
            ('an enter', ':q', '\n', (LIST_PAGE, f':q  {AGAIN}')),
            ('an unknown one', ':', 'z\n', (LIST_PAGE, f':z  {AGAIN}')),
            ('two enters', ':x', '\n\n', (HOME, '')),
            ('no letter', ':', '\n', (LIST_PAGE, '')),
            ('an escape', ':q', '\x1b', (LIST_PAGE, '')),
            ('a deleted text', ':q', '\b', (LIST_PAGE, HINT)),
            (
                'a later command',
                ':q',
                '\x1b:h\n',
                ([*LIST_PAGE, 'help'], ''),
            ),
        ):
            with t.subTest(label):
                source = one_step(t)
                app = todo_app(t, source)
                names = {'\n': 'enter', '\x1b': 'escape', '\b': 'backspace'}

                async with app.run_test(size=(80, 24)) as pilot:
                    await press_with_pause(pilot, 'enter', 'l', 'g', 'space')
                    await settled(pilot)
                    with SourceLock(source):
                        await pilot.press('y', *before)
                    await unchanged(pilot)
                    keys = [names.get(each, each) for each in after]
                    await pilot.press(*keys)
                    await unchanged(pilot)
                    ret = (pages(app), command(app))

                t.assertEqual(ret, expected)

        with t.subTest('the home page below'):
            source = one_step(t)
            app = todo_app(t, source)

            async with app.run_test(size=(80, 24)) as pilot:
                await press_with_pause(pilot, 'j', 'l', 'g', 'space')
                await settled(pilot)
                with SourceLock(source):
                    await pilot.press('y', *':q')
                await unchanged(pilot)
                await pilot.press('enter')
                await unchanged(pilot)
                home = (pages(app), command(app))

            t.assertEqual(home, (HOME, f':q  {AGAIN}'))

        with t.subTest('a click'):
            source = one_step(t)
            app = todo_app(t, source)

            async with app.run_test(size=(80, 24)) as pilot:
                await press_with_pause(pilot, 'enter', 'l', 'g', 'space')
                await settled(pilot)
                with SourceLock(source):
                    await pilot.press('y', *':q')
                await unchanged(pilot)
                await pilot.click(LineList, offset=(5, 0))
                await unchanged(pilot)
                click = (pages(app), command(app))

            t.assertEqual(click, (LIST_PAGE, ''))

        with t.subTest('the page stays'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await press_with_pause(pilot, *STEPS['task'])
                with SourceLock(t.source):
                    await pilot.press('g', 'space', *':x')
                await unchanged(pilot)
                during = (pages(app), command(app), len(written(t.source)))
                await pilot.press('enter')
                await unchanged(pilot)
                last = pages(app)

            t.assertEqual(during, (TASK_PAGE, ':x', 1))
            t.assertEqual(last, HOME)

    async def test_quit_all(t) -> None:
        no_burst(t)
        for page, steps in STEPS.items():
            for text in (':q', ':qa'):
                with t.subTest(page, text=text):
                    app = todo_app(t, t.source)

                    async with app.run_test(size=(80, 24)) as pilot:
                        await pilot.press(*steps, *text, 'enter')

                    t.assertEqual(app.return_code, 0)

    async def test_quit_all_in_write(t) -> None:
        quick_tick(t)
        no_burst(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await press_with_pause(pilot, *STEPS['task'])
            with SourceLock(t.source):
                await pilot.press('g', 'space', *':qa', 'enter')
                during = (app.return_code, len(written(t.source)))
            await settled(pilot)
        ret = (app.return_code, len(written(t.source)))

        t.assertEqual((during, ret), ((None, 0), (0, 1)))

    async def test_quit_all_time(t) -> None:
        # The gap before each key, the `:` included, and the last row.
        asks, short = f':qa  {AGAIN}', f':q  {AGAIN}'
        for label, text, gaps, code, line in (
            ('one letter apart', ':qa', (0, 0.0625, 0.01, 0.0625), 0, ''),
            ('no letter apart', ':qa', (0, 0.001, 0.001, 0.08), None, asks),
            ('an enter at once', ':qa', (0, 1, 1, 0.01), None, asks),
            ('a second enter', ':qa', (0, 0.001, 0.001, 0.08, 0.2), 0, ''),
            ('two enters at once', ':qa', (0, 1, 1, 0.01, 0.01), None, asks),
            ('the short name, apart', ':q', (0, 0.0625, 0.0625), 0, ''),
            ('the short name at once', ':q', (0, 0.001, 0.08), None, short),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)
                time = after_real_keys()
                keys = keys_of(f'{text}\n\n')

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*STEPS['task'])
                    for gap, key in zip(gaps, keys):
                        time += gap
                        await press_at(pilot, time, key)
                    ret = (
                        app.return_code,
                        command(app) if code is None else '',
                    )

                t.assertEqual(ret, (code, line))

    async def test_paste_without_marks(t) -> None:
        # The rest of the text goes on in the command line.
        for page in STEPS:
            for text in (':q', ':qa'):
                with t.subTest(page, text=text):
                    app = todo_app(t, t.source)
                    start = after_real_keys()

                    async with app.run_test(size=(80, 24)) as pilot:
                        await pilot.press(*STEPS[page])
                        before = pages(app)
                        for n, key in enumerate(keys_of(f'{text}\nd x')):
                            app.post_message(key_at(start + n / 1024, key))
                        await unchanged(pilot)
                        ret = (state(app), len(written(t.source)))

                    t.assertEqual((ret[0].code, ret[0].pages), (None, before))
                    t.assertEqual((ret[0].command, ret[1]), (f'{text}d x', 0))

    async def test_write_end_time(t) -> None:
        # The keys of one command, before and after the end of a write.
        quick_tick(t)
        no_quiet_time(t)
        source = one_step(t)
        app = todo_app(t, source)
        start = after_real_keys()

        async with app.run_test(size=(80, 24)) as pilot:
            opens = ((0, 'enter'), (3, 'l'), (5, 'g'), (6, 'space'))
            for time, key in opens:
                await press_at(pilot, start + time, key)
            with SourceLock(source):
                app.post_message(key_at(start + 9, 'y'))
                for time, key in ((10, 'colon'), (11, 'q'), (12, 'a')):
                    app.post_message(key_at(start + time, key))
                await pilot.pause()
            await unchanged(pilot)
            lines = []
            for late in (12.01, 12.02):
                await press_at(pilot, start + late, 'enter')
                lines.append((pages(app), command(app)))
            await press_at(pilot, start + 12.5, 'enter')

        t.assertEqual(lines, [(LIST_PAGE, f':qa  {AGAIN}')] * 2)
        # The tick completes the task too.
        t.assertEqual((app.return_code, len(written(source))), (0, 2))

    async def test_save_after_keys(t) -> None:
        # The first key asks for a form, which opens behind the keys that wait.
        # The command line has them by then.
        for key in ('d', 'x'):
            with t.subTest(key):
                source = source_dir(t)
                write(source, 'a-list', TASK, *THREE)
                app = todo_app(t, source)
                start = after_real_keys()
                counts = []

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*STEPS['task'])
                    for n, each in enumerate(keys_of(f'{key}:{key}')):
                        app.post_message(key_at(start + n / 1024, each))
                    await unchanged(pilot)
                    for pause in (0.5, 1.0):
                        await press_at(pilot, start + pause, 'ctrl+s')
                        await unchanged(pilot)
                        counts.append(len(written(source)))

                t.assertEqual(counts, [0, 1])

    async def test_not_here(t) -> None:
        # No page has an entry for this row.
        row = Command(('zz',), 'do nothing')
        t.enterContext(patch.dict(COMMANDS, {'nowhere': row}))
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*':zz', 'enter')
            ret = state(app)

        line = "On this screen, ':zz' does nothing."
        t.assertEqual(ret, State(None, HOME, '', line))


def footer_key(app: TodoApp, name: str) -> Widget:
    """The key `name` in the footer."""
    keys = app.screen.query('FooterKey')
    return next(each for each in keys if getattr(each, 'key', '') == name)


def one_step(t: IsolatedAsyncioTestCase) -> Path:
    """A source whose first task has one open subtask."""
    source = source_dir(t)
    write(source, 'a-list', TASK, THREE[0], '- [ ] Another task')
    return source
