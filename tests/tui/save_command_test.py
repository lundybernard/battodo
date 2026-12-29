"""End-to-end tests of the commands that leave a form with a save, or without.

A test of a time gives each key a time of its own, so it does not wait.
"""

from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.pilot import Pilot

from battodo.lock import SourceLock
from tests.sources import source_dir, write

from .apps import shown, todo_app
from .closes import after_real_keys, key_at, keys_of, unchanged, written
from .command_guard_test import AGAIN, FORM
from .command_line_test import STEPS, TASK_PAGE, State, state
from .form_command_test import EDIT, LINES, TEXT
from .form_fields import no_burst, typed
from .last_subtask_form_test import CLOSED, QUESTION, TWO
from .outline_test import TASK, THREE
from .tick_test import press_at

CUT = 'The command did not run: a key came too soon. Press : to type it again.'


class DropCommandTests(IsolatedAsyncioTestCase):
    """End-to-end tests for `:q!` and `:qa!`."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = three_steps(t)
        t.start = after_real_keys()

    async def after(t, *keys: str) -> State:
        """What stands after `keys`."""
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*keys)
            await unchanged(pilot)
            return state(app)

    async def test_drop(t) -> None:
        no_burst(t)
        for form, (steps, change, below) in LINES.items():
            for label, keys in (('unchanged', ()), ('changed', change)):
                with t.subTest(form, label=label):
                    ret = await t.after(*steps, *keys, *':q!', 'enter')

                    t.assertEqual(ret, State(None, below, '', ''))
                    t.assertEqual(written(t.source), [])

    async def test_quit_and_drop(t) -> None:
        no_burst(t)
        for form, (steps, change, _) in LINES.items():
            for label, keys in (('unchanged', ()), ('changed', change)):
                with t.subTest(form, label=label):
                    ret = await t.after(*steps, *keys, *':qa!', 'enter')

                    t.assertEqual(ret.code, 0)
                    t.assertEqual(written(t.source), [])

    async def test_page(t) -> None:
        # A page has no change to drop.
        no_burst(t)
        for page, steps in STEPS.items():
            for command, like in ((':q!', ':q'), (':qa!', ':qa')):
                with t.subTest(page, command=command):
                    ret = await t.after(*steps, *command, 'enter')
                    expected = await t.after(*steps, *like, 'enter')

                    t.assertEqual(ret, expected)

    async def test_question(t) -> None:
        # The question of a last subtask asks for a save, and this is none.
        no_burst(t)
        write(t.source, 'a-list', TASK, CLOSED, TWO)
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('j', 'enter', 'D', 'ctrl+s')
            await unchanged(pilot)
            question = shown(app, '#banner')
            await pilot.press(*':q!', 'enter')
            await unchanged(pilot)
            ret = state(app)

        t.assertEqual(question, QUESTION)
        t.assertEqual(ret, State(None, TASK_PAGE, '', ''))
        t.assertEqual(written(t.source), [])

    async def test_write(t) -> None:
        # A form takes no command while its write runs.
        no_burst(t)
        for command in (':q!', ':qa!'):
            with t.subTest(command):
                source = three_steps(t)
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*EDIT, *TEXT)
                    with SourceLock(source):
                        await pilot.press('ctrl+s', *command, 'enter')
                        during = state(app)
                    await unchanged(pilot)
                    ret = (state(app).pages, len(written(source)))

                t.assertEqual(during, State(None, FORM, '', ''))
                t.assertEqual(ret, (TASK_PAGE, 1))

    async def test_time(t) -> None:
        # The gap before each key, the `:` included.
        for command, code in ((':q!', None), (':qa!', 0)):
            done = (code, True, '')
            asks = (None, False, f'{command}  {AGAIN}')
            fast = (0.001,) * (len(command) - 1)
            for label, gaps, expected in (
                ('one letter apart', (0, 0.0625, *fast[1:], 0.0625), done),
                ('no letter apart', (0, *fast, 0.08), asks),
                ('an enter at once', (0, 1, *fast[1:], 0.01), asks),
                ('a second enter', (0, *fast, 0.08, 0.2), done),
            ):
                with t.subTest(command, label=label):
                    app = todo_app(t, t.source)
                    time = after_real_keys()

                    async with app.run_test(size=(80, 24)) as pilot:
                        await open_changed(pilot)
                        for gap, key in zip(gaps, keys_of(f'{command}\n\n')):
                            time += gap
                            await press_at(pilot, time, key)
                        await unchanged(pilot)
                        ret = state(app)

                    leaves = ret.code == 0 or ret.pages != FORM
                    t.assertEqual((ret.code, leaves, ret.command), expected)

    async def test_cut(t) -> None:
        # All keys arrive in one turn of the event loop.
        for command in (':q!', ':qa!'):
            for late in ('z', 'j', 'zz', '\n'):
                for focus in (True, False):
                    with t.subTest(command, late=late, focus=focus):
                        app = todo_app(t, t.source)
                        keys = keys_of(f'{command}\n')
                        times: list[float] = [*range(len(keys))]
                        soon = [times[-1] + n / 64 for n in (2, 3)]

                        async with app.run_test(size=(80, 24)) as pilot:
                            await open_changed(pilot)
                            before = typed(app)
                            if not focus:
                                app.screen.set_focus(None)
                            for time, name in (
                                *zip(times, keys),
                                *zip(soon, keys_of(late)),
                            ):
                                app.post_message(key_at(t.start + time, name))
                            await unchanged(pilot)
                            ret, after = state(app), typed(app)

                        t.assertEqual(ret, State(None, FORM, '', CUT))
                        t.assertEqual(after, before)

    async def test_next_key(t) -> None:
        # Each key arrives before the program handles the first one. None of
        # them acts on the form that the command closed.
        for command, code in ((':q!', None), (':qa!', 0)):
            for label, last, end in (
                ('a save', ('ctrl+s', 'ctrl+s'), code),
                ('a key that goes back', ('escape',), code),
                ('a key that quits', ('ctrl+q',), 0),
            ):
                with t.subTest(command, label=label):
                    app = todo_app(t, t.source)
                    keys = keys_of(f'{command}\n')
                    times = [*range(len(keys))]
                    late = [times[-1] + 0.0625 + 2 * n for n in range(2)]

                    async with app.run_test(size=(80, 24)) as pilot:
                        await open_changed(pilot)
                        for time, name in (
                            *zip(times, keys),
                            *zip(late, last),
                        ):
                            app.post_message(key_at(t.start + time, name))
                        await unchanged(pilot)
                        ret = state(app)

                    t.assertEqual(ret.code, end)
                    if end is None:
                        t.assertEqual(ret.pages, TASK_PAGE)
                    t.assertEqual(written(t.source), [])


async def open_changed(pilot: Pilot[None]) -> None:
    """Open the edit form of a task, and change its title at any speed."""
    with patch('battodo.tui.keys._BURST', 0.0):
        await pilot.press(*EDIT, *TEXT)
        await unchanged(pilot)


def three_steps(t: IsolatedAsyncioTestCase) -> Path:
    """A source with a task of three open subtasks, and another task."""
    source = source_dir(t)
    write(source, 'a-list', TASK, *THREE, '- [ ] Another task')
    return source
