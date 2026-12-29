"""End-to-end tests of the command that saves a form and keeps it open.

A test of a time gives each key a time of its own, so it does not wait.
"""

from collections.abc import Sequence
from dataclasses import replace
from re import sub
from typing import Any, NamedTuple, Protocol
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.pilot import Pilot

from battodo.lib import update_item
from battodo.lock import SourceLock
from battodo.receipt import TaskReceipt
from battodo.tui.addition import Addition
from battodo.tui.outcome import Change
from battodo.tui.session import Session
from tests.cli.cli_runner import run_cli
from tests.environment import SOURCE_VAR
from tests.pinned_keys import quick_tick
from tests.sources import file_texts

from .apps import shown, todo_app
from .closes import (
    after_real_keys,
    key_at,
    keys_of,
    no_burst_time,
    no_text_pause,
    paint_after_write,
    unchanged,
    written,
)
from .command_guard_test import AGAIN, FORM
from .command_line_test import HOME, STEPS, TASK_PAGE, State, command, state
from .form_command_test import CLOSE, EDIT, LINES, QUIT_REFUSED, TEXT
from .form_fields import focused, in_field, no_burst, typed
from .last_subtask_form_test import QUESTION
from .save_command_test import (
    CLOCK,
    CUT,
    NO_TITLE,
    SAVE_AGAIN,
    banner,
    command_at,
    last_step,
    open_changed,
    three_steps,
)
from .stray_save_test import ASKS, NO_CHANGE
from .tick_test import press_at

WRITE = (*':w', 'enter')
STAYS = State(None, FORM, '', '')
SAID = 'The change is saved, and the form stays open.'
SAVED = STAYS._replace(message=SAID)
CHANGED = "'A task' is changed: title 'A taskx'"


class After(NamedTuple):
    """What stands after some keys, with the top and the texts of a form."""

    state: State
    top: str
    texts: list[str]
    records: int


class WriteCommandTests(IsolatedAsyncioTestCase):
    """End-to-end tests for `:w`, in a form that is no close."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = three_steps(t)
        t.start = after_real_keys()

    async def after(t, *keys: str, then: Sequence[str] = ()) -> After:
        """What stands after `keys`, on a source of its own.

        The keys of `then` come after the write that the first ones start.
        """
        t.source = three_steps(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            for each in (keys, then):
                await pilot.press(*each)
                await unchanged(pilot)
            # Each new task gets a random id.
            top = sub(r'the id \w+', 'an id', banner(app))
            texts = typed(app) if app.is_running else []
            return After(state(app), top, texts, len(written(t.source)))

    async def test_save(t) -> None:
        # The write is the one of the save key.
        no_burst(t)
        for steps, name, kind in (
            (EDIT, 'A task', 'Task   '),
            (('j', 'enter', 'E'), 'One', 'Subtask'),
        ):
            with t.subTest(name):
                await t.after(*steps, *TEXT, 'ctrl+s')
                expected = file_texts(t.source)['a-list.md']
                t.source = three_steps(t)
                app = todo_app(t, t.source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await pilot.press(*steps, *TEXT, *WRITE)
                    await unchanged(pilot)
                    ret, top = state(app), banner(app)
                    target = shown(app, '#target')
                    place = (focused(app), in_field(app), typed(app)[0])

                t.assertEqual(ret, SAVED)
                t.assertEqual(top, f"'{name}' is changed: title '{name}x'")
                t.assertIn(f'{kind}      {name}x\n', target)
                t.assertEqual(place, (0, False, f'{name}x'))
                t.assertEqual(len(written(t.source)), 1)
                t.assertEqual(file_texts(t.source)['a-list.md'], expected)

    async def test_leave(t) -> None:
        # The form has no change after the write, so nothing asks.
        no_burst(t)
        for keys, code in (
            ((*':q', 'enter'), 0),
            ((*':x', 'enter'), None),
            (('q',), None),
            (('escape',), None),
            ((*':qa', 'enter'), 0),
            (('ctrl+q',), 0),
        ):
            with t.subTest(keys=keys):
                ret = await t.after(*EDIT, *TEXT, *WRITE, then=keys)

                t.assertEqual((ret.state.code, ret.records), (code, 1))
                if code is None:
                    t.assertEqual(ret.state, State(None, TASK_PAGE, '', ''))

    async def test_second_write(t) -> None:
        no_burst(t)
        due = ('j', 'i', *'2026-08-31', 'escape')
        for label, keys, expected, count in (
            ('no new change', WRITE, State(None, FORM, '', NO_CHANGE), 1),
            ('a new change', (*due, *WRITE), SAVED, 2),
            (
                'a new change, by the save key',
                (*due, 'ctrl+s'),
                State(None, TASK_PAGE, '', ''),
                2,
            ),
        ):
            with t.subTest(label):
                ret = await t.after(*EDIT, *TEXT, *WRITE, then=keys)

                top = "'A taskx' is changed: due '2026-08-31'"
                t.assertEqual((ret.state, ret.records), (expected, count))
                t.assertEqual(ret.top, top if count == 2 else CHANGED)

    async def test_undo(t) -> None:
        # The text of before the write is a change of the written one.
        no_burst(t)
        undone = "'A taskx' is changed: title 'A task'"
        quits = (*':q', 'enter')
        for label, keys, message, top, text, count in (
            ('a quit', quits, QUIT_REFUSED, CHANGED, 'A task', 1),
            ('a write', WRITE, SAID, undone, 'A task', 2),
            ('a redo', ('ctrl+r', *WRITE), NO_CHANGE, CHANGED, 'A taskx', 1),
        ):
            with t.subTest(label):
                ret = await t.after(*EDIT, *TEXT, *WRITE, then=('u', *keys))

                t.assertEqual(ret.state, State(None, FORM, '', message))
                t.assertEqual((ret.top, ret.texts[0]), (top, text))
                t.assertEqual(ret.records, count)

        with t.subTest('a redo of a day'):
            # The text of the redo is the written day without its hyphens.
            day = ('j', 'i', *'20260912', 'escape')
            leave = ('u', 'ctrl+r', 'q')

            ret = await t.after(*EDIT, *day, *WRITE, then=leave)

            t.assertEqual(ret.state, State(None, TASK_PAGE, '', ''))
            t.assertEqual(ret.records, 1)

    async def test_other_writer(t) -> None:
        # The second write compares with the task as the first one left it.
        no_burst(t)
        # A save counts at once after the refusal.
        t.enterContext(patch('battodo.tui.keys.REPEAT', 0.0))
        app = todo_app(t, t.source)
        update = ['task', 'ab12cd', 'update', '--due', '2026-10-01']

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press(*EDIT, *TEXT, *WRITE)
            await unchanged(pilot)
            run_cli(update, {SOURCE_VAR: str(t.source)})
            await pilot.press(*TEXT, *WRITE)
            await unchanged(pilot)
            ret, top, texts = state(app), banner(app), typed(app)
            count = len(written(t.source))
            await pilot.press(*WRITE)
            await unchanged(pilot)
            last = (state(app), len(written(t.source)))

        t.assertEqual(ret, STAYS)
        t.assertEqual(
            top.partition('.')[0],
            "'A taskx' is not changed: another writer changed it",
        )
        t.assertEqual(texts[:2], ['A taskxx', '2026-10-01'])
        t.assertEqual((count, last), (2, (SAVED, 3)))

    async def test_leave_after_question(t) -> None:
        # The line of the finished write stays on the page below, also if the
        # write before it asked for one more save.
        no_burst(t)
        t.enterContext(patch('battodo.tui.keys.REPEAT', 0.0))
        app = todo_app(t, t.source)
        update = ['task', 'ab12cd', 'update', '--due', '2026-10-01']

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press(*EDIT, *TEXT)
            run_cli(update, {SOURCE_VAR: str(t.source)})
            for keys in (WRITE, WRITE, ('q',)):
                await pilot.press(*keys)
                await unchanged(pilot)
            ret = (state(app).pages, banner(app))

        t.assertEqual(ret, (TASK_PAGE, CHANGED))

    async def test_other_text(t) -> None:
        # The form can show another text than the user left there. A save then
        # counts after the time to read it.
        no_burst(t)
        clock = t.enterContext(patch(CLOCK, autospec=True))
        day = ('j', 'i', *'20260912', 'escape')
        spaces = ('i', 'space', 'x', 'space', 'escape')
        lines = ('G', 'i', 'space', 'a', 'enter', 'enter', 'b', 'escape')
        again = f':w  {AGAIN}'
        for label, change, place, text, keys, expected in (
            ('a day, too soon', day, 1, '2026-09-12', at(0.5, 'ctrl+s'), 1),
            ('a day', day, 1, '2026-09-12', at(1.125, 'ctrl+s'), 2),
            ('a day, :w', day, 1, '2026-09-12', command_at(0.5, ':w'), 1),
            ('a description', lines, 6, 'a\nb', at(0.5, 'ctrl+s'), 1),
            ('a title', spaces, 0, 'A task x', at(0.5, 'ctrl+s'), 2),
        ):
            with t.subTest(label):
                clock.return_value = 0.0
                t.source = three_steps(t)
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*EDIT, *change)
                    with SourceLock(t.source):
                        await pilot.press(*WRITE)
                        clock.return_value = t.start
                    await unchanged(pilot)
                    ret = (state(app).pages, typed(app)[place])
                    reduces = app.screen.query_one('#reduced').display
                    before = len(written(t.source))
                    await press(t, pilot, (0.25, 'u'), *keys)
                    line = command(app)
                    count = len(written(t.source))

                t.assertEqual((*ret, reduces), (FORM, text, False))
                t.assertEqual((before, count), (1, expected))
                t.assertEqual(line, again if ':w' in label else '')

    async def test_new(t) -> None:
        # The write makes the thing, so a second one would make it again.
        no_burst(t)
        for form in ('a new task', 'a new subtask', 'a note'):
            with t.subTest(form):
                steps, change, below = LINES[form]

                ret = await t.after(*steps, *change, *WRITE)
                expected = await t.after(*steps, *change, 'ctrl+s')

                t.assertEqual(ret, expected)
                t.assertEqual(ret.state, State(None, below, '', ''))
                t.assertEqual(ret.records, 1)

    async def test_refusal(t) -> None:
        # The form shows what it shows after the save key.
        no_burst(t)
        erased = ('i', *['backspace'] * 6, 'escape')
        no_day = ('j', 'i', 'x', 'escape')
        no_note = 'a note is needed: type one, then press ctrl+s'
        for label, keys, line in (
            ('an unchanged task', EDIT, NO_CHANGE),
            ('an unchanged subtask', ('j', 'enter', 'E'), NO_CHANGE),
            ('an untouched new task', ('o', 'escape'), NO_TITLE),
            ('an untouched note', ('j', 'enter', 'n', 'escape'), no_note),
            ('an empty title', (*EDIT, *erased), NO_TITLE),
            ('a bad date', (*EDIT, *no_day), ''),
            ('a task that stays open', (*CLOSE, 'l', 'l'), NO_CHANGE),
        ):
            with t.subTest(label):
                ret = await t.after(*keys, *WRITE)
                expected = await t.after(*keys, 'ctrl+s')

                t.assertEqual(ret, expected)
                t.assertEqual(ret.state.pages[-1], 'FormScreen')
                t.assertEqual((ret.state.message, ret.records), (line, 0))

    async def test_no_task(t) -> None:
        # btodo can write a change and then not read the task again.
        no_burst(t)

        def unread(*args: Any, **given: Any) -> TaskReceipt:
            return replace(update_item(*args, **given), task=None)

        t.enterContext(
            patch(
                'battodo.tui.session.update_item',
                autospec=True,
                side_effect=unread,
            )
        )

        ret = await t.after(*EDIT, *TEXT, *WRITE)

        t.assertEqual(ret.state, State(None, TASK_PAGE, '', ''))
        t.assertEqual((ret.top, ret.records), ("'A task' is changed", 1))

    async def test_page(t) -> None:
        no_burst(t)
        for page, steps in STEPS.items():
            with t.subTest(page):
                ret = await t.after(*steps, *WRITE)
                before = await t.after(*steps)

                line = "On this screen, ':w' does nothing."
                t.assertEqual(ret.state, before.state._replace(message=line))
                t.assertEqual(ret.records, 0)

    async def test_time(t) -> None:
        # The gap before each key, the `:` included.
        asks = f':w  {AGAIN}'
        for label, gaps, expected in (
            ('each key apart', (0, 0.0625, 0.0625), ('', 1)),
            ('no letter apart', (0, 0.001, 0.08), (asks, 0)),
            ('an enter at once', (0, 1, 0.01), (asks, 0)),
            ('a second enter', (0, 0.001, 0.08, 0.2), ('', 1)),
            ('two enters at once', (0, 1, 0.01, 0.01), (asks, 0)),
        ):
            with t.subTest(label):
                t.source = three_steps(t)
                app = todo_app(t, t.source)
                time = after_real_keys()

                async with app.run_test(size=(80, 24)) as pilot:
                    await open_changed(pilot)
                    for gap, key in zip(gaps, keys_of(':w\n\n')):
                        time += gap
                        await press_at(pilot, time, key)
                    await unchanged(pilot)
                    ret = (state(app).command, len(written(t.source)))

                t.assertEqual(ret, expected)

    async def test_cut(t) -> None:
        # Both keys arrive in one turn of the event loop. The save key then
        # closes the form: the stopped command leaves nothing behind.
        for key in ('z', 'j', 'enter'):
            with t.subTest(key=key):
                t.source = three_steps(t)
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await open_changed(pilot)
                    for time, name in zip(
                        (0, 1, 2, 2.03125), [*keys_of(':w\n'), key]
                    ):
                        app.post_message(key_at(t.start + time, name))
                    await unchanged(pilot)
                    ret, count = state(app), len(written(t.source))
                    await press(t, pilot, (4, 'ctrl+s'))
                    last = (state(app).pages, len(written(t.source)))

                t.assertEqual((ret, count), (State(None, FORM, '', CUT), 0))
                t.assertEqual(last, (TASK_PAGE, 1))

    async def test_held_enter(t) -> None:
        # The repeats of the Enter write nothing more, and start no edit.
        app = todo_app(t, t.source)
        repeats = [(0.75 + n / 32, 'enter') for n in range(40)]

        async with app.run_test(size=(80, 24)) as pilot:
            await open_changed(pilot)
            await press(t, pilot, *command_at(0, ':w'), *repeats)
            ret, place = state(app), (focused(app), in_field(app))

        t.assertEqual((ret, place), (SAVED, (0, False)))
        t.assertEqual(len(written(t.source)), 1)

    async def test_key_in_write(t) -> None:
        # The form takes no key while its write runs, and opens no command.
        no_burst(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*EDIT, *TEXT)
            with SourceLock(t.source):
                await pilot.press(*WRITE, *WRITE, 'j', 'i', 'z')
                during = (state(app), typed(app)[0], focused(app))
            await unchanged(pilot)
            ret, place = state(app), (focused(app), in_field(app))

        t.assertEqual(during, (STAYS, 'A taskx', 0))
        t.assertEqual((ret, place), (SAVED, (0, False)))
        t.assertEqual(len(written(t.source)), 1)

    async def test_key_after_write(t) -> None:
        # The form takes no part of a text that started during the write.
        no_burst(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(120, 24)) as pilot:
            await open_changed(pilot)
            with SourceLock(t.source):
                await pilot.press(*WRITE)
                await press_at(pilot, t.start, 'j')
            await unchanged(pilot)
            await press_at(pilot, t.start + 0.25, 'i')
            await press_at(pilot, t.start + 0.5, 'z')
            ret, place = state(app), (focused(app), in_field(app))
            texts = typed(app)
            await press_at(pilot, t.start + 1.125, 'j')
            await press_at(pilot, t.start + 1.375, 'i')
            last = (state(app), focused(app), in_field(app))

        line = (
            'A key came during a write. Wait a moment, then type the last keys'
            ' again.'
        )
        t.assertEqual((ret, place), (State(None, FORM, '', line), (0, False)))
        t.assertEqual(texts[0], 'A taskx')
        t.assertEqual(last, (STAYS, 1, True))

    async def test_key_after_refusal(t) -> None:
        # The first `j` comes before the form shows why nothing is written.
        no_burst(t)
        paint_after_write(t, t.start + 1)
        app = todo_app(t, t.source)
        update = ['task', 'ab12cd', 'update', '--due', '2026-10-01']

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*EDIT, *TEXT)
            run_cli(update, {SOURCE_VAR: str(t.source)})
            await pilot.press(*WRITE)
            await unchanged(pilot)
            await press(t, pilot, (0.75, 'j'), (1.125, 'j'))
            ret, place = state(app), focused(app)
            await press(t, pilot, (1.75, 'j'))
            last = (state(app), focused(app))

        line = (
            'A key came during a write. Wait a moment, then type the last keys'
            ' again.'
        )
        t.assertEqual((ret, place), (State(None, FORM, '', line), 0))
        t.assertEqual(last, (STAYS, 1))
        t.assertEqual(len(written(t.source)), 1)

    async def test_other_writer_in_write(t) -> None:
        # No undo brings a text back over the one of another writer.
        no_burst(t)

        def late(*args: Any, **given: Any) -> TaskReceipt:
            path = t.source / 'a-list.md'
            text = path.read_text().replace('2026-08-31', '2026-10-01')
            path.write_text(text)
            return update_item(*args, **given)

        due = ('j', 'i', *'2026-08-31', 'escape')
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press(*EDIT, *due, *WRITE)
            await unchanged(pilot)
            # Only the second write meets the other writer.
            t.enterContext(
                patch(
                    'battodo.tui.session.update_item',
                    autospec=True,
                    side_effect=late,
                )
            )
            await pilot.press('g', 'i', 'x', 'escape', *WRITE)
            await unchanged(pilot)
            shows = typed(app)[:2]
            await pilot.press('u', 'u')
            ret = (typed(app)[:2], state(app).message)

        t.assertEqual(shows, ['A taskx', '2026-10-01'])
        t.assertEqual(ret, (shows, 'This form has no edit to undo.'))

    async def test_quit_in_write(t) -> None:
        # The quit waits for the end of the write.
        no_burst(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*EDIT, *TEXT)
            with SourceLock(t.source):
                await pilot.press(*WRITE, 'ctrl+q')
                during = app.return_code
            await unchanged(pilot)

        t.assertEqual((during, app.return_code), (None, 0))
        t.assertEqual(len(written(t.source)), 1)

    async def test_hint(t) -> None:
        # A narrow terminal still shows the name of each command.
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 24)) as pilot:
            await pilot.press(*EDIT, ':')
            ret = command(app)

        expected = (
            ':  Type :w :x :q :q! :h (! drops a ch\N{HORIZONTAL ELLIPSIS}'
        )
        t.assertEqual(ret, expected)


class WriteCloseTests(IsolatedAsyncioTestCase):
    """End-to-end tests for `:w` in the form that closes a task."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = three_steps(t)
        t.start = after_real_keys()

    async def test_like_leave(t) -> None:
        # The write closes the task, so the form closes, as after `:x`. The
        # Enter comes three times, with a pause, until the form is gone.
        done = f"done? {SAVE_AGAIN} Task: 'A task'"
        step = f"done? {SAVE_AGAIN} Subtask: 'One'"
        scratch = f"scratched? {SAVE_AGAIN} Task: 'A task'"
        stays = f"stays open? {SAVE_AGAIN} Task: 'A task'"
        for label, text, line, counts, stands in (
            ('a close', 'd:', '', [1], HOME),
            ('a subtask', 'D:', '', [1], TASK_PAGE),
            ('a letter on the page', 'zd:', done, [0, 0, 1], HOME),
            ('a letter in the form', 'dz:', done, [0, 0, 1], HOME),
            ('a letter before a subtask', 'zD:', step, [0, 0, 1], TASK_PAGE),
            ('another command', 'd:foo\n:', done, [0, 0, 1], HOME),
            ('a command that goes up', 'e:x\nd:', done, [0, 0, 1], HOME),
            ('a scratch', 'x:', scratch, [0, 0, 1], HOME),
            ('a letter, and another outcome', 'dzll:', stays, [0, 0, 0], FORM),
        ):
            with t.subTest(label):
                t.source = three_steps(t)
                app = todo_app(t, t.source)
                names = keys_of(f'{text}w')
                end = len(names) / 8
                ret: list[int] = []
                lines = []

                async with app.run_test(size=(200, 24)) as pilot:
                    await pilot.press('j', 'enter')
                    await press(
                        t,
                        pilot,
                        *((n / 8, k) for n, k in enumerate(names)),
                    )
                    for pause in (0, 0.5, 1.5):
                        if not any(ret):
                            await press(t, pilot, (end + pause, 'enter'))
                            ret.append(len(written(t.source)))
                            lines.append(command(app))
                    pages = state(app).pages

                t.assertEqual(ret, counts)
                t.assertEqual(lines[0], f':w  {line}' if line else '')
                t.assertEqual(pages, stands)

    async def test_last_subtask(t) -> None:
        # Only a second save closes both, and only after the time to read.
        soon = f":w  done? {SAVE_AGAIN} Subtask: 'Two'"
        for label, keys, expected in (
            ('a second command', command_at(2.125, ':w'), (HOME, 2, '')),
            ('a command too soon', command_at(1.25, ':w'), (FORM, 0, soon)),
            ('the save key', at(2.25, 'ctrl+s'), (HOME, 2, '')),
            (
                'a letter, then the save key',
                [*at(2.25, 'z'), *at(3, 'ctrl+s')],
                (FORM, 0, ASKS),
            ),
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
                        await press(t, pilot, *command_at(0, ':w'))
                        asked = (state(app), banner(app))
                        await press(t, pilot, *keys)
                        ret, count = state(app), len(written(t.source))

                t.assertEqual(asked, (STAYS, QUESTION))
                t.assertEqual((ret.pages, count, ret.message), expected)

    async def test_text_after_write(t) -> None:
        # A text that starts during the write is no answer to the question, so
        # the save after it asks again.
        again = f":w  done? {SAVE_AGAIN} Subtask: 'Two'"
        for label, keys, message in (
            ('the save key', at(2.25, 'ctrl+s'), ASKS),
            ('a command', command_at(2.25, ':w'), again),
        ):
            with t.subTest(label):
                t.source = last_step(t)
                app = todo_app(t, t.source)

                async with app.run_test(size=(200, 24)) as pilot:
                    with patch(CLOCK, autospec=True) as clock:
                        clock.return_value = 0.0
                        await pilot.press('j', 'enter', 'D')
                        await unchanged(pilot)
                        clock.return_value = t.start + 0.5
                        with SourceLock(t.source):
                            for time, name in (
                                *command_at(0, ':w'),
                                *at(0.4375, 'z'),
                            ):
                                app.post_message(key_at(t.start + time, name))
                                await pilot.pause()
                        await unchanged(pilot)
                        asked = banner(app)
                        text = [(0.75 + n / 4, 'z') for n in range(4)]
                        await press(t, pilot, *text, *keys)
                        ret, count = state(app), len(written(t.source))

                t.assertEqual(asked, QUESTION)
                t.assertEqual((ret.pages, count), (FORM, 0))
                t.assertEqual(ret.message, message)

    async def test_next_form(t) -> None:
        # The Enter of a command that wrote is no letter that did nothing. The
        # one of a command without a write is.
        for label, change, expected in (
            ('a write', TEXT, (2, '')),
            ('no write', (), (0, ASKS)),
        ):
            with t.subTest(label):
                t.source = three_steps(t)
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter')
                    keys = ('e', *change, 'colon', 'w', 'enter', 'escape', 'd')
                    times = [n / 8 for n in range(len(keys))]
                    await press(t, pilot, *zip(times, keys))
                    stands = state(app).pages
                    await press(t, pilot, (times[-1] + 0.25, 'ctrl+s'))
                    ret = (len(written(t.source)), state(app).message)

                t.assertEqual(stands, FORM)
                t.assertEqual(ret, expected)


class SecondWriteTests(IsolatedAsyncioTestCase):
    """End-to-end tests for a change while another write runs."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = three_steps(t)
        begin = Session.begin

        def begin_after_another(session: Session, change: Change) -> bool:
            begin(session, Addition('a-list', 'Another'))
            return begin(session, change)

        t.enterContext(
            patch.object(
                Session,
                'begin',
                autospec=True,
                side_effect=begin_after_another,
            )
        )

    async def test_form(t) -> None:
        # The form keeps the text, and names the write that runs.
        no_burst(t)
        for label, keys in (
            ('the save key', ('ctrl+s',)),
            ('a command', (*':x', 'enter')),
            ('a command that stays', WRITE),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await pilot.press(*EDIT, *TEXT)
                    before = typed(app)
                    await pilot.press(*keys)
                    await unchanged(pilot)
                    ret, after = state(app), typed(app)
                    top = shown(app, '#banner')

                t.assertEqual(ret, State(None, FORM, '', ''))
                t.assertEqual(after, before)
                t.assertEqual(top, RUNS)
                t.assertEqual(written(t.source), [])

    async def test_tick(t) -> None:
        quick_tick(t)
        no_burst_time(t)
        no_text_pause(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('j', 'enter', 'j', 'space')
            await unchanged(pilot)
            ret, top = state(app).pages, shown(app, '#banner')

        t.assertEqual((ret, top), (TASK_PAGE, RUNS))
        t.assertEqual(written(t.source), [])


class _Timed(Protocol):
    """A test that has a start for the times of its keys."""

    start: float


async def press(
    t: _Timed, pilot: Pilot[None], *keys: tuple[float, str]
) -> None:
    """Press each key, at its time after the start of the test."""
    for time, name in keys:
        await press_at(pilot, t.start + time, name)
        await unchanged(pilot)


def at(time: float, name: str) -> list[tuple[float, str]]:
    """One key and its time."""
    return [(time, name)]


# What the top says while the other write runs.
RUNS = (
    "adding 'Another': a quit waits for the end of this write, and no other"
    ' write starts before it'
)
