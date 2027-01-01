"""End-to-end tests of a command that changes after the line asked for an Enter.

Each key has a time of its own, so no test waits.
"""

from typing import cast
from unittest import IsolatedAsyncioTestCase

from textual.pilot import Pilot

from battodo.tui.app import TodoApp

from .apps import todo_app
from .closes import after_real_keys, keys_of, written
from .command_guard_test import AGAIN, FORM
from .command_line_test import STEPS, TASK_PAGE, state
from .form_command_test import CLOSE, EDIT, HINT
from .form_fields import typed
from .form_help_test import HELP, panel
from .save_command_test import (
    SAVE_AGAIN,
    command_at,
    open_changed,
    three_steps,
)
from .write_command_test import press


class CommandChangeTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.command_line.CommandLine, changed."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = three_steps(t)
        t.start = after_real_keys()

    async def after(
        t, pilot: Pilot[None], *keys: tuple[float, str]
    ) -> tuple[int | None, str]:
        """The exit code and the command line after the last key.

        Each key comes at its time after the start of the test.
        """
        await press(t, pilot, *keys)
        stands = state(cast(TodoApp, pilot.app))
        return stands.code, stands.command

    async def test_drop(t) -> None:
        # `:q` keeps a changed form open, and `:q!` drops its change. An Enter
        # that answers the first command does not run the second one.
        for command in (':q', ':qa'):
            with t.subTest(command):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await open_changed(pilot)
                    before = typed(app)
                    asked = await t.after(pilot, *at_once(0, command))
                    changed = await t.after(pilot, (1, '!'))
                    ret = await t.after(pilot, (2, 'enter'))
                    # Without the question the program ends at this Enter,
                    # so this assertion stands before the last key.
                    t.assertEqual(ret, (None, f'{command}!  {AGAIN}'))

                    after = (state(app).pages, typed(app))
                    last, _ = await t.after(pilot, (3, 'enter'))

                t.assertEqual(asked, (None, f'{command}  {AGAIN}'))
                t.assertEqual(changed, (None, f'{command}!'))
                t.assertEqual(after, (FORM, before))
                t.assertEqual(last, 0)
                t.assertEqual(written(t.source), [])

    async def test_save(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await open_changed(pilot)
            asked = await t.after(pilot, *at_once(0, ':w'))
            ret = await t.after(pilot, (1, 'q'), (2, 'enter'))
            count = len(written(t.source))
            await t.after(pilot, (3, 'enter'))
            last = (state(app).pages, len(written(t.source)))

        t.assertEqual(asked, (None, f':w  {AGAIN}'))
        t.assertEqual((ret, count), ((None, f':wq  {AGAIN}'), 0))
        t.assertEqual(last, (TASK_PAGE, 1))

    async def test_page(t) -> None:
        for page, steps in STEPS.items():
            for last_letter in 'a!':
                with t.subTest(page, last_letter=last_letter):
                    app = todo_app(t, t.source)
                    keys = ((1, last_letter), (2, 'enter'))

                    async with app.run_test(size=(80, 24)) as pilot:
                        await pilot.press(*steps)
                        await t.after(pilot, *at_once(0, ':q'))
                        ret = await t.after(pilot, *keys)
                        # Without the question the program ends at this Enter,
                        # so this assertion stands before the last key.
                        t.assertEqual(ret, (None, f':q{last_letter}  {AGAIN}'))

                        last, _ = await t.after(pilot, (3, 'enter'))

                    t.assertEqual(last, 0)

    async def test_help(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*EDIT)
            await t.after(pilot, (0, HELP), *at_once(1.25, ':q'))
            ret = await t.after(pilot, (3, 'a'), (4, 'enter'))
            # Without the question the program ends at this Enter,
            # so this assertion stands before the last key.
            t.assertEqual(ret, (None, f':qa  {AGAIN}'))

            shows = panel(app) is not None
            last, _ = await t.after(pilot, (5, 'enter'))

        t.assertIs(shows, True)
        t.assertEqual(last, 0)

    async def test_same_text(t) -> None:
        # The question goes at the first change, and does not come back with
        # the text.
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await open_changed(pilot)
            await t.after(pilot, *at_once(0, ':q!'))
            same = await t.after(pilot, (1, 'a'), (2, 'backspace'))
            ret = await t.after(pilot, (3, 'enter'))
            # Without the question the program ends at this Enter,
            # so this assertion stands before the last key.
            t.assertEqual(ret, (None, f':q!  {AGAIN}'))

            last, _ = await t.after(pilot, (4, 'enter'))

        t.assertEqual(same, (None, ':q!'))
        t.assertEqual(last, 0)

    async def test_save_question(t) -> None:
        # The form asks its own question before this save. A command that
        # changes behind that question still asks for one more Enter.
        app = todo_app(t, t.source)
        question = "scratched? enter saves. Task: 'A task'"
        save = ((0, 'colon'), (1, 'w'), (2, 'enter'))

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('j', 'enter', 'x')
            asked = await t.after(pilot, *save)
            ret = await t.after(pilot, (4, 'q'), (5, 'enter'))
            count = len(written(t.source))

        t.assertEqual(asked, (None, f':w  {question}'))
        t.assertEqual((ret, count), ((None, f':wq  {AGAIN}'), 0))

    async def test_hint_after_save_question(t) -> None:
        # Without its text, the command shows the hint of a form.
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*CLOSE)
            keys = ((0, 'z'), *command_at(0.125, ':x'))
            _, asked = await t.after(pilot, *keys)
            _, ret = await t.after(pilot, (5, 'backspace'))

        t.assertIn(SAVE_AGAIN, asked)
        t.assertEqual(ret, HINT)


def at_once(time: float, command: str) -> list[tuple[float, str]]:
    """Each key of `command` without a pause, and an Enter after one."""
    keys = [(time + n / 1024, key) for n, key in enumerate(keys_of(command))]
    return [*keys, (time + 0.25, 'enter')]
