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
from .form_fields import no_burst
from .outline_test import TASK, THREE

# Each screen: the keys that open it, and its entries from left to right.
SCREENS = {
    'the home screen': (
        '',
        [
            'k Up',
            'g First',
            'G Last',
            'l Open',
            'r Read again',
            'o New',
            'a All',
            '? Help',
            '^q Quit',
        ],
    ),
    'a list': (
        'enter',
        [
            'k Up',
            'g First',
            'G Last',
            'l Open',
            'r Read again',
            'o New',
            'h Back',
            '? Help',
        ],
    ),
    'a task': (
        'j enter',
        [
            'space Tick',
            'e/E Edit',
            'o New',
            'd Done',
            'x Scratch',
            'i Info',
            'h Back',
            '? Help',
        ],
    ),
    'a history': (
        'j enter i',
        ['k Up', 'g First', 'G Last', 'r Read again', 'h Back', '? Help'],
    ),
    'a help': ('?', ['j Down', 'k Up', 'g First', 'G Last', 'h Back']),
    'a question': (
        'j enter G space',
        ['j Down', 'k Up', 'g First', 'G Last', 'n No'],
    ),
    'a line of a form': ('j enter e', ['⏎ Edit', '^s Save', 'esc Back']),
    'a line with a choice': (
        'j enter d',
        ['→ Next', '← Previous', '^s Save', 'esc Back'],
    ),
    'a field': ('o', ['⏎ Done', '^s Save', 'esc Done']),
    'a description': ('o shift+tab', ['^s Save', 'esc Done']),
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

    async def test_other_keys(t) -> None:
        pin_keys(
            t,
            {
                **PINNED,
                'add': ('c',),
                'edit_subtask': ('w',),
                'save': ('f2',),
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
