"""End-to-end tests of the commands that leave a form with a save, or without.

A test of a time gives each key a time of its own, so it does not wait.
"""

from pathlib import Path
from re import sub
from typing import cast
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.pilot import Pilot

from battodo.lock import SourceLock
from battodo.tui.app import TodoApp
from tests.sources import source_dir, write

from .apps import shown, todo_app
from .closes import after_real_keys, key_at, keys_of, unchanged, written
from .command_guard_test import AGAIN, FORM
from .command_line_test import STEPS, TASK_PAGE, State, state
from .form_command_test import CLOSE, EDIT, LINES, TEXT
from .form_fields import no_burst, typed
from .last_subtask_form_test import CLOSED, QUESTION, TWO
from .outline_test import TASK, THREE
from .stray_save_test import ASKS
from .tick_test import press_at

CLOCK = 'battodo.tui.fresh_screen.monotonic'
SAVES = (':x', ':wq')
SAVE_AGAIN = 'enter saves.'
NO_TITLE = 'a title is needed: type one, then press ctrl+s'
WAIT = 'Wait 1 second without a key, then press ctrl+s again.'
CUT = 'The command did not run: a key came too soon. Press : to type it again.'
DAY_ALONE = (
    'Date alone is no change: change another field, or press escape to go back'
)


class DropCommandTests(IsolatedAsyncioTestCase):
    """End-to-end tests for `:q!` and its second name `:qa!`."""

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

    async def test_quit_and_drop(t) -> None:
        no_burst(t)
        for form, (steps, change, _) in LINES.items():
            for label, keys in (('unchanged', ()), ('changed', change)):
                for command in (':q!', ':qa!'):
                    with t.subTest(form, label=label, command=command):
                        ret = await t.after(*steps, *keys, *command, 'enter')

                        t.assertEqual(ret.code, 0)
                        t.assertEqual(written(t.source), [])

    async def test_page(t) -> None:
        # A page has no change to drop.
        no_burst(t)
        for page, steps in STEPS.items():
            for command in (':q!', ':qa!'):
                with t.subTest(page, command=command):
                    ret = await t.after(*steps, *command, 'enter')
                    t.assertEqual(ret.code, 0)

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

        t.assertEqual(question, QUESTION)
        t.assertEqual(app.return_code, 0)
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
        for command in (':q!', ':qa!'):
            done, asks = (0, ''), (None, f'{command}  {AGAIN}')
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

                    t.assertEqual((ret.code, ret.command), expected)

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
        # them saves the form.
        for command in (':q!', ':qa!'):
            for label, last in (
                ('a save', ('ctrl+s', 'ctrl+s')),
                ('a key that goes back', ('escape',)),
                ('a key that quits', ('ctrl+q',)),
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

                    t.assertEqual(app.return_code, 0)
                    t.assertEqual(written(t.source), [])


class SaveCommandTests(IsolatedAsyncioTestCase):
    """End-to-end tests for `:x` and `:wq`, in a form that is no close."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = three_steps(t)
        t.start = after_real_keys()

    async def after(t, *keys: str) -> tuple[State, str, list[str]]:
        """What stands after `keys`, the top, and the types of the records."""
        source = three_steps(t)
        app = todo_app(t, source)

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press(*keys)
            await unchanged(pilot)
            kinds = [kind for kind, *_ in written(source)]
            # Each new task gets a random id.
            top = sub(r'the id \w+', 'an id', shown(app, '#banner'))
            return state(app), top, kinds

    async def test_save(t) -> None:
        # Each form writes what its save key writes, and says the same.
        no_burst(t)
        for form, (steps, change, _) in LINES.items():
            # The other choice of a close asks first.
            keys = () if form.startswith('the close') else change
            expected = await t.after(*steps, *keys, 'ctrl+s')
            for command in SAVES:
                with t.subTest(form, command=command):
                    ret = await t.after(*steps, *keys, *command, 'enter')

                    t.assertEqual(ret, expected)
                    t.assertEqual(len(ret[2]), 1)

    async def test_unchanged(t) -> None:
        # A form without a change goes up, also a new one that lacks a text.
        no_burst(t)
        for form, (steps, _, below) in LINES.items():
            if form.startswith('the close'):
                continue
            for command in SAVES:
                with t.subTest(form, command=command):
                    ret = await t.after(*steps, *command, 'enter')

                    t.assertEqual(ret, (State(None, below, '', ''), '', []))

    async def test_next_key(t) -> None:
        # Each key arrives before the program handles the first one. None of
        # them acts on the page below the form.
        for command in SAVES:
            for last in (('ctrl+s', 'ctrl+s'), ('escape',)):
                with t.subTest(command, last=last):
                    app = todo_app(t, t.source)
                    keys = (*keys_of(f'{command}\n'), *last)

                    async with app.run_test(size=(80, 24)) as pilot:
                        await pilot.press(*EDIT)
                        for n, key in enumerate(keys):
                            app.post_message(key_at(t.start + n, key))
                        await unchanged(pilot)
                        ret = state(app)

                    t.assertEqual(ret, State(None, TASK_PAGE, '', ''))
                    t.assertEqual(written(t.source), [])

    async def test_refusal(t) -> None:
        # The form stays, and shows what the save key shows.
        no_burst(t)
        erased = ('i', *['backspace'] * 6, 'escape')
        no_day = ('j', 'i', 'x', 'escape')
        for label, keys, line in (
            ('an empty title', (*EDIT, *erased), NO_TITLE),
            ('a new task without a title', ('o', 'escape', *no_day), NO_TITLE),
            ('a bad date', (*EDIT, *no_day), ''),
            (
                'a day alone for a task that stays open',
                (*CLOSE, 'l', 'l', *no_day),
                DAY_ALONE,
            ),
        ):
            expected = await t.after(*keys, 'ctrl+s')
            for command in SAVES:
                with t.subTest(label, command=command):
                    ret = await t.after(*keys, *command, 'enter')

                    t.assertEqual(ret, expected)
                    t.assertEqual(ret[0].pages[-1], 'form')
                    t.assertEqual((ret[0].message, ret[2]), (line, []))

    async def test_page(t) -> None:
        # A page has no change to save, so the command goes up as the key does.
        no_burst(t)
        for page, steps in STEPS.items():
            expected = await t.after(*steps, 'q')
            for command in SAVES:
                with t.subTest(page, command=command):
                    ret = await t.after(*steps, *command, 'enter')

                    t.assertEqual(ret, expected)

    async def test_time(t) -> None:
        # The gap before each key, the `:` included.
        asks = f':wq  {AGAIN}'
        for label, gaps, expected in (
            ('one letter apart', (0, 0.0625, 0.01, 0.0625), ('', 1)),
            ('no letter apart', (0, 0.001, 0.001, 0.08), (asks, 0)),
            ('an enter at once', (0, 1, 1, 0.01), (asks, 0)),
            ('a second enter', (0, 0.001, 0.001, 0.08, 0.2), ('', 1)),
            ('two enters at once', (0, 1, 1, 0.01, 0.01), (asks, 0)),
        ):
            with t.subTest(label):
                source = three_steps(t)
                app = todo_app(t, source)
                time = after_real_keys()

                async with app.run_test(size=(80, 24)) as pilot:
                    await open_changed(pilot)
                    for gap, key in zip(gaps, keys_of(':wq\n\n')):
                        time += gap
                        await press_at(pilot, time, key)
                    await unchanged(pilot)
                    ret = (state(app).command, len(written(source)))

                t.assertEqual(ret, expected)

    async def test_cut(t) -> None:
        # Both keys arrive in one turn of the event loop.
        for key in ('z', 'j', 'enter'):
            for focus in (True, False):
                with t.subTest(key=key, focus=focus):
                    app = todo_app(t, t.source)
                    times = (0, 1, 2, 2.03125)

                    async with app.run_test(size=(80, 24)) as pilot:
                        await open_changed(pilot)
                        if not focus:
                            app.screen.set_focus(None)
                        for time, name in zip(times, keys_of(':x\n') + [key]):
                            app.post_message(key_at(t.start + time, name))
                        await unchanged(pilot)
                        ret = state(app)

                    t.assertEqual(ret, State(None, FORM, '', CUT))
                    t.assertEqual(written(t.source), [])

    async def test_open(t) -> None:
        # No save waits while the command line is open.
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await open_changed(pilot)
            for time, name in ((0, 'ctrl+s'), (0.03125, 'colon'), (1, 'x')):
                app.post_message(key_at(t.start + time, name))
            await unchanged(pilot)
            ret = (state(app).pages, state(app).command)

        t.assertEqual(ret, (FORM, ':x'))
        t.assertEqual(written(t.source), [])


class CloseCommandTests(IsolatedAsyncioTestCase):
    """End-to-end tests for `:x` and `:wq` in the form that closes a task."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = three_steps(t)
        t.start = after_real_keys()

    async def press(
        t, pilot: Pilot[None], *keys: tuple[float, str]
    ) -> list[tuple[int, str, str]]:
        """Press each key, at its time after the start of the test.

        The answer holds, after each key, the count of the records, the open
        command line or else the message row, and the top of the form.
        """
        ret, app = [], cast(TodoApp, pilot.app)
        for time, name in keys:
            await press_at(pilot, t.start + time, name)
            await unchanged(pilot)
            stands = state(app)
            ret.append(
                (
                    len(written(t.source)),
                    stands.command or stands.message,
                    banner(app),
                )
            )
        return ret

    async def test_first_enter(t) -> None:
        # The line names the task and the outcome where the first Enter can
        # belong to a text for another window. Each key comes after a pause.
        done = f"done? {SAVE_AGAIN} Task: 'A task'"
        scratch = f"scratched? {SAVE_AGAIN} Task: 'A task'"
        step = f"done? {SAVE_AGAIN} Subtask: 'One'"
        for label, text, line in (
            ('a close', 'd:x', None),
            ('a close, by the other name', 'd:wq', None),
            ('a move, and a close', 'jd:x', None),
            ('a subtask', 'D:x', None),
            ('a letter on the page', 'zd:x', done),
            ('a letter in the form', 'dz:wq', done),
            ('a letter before a subtask', 'zD:x', step),
            ('a letter, and a move', 'dzj:x', done),
            ('another command', 'd:foo\n:x', done),
            ('a command that is erased', 'd:w<<:x', done),
            ('a command that goes up', 'e:x\nd:x', done),
            ('a scratch', 'x:x', scratch),
            ('a scratch by the outcome', 'dl:x', scratch),
        ):
            with t.subTest(label):
                t.source = three_steps(t)
                app = todo_app(t, t.source)
                names = [
                    'backspace' if each == '<' else each
                    for each in keys_of(text)
                ]
                end = len(names) / 8
                command = f':{text.rpartition(":")[2]}'

                async with app.run_test(size=(200, 24)) as pilot:
                    await pilot.press('j', 'enter')
                    times = [n / 8 for n in range(len(names))]
                    await t.press(pilot, *zip(times, names))
                    ((first, stands, _),) = await t.press(
                        pilot, (end, 'enter')
                    )
                    held = await t.press(pilot, (end + 0.5, 'enter'))
                    ((last, _, _),) = await t.press(
                        pilot, (end + 1.5, 'enter')
                    )

                if line is None:
                    t.assertEqual(first, 1)
                    continue
                shows = (0, f'{command}  {line}', '')
                t.assertEqual((first, stands), shows[:2])
                t.assertEqual(held, [shows])
                t.assertEqual(last, 1)

    async def test_pause_before(t) -> None:
        # The letter does not count 2 seconds before the `:`.
        for pause, expected in ((1.875, 0), (2, 1)):
            with t.subTest(pause=pause):
                t.source = three_steps(t)
                app = todo_app(t, t.source)
                keys = ((1, 'z'), (1 + pause, 'colon'), (4, 'x'), (5, 'enter'))

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter')
                    ret = await t.press(pilot, (0, 'd'), *keys)

                t.assertEqual(ret[-1][0], expected)

    async def test_changed_scratch(t) -> None:
        # Another changed line shows that the user wants this form.
        no_burst(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter', 'x', 'j', 'j', 'i', 'a', 'escape')
            await pilot.press(*':x', 'enter')
            await unchanged(pilot)

        t.assertEqual(len(written(t.source)), 1)

    async def test_held_enter(t) -> None:
        # A key that the user holds confirms nothing, at any speed.
        for text in ('x:x\n', 'dz:x\n'):
            for gap in (0.03125, 0.0625, 0.125):
                with t.subTest(text, gap=gap):
                    app = todo_app(t, t.source)
                    names = keys_of(text)
                    times = [n / 8 for n in range(len(names))]
                    first = times[-1] + 0.5
                    repeats = [first + n * gap for n in range(int(2 / gap))]
                    # One of the fast repeats comes late.
                    repeats[-1] += 0.0625

                    async with app.run_test(size=(80, 24)) as pilot:
                        await pilot.press('j', 'enter')
                        await t.press(pilot, *zip(times, names))
                        for time in repeats:
                            await press_at(pilot, t.start + time, 'enter')
                        await unchanged(pilot)
                        ret = state(app).pages

                    t.assertEqual(ret, FORM)
                    t.assertEqual(written(t.source), [])

    async def test_edited_line(t) -> None:
        # An Enter is an answer only while the line shows the question.
        app = todo_app(t, t.source)
        asks = f":x  scratched? {SAVE_AGAIN} Task: 'A task'"

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('j', 'enter', 'x')
            first = await t.press(pilot, *command_at(1, ':x'))
            ret = await t.press(
                pilot, (3, 'backspace'), (4, 'x'), (5, 'enter'), (7, 'enter')
            )

        t.assertEqual(first[-1][:2], (0, asks))
        t.assertEqual([each[0] for each in ret], [0, 0, 0, 1])
        t.assertEqual([each[1] for each in ret[1:3]], [':x', asks])

    async def test_unseen_line(t) -> None:
        # Each key arrives before the program handles the first one, so the
        # user did not read what the second Enter confirms.
        clock = t.enterContext(patch(CLOCK, autospec=True))
        clock.return_value = 0.0
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter', 'x')
            await unchanged(pilot)
            # The line shows shortly before the time of the second Enter.
            clock.return_value = t.start + 5.5
            for n, key in enumerate(keys_of(':x\n\n')):
                app.post_message(key_at(t.start + 2 * n, key))
            await unchanged(pilot)
            ret = state(app)

        t.assertEqual(ret.pages, FORM)
        t.assertEqual(ret.command[:2], ':x')
        t.assertEqual(written(t.source), [])

    async def test_save_key_after(t) -> None:
        # The save key asks by its own rule after a command that ran nothing.
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter')
            keys = ((0, 'x'), (0.125, 'colon'), (0.25, 'x'), (0.375, 'enter'))
            await t.press(pilot, *keys)
            ret = await t.press(
                pilot, (1.75, 'escape'), (2, 'ctrl+s'), (2.25, 'ctrl+s')
            )

        t.assertEqual([count for count, *_ in ret], [0, 0, 1])
        t.assertEqual(ret[1][1], ASKS)

    async def test_cut(t) -> None:
        # The letters of a command that did not run count for the save key.
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter', 'd')
            await unchanged(pilot)
            for time, name in zip((0, 1, 2, 2.03125), keys_of(':x\nj')):
                app.post_message(key_at(t.start + time, name))
            await unchanged(pilot)
            stands = state(app).message
            ret = await t.press(pilot, (2.5, 'ctrl+s'))

        t.assertEqual(stands, CUT)
        t.assertEqual(ret, [(0, ASKS, '')])

    async def test_letter_after_command(t) -> None:
        # The letter counts, and not the older Enter of the command.
        app = todo_app(t, t.source)
        times = (0, 0.125, 0.25, 0.375, 0.5, 2.25, 2.625)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter')
            await t.press(pilot, *zip(times, keys_of(':foo\nzd')))
            ret = await t.press(pilot, (2.875, 'ctrl+s'))

        t.assertEqual(ret, [(0, ASKS, '')])

    async def test_save_key_in_pause(t) -> None:
        # The form says why the save key does nothing right after the question.
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            with patch(CLOCK, autospec=True) as clock:
                clock.return_value = 0.0
                await pilot.press('j', 'enter', 'x')
                await unchanged(pilot)
                clock.return_value = t.start + 1
                await t.press(pilot, *command_at(0, ':x'))
                ret = await t.press(pilot, (1.5, 'ctrl+s'), (3, 'ctrl+s'))

        t.assertEqual([each[:2] for each in ret], [(0, WAIT), (1, '')])

    async def test_cut_title(t) -> None:
        # A cut can part two characters that belong together.
        tone = '\N{EMOJI MODIFIER FITZPATRICK TYPE-4}'
        title = 'a' * 40 + f'\N{THUMBS UP SIGN}{tone}' + 'c' * 29
        t.source = source_dir(t)
        write(t.source, 'a-list', f'- [ ] {title} [ID:ab12cd]')
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('j', 'enter', 'x')
            *_, ret = await t.press(pilot, *command_at(1, ':x'))

        t.assertIn(SAVE_AGAIN, ret[1])
        t.assertNotIn(tone, ret[1])

    async def test_last_subtask(t) -> None:
        # Only a second save closes both, and only while the question stands.
        asked = (0, '', QUESTION)
        done = (2, '', "'Two' is completed, and with it 'A task'")
        first = ((0, 'D'), *command_at(0.125, ':x'))
        for label, keys, expected in (
            ('two commands', command_at(2, ':wq'), done),
            ('a command, then the save key', ((2, 'ctrl+s'),), done),
            (
                'a command after a change that is taken back',
                ((1.5, 'l'), (1.75, 'h'), *command_at(2, ':x')),
                asked,
            ),
        ):
            with t.subTest(label):
                t.source = last_step(t)
                app = todo_app(t, t.source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await pilot.press('j', 'enter')
                    before = await t.press(pilot, *first)
                    ret = await t.press(pilot, *keys)

                t.assertEqual(before[-1], asked)
                t.assertEqual(ret[-1], expected)

        with t.subTest('a command that asks once more'):
            t.source = last_step(t)
            app = todo_app(t, t.source)
            # The Enter comes too soon after the last letter.
            burst = ((2, 'colon'), (2.25, 'x'), (2.28125, 'enter'))

            async with app.run_test(size=(200, 24)) as pilot:
                await pilot.press('j', 'enter')
                await t.press(pilot, *first)
                ret = await t.press(pilot, *burst, (2.5, 'enter'))

            t.assertEqual(ret[-2:], [(0, f':x  {AGAIN}', ''), asked])

        with t.subTest('a letter after the question'):
            t.source = last_step(t)
            app = todo_app(t, t.source)

            async with app.run_test(size=(200, 24)) as pilot:
                await pilot.press('j', 'enter')
                await t.press(pilot, *first)
                ret = await t.press(
                    pilot, (2, 'z'), *command_at(2.125, ':x'), (3.5, 'enter')
                )

            line = f":x  done? {SAVE_AGAIN} Subtask: 'Two'"
            t.assertEqual(ret[-2:], [(0, line, ''), asked])

    async def test_pause(t) -> None:
        # The question shows one second after the first save. A save counts one
        # second after that.
        for label, late, expected in (
            ('in the pause', 1.875, 0),
            ('after the pause', 2.125, 2),
        ):
            with t.subTest(label):
                t.source = last_step(t)
                app = todo_app(t, t.source)

                async with app.run_test(size=(200, 24)) as pilot:
                    with patch(CLOCK, autospec=True) as clock:
                        clock.return_value = 0.0
                        await pilot.press('j', 'enter', 'D')
                        await unchanged(pilot)
                        clock.return_value = t.start + 1
                        await t.press(pilot, *command_at(0, ':x'))
                        *_, ret = await t.press(
                            pilot, *command_at(late - 0.25, ':x')
                        )

                t.assertEqual(ret[0], expected)

    async def test_next_form(t) -> None:
        # The keys of the next form and its save follow at once.
        steps = '  - [ ] Four [ID:st04ab]'
        for label, save in (
            ('the save key', ('ctrl+s',)),
            ('a command', ('colon', 'x', 'enter')),
        ):
            with t.subTest(label):
                t.source = source_dir(t)
                write(t.source, 'a-list', TASK, *THREE, steps)
                app = todo_app(t, t.source)
                counts = []

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter')
                    for n in range(3):
                        keys = ('j', 'space', *save)
                        times = [n + each / 8 for each in range(len(keys))]
                        *_, last = await t.press(pilot, *zip(times, keys))
                        counts.append(last[0])

                t.assertEqual(counts, [1, 2, 3])

    async def test_next_form_after_text(t) -> None:
        # An Enter that ended a command without a write still counts.
        for label, text, expected in (
            ('a form without a change', 'e:x\n', 0),
            ('a command before the one that saved', 'eix\x1b:foo\n:x\n', 1),
        ):
            with t.subTest(label):
                t.source = three_steps(t)
                app = todo_app(t, t.source)
                names = [
                    'escape' if each == '\x1b' else each
                    for each in keys_of(text)
                ]
                times = [n / 8 for n in range(len(names))]
                end = times[-1]

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter')
                    await t.press(pilot, *zip(times, names))
                    stands = state(app).pages
                    ret = await t.press(
                        pilot, (end + 0.125, 'd'), (end + 0.375, 'ctrl+s')
                    )

                t.assertEqual(stands, TASK_PAGE)
                t.assertEqual(ret[-1][:2], (expected, ASKS))


async def open_changed(pilot: Pilot[None]) -> None:
    """Open the edit form of a task, and change its title at any speed."""
    with patch('battodo.tui.keys._BURST', 0.0):
        await pilot.press(*EDIT, *TEXT)
        await unchanged(pilot)


def command_at(time: float, command: str) -> list[tuple[float, str]]:
    """Each key of `command` and its Enter, from `time` on, with pauses."""
    names = keys_of(f'{command}\n')
    return [(time + n / 8, name) for n, name in enumerate(names)]


def banner(app: TodoApp) -> str:
    """The text at the top of the screen, if the screen has one."""
    return shown(app, '#banner') if app.screen.query('#banner') else ''


def last_step(t: IsolatedAsyncioTestCase) -> Path:
    """A source with a task whose second subtask is the last open one."""
    source = source_dir(t)
    write(source, 'a-list', TASK, CLOSED, TWO)
    return source


def three_steps(t: IsolatedAsyncioTestCase) -> Path:
    """A source with a task of three open subtasks, and another task."""
    source = source_dir(t)
    write(source, 'a-list', TASK, *THREE, '- [ ] Another task')
    return source
