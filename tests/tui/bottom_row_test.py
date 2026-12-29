"""End-to-end tests of the line of keys at the bottom of each screen.

Only this module and `look_test.py` pin the entries and their order.
"""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from battodo.tui.key_table import BOTTOM_ROWS
from battodo.tui.page_screen import KeyFooter
from tests.pinned_keys import PINNED, pin_keys
from tests.sources import source_dir, write

from .apps import footer, table_app, todo_app
from .closes import no_quiet_time, no_text_pause
from .form_fields import focused, forms, no_burst, typed
from .outline_test import TASK, THREE
from .tick_test import click_key

# Each screen: the keys that open it, and its entries from left to right.
SCREENS = {
    'the home screen': (
        '',
        [
            '? Help',
            'l/→ Open',
            'o New',
            'd Done',
            'x Scratch',
            'a All',
            'r Read again',
            '^q Quit',
        ],
    ),
    'a list': (
        'enter',
        [
            '? Help',
            'l/→ Open',
            'o New',
            'd Done',
            'x Scratch',
            'r Read again',
            'h/← Back',
        ],
    ),
    'a task': (
        'j enter',
        [
            '? Help',
            'space Tick',
            'e/E Edit',
            'o New',
            'd Done',
            'x Scratch',
            'i Info',
            'h/← Back',
        ],
    ),
    'a history': ('j enter i', ['? Help', 'h/← Back', 'r Read again']),
    'a help': ('?', ['h/← Back']),
    'a question': ('j enter G space', ['n No']),
    'a line of a form': (
        'j enter e',
        [
            '? Help',
            '⏎ Edit',
            '^s Save',
            'esc Back',
            'u Undo',
            '^r Redo',
            ': Command',
        ],
    ),
    'a line with a choice': (
        'j enter d',
        [
            '? Help',
            '→ Next',
            '← Previous',
            '^s Save',
            'esc Back',
            'u Undo',
            '^r Redo',
            ': Command',
        ],
    ),
    'the help of a form': ('j enter e ?', ['esc Back']),
    'a line of a form, after its help': (
        'j enter e ? escape',
        [
            '? Help',
            '⏎ Edit',
            '^s Save',
            'esc Back',
            'u Undo',
            '^r Redo',
            ': Command',
        ],
    ),
    'a field': ('o', ['⏎ Done', 'esc Done', '^s Save', 'tab Next field']),
    'a description': (
        'o shift+tab',
        ['esc Done', '^s Save', 'tab Next field'],
    ),
}


class BottomRowTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.page_screen.KeyFooter."""

    maxDiff = None

    async def asyncSetUp(t) -> None:
        t.source = source_dir(t)
        *steps, last = THREE
        # A `space` on a ticked subtask opens a question.
        ticked = last.replace('[ ]', '[x]')
        write(t.source, 'a-list', TASK, *steps, ticked)
        no_quiet_time(t)
        no_text_pause(t)
        no_burst(t)

    async def test_entries(t) -> None:
        for label, (keys, expected) in SCREENS.items():
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*keys.split())
                    ret = await footer(pilot)

                t.assertEqual(ret, expected)

    async def test_narrow_screen(t) -> None:
        for label in (
            'the home screen',
            'a list',
            'a task',
            'a history',
            'a line of a form',
            'a line with a choice',
        ):
            with t.subTest('the help shows', label=label):
                keys, _ = SCREENS[label]
                app = todo_app(t, t.source)

                async with app.run_test(size=(40, 24)) as pilot:
                    await pilot.press(*keys.split())
                    ret = await footer(pilot)

                t.assertIn('? Help', ret)

    async def test_click(t) -> None:
        with t.subTest('a key of a page'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press('j')
                before = await footer(pilot)
                t.assertIn('x Scratch', before)
                await click_key(pilot, 'x')
                ret = forms(app)

            t.assertEqual(ret, 1)

        with t.subTest('an entry with two keys'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                before = await footer(pilot)
                t.assertIn('l/→ Open', before)
                await click_key(pilot, 'l')
                ret = len(app.screen_stack)

            t.assertEqual(ret, 2)

        with t.subTest('a key of a field, and one of a line'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press('o', 'x')
                in_field = await footer(pilot)
                t.assertIn('tab Next field', in_field)
                await click_key(pilot, 'tab')
                moved = (focused(app), typed(app)[0])
                await pilot.press('escape')
                on_line = await footer(pilot)
                t.assertIn('u Undo', on_line)
                await click_key(pilot, 'u')
                undone = typed(app)[0]

            t.assertEqual(moved, (1, 'x'))
            t.assertEqual(undone, '')

    async def test_other_keys(t) -> None:
        pin_keys(
            t,
            {
                **PINNED,
                'add': ('c',),
                'edit_subtask': ('w',),
                'save': ('f2',),
                'back': ('b', 'left'),
            },
        )
        app = table_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter')
            ret = await footer(pilot)
            await pilot.press('c')
            in_form = await footer(pilot)

        t.assertIn('f2 Save', in_form)
        t.assertIn('c New', ret)
        t.assertIn('e/w Edit', ret)
        t.assertIn('b/← Back', ret)

    @patch.dict(BOTTOM_ROWS, home=('quit', 'banner_down', 'yes', 'up'))
    async def test_other_row(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            ret = await footer(pilot)

        # The home screen has no key for `yes`.
        t.assertEqual(ret, ['^q Quit', 'J Banner down', 'k Up'])

    async def test_early_compose(t) -> None:
        row = KeyFooter()
        ret = list(row.compose())
        t.assertEqual(ret, [])
