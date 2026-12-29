"""End-to-end tests of the help of a form and its command line.

A test of a time gives each key a time of its own, so it does not wait.
"""

from typing import NamedTuple
from unittest import IsolatedAsyncioTestCase

from textual.pilot import Pilot

from battodo.tui.app import TodoApp
from tests.sources import source_dir, write

from .apps import shown, todo_app
from .closes import after_real_keys, key_at, unchanged, written
from .command_guard_test import FORM
from .command_line_test import command
from .form_command_test import CLOSE, EDIT, LINES
from .form_fields import fill, focused, no_burst
from .form_help_test import CHANGED, Held, held, help_lines, panel
from .go_up_test import pages
from .last_subtask_form_test import QUESTION
from .outline_test import TASK, THREE
from .save_command_test import CUT, banner, command_at, last_step
from .tick_test import press_at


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


def seen(app: TodoApp) -> Seen:
    """What the form shows now."""
    return Seen(held(app), help_lines(app), shown(app, '#message').strip())
