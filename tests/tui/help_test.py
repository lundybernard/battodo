"""End-to-end tests of the help page, with no terminal behind it."""

from dataclasses import replace
from re import match
from time import monotonic
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from battodo.lock import SourceLock
from battodo.tui.app import TodoApp
from battodo.tui.help_page import CommandList
from battodo.tui.key_table import COMMANDS, TABLE
from tests.pinned_keys import PINNED, pin_keys, quick_tick
from tests.sources import source_dir, write

from .apps import (
    copied,
    cursor,
    painted,
    shown,
    table_app,
    todo_app,
)
from .closes import (
    key_at,
    no_burst_time,
    no_quiet_time,
    press_with_pause,
    unchanged,
    until,
    written,
)
from .form_fields import forms, typed
from .go_up_test import pages
from .outline_test import TASK, THREE, under_cursor
from .shipped_keys_test import PAGES, key_of

# The keys that open each page with a help page.
STEPS = {
    'home': (),
    'list': ('enter',),
    'task': ('j', 'l'),
    'history': ('j', 'l', 'i'),
}


class HelpPaneTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.help_pane.HelpPane."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE, '- [ ] Another task')

    async def test_pages(t) -> None:
        for page, expected in (
            (
                'home',
                (
                    'Help: home screen',
                    'j/↓     move down',
                    'l/→     open the list or the task',
                    'J       scroll a long message at the top down',
                    'q       on the home screen: say how to quit',
                    '^q/^c   quit. While text is selected, ctrl+c copies it',
                ),
            ),
            (
                'list',
                (
                    'Help: list',
                    'l/→        open the list or the task',
                    'h/←/esc/q  go back',
                ),
            ),
            (
                'task',
                (
                    'Help: task',
                    'e          on a task: open the form that changes it',
                ),
            ),
            (
                'history',
                (
                    'Help: task history',
                    'G/end      go to the last line',
                    'h/←/esc/q  go back',
                    'pgdn       move down by a page',
                    'pgup       move up by a page',
                ),
            ),
        ):
            with t.subTest(page):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*STEPS[page], '?')
                    lines = help_lines(app)

                ret = tuple(line for line in lines if line in expected)
                t.assertEqual(ret, expected)

    async def test_how_to_quit(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 40)) as pilot:
            await pilot.press('?')
            lines = help_lines(app)

        # The rows with a fixed key follow the rows with one that can change.
        ret = lines[lines.index('pgdn    move down by a page') - 1]
        t.assertEqual(ret, 'q       on the home screen: say how to quit')

    async def test_shipped_table(t) -> None:
        for page in STEPS:
            with t.subTest('a text for each action of the page', page=page):
                steps, rows = PAGES[page]
                app = table_app(t, t.source)

                async with app.run_test(size=(120, 40)) as pilot:
                    await pilot.press(*(key_of(step) for step in steps))
                    await pilot.press(key_of('help'))
                    lines = shown(app, '#help').splitlines()

                ret = sorted(line.split(maxsplit=1)[1] for line in lines[1:])
                texts = [TABLE[row].help_text for row in rows]
                t.assertEqual(ret, sorted(texts))

    async def test_changed_table(t) -> None:
        pin_keys(
            t,
            {
                **PINNED,
                'done': ('x',),
                'scratch': ('d',),
                'read_again': ('r', 'f5'),
                'help': ('f1',),
            },
        )
        app = table_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'l', 'f1')
            ret = shown(app, '#help').splitlines()

        for line in (
            'x          on a task: open the form that closes it, as Complete',
            'd          on a task: open the form that closes it, as scratched',
            'r/f5       read the source again',
        ):
            t.assertIn(line, ret)

    async def test_commands(t) -> None:
        for page, steps in STEPS.items():
            with t.subTest('the commands stand below the keys', page=page):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 40)) as pilot:
                    await pilot.press(*steps, '?')
                    ret = help_lines(app)[-5:]

                t.assertEqual(
                    ret,
                    [
                        'Commands',
                        (
                            ':x/:wq           save a change, and go back. '
                            'At home, say how to quit'
                        ),
                        ':q/:qa/:q!/:qa!  quit',
                        ':e/:edit         read the source again',
                        ':h/:help         show the keys of the page',
                    ],
                )

    async def test_shipped_commands(t) -> None:
        # The first command of each line.
        rows = ('save_and_leave', 'quit_all', 'read_source', 'show_help')
        texts = [COMMANDS[row].does for row in rows]
        for label, width, words in (
            ('a screen of 80 columns has room for each line', 80, None),
            ('a screen of 40 columns shows the first words', 40, 2),
        ):
            with t.subTest(label):
                app = table_app(t, t.source)

                async with app.run_test(size=(width, 60)) as pilot:
                    await pilot.press(key_of('help'))
                    lines = help_lines(app)

                ret = [
                    line.split()[1:][:words]
                    for line in lines
                        if match(r':\S', line)
                ]  # fmt: skip
                t.assertEqual(ret, [text.split()[:words] for text in texts])

    async def test_changed_commands(t) -> None:
        pin_keys(t)
        row = replace(COMMANDS['quit_all'], names=('up', 'u'), does='go away')
        t.enterContext(patch.dict(COMMANDS, quit_all=row))
        app = table_app(t, t.source)

        async with app.run_test(size=(80, 40)) as pilot:
            await pilot.press('j', 'l', '?')
            ret = help_lines(app)

        t.assertIn(':up/:u/:q!/:qa!  go away', ret)

    async def test_own_commands(t) -> None:
        own = {'quit_all': 'app.quit', 'save_and_stay': 'read_again'}
        block = CommandList(own).block
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 40)) as pilot:
            await pilot.press('j', 'l')
            page = type(app.screen)
            t.enterContext(patch.object(page, 'command_help', block))
            await pilot.press('?')
            ret = help_lines(app)[-3:]

        t.assertEqual(
            ret,
            [
                'Commands',
                ':w      save a change, and stay in the form',
                ':q/:qa  quit',
            ],
        )

    async def test_leave(t) -> None:
        for key in ('escape', 'h', '?'):
            with t.subTest('a list', key=key):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('enter', 'j')
                    page, before = app.screen, cursor(app)
                    await pilot.press('?')
                    away = app.screen is not page
                    await pilot.press(key)
                    await unchanged(pilot)
                    ret = (away, app.screen is page, cursor(app))

                t.assertIn('Another task', before)
                t.assertEqual(ret, (True, True, before))

            with t.subTest('a task that is scrolled', key=key):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 8)) as pilot:
                    await pilot.press('j', 'l', 'j', 'j')
                    page, line = app.screen, under_cursor(app)
                    place = page.query_one('#task').scroll_offset.y
                    await pilot.press('?')
                    away = app.screen is not page
                    await pilot.press(key)
                    await unchanged(pilot)
                    is_back = app.screen is page
                    after = page.query_one('#task').scroll_offset.y
                    line_after = under_cursor(app)

                t.assertGreater(place, 0)
                t.assertEqual(line, ('[ ] Three', 'painted'))
                t.assertEqual((away, is_back), (True, True))
                t.assertEqual((line_after, after), (line, place))

    async def test_second_key(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'l')
            page = app.screen
            # A second key can arrive below the new screen, or below the page
            # that the first one shows again.
            for _ in range(2):
                await page.run_action('help')
            await unchanged(pilot)
            opened, help_page = len(app.screen_stack), app.screen
            for _ in range(2):
                await help_page.run_action('leave')
            await unchanged(pilot)
            ret = (opened, app.screen is page)

        t.assertEqual(ret, (3, True))

    async def test_keys_below(t) -> None:
        no_quiet_time(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'l', '?')
            before, view = shown(app, '#help'), app._session.view
            for key in ('j', 'space', 'd', 'x', 'o', 'e', 'E', 'i', 'r'):
                await pilot.press(key)
            await unchanged(pilot)
            after, depth = shown(app, '#help'), len(app.screen_stack)
            is_same_read = app._session.view is view
            await pilot.press('escape')
            place = under_cursor(app)

        t.assertEqual((after, depth), (before, 3))
        t.assertTrue(is_same_read)
        t.assertEqual(written(t.source), [])
        t.assertEqual(place, ('[ ] One', 'painted'))

    async def test_running(t) -> None:
        quick_tick(t)
        no_quiet_time(t)
        no_burst_time(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(120, 24)) as pilot:
            with SourceLock(t.source):
                await press_with_pause(pilot, 'j', 'l', 'g', 'space', '?')
                opened, progress = pages(app)[-1], shown(app, '#banner')
            await unchanged(pilot)
            ret = shown(app, '#banner')

        t.assertEqual(opened, 'help')
        t.assertEqual(
            progress,
            "closing 'One': a quit waits for the end of this write, and no"
            ' other write starts before it',
        )
        t.assertEqual(ret, "'One' is completed")

    async def test_quit(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('?')
            await pilot.press('ctrl+q')

        t.assertEqual(app.return_code, 0)

    async def test_narrow_screen(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 12)) as pilot:
            await pilot.press('?')
            text = app.screen.query_one('TextScroll')
            heading, *_ = help_lines(app)
            places = []
            for key in ('j', 'k', 'G'):
                await pilot.press(key)
                places.append(text.scroll_offset.y)
            end = help_lines(app)
            await pilot.press('g')
            down, up, last, first = *places, text.scroll_offset.y

        t.assertEqual(heading, 'Help: home screen')
        t.assertEqual((down, up, first), (1, 0, 0))
        t.assertGreater(last, 1)
        t.assertEqual(
            # The scrollbar can stand behind a line. Its end is a block of any
            # height.
            [line.rstrip(' ▁▂▃▄▅▆▇█') for line in end[-2:]],
            [
                ':h/:help         show the keys of',
                '                 the page',
            ],
        )

    async def test_paging(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 12)) as pilot:
            await pilot.press('j', 'l', '?')
            text = app.screen.query_one('TextScroll')
            page = text.size.height
            ret = []
            for key in ('pagedown', 'pagedown', 'pageup', 'pageup'):
                await pilot.press(key)
                ret.append(text.scroll_offset.y)

        t.assertEqual(ret, [page, 2 * page, page, 0])

    async def test_changed_paging(t) -> None:
        pin_keys(t, {**PINNED, 'page_down': ('ctrl+f',)})

        with t.subTest('the text of the help'):
            app = table_app(t, t.source)

            async with app.run_test(size=(80, 12)) as pilot:
                await pilot.press('j', 'l', '?')
                text = app.screen.query_one('TextScroll')
                page, lines = text.size.height, shown(app, '#help')
                ret = []
                for _ in range(2):
                    await pilot.press('ctrl+f')
                    ret.append(text.scroll_offset.y)

            t.assertIn('^f/pgdn    move down by a page', lines.splitlines())
            t.assertEqual(ret, [page, 2 * page])

        with t.subTest('the lines of a page'):
            app = table_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press('ctrl+f')
                last = cursor(app)
                await pilot.press('pageup')
                first = cursor(app)

            t.assertIn('Another task', last)
            t.assertEqual(first, 'A list')

    async def test_copy(t) -> None:
        # A text starts at x=8.
        for label, drag, widths, expected in (
            (
                'a whole line that wraps',
                ((0, 19), (37, 21)),
                [40],
                (
                    'o       open the form of a new task, or on a task that '
                    'of a new subtask'
                ),
            ),
            ('a part of one row', ((8, 27), (11, 27)), [40], 'list'),
            (
                'across a wrap',
                ((15, 12), (10, 13)),
                [40],
                'a long message at the top',
            ),
            (
                'across two lines of the text',
                ((8, 13), (13, 14)),
                [40],
                'top down\nK       scroll',
            ),
            ('the last row', ((0, 35), (37, 35)), [40], 'ctrl+c copies it'),
            (
                'to a place behind the end of a row',
                ((8, 28), (37, 29)),
                [40],
                'show the keys of the page, or go back from them',
            ),
            (
                'rows that are gone from a wider screen',
                ((8, 26), (37, 27)),
                [40, 80],
                '',
            ),
            (
                'from a place behind the end of a narrower row',
                ((60, 12), (10, 13)),
                [80, 40],
                ' top',
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                ret = await copied(app, '?', '#help', drag, widths)

                t.assertEqual(ret, (expected, None))

    async def test_early_key(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j')
            app.post_message(key_at(monotonic(), 'l'))
            # The key arrives before the page of the task shows its lines.
            await until(lambda: pages(app)[-1] == 'task')
            app.post_message(key_at(monotonic(), 'question_mark'))
            await unchanged(pilot)
            ret = help_lines(app)[:2]

        t.assertEqual(ret, ['Help: task', 'j/↓        move down'])

    async def test_no_help(t) -> None:
        with t.subTest('a form'):
            no_burst_time(t)
            write(t.source, 'a-list', TASK, THREE[0].replace('[ ]', '[x]'))
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press('o', '?')
                await unchanged(pilot)
                ret = (typed(app)[0], forms(app), len(app.screen_stack))

            t.assertEqual(ret, ('?', 1, 2))

        with t.subTest('a question'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await press_with_pause(pilot, 'j', 'l', 'g', 'space')
                question = app.screen
                await pilot.press('?')
                await unchanged(pilot)
                title = shown(app, '#question').splitlines()[0]
                is_open = app.screen is question

            t.assertEqual((title, is_open), ('Open this subtask again?', True))


def help_lines(app: TodoApp) -> list[str]:
    """Each line of the help that stands on the screen."""
    lines = painted(app, 'TextScroll').splitlines()
    return [line[1:].rstrip() for line in lines if line.strip()]
