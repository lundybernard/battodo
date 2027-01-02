"""End-to-end tests of the shipped key table, on each kind of page.

A page opens by the keys of the table, so a change of a key changes nothing
here, but for the arrows and for the keys that the tests of the banner, the
history and the new read name.
"""

from string import punctuation
from unittest import IsolatedAsyncioTestCase, TestCase

from textual.keys import (
    REPLACED_KEYS,
    Keys,
    _character_to_key,
    format_key,
    key_to_character,
)

from battodo.tui.key_table import BOTTOM_ROWS, TABLE, names, shown_key
from tests.sources import source_dir, write

from .apps import footer, painted, table_app
from .closes import no_quiet_time, no_text_pause, unchanged
from .form_fields import no_burst, typed
from .go_up_test import pages
from .outline_test import TASK, THREE

READ = 'The source is read again.'
LINES = ('down', 'up', 'first', 'last')
TEXT = (*LINES, 'page_down', 'page_up')
PAGE = (
    *TEXT,
    'banner_down',
    'banner_up',
    'read_again',
    'command',
    'help',
    'quit',
)
FORM = (
    'form_banner_down',
    'form_banner_up',
    'next_field',
    'previous_field',
    'save',
)
MODIFIERS = {'alt', 'ctrl', 'hyper', 'meta', 'shift', 'super'}
# Each page: the actions, or the fixed keys, that open it, and the actions
# that it has.
PAGES = {
    'home': (
        (),
        (
            *PAGE,
            'update',
            'open',
            'add',
            'tick',
            'done',
            'scratch',
            'every_list',
            'how_to_quit',
        ),
    ),
    'list': (
        ('enter',),
        (
            *PAGE,
            'update',
            'open',
            'add',
            'tick',
            'done',
            'scratch',
            'back',
        ),
    ),
    'task': (
        ('down', 'open'),
        (
            *PAGE,
            'back',
            'update',
            'tick',
            'done',
            'scratch',
            'manage_subtask',
            'add',
            'edit',
            'edit_subtask',
            'note',
            'note_subtask',
            'history',
            'history_subtask',
        ),
    ),
    'history': (('down', 'open', 'history'), (*PAGE, 'back')),
    'help': (
        ('help',),
        (
            *TEXT,
            'banner_down',
            'banner_up',
            'command',
            'back',
            'help',
            'quit',
        ),
    ),
    'question': (
        ('down', 'open', 'last', 'tick'),
        (*TEXT, 'yes', 'no', 'quit'),
    ),
    'line of a form': (
        ('down', 'open', 'edit'),
        (
            *FORM,
            *LINES,
            'command',
            'help',
            'edit_line_key',
            'leave',
            'leave_unchanged',
            'undo',
            'redo',
        ),
    ),
    'line with a choice': (
        ('down', 'open', 'done'),
        (
            *FORM,
            *LINES,
            'command',
            'help',
            'next_choice',
            'previous_choice',
            'leave',
            'leave_unchanged',
            'undo',
            'redo',
        ),
    ),
    'form': (('add',), (*FORM, 'end_edit')),
    'description': (
        ('down', 'open', 'edit', 'previous_field', 'edit_line'),
        (*FORM, 'end_edit'),
    ),
}


class PagesTests(TestCase):
    """Contract test for the actions of `PAGES`."""

    def test_rows(t) -> None:
        # The Enter of these rows never changes.
        ret = {
            'edit_line',
            'end_line',
            *(row for _, rows in PAGES.values() for row in rows),
        }
        t.assertEqual(ret, set(TABLE))

    def test_bottom_rows(t) -> None:
        # The two parts of a form have more than one page here.
        lines = ('line of a form', 'line with a choice')
        parts = {
            'form': lines,
            # The line below the help keeps the focus, and so its keys.
            'form_help': lines,
            'field': ('form', 'description'),
        }
        fixed = {'form': {'edit_line'}, 'field': {'end_line'}}
        for name, entries in BOTTOM_ROWS.items():
            with t.subTest('an entry without a key never shows', name=name):
                pages = parts.get(name, (name,))
                rows = {row for page in pages for row in PAGES[page][1]}
                ret = set(entries) - rows - fixed.get(name, set())
                t.assertEqual(ret, set())


class ShownKeyTests(TestCase):
    """Contract test for battodo.tui.key_table.shown_key."""

    def test_punctuation(t) -> None:
        for each in punctuation:
            with t.subTest('a hint shows what the footer shows', key=each):
                name = _character_to_key(each)
                ret = shown_key(name)
                t.assertEqual(ret, format_key(name))


class ShippedKeysTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.key_table.TABLE."""

    async def asyncSetUp(t) -> None:
        t.source = source_dir(t)
        *steps, last = THREE
        ticked = last.replace('[ ]', '[x]')
        write(t.source, 'a-list', TASK, *steps, ticked)
        no_quiet_time(t)
        no_text_pause(t)
        no_burst(t)

    async def test_pages(t) -> None:
        for page, (steps, rows) in PAGES.items():
            app = table_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*(key_of(step) for step in steps))
                shown = await footer(pilot)
                bindings = app.screen.active_bindings

            with t.subTest('each key starts its own action', page=page):
                found = {
                    key: each.binding.id for key, each in bindings.items()
                }
                # A widget of Textual binds `left` to a scroll, and passes it
                # on where its text is not wide: `test_left` presses it.
                expected = [
                    (key, row)
                    for row in rows
                    for key in TABLE[row].keys
                        if key != 'left'
                ]  # fmt: skip
                ret = [(key, found.get(key)) for key, _ in expected]
                t.assertEqual(ret, expected)

            with t.subTest('the footer fits 80 columns', page=page):
                t.assertNotIn('', shown)

    async def test_left(t) -> None:
        for page in ('list', 'task', 'history', 'help'):
            with t.subTest('left goes back', page=page):
                steps, _ = PAGES[page]
                app = table_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*(key_of(step) for step in steps))
                    *below, _ = app.screen_stack
                    await pilot.press('left')
                    ret = list(app.screen_stack)

                t.assertEqual(ret, below)

    async def test_right(t) -> None:
        for label, steps, opened in (
            ('a list, from the home screen', (), 'list'),
            ('a task, from the home screen', ('down',), 'task'),
            ('a task, from its list', ('enter',), 'task'),
        ):
            with t.subTest(label):
                app = table_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*steps, 'right')
                    ret = pages(app)[-1]

                t.assertEqual(ret, opened)

    async def test_other_arrows(t) -> None:
        for page, key in (
            ('home', 'left'),
            ('question', 'left'),
            ('question', 'right'),
        ):
            with t.subTest('the key does nothing', page=page, key=key):
                steps, _ = PAGES[page]
                app = table_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*(key_of(step) for step in steps))
                    before = list(app.screen_stack)
                    await pilot.press(key)
                    ret = list(app.screen_stack)

                t.assertEqual(ret, before)

        with t.subTest('each key moves the cursor of a field'):
            app = table_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(key_of('add'), *'ab', 'left', 'c')
                await pilot.press('right', 'd')
                title = typed(app)[0]

            t.assertEqual(title, 'acbd')

    async def test_banner(t) -> None:
        for page in ('home', 'list', 'task', 'history', 'help'):
            with t.subTest('the keys of a form scroll it', page=page):
                ret = await t.rows_of(page, 'ctrl+down', 'ctrl+up', 'J')
                t.assertEqual(ret, ['banner_down', 'banner_up', None])

    async def rows_of(t, page: str, *keys: str) -> list[str | None]:
        """The action that each of `keys` starts on a page, or None."""
        steps, _ = PAGES[page]
        app = table_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*(key_of(step) for step in steps))
            found = {
                key: each.binding.id
                for key, each in app.screen.active_bindings.items()
            }

        return [found.get(key) for key in keys]

    async def test_history(t) -> None:
        for label, key, expected in (
            ('this key opens it', 'K', ['home', 'task', 'history']),
            ('the old key opens nothing', 'i', ['home', 'task']),
        ):
            with t.subTest(label, key=key):
                app = table_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('down', 'right', key)
                    await unchanged(pilot)
                    ret = pages(app)

                t.assertEqual(ret, expected)

    async def test_read_again(t) -> None:
        for page in ('home', 'list', 'task', 'history'):
            for label, key, expected in (
                ('this key reads it', 'ctrl+l', READ),
                ('the old key does nothing', 'r', ''),
            ):
                with t.subTest(label, page=page, key=key):
                    ret = await t.said_after(page, key)
                    t.assertEqual(ret, expected)
        for key in ('ctrl+l', 'r'):
            with t.subTest('the help has neither key', key=key):
                ret = await t.said_after('help', key)
                t.assertEqual(ret, '')

    async def said_after(t, page: str, *keys: str) -> str:
        """The message row of a page after `keys`."""
        steps, _ = PAGES[page]
        app = table_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*(key_of(step) for step in steps), *keys)
            await unchanged(pilot)
            return painted(app, '#message').strip()

    async def test_read_source(t) -> None:
        for page in ('home', 'list', 'task', 'history'):
            for name in ('e', 'edit'):
                with t.subTest('a page reads it', page=page, name=name):
                    ret = await t.said_after(page, ':', *name, 'enter')
                    t.assertEqual(ret, READ)
        # A form and the help show no line that a new read can change.
        for page in ('help', 'line of a form'):
            for name in ('e', 'edit'):
                with t.subTest('it does nothing here', page=page, name=name):
                    ret = await t.said_after(page, ':', *name, 'enter')
                    t.assertEqual(
                        ret, f"On this screen, ':{name}' does nothing."
                    )

    def test_names(t) -> None:
        for key in names(*TABLE):
            with t.subTest('Textual gives a key this name', key=key):
                ret = is_known(key)
                t.assertTrue(
                    ret,
                    'no key has this name: write a name of `Keys` in '
                    'textual.keys, or that of a character, such as '
                    '`question_mark`, after its modifiers in the order of '
                    'the alphabet',
                )

    def test_letters(t) -> None:
        # A form reads these keys before its field types them.
        for key in names(
            'save', 'leave', 'end_edit', 'next_field', 'previous_field'
        ):
            with t.subTest('a field can type each letter', key=key):
                ret = character(key) or '\x00'
                t.assertFalse(ret.isprintable())


def key_of(step: str) -> str:
    """The first key of an action, or `step` if it is a fixed key."""
    return TABLE[step].names[0] if step in TABLE else step


def is_known(name: str) -> bool:
    """Whether Textual gives a key this name.

    `Keys` leaves out most names with a modifier, such as `ctrl+enter`.
    """
    known = {each.value for each in Keys}
    *modifiers, key = name.split('+')
    typed = character(key)
    is_key = key in known or (
        typed is not None and _character_to_key(typed) == key
    )
    # Textual sorts the modifiers.
    in_order = sorted(MODIFIERS.intersection(modifiers))
    return name in known or (is_key and modifiers == in_order)


def character(key: str) -> str | None:
    """What a key types. Textual has a second name for some characters."""
    return key_to_character(REPLACED_KEYS.get(key, key))
