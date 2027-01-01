"""End-to-end tests of the help of a form: `?` on a line of it.

A test of a time gives each key a time of its own, so it does not wait.
"""

from collections.abc import Sequence
from dataclasses import replace
from typing import Any, NamedTuple
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.app import App
from textual.events import (
    AppBlur,
    AppFocus,
    MouseDown,
    MouseScrollDown,
    MouseUp,
    Paste,
)
from textual.geometry import Region
from textual.pilot import Pilot

from battodo.lock import SourceLock
from battodo.tui.app import TodoApp
from battodo.tui.key_table import BOTTOM_ROWS, COMMANDS, TABLE
from tests.cli.cli_runner import run_cli
from tests.environment import SOURCE_VAR
from tests.pinned_keys import PINNED, pin_keys, show_entries
from tests.sources import source_dir, write

from .apps import painted, shown, table_app, todo_app
from .closes import (
    after_real_keys,
    key_at,
    no_quiet_time,
    unchanged,
    until,
    written,
)
from .command_line_test import command
from .form_click_test import click_at
from .form_command_test import CLOSE, EDIT, LINES, TEXT
from .form_fields import fill, focused, in_field, no_burst, typed
from .form_modes_test import LEAVE_AGAIN
from .go_up_test import pages
from .last_subtask_form_test import CLOSED, QUESTION, TWO
from .outline_test import TASK, THREE
from .save_command_test import CUT
from .tick_test import click_key, press_at

REPORTS = {'blur': AppBlur, 'focus': AppFocus}
SIZES = ((80, 24), (40, 10), (20, 5), (12, 3), (100, 30), (80, 24))
HELP = 'question_mark'
CLOSES = (HELP, 'q', 'escape')
CHANGED = 'A taskx'
EARLY = 'Too soon. Wait, then click again.'
WAITS = 'Your change waits. escape goes back.'
UNCHANGED = 'Press escape to go back to the form.'
TOO_SOON = 'A key came too soon. Wait a moment, then type the last keys again.'
# What the help shows for each key, and the row of its text.
SAVES = (('^s', 'save'), ('esc', 'leave'))
MOVES = (
    ('j/↓', 'down'),
    ('k/↑', 'up'),
    ('g/home', 'first'),
    ('G/end', 'last'),
    ('q', 'leave_unchanged'),
    ('u/^z', 'undo'),
    ('^r/^y', 'redo'),
    ('?', 'help'),
    ('tab', 'next_field'),
    ('shift+tab', 'previous_field'),
    (':', 'command'),
    ('^↓', 'form_banner_down'),
    ('^↑', 'form_banner_up'),
    ('^q/^c', 'quit'),
)
CHOICES = (('→/l', 'next_choice'), ('←/h', 'previous_choice'))
COMMAND_NAMES = (
    (':w', 'save_and_stay'),
    (':x/:wq', 'save_and_leave'),
    (':q/:qa', 'quit_all'),
    (':q!/:qa!', 'quit_and_drop'),
    (':h/:help', 'show_help'),
)
PANEL_COMMANDS = ((':q/:qa', 'quit_all'), (':h/:help', 'show_help'))


class Held(NamedTuple):
    """What a form keeps below its help."""

    pages: list[str]
    line: int
    edits: bool
    texts: list[str]
    command: str


def held(app: TodoApp) -> Held:
    """What the form keeps now."""
    return Held(
        pages(app), focused(app), in_field(app), typed(app), command(app)
    )


def panel(app: App[None]) -> Region | None:
    """The place of the help on the screen, or None while it does not show."""
    found = [each for each in app.screen.query('FormHelp') if each.display]
    return found[0].region if found else None


def help_lines(app: App[None]) -> list[str]:
    """Each line of the help, or none while it does not show."""
    if panel(app) is None:
        return []
    lines = painted(app, 'FormHelp').splitlines()
    return [line.strip() for line in lines if line.strip()]


def key_lines(title: str, keys: Sequence[tuple[str, str]]) -> list[str]:
    """The lines of one part of the help, by the texts of the tables."""
    width = max(len(names) for names, _ in keys)
    return [
        title,
        *(
            f'{names:{width}}  '
            f'{COMMANDS[row].does if row in COMMANDS else TABLE[row].does}'
            for names, row in keys
        ),
    ]


class FormHelpTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the help of a FormScreen."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE, '- [ ] Another task')
        t.start = after_real_keys()

    async def press(
        t, pilot: Pilot[None], *keys: tuple[float, str]
    ) -> list[bool]:
        """Press each key, at its time after the start of the test.

        The answer says whether the help shows after each key.
        """
        ret = []
        for time, name in keys:
            await press_at(pilot, t.start + time, name)
            await unchanged(pilot)
            ret.append(pilot.app.is_running and panel(pilot.app) is not None)
        return ret

    async def test_covered_line(t) -> None:
        no_burst(t)
        for label, steps, change in (
            ('a line of text', EDIT, TEXT),
            ('the last line', (*EDIT, 'G'), TEXT),
            ('a line with a choice', CLOSE, ('l',)),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)
                places, lines = [], []

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*steps)
                    first = typed(app)
                    await pilot.press(*change)
                    before, line = held(app), app.focused
                    await pilot.press('?')
                    for size in SIZES:
                        await pilot.resize_terminal(*size)
                        await pilot.press('x', 'enter')
                        places.append(panel(app))
                        lines.append(app.focused is line)
                    for report in (AppBlur, AppFocus):
                        app.post_message(report())
                        await pilot.pause()
                    during = held(app)
                    await pilot.press('escape')
                    after = (panel(app), held(app), app.focused is line)
                    await pilot.press('u')
                    last = typed(app)

                # The last two rows stay in view.
                covered = [Region(0, 0, x, y - 2) for x, y in SIZES]
                t.assertEqual(places, covered)
                t.assertEqual(lines, [True] * len(SIZES))
                t.assertEqual(during, before)
                t.assertEqual(after, (None, before, True))
                t.assertNotEqual(before.texts, first)
                t.assertEqual(last, first)

    async def test_content(t) -> None:
        enter = ('⏎', 'edit_line')
        field = (('esc', 'end_edit'), ('⏎', 'end_line'))
        for label, steps, line in (
            (
                'a line of text',
                EDIT,
                (enter, ('e/i', 'edit_line_key'), *SAVES, *MOVES),
            ),
            ('a line with a choice', CLOSE, (*CHOICES, *SAVES, *MOVES)),
        ):
            for task in (TASK, '- [ ] Another [b]name[/b] [ID:ab12cd]'):
                with t.subTest(label, task=task):
                    write(t.source, 'a-list', task)
                    app = todo_app(t, t.source)

                    async with app.run_test(size=(100, 50)) as pilot:
                        await pilot.press(*steps, '?')
                        ret = help_lines(app)
                        parts = app.screen.query('FormHelp > BlockText')
                        tops = [each.region.y for each in parts]

                    expected = [
                        *key_lines('Help: a form', line),
                        *key_lines('In a field', field),
                        *key_lines('Commands', COMMAND_NAMES),
                        *key_lines('Commands in this help', PANEL_COMMANDS),
                    ]
                    t.assertEqual(ret, expected)
                    # An empty line stands above each part but the first one.
                    second = len(line) + 2
                    third = second + len(field) + 2
                    last = third + len(COMMAND_NAMES) + 2
                    t.assertEqual(tops, [0, second, third, last])

    async def test_other_table(t) -> None:
        # An edit of a row of a table is the only edit.
        pin_keys(t, {**PINNED, 'undo': ('f2',), 'end_edit': ('f3',)})
        redo = replace(TABLE['redo'], does='a [b]new[/b] text')
        t.enterContext(patch.dict(TABLE, redo=redo))
        drop = replace(COMMANDS['quit_and_drop'], names=('zz',))
        t.enterContext(patch.dict(COMMANDS, quit_and_drop=drop))
        app = table_app(t, t.source)

        async with app.run_test(size=(100, 50)) as pilot:
            await pilot.press(*EDIT, '?')
            ret = help_lines(app)

        for label, line in (
            ('a key of the line', f'f2         {TABLE["undo"].does}'),
            ('a key of a field', f'f3  {TABLE["end_edit"].does}'),
            ('a text, as typed', '^r/^y      a [b]new[/b] text'),
            ('a command', f':zz       {drop.does}'),
        ):
            with t.subTest(label):
                t.assertIn(line, ret)

    async def test_every_key(t) -> None:
        no_burst(t)
        for form, (steps, change, _) in LINES.items():
            for focus in (True, False):
                with t.subTest(form, focus=focus):
                    app = todo_app(t, t.source)
                    keys = [
                        key
                        for row in TABLE
                            if row not in ('quit', 'command')
                        for key in TABLE[row].names
                            if key not in CLOSES
                    ]  # fmt: skip

                    async with app.run_test(size=(80, 24)) as pilot:
                        await pilot.press(*steps, *change)
                        await unchanged(pilot)
                        await pilot.press('?')
                        if not focus:
                            app.screen.set_focus(None)
                        before = held(app)
                        await pilot.press(*dict.fromkeys((*keys, 'x', 'z')))
                        for name in ('ctrl+s', 'enter', 'u'):
                            app.simulate_key(name)
                        app.post_message(Paste('text'))
                        await unchanged(pilot)
                        during = (panel(app) is not None, held(app))
                        await pilot.press('escape')
                        after = (panel(app), held(app))

                    t.assertEqual(during, (True, before))
                    t.assertEqual(after, (None, before))
                    t.assertEqual(written(t.source), [])

    async def test_scroll(t) -> None:
        no_burst(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 10)) as pilot:
            await pilot.press(*EDIT, '?')
            before, area = held(app), app.screen.query_one('FormHelp')
            page, end = area.size.height, area.max_scroll_y
            for keys, expected in (
                ('j down j', 3),
                ('j down j k up', 1),
                ('G', end),
                ('end', end),
                ('G g', 0),
                ('end home', 0),
                ('pagedown pagedown', 2 * page),
                ('pagedown pagedown pageup', page),
            ):
                with t.subTest(keys):
                    area.scroll_home(animate=False)
                    await pilot.press(*keys.split())
                    ret = (area.scroll_offset.y, held(app))
                    t.assertEqual(ret, (expected, before))

            await pilot.press('G', 'escape', '?')
            start = area.scroll_offset.y
            await pilot.resize_terminal(100, 60)
            await pilot.press('G', 'j', 'pagedown')
            wide = (area.scroll_offset.y, held(app))

        t.assertEqual(start, 0)
        # The help has nothing to scroll here.
        t.assertEqual(wide, (0, before))

    async def test_message(t) -> None:
        no_burst(t)
        for size, change, expected in (
            ((80, 24), TEXT, WAITS),
            ((40, 10), TEXT, WAITS),
            ((20, 5), TEXT, 'Your change waits'),
            ((80, 24), (), UNCHANGED),
            ((40, 10), (), UNCHANGED),
        ):
            app = todo_app(t, t.source)
            lines = []

            async with app.run_test(size=size) as pilot:
                await pilot.press(*EDIT, *change)
                for key in ('?', 'x', 'j', 'ctrl+s'):
                    await pilot.press(key)
                    lines.append(shown(app, '#message').strip())
                await pilot.press('escape')
                after = shown(app, '#message')

            for line in lines:
                with t.subTest(expected, size=size):
                    t.assertEqual(line[: len(expected)], expected)
            with t.subTest('after it', line=expected, size=size):
                t.assertEqual(after, '')

    async def test_click(t) -> None:
        show_entries(t, 'help', 'leave', 'save')
        no_burst(t)
        no_quiet_time(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*EDIT, *TEXT)
            before = held(app)
            await click_key(pilot, HELP)
            opened = panel(app) is not None
            for offset in ((14, 3), (5, 10)):
                await pilot.click(offset=offset, times=2)
            await click_key(pilot, 'ctrl+s')
            during = (panel(app) is not None, held(app))
            await click_key(pilot, 'escape')
            after = (panel(app), held(app))

        t.assertIs(opened, True)
        t.assertEqual(during, (True, before))
        t.assertEqual(after, (None, before))
        t.assertEqual(written(t.source), [])

    async def test_double_click(t) -> None:
        # The first entry of a line stands where the entry of the help was.
        show_entries(t, 'leave')
        t.enterContext(patch.dict(BOTTOM_ROWS, form=('undo',)))
        no_burst(t)
        clock = t.enterContext(
            patch('battodo.tui.fresh_screen.monotonic', autospec=True)
        )
        clock.return_value = 0.0
        new_key = t.enterContext(patch('battodo.tui.app.Key', autospec=True))
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*EDIT)
            first = typed(app)
            await pilot.press(*TEXT)
            changed = typed(app)
            await t.press(pilot, (0, HELP))
            place = app.screen.query('FooterKey')[0].region.offset
            clock.return_value = t.start + 1.25
            for time in (1.25, 1.5, 1.875):
                new_key.side_effect = lambda name, _, at=t.start + time: (
                    key_at(at, name)
                )
                await pilot.click(offset=place)
                await unchanged(pilot)
                is_early = shown(app, '#message').strip() == EARLY
                ret.append((panel(app), typed(app), is_early))

        t.assertNotEqual(changed, first)
        t.assertEqual(
            ret,
            [
                (None, changed, False),
                (None, changed, True),
                (None, first, False),
            ],
        )

    async def test_click_before_paint(t) -> None:
        # The click comes before the screen has painted the help.
        no_burst(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*EDIT, *TEXT)
            before = held(app)
            place = app.screen.query('FormField')[1].region.offset
            app.post_message(key_at(t.start, HELP))
            await until(lambda: panel(app) is not None)
            for event in (MouseDown, MouseUp):
                app.post_message(
                    event(None, *place, 0, 0, 1, False, False, False)
                )
            await unchanged(pilot)
            during = (panel(app) is not None, held(app))
            await pilot.press('escape')
            after = held(app)

        t.assertEqual(during, (True, before))
        t.assertEqual(after, before)

    async def test_wheel(t) -> None:
        no_burst(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 10)) as pilot:
            await pilot.press(*EDIT, '?')
            before = held(app)
            form = app.screen.query_one('FormScroll')
            area = app.screen.query_one('FormHelp')
            top = form.scroll_offset
            for _ in range(60):
                app.post_message(
                    MouseScrollDown(None, 5, 3, 0, 0, 0, False, False, False)
                )
            await unchanged(pilot)
            ret = (area.scroll_offset.y, form.scroll_offset, held(app))
            end = area.max_scroll_y

        t.assertEqual(ret, (end, top, before))

    async def test_held_key(t) -> None:
        # A held key repeats after a delay, and then 16 times a second.
        repeats = [n / 16 for n in range(10, 32)]
        for name in CLOSES:
            for title in ('A task', CHANGED):
                with t.subTest('a key that closes', key=name, title=title):
                    app = todo_app(t, t.source)
                    keys = [(1.25 + time, name) for time in repeats]

                    async with app.run_test(size=(80, 24)) as pilot:
                        await pilot.press(*EDIT)
                        await fill(pilot, title)
                        before = held(app)
                        opened = await t.press(pilot, (0, HELP))
                        closed = await t.press(pilot, (1.25, name))
                        after = await t.press(pilot, *keys)
                        ret = held(app)

                    t.assertEqual((opened, closed), ([True], [False]))
                    t.assertEqual(after, [False] * len(keys))
                    t.assertEqual(ret, before)

        with t.subTest('the key that opens'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*EDIT)
                shows = await t.press(
                    pilot, (0, HELP), *((time, HELP) for time in repeats)
                )

            t.assertEqual(shows, [True] * (len(repeats) + 1))

    async def test_text(t) -> None:
        for name in CLOSES:
            with t.subTest('a text that ends in the key', key=name):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*EDIT)
                    before = held(app)
                    ret = await t.press(
                        pilot,
                        (0, HELP),
                        (1.5, 'a'),
                        (1.53125, name),
                        # The key alone counts at once.
                        (1.625, name),
                    )
                    after = held(app)

                t.assertEqual(ret, [True, True, True, False])
                t.assertEqual(after, before)

    async def test_quit(t) -> None:
        for key in ('ctrl+q', 'ctrl+c'):
            with t.subTest('an unchanged form', key=key):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*EDIT)
                    opened = await t.press(pilot, (0, HELP))
                    await t.press(pilot, (1.25, key))

                t.assertEqual((opened, app.return_code), ([True], 0))

            with t.subTest('a changed form asks first', key=key):
                app = todo_app(t, t.source)
                asks = (
                    f'a change is not saved: press {key} again to quit without'
                    ' it'
                )

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*EDIT)
                    await fill(pilot, CHANGED)
                    before = held(app)
                    shows = await t.press(pilot, (0, HELP), (1.25, key))
                    ret = (held(app), shown(app, '#message').strip())
                    await t.press(pilot, (2.5, key))

                t.assertEqual(shows, [True, False])
                t.assertEqual(ret, (before, asks))
                t.assertEqual(app.return_code, 0)

        with t.subTest('a selected text of the help'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*EDIT)
                before = held(app)
                await t.press(pilot, (0, HELP))
                await pilot.mouse_down(offset=(1, 0))
                await pilot.hover(offset=(4, 0))
                await pilot.mouse_up(offset=(4, 0))
                shows = await t.press(pilot, (1.25, 'ctrl+c'))
                copy = (app.clipboard, held(app))
                shows += await t.press(pilot, (2.5, 'escape'))
                left = app.screen.get_selected_text()

            t.assertEqual(shows, [True, False])
            t.assertEqual(copy, ('Help', before))
            t.assertIsNone(left)

    async def test_questions(t) -> None:
        with t.subTest('a key that goes back asks again'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*EDIT)
                await fill(pilot, CHANGED)
                before = held(app)
                shows = await t.press(
                    pilot, (0, 'escape'), (1.25, HELP), (2.5, 'escape')
                )
                await t.press(pilot, (3.75, 'escape'))
                ret = (held(app), shown(app, '#message').strip())

            t.assertEqual(shows, [False, True, False])
            t.assertEqual(ret, (before, LEAVE_AGAIN))

        with t.subTest('a save of a last subtask asks again'):
            write(t.source, 'a-list', TASK, CLOSED, TWO)
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press('j', 'enter', 'D')
                shows = await t.press(
                    pilot,
                    (0, 'ctrl+s'),
                    (1.25, HELP),
                    (2.5, 'escape'),
                    (3.75, 'ctrl+s'),
                )
                # The question wraps at the end of the row.
                question = ' '.join(shown(app, '#banner').split())
                asked = (question, len(written(t.source)))

            t.assertEqual(shows, [False, True, False, False])
            t.assertEqual(asked, (QUESTION, 0))

    async def test_save_after_text(t) -> None:
        # The form closes a task, so a save soon after a letter asks again.
        for label, keys, expected in (
            ('the key that opens', '1 escape 1.5 ctrl+s', 0),
            ('a letter', '2.5 a 3.5 escape 4.25 ctrl+s', 0),
            ('a paste', '2.5 paste 3.5 escape 4.25 ctrl+s', 0),
            (
                'a paste while the terminal has no focus',
                '2 blur 2.5 paste 2.75 focus 3.5 escape 4.25 ctrl+s',
                0,
            ),
            ('a letter that closes', '2.5 q 3.25 ctrl+s', 0),
            (
                'a letter, then a save in the help',
                '2.5 a 3 ctrl+s 3.5 escape 4.25 ctrl+s',
                0,
            ),
            ('a command after a letter', '2.5 q 3 colon 3.5 x 4 enter', 0),
            ('an escape is no letter', '2.5 escape 3.25 ctrl+s', 1),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', TASK, *THREE)
                app = todo_app(t, source)
                words = keys.split()

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*CLOSE)
                    await t.press(pilot, (0, HELP))
                    for time, name in zip(words[::2], words[1::2]):
                        event = key_at(t.start + float(time), name)
                        if name in REPORTS:
                            app.post_message(REPORTS[name]())
                        elif name == 'paste':
                            paste = Paste('text')
                            paste.time = event.time
                            app.post_message(paste)
                        else:
                            app.post_message(event)
                        await unchanged(pilot)
                    ret = len(written(source))

                t.assertEqual(ret, expected)

    async def test_pause(t) -> None:
        # The time to read a refusal starts again when the rows show again.
        clock = t.enterContext(
            patch('battodo.tui.fresh_screen.monotonic', autospec=True)
        )
        clock.return_value = 0.0
        update = ['task', 'ab12cd', 'update', '--due', '2026-10-01']
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*EDIT)
            await fill(pilot, CHANGED)
            run_cli(update, {SOURCE_VAR: str(t.source)})
            before = len(written(t.source))
            clock.return_value = t.start + 0.25
            shows = await t.press(pilot, (0, 'ctrl+s'), (0.375, HELP))
            clock.return_value = t.start + 1.5
            shows += await t.press(pilot, (1.4375, 'escape'))
            for time in (1.75, 2.875):
                await t.press(pilot, (time, 'ctrl+s'))
                ret.append(len(written(t.source)) - before)

        t.assertEqual(shows, [False, True, False])
        t.assertEqual(ret, [0, 1])

    async def test_second_help(t) -> None:
        # The first help opens in the pause of a refusal, the second after it.
        clock = t.enterContext(
            patch('battodo.tui.fresh_screen.monotonic', autospec=True)
        )
        clock.return_value = 0.0
        update = ['task', 'ab12cd', 'update', '--due', '2026-10-01']
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*EDIT)
            await fill(pilot, CHANGED)
            run_cli(update, {SOURCE_VAR: str(t.source)})
            before = len(written(t.source))
            clock.return_value = t.start + 0.25
            shows = await t.press(pilot, (0, 'ctrl+s'), (0.375, HELP))
            clock.return_value = t.start + 1.5
            shows += await t.press(pilot, (1.4375, 'escape'), (2.875, HELP))
            clock.return_value = t.start + 4.1875
            shows += await t.press(pilot, (4.125, 'escape'))
            await t.press(pilot, (4.4375, 'ctrl+s'))
            ret = len(written(t.source)) - before

        t.assertEqual(shows, [False, True, False, True, False])
        t.assertEqual(ret, 1)

    async def test_early_click(t) -> None:
        clock = t.enterContext(
            patch('battodo.tui.fresh_screen.monotonic', autospec=True)
        )
        for key in ('escape', 'ctrl+q'):
            with t.subTest('a click on the save key', after=key):
                source = source_dir(t)
                write(source, 'a-list', TASK, *THREE)
                clock.return_value = 0.0
                app = todo_app(t, source)
                ret = []

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*EDIT)
                    await fill(pilot, CHANGED)
                    await t.press(pilot, (0, HELP))
                    clock.return_value = t.start + 1.5
                    await t.press(pilot, (1.4375, key))
                    for time in (1.75, 2.25):
                        click_at(app, t.start + time, 'ctrl+s')
                        await unchanged(pilot)
                        line = shown(app, '#message').strip()
                        ret.append((len(written(source)), line))

                t.assertEqual(ret, [(0, EARLY), (1, '')])

        with t.subTest('a click before the rows show again'):
            clock.return_value = 0.0
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*EDIT)
                await fill(pilot, CHANGED)
                await t.press(pilot, (0, HELP))
                app.post_message(key_at(t.start + 1.4375, 'escape'))
                click_at(app, t.start + 1.75, 'ctrl+s')
                await unchanged(pilot)
                stays = (panel(app), pages(app)[-1])

            t.assertEqual(stays, (None, 'form'))
            t.assertEqual(written(t.source), [])

    async def test_lost_key(t) -> None:
        # The program stands still as the help closes, so the `i` is lost.
        for label, first in (
            ('a form', ()),
            ('a form that stays after a write', ('colon', 'w', 'enter')),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)
                keys = [(n / 4 - 9, name) for n, name in enumerate(first)]

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*EDIT)
                    if first:
                        await fill(pilot, CHANGED)
                    await t.press(pilot, *keys, (0, HELP))
                    before = held(app)
                    for time, name in ((1.25, 'escape'), (1.4375, 'i')):
                        app.post_message(key_at(t.start + time, name))
                    await unchanged(pilot)
                    # A letter of the text after the `i`: it would go back.
                    await t.press(pilot, (1.75, 'q'))
                    ret = (held(app), shown(app, '#message').strip())

                t.assertEqual(ret, (before, TOO_SOON))

    async def test_action_below(t) -> None:
        # No key gets here: what a write says must show in any case.
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*EDIT)
            form: Any = app.screen
            for label, act in (
                ('a send', form.action_send),
                ('the start and the end of a write', form.show),
            ):
                with t.subTest(label):
                    form.action_help()
                    opened = panel(app) is not None
                    act()
                    await unchanged(pilot)
                    ret = panel(app)

                    t.assertIs(opened, True)
                    t.assertIsNone(ret)

    async def test_write(t) -> None:
        line = [(-2.0, 'colon'), (-1.0, 'w')]
        for label, keys, pause, expected, opens in (
            ('a key that stops a command', line, 0.03125, (CUT, 0), False),
            ('a key after a command', line, 0.0625, ('', 1), True),
            ('a key after a save', [], 0.0625, ('', 1), False),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', TASK, *THREE)
                app = todo_app(t, source)
                last = 'enter' if keys else 'ctrl+s'

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*EDIT)
                    await fill(pilot, CHANGED)
                    await t.press(pilot, *keys)
                    # The two keys come in one stall of the program.
                    for time, name in ((0, last), (pause, HELP)):
                        app.post_message(key_at(t.start + time, name))
                    await unchanged(pilot)
                    line_shown = shown(app, '#message').strip()
                    shows = panel(app)

                cut = line_shown if line_shown == CUT else ''
                t.assertIs(shows is not None, opens)
                t.assertEqual((cut, len(written(source))), expected)

        with t.subTest('a key during a write'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*EDIT)
                await fill(pilot, CHANGED)
                with SourceLock(t.source):
                    app.post_message(key_at(t.start, 'ctrl+s'))
                    await pilot.pause(0.1)
                    app.post_message(key_at(t.start + 1, HELP))
                    await pilot.pause()
                    during = (panel(app), pages(app)[-1])
                await unchanged(pilot)
                ret = pages(app)[-1]

            t.assertEqual((during, ret), ((None, 'form'), 'task'))

    async def test_field(t) -> None:
        # The key of the help types its character in every field.
        no_burst(t)
        for form, (steps, change, _) in LINES.items():
            with t.subTest(form):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*steps, 'g')
                    count = len(typed(app))
                    for _ in range(count):
                        await pilot.press('enter', '?', 'escape', 'j')
                        # A line with a choice shows the help.
                        if panel(app):
                            await pilot.press('escape', 'j')
                    ret = [text.count('?') for text in typed(app)]

                has_choice = change != TEXT
                expected = [0] * has_choice + [1] * (count - has_choice)
                t.assertEqual(ret, expected)

    async def test_open_again(t) -> None:
        # The help opens at its top in one step, also while the animations of
        # Textual are on.
        no_burst(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 10)) as pilot:
            await pilot.press(*EDIT, '?', 'G')
            area = app.screen.query_one('FormHelp')
            end = area.scroll_offset.y
            await pilot.press('escape')
            app.animation_level = 'full'
            app.post_message(key_at(t.start, HELP))
            await until(lambda: area.scroll_offset.y != end)
            ret = area.scroll_offset.y

        t.assertGreater(end, 0)
        t.assertEqual(ret, 0)
