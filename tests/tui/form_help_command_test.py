"""End-to-end tests of the help of a form and its command line.

A test of a time gives each key a time of its own, so it does not wait.
"""

from typing import NamedTuple
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.events import Paste
from textual.pilot import Pilot

from battodo.tui.app import TodoApp
from battodo.tui.key_table import COMMANDS, Command
from tests.cli.cli_runner import run_cli
from tests.environment import SOURCE_VAR
from tests.pinned_keys import PINNED_COMMANDS
from tests.sources import source_dir, write

from .apps import shown, todo_app
from .closes import after_real_keys, key_at, keys_of, unchanged, written
from .command_guard_test import AGAIN, FORM, PASTED
from .command_line_test import command, state
from .form_command_test import (
    CLOSE,
    EDIT,
    LINES,
    QUIT_REFUSED,
    STAYS_OPEN,
)
from .form_fields import fill, focused, no_burst
from .form_help_test import (
    CHANGED,
    HELP,
    TOO_SOON,
    UNCHANGED,
    WAITS,
    Held,
    held,
    help_lines,
    panel,
)
from .go_up_test import pages
from .last_subtask_form_test import QUESTION
from .outline_test import TASK, THREE
from .save_command_test import CUT, banner, command_at, last_step
from .tick_test import press_at

HINT = (
    ':  Commands: :q quits. escape closes the line. Then escape closes the'
    ' help.'
)
# The commands that act in the help of a form.
LIST = 'battodo.tui.form_help.FORM_HELP_COMMANDS'
ASKS_TO_QUIT = 'a change is not saved: press ctrl+q again to quit without it'
# A command that does nothing in the help, and one that no form takes.
REFUSED = (
    *(
        name
        for row, names in PINNED_COMMANDS.items()
            if row not in ('quit_all', 'show_help')
        for name in names
    ),
    'zz',
)  # fmt: skip


class Seen(NamedTuple):
    """What a form keeps, its help, and its message row."""

    form: Held
    lines: list[str]
    message: str


class FormHelpCommandTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the commands of the help of a FormScreen."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE, '- [ ] Another task')
        t.start = after_real_keys()

    async def press(t, pilot: Pilot[None], *keys: tuple[float, str]) -> None:
        """Press each key, at its time after the start of the test."""
        for time, name in keys:
            await press_at(pilot, t.start + time, name)
            await unchanged(pilot)

    async def after(t, *keys: str) -> Seen:
        """What a form shows after `keys`."""
        app = todo_app(t, t.source)

        async with app.run_test(size=(100, 50)) as pilot:
            await pilot.press(*keys)
            await unchanged(pilot)
            return seen(app)

    async def test_open(t) -> None:
        no_burst(t)
        for form, (steps, change, _) in LINES.items():
            for text, keys in (
                (':h', steps),
                (':h', (*steps, *change)),
                (':help', steps),
            ):
                with t.subTest(form, text=text, keys=keys):
                    ret = await t.after(*keys, *text, 'enter')
                    by_key = await t.after(*keys, '?')

                    t.assertNotEqual(ret.lines, [])
                    t.assertEqual(ret, by_key)
        t.assertEqual(written(t.source), [])

    async def test_no_focus(t) -> None:
        no_burst(t)
        for steps in (EDIT, CLOSE):
            with t.subTest(steps):
                by_key = await t.after(*steps, '?')
                app = todo_app(t, t.source)

                async with app.run_test(size=(100, 50)) as pilot:
                    await pilot.press(*steps)
                    app.screen.set_focus(None)
                    await pilot.press(*':h', 'enter')
                    ret = seen(app)
                    await pilot.press('escape', 'j')
                    after = (panel(app), focused(app))

                t.assertEqual(ret, by_key)
                # The first key after the help moves from the first line.
                t.assertEqual(after, (None, 1))

    async def test_question(t) -> None:
        # The next save of a last subtask asks again, as after the `?`.
        t.source = last_step(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('j', 'enter', 'D')
            await t.press(pilot, (0, 'ctrl+s'))
            asked = banner(app)
            await t.press(pilot, *command_at(1.25, ':h'))
            during = (panel(app) is not None, banner(app))
            await t.press(pilot, (3, 'escape'), (4.25, 'ctrl+s'))
            after = (panel(app), banner(app), len(written(t.source)))

        t.assertEqual(asked, QUESTION)
        t.assertEqual(during, (True, ''))
        t.assertEqual(after, (None, QUESTION, 0))

    async def test_command_before(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*CLOSE)
            # After a letter that did nothing, the command asks for an Enter.
            await t.press(pilot, (0, 'z'), *command_at(0.5, ':x'))
            asks = command(app).startswith(':x  ')
            other = ((3, 'backspace'), (3.125, 'h'), (3.25, 'enter'))
            await t.press(pilot, *other)
            opened = (panel(app) is not None, command(app))
            await t.press(pilot, (5, 'escape'), (6, 'colon'), (6.25, 'enter'))
            after = (panel(app), pages(app), command(app))

        t.assertIs(asks, True)
        t.assertEqual(opened, (True, ''))
        t.assertEqual(after, (None, FORM, ''))
        t.assertEqual(written(t.source), [])

    async def test_command_after(t) -> None:
        # The form takes the first command, and the help refuses the second.
        no_burst(t)
        by_key = await t.after(*CLOSE, '?', *':x', 'enter')

        ret = await t.after(*CLOSE, *':h', 'enter', *':x', 'enter')

        t.assertNotEqual(ret.lines, [])
        t.assertEqual(ret, by_key)
        t.assertEqual(written(t.source), [])

    async def test_cut_command(t) -> None:
        # The `:` stops the command before it, and opens the next one.
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*EDIT)
            await fill(pilot, CHANGED)
            before = held(app)
            # The keys come in one stall of the program.
            for time, name in (*command_at(0, ':x'), (0.28125, 'colon')):
                app.post_message(key_at(t.start + time, name))
            await unchanged(pilot)
            line = shown(app, '#message').strip()
            await t.press(pilot, (1, 'h'), (1.125, 'enter'))
            opened, after = panel(app) is not None, held(app)

        t.assertEqual(line, CUT)
        t.assertIs(opened, True)
        t.assertEqual(after, before)
        t.assertEqual(written(t.source), [])

    async def test_open_line(t) -> None:
        for name, shows, message in (
            ('escape', True, WAITS),
            ('click', True, WAITS),
            ('ctrl+s', True, WAITS),
            ('ctrl+q', False, ASKS_TO_QUIT),
        ):
            with t.subTest(name):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*EDIT)
                    await fill(pilot, CHANGED)
                    before = held(app)
                    await t.press(pilot, (0, HELP), (1.25, 'colon'))
                    lines = [command(app)]
                    await t.press(pilot, (1.5, 'x'))
                    lines.append(command(app))
                    await t.press(pilot, (1.75, name))
                    ret = seen(app)

                t.assertEqual(lines, [HINT, ':x'])
                t.assertEqual((ret.form, ret.message), (before, message))
                t.assertIs(ret.lines != [], shows)
                t.assertEqual(written(t.source), [])

    async def test_refused(t) -> None:
        nowhere = Command(('zz',), 'do nothing', is_guarded=True)
        t.enterContext(patch.dict(COMMANDS, nowhere=nowhere))
        for name in REFUSED:
            # The keys of a paste, and those that a user types.
            for gap in (1 / 1024, 0.125):
                for steps in (EDIT, CLOSE):
                    with t.subTest(name, gap=gap, steps=steps):
                        app = todo_app(t, t.source)
                        keys = keys_of(f':{name}\n')

                        async with app.run_test(size=(80, 24)) as pilot:
                            await pilot.press(*steps)
                            await fill(pilot, CHANGED)
                            before = held(app)
                            await t.press(pilot, (0, HELP))
                            for n, key in enumerate(keys):
                                time = t.start + 1.25 + n * gap
                                app.post_message(key_at(time, key))
                            await unchanged(pilot)
                            first = seen(app)
                            await t.press(pilot, (3, 'enter'))
                            second = seen(app)

                        line = f"On this screen, ':{name}' does nothing."
                        t.assertEqual(first.message, line)
                        t.assertEqual(second.message, WAITS)
                        for each in (first, second):
                            t.assertNotEqual(each.lines, [])
                            t.assertEqual(each.form, before)
                        t.assertEqual(written(t.source), [])

    async def test_other_list(t) -> None:
        # An edit of the list in the key table is the only edit.
        t.enterContext(patch(LIST, new=('show_help',)))
        no_burst(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(100, 50)) as pilot:
            await pilot.press(*EDIT, '?')
            lines = help_lines(app)
            await pilot.press(*':q', 'enter')
            ret = seen(app)

        line = f':h/:help  {COMMANDS["show_help"].does}'
        t.assertEqual(lines[-2:], ['Commands in this help', line])
        t.assertEqual(ret.lines, lines)
        t.assertEqual(ret.message, "On this screen, ':q' does nothing.")

    async def test_quit_no_focus(t) -> None:
        no_burst(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*EDIT, '?')
            app.screen.set_focus(None)
            await pilot.press(*':q')
            line = command(app)
            await pilot.press('enter')

        t.assertEqual((line, app.return_code), (':q', 0))

    async def test_refused_no_focus(t) -> None:
        no_burst(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*EDIT)
            await fill(pilot, CHANGED)
            await pilot.press('?')
            app.screen.set_focus(None)
            before = held(app)
            await pilot.press(*':q', 'enter')
            await unchanged(pilot)
            ret = seen(app)

        t.assertEqual(ret, Seen(before, [], QUIT_REFUSED))
        t.assertIsNone(app.return_code)
        t.assertEqual(written(t.source), [])

    async def test_quit_once(t) -> None:
        # Each key arrives before the program handles the first one.
        for gap, line, is_open in (
            (1 / 1024, f':q  {AGAIN}', True),
            (0.125, '', False),
        ):
            with t.subTest('one command', gap=gap):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*EDIT)
                    await fill(pilot, CHANGED)
                    before = held(app)
                    for n, key in enumerate(keys_of(':h\n:q\n')):
                        app.post_message(key_at(t.start + n * gap, key))
                    await unchanged(pilot)
                    ret, opened = held(app), panel(app) is not None

                t.assertEqual(ret, before._replace(command=line))
                t.assertIs(opened, is_open)
                t.assertIsNone(app.return_code)

        with t.subTest('an Enter that the user holds'):
            app = todo_app(t, t.source)
            repeats = [(2 + n / 32, 'enter') for n in range(48)]

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*EDIT)
                await fill(pilot, CHANGED)
                before = held(app)
                await t.press(pilot, (0, HELP), *command_at(1.25, ':q'))
                closed = panel(app) is None
                await t.press(pilot, *repeats)
                after = (panel(app), held(app))

            t.assertIs(closed, True)
            t.assertEqual(after, (None, before))
        t.assertEqual(written(t.source), [])

    async def test_quit_twice(t) -> None:
        # The keys of the second command come before the rows show again, or
        # while the help still shows, so they are no answer.
        for gap in (1 / 1024, 0.0625, 0.125, 1.0):
            with t.subTest(gap=gap):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*EDIT)
                    await fill(pilot, CHANGED)
                    before = held(app)
                    await t.press(pilot, (0, HELP))
                    for n, key in enumerate(keys_of(':q\n:q\n')):
                        time = t.start + 1.25 + n * gap
                        app.post_message(key_at(time, key))
                    await unchanged(pilot)
                    ret = held(app)

                t.assertEqual(ret, before)
                t.assertIsNone(app.return_code)
        t.assertEqual(written(t.source), [])

    async def test_quit(t) -> None:
        no_burst(t)
        keys = (*':q', 'enter')
        for form, (steps, change, _) in LINES.items():
            unchanged_form = (*steps, *STAYS_OPEN.get(form, ()))
            with t.subTest(form, label='unchanged'):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*unchanged_form, '?', *keys)

                t.assertEqual(app.return_code, 0)

            with t.subTest(form, label='changed'):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*steps, *change)
                    await unchanged(pilot)
                    before, line = held(app), app.focused
                    await pilot.press('?', *keys)
                    await unchanged(pilot)
                    first, is_same = seen(app), app.focused is line
                    # A second command is no answer.
                    await pilot.press(*keys)
                    await unchanged(pilot)
                    second = seen(app)

                t.assertEqual(first, Seen(before, [], QUIT_REFUSED))
                t.assertIs(is_same, True)
                t.assertEqual(second, first)
                t.assertIsNone(app.return_code)
        t.assertEqual(written(t.source), [])

    async def test_quit_time(t) -> None:
        # The gap before each key, the `:` included.
        asks = f':qa  {AGAIN}'
        fast = (1.25, 0.001, 0.001, 0.08)
        for label, text, gaps, code, line in (
            ('one letter apart', ':qa\n', (1.25, 0.0625, 0.01, 0.0625), 0, ''),
            ('no letter apart', ':qa\n', fast, None, asks),
            ('an enter at once', ':qa\n', (1.25, 1, 1, 0.01), None, asks),
            ('a second enter', ':qa\n\n', (*fast, 0.2), 0, ''),
            (
                'no letter apart, after another command',
                ':h\n:qa\n',
                (1.25, 1, 1, *fast),
                None,
                asks,
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)
                time = t.start

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*EDIT)
                    await t.press(pilot, (0, HELP))
                    for gap, key in zip(gaps, keys_of(text)):
                        time += gap
                        await press_at(pilot, time, key)
                    await unchanged(pilot)
                    ret = state(app)

                t.assertEqual((ret.code, ret.command), (code, line))

    async def test_lost_key(t) -> None:
        # The program stands still as the help closes, so the `i` is lost.
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*EDIT)
            await fill(pilot, CHANGED)
            await t.press(pilot, (0, HELP))
            before = held(app)
            for time, name in (*command_at(1.25, ':q'), (1.6875, 'i')):
                app.post_message(key_at(t.start + time, name))
            await unchanged(pilot)
            # A letter of the text after the `i`.
            await t.press(pilot, (2, 'q'))
            ret = seen(app)

        t.assertEqual(ret, Seen(before, [], TOO_SOON))

    async def test_help_again(t) -> None:
        no_burst(t)
        for text in (':h', ':help'):
            for title, message in (('A task', UNCHANGED), (CHANGED, WAITS)):
                with t.subTest(text, title=title):
                    app = todo_app(t, t.source)

                    async with app.run_test(size=(80, 10)) as pilot:
                        await pilot.press(*EDIT)
                        await fill(pilot, title)
                        await pilot.press('?', 'G')
                        before, area = seen(app), app.screen.query('FormHelp')
                        place = area[0].scroll_offset
                        await pilot.press(*text)
                        line = command(app)
                        await pilot.press('enter')
                        ret, after = seen(app), area[0].scroll_offset

                    t.assertEqual(line, text)
                    t.assertEqual(ret, before)
                    t.assertEqual(ret.message, message)
                    t.assertEqual(after, place)

    async def test_pause(t) -> None:
        # A second `:h` keeps the time to read a refusal.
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
            await t.press(pilot, (0, 'ctrl+s'), *command_at(0.375, ':h'))
            await t.press(pilot, (1.3125, 'colon'), (1.4375, 'h'))
            line = command(app)
            clock.return_value = t.start + 1.75
            await t.press(pilot, (1.8125, 'enter'), (1.9375, 'escape'))
            for time in (2.25, 3.25):
                await t.press(pilot, (time, 'ctrl+s'))
                writes = written(t.source)
                ret.append(len(writes) - before)

        t.assertEqual(line, ':h')
        t.assertEqual(ret, [0, 1])

    async def test_paste(t) -> None:
        no_burst(t)
        for has_focus in (True, False):
            with t.subTest(has_focus=has_focus):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*CLOSE, '?', *':q')
                    if not has_focus:
                        app.screen.set_focus(None)
                    before = held(app)
                    app.post_message(Paste('\n:q\nd'))
                    await unchanged(pilot)
                    ret = seen(app)

                t.assertEqual(before.command, ':q')
                t.assertEqual(ret.form, before._replace(command=''))
                t.assertNotEqual(ret.lines, [])
                t.assertEqual(ret.message, PASTED)


def seen(app: TodoApp) -> Seen:
    """What the form shows now."""
    return Seen(held(app), help_lines(app), shown(app, '#message').strip())
