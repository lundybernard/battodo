"""End-to-end tests of the tick on the subtasks of the task screen."""

from itertools import product
from pathlib import Path
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.events import Key, Paste
from textual.pilot import Pilot

from battodo.lock import SourceLock
from battodo.tui.app import TodoApp
from battodo.tui.outcome import Outcome
from battodo.tui.task_text import TaskText
from tests.behavioral.mutate.last_subtask_test import log_text, recorded
from tests.cli.cli_runner import run_cli
from tests.environment import SOURCE_VAR
from tests.pinned_keys import quick_tick, show_entries
from tests.sources import file_texts, source_dir, write

from .apps import shown, todo_app
from .closes import (
    CHANGED,
    after_real_keys,
    close_source,
    key_at,
    no_burst_time,
    press_with_pause,
    settled,
    unchanged,
    written,
)
from .form_fields import fill
from .go_up_test import pages
from .outline_test import TASK, THREE, long_source, under_cursor
from .task_test import scroll, write_notes

SIZES = ((80, 24), (40, 10))
WAIT = 'Wait 2 seconds without a key, then press space again.'
# The same line on a screen of 40 columns.
WAIT_40 = 'Wait 2 seconds without a key, then pr…'
SECOND = 'Press space a second time, after 1 second without a key.'
MOVED = (
    'the list changed, and the cursor stands on another subtask: look at it, '
    'then press space again.'
)
NO_ID = (
    "'Two' is not closed: it has no id. On the command line, a note gives it "
    "one: btodo task '<a part of its title>' note '<a note>'"
)


class TickTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the tick of battodo.tui.task_pane.TaskPane."""

    maxDiff = None

    def setUp(t) -> None:
        quick_tick(t)
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        no_burst_time(t)

    async def test_record(t) -> None:
        for size in SIZES:
            with t.subTest(size=size):
                source, twin = source_dir(t), source_dir(t)
                for each in (source, twin):
                    write(each, 'a-list', TASK, *THREE)
                app = todo_app(t, source)

                async with app.run_test(size=size) as pilot:
                    await press_with_pause(pilot, 'j', 'l', 'j', 'space')
                    await settled(pilot)
                    line = under_cursor(app)
                    banner = shown(app, '#banner')
                    depth = len(app.screen_stack)
                _, _, code = run_cli(
                    ['task', 'st02ab', 'done'], {SOURCE_VAR: str(twin)}
                )

                t.assertEqual(line, ('[x] Two', 'painted'))
                t.assertEqual((banner, depth), ("'Two' is completed", 2))
                t.assertEqual(
                    written(source),
                    [('TaskCompleted', 'task/st02ab', 'agent', 'tui')],
                )
                t.assertEqual(code, 0)
                t.assertEqual(events(source), events(twin))
                t.assertEqual(log_text(source), log_text(twin))
                t.assertEqual(
                    (source / 'a-list.md').read_text(encoding='utf-8'),
                    (twin / 'a-list.md').read_text(encoding='utf-8'),
                )

    async def test_each_line(t) -> None:
        steps = [f'  - [ ] Step {n} [ID:st{n:02}ab]' for n in range(12)]
        write(t.source, 'a-list', TASK, *steps)
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 10)) as pilot:
            await press_with_pause(pilot, 'j', 'l', 'j', 'k')
            for _ in steps[1:]:
                await pilot.press('space')
                await settled(pilot)
                await pilot.press('j')
            line = under_cursor(app)

        t.assertEqual(line, ('[ ] Step 11', 'painted'))
        t.assertEqual(
            [stream for _, stream, *_ in written(t.source)],
            [f'task/st{n:02}ab' for n in range(11)],
        )

    async def test_group(t) -> None:
        one, two, three = THREE
        write(t.source, 'a-list', TASK, one, f'  {two}', three)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await press_with_pause(pilot, 'j', 'l', 'j', 'space')
            await settled(pilot)
            banner = shown(app, '#banner')
            depth = len(app.screen_stack)

        t.assertEqual(banner, "'Two' is completed, and with it 'One'")
        t.assertEqual(depth, 2)
        t.assertEqual(len(written(t.source)), 2)

    async def test_refused(t) -> None:
        one, two, three = THREE
        for label, lines, message in (
            (
                'open subtasks',
                (one, two, f'  {three}', '    - [ ] Four'),
                "'Two' has 2 open subtasks: tick them first",
            ),
            ('no id', (one, '  - [ ] Two', three), NO_ID),
        ):
            for size in SIZES:
                with t.subTest(label, size=size):
                    write(t.source, 'a-list', TASK, *lines)
                    before = file_texts(t.source)
                    app = todo_app(t, t.source)

                    async with app.run_test(size=size) as pilot:
                        await press_with_pause(pilot, 'j', 'l', 'j', 'space')
                        await unchanged(pilot)
                        banner = shown(app, '#banner')
                        depth = len(app.screen_stack)

                    t.assertEqual(depth, 2)
                    t.assertEqual(' '.join(banner.split()), message)
                    t.assertEqual(file_texts(t.source), before)

    async def test_changed_meanwhile(t) -> None:
        one, two, three = THREE
        closed = two.replace('[ ]', '[x]')
        for label, line, message in (
            (
                'closed',
                closed,
                "'Two' is not closed: id: no open task has the id 'st02ab'",
            ),
            (
                'renamed',
                two.replace('Two', 'Second'),
                f"'Two' is not closed: {CHANGED}",
            ),
        ):
            with t.subTest(label):
                write(t.source, 'a-list', TASK, *THREE)
                app = todo_app(t, t.source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await press_with_pause(pilot, 'j', 'l', 'j')
                    write(t.source, 'a-list', TASK, one, line, three)
                    await pilot.press('space')
                    await unchanged(pilot)
                    banner = shown(app, '#banner')

                t.assertEqual(banner, message)
                t.assertEqual(written(t.source), [])

    async def test_running(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            with SourceLock(t.source):
                await press_with_pause(
                    pilot, 'j', 'l', 'g', 'space', 'j', 'space'
                )
                banner = shown(app, '#banner')
                held = written(t.source)
            await unchanged(pilot)
            line = under_cursor(app)

        t.assertEqual(
            banner,
            "closing 'One': a quit waits for the end of this write, and no "
            'other write starts before it',
        )
        t.assertEqual(held, [])
        t.assertEqual([each[1] for each in written(t.source)], ['task/st01ab'])
        t.assertEqual(line, ('[ ] Two', 'painted'))

    async def test_left_page(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            with SourceLock(t.source):
                await press_with_pause(pilot, 'j', 'l', 'g', 'space', 'escape')
            await settled(pilot)
            depth = len(app.screen_stack)
            banner = shown(app, '#banner')

        t.assertEqual((depth, banner), (1, "'One' is completed"))

    async def test_reading_place(t) -> None:
        write_notes(t.source, 'A line\n' * 20)
        app = todo_app(t, t.source)

        async with app.run_test(size=(60, 20)) as pilot:
            await press_with_pause(pilot, 'j', 'l', 'G', 'j', 'j')
            before = (scroll(app), under_cursor(app))
            await pilot.press('space')
            await settled(pilot)
            after = (scroll(app), under_cursor(app))

        t.assertEqual(before, (2, ('[ ] Three', 'painted')))
        t.assertEqual(after, (2, ('[x] Three', 'painted')))


class TickGuardTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the keys that tick nothing."""

    maxDiff = None

    def setUp(t) -> None:
        quick_tick(t)
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        t.start = after_real_keys()
        no_burst_time(t)

    async def test_prose(t) -> None:
        for text, *expected in (
            # The first `i` opens the history, which takes the other keys.
            ('buy milk g jk mint ', ('', 3), ('', 3)),
            ('buy a jug g jk but ', (WAIT, 2), (WAIT_40, 2)),
            # Into the history, back, and then a space.
            ('i h j ', (WAIT, 2), (WAIT_40, 2)),
        ):
            sizes = zip(SIZES, expected, strict=True)
            for (size, state), pause in product(sizes, (0.0, 0.125, 0.25)):
                with t.subTest(text, size=size, pause=pause):
                    app = todo_app(t, t.source)

                    async with app.run_test(size=size) as pilot:
                        await pilot.press('j', 'l')
                        for place, name in enumerate(text):
                            time = t.start + place * pause
                            await press_at(pilot, time, name)
                        await unchanged(pilot)
                        banner = shown(app, '#message')
                        depth = len(app.screen_stack)

                    t.assertEqual((banner, depth), state)
                    t.assertEqual(written(t.source), [])

    async def test_text_without_lines(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'l')
            await press_at(pilot, t.start, 'a')
            # The key arrives before the text has the lines of the page.
            vars(app.screen.query_one('#task'))['_outline'] = ()
            await press_at(pilot, t.start + 0.25, 'space')
            ret = (shown(app, '#message'), len(app.screen_stack))

        t.assertEqual(ret, ('', 2))

    async def test_after_text(t) -> None:
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'l')
            for time, name in (
                (0.0, 'a'),
                (0.125, ' '),
                (1.5, 'j'),
                (1.875, ' '),
                (3.0, ' '),
            ):
                await press_at(pilot, t.start + time, name)
                await unchanged(pilot)
                banner = shown(app, '#banner')
                line = shown(app, '#message')
                ret.append((banner, line, len(written(t.source))))

        quiet = ('', '', 0)
        hint = ('', WAIT, 0)
        ticked = ("'Two' is completed", '', 1)
        t.assertEqual(ret, [quiet, hint, quiet, hint, ticked])

    async def test_held_key(t) -> None:
        repeating = '  - [ ] One [DUE:2026-08-05] [REPEAT:7d] [ID:st01ab]'
        again = (
            "'One' is completed\n"
            "'One' repeats: it is open again, and due 2026-08-12"
        )
        for first, message in (
            (THREE[0], "'One' is completed"),
            (repeating, again),
        ):
            with t.subTest(first):
                source = source_dir(t)
                write(source, 'a-list', TASK, first, *THREE[1:])
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'l', 'g')
                    for time in (0.0, 0.75, 0.875, 1.0, 1.125, 2.0):
                        await press_at(pilot, t.start + time, ' ')
                    await unchanged(pilot)
                    banner = shown(app, '#banner')

                t.assertEqual(banner, message)
                t.assertEqual(len(written(source)), 1)

    async def test_early_space(t) -> None:
        for label, before, keys, place in (
            ('a line on the screen', 'jjjjjjj', 'k', 'painted'),
            ('a line below the screen', '', 'jjjjjj', 'cut'),
        ):
            with t.subTest(label):
                source = source_dir(t)
                long_source(source)
                app = todo_app(t, source)

                async with app.run_test(size=(40, 10)) as pilot:
                    await pilot.press('j', 'l', *before)
                    # The space arrives before the jump to the line.
                    with patch.object(TaskText, '_reveal', autospec=True):
                        for name in (*keys, ' '):
                            app.post_message(a_key(t.start, name))
                        await unchanged(pilot)
                        early = (under_cursor(app), ticked(source))

                    # After a wrong tick, the next space opens a question.
                    t.assertEqual(early, (('[ ] Step 6', place), []))

                    # The patch drops the jump, so only another early space
                    # shows that such a space jumps to the line.
                    await press_at(pilot, t.start + 2, ' ')
                    await unchanged(pilot)
                    late = (under_cursor(app), ticked(source))

                t.assertEqual(late, (('[ ] Step 6', 'painted'), []))

    async def test_unseen_line(t) -> None:
        long_source(t.source)
        for size in SIZES:
            with t.subTest(size=size):
                app = todo_app(t, t.source)

                async with app.run_test(size=size) as pilot:
                    await press_with_pause(pilot, 'j', 'l', 'G', 'G')
                    away = under_cursor(app)
                    await pilot.press('space')
                    await unchanged(pilot)
                    back = under_cursor(app)
                    depth = len(app.screen_stack)

                t.assertEqual(away[1], 'cut')
                t.assertEqual(back, (away[0], 'painted'))
                t.assertEqual(depth, 2)
                t.assertEqual(ticked(t.source), [])

    async def test_moved_cursor(t) -> None:
        one, _, three = THREE
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('j', 'l', 'j')
            write(t.source, 'a-list', TASK, one, three)
            for time, name in (
                (0.0, 'r'),
                (0.5, ' '),
                (2.0, ' '),
                (3.0, ' '),
            ):
                await press_at(pilot, t.start + time, name)
                await unchanged(pilot)
                banner = shown(app, '#banner')
                row = shown(app, '#message')
                ret.append((banner, row, len(written(t.source))))
            line = under_cursor(app)

        t.assertEqual(
            ret,
            [
                ('', 'The source is read again.', 0),
                ('', WAIT, 0),
                (MOVED, '', 0),
                ("'Three' is completed", '', 1),
            ],
        )
        t.assertEqual(line, ('[x] Three', 'painted'))

    async def test_moved_by_tick(t) -> None:
        group = '  - [ ] A group [DUE:2026-08-05] [REPEAT:7d] [ID:gr01ab]'
        one, two, three = THREE
        moved = f"{MOVED}\n'One' is completed, and with it 'A group'"
        for label, names, expected in (
            ('a space', ' ', (moved, 2)),
            ('a key that moves the cursor', 'j ', ("'Three' is completed", 3)),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', TASK, group, f'  {one}', two, three)
                app = todo_app(t, source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await press_with_pause(pilot, 'j', 'l', 'j', 'space')
                    await settled(pilot)
                    line = under_cursor(app)
                    for name in names:
                        await press_at(pilot, t.start, name)
                    await unchanged(pilot)
                    ret = (shown(app, '#banner'), len(written(source)))

                # The group is open again, and its subtask is gone.
                t.assertEqual(line, ('[ ] Two', 'painted'))
                t.assertEqual(ret, expected)

    async def test_click(t) -> None:
        show_entries(t, 'tick')
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await press_with_pause(pilot, 'j', 'l', 'j')
            await click_key(pilot, 'space')
            banner = shown(app, '#message')
            rows = app.screen.query('SubtaskRow')
            await pilot.click(rows[2])
            await pilot.click(rows[2])
            await unchanged(pilot)
            line = under_cursor(app)

        t.assertEqual(banner, SECOND)
        t.assertEqual(line, ('[ ] Three', 'painted'))
        t.assertEqual(written(t.source), [])

    async def test_locked(t) -> None:
        app = todo_app(t, t.source)
        t.enterContext(patch('battodo.lock.WAIT', 0.05))

        async with app.run_test(size=(200, 24)) as pilot:
            with SourceLock(t.source):
                await press_with_pause(pilot, 'j', 'l', 'g', 'space')
                await settled(pilot)
            await unchanged(pilot)
            banner = shown(app, '#banner')
            line = under_cursor(app)

        t.assertIn("'One' is not closed: ", banner)
        t.assertIn('is in use by another btodo: try again', banner)
        t.assertEqual(line, ('[ ] One', 'painted'))
        t.assertEqual(written(t.source), [])


class TickPasteTests(IsolatedAsyncioTestCase):
    """End-to-end tests for a paste into the page of a task."""

    async def test_paste(t) -> None:
        quick_tick(t)
        start = after_real_keys()
        for text in ('jam in milk ' * 3, 'j j j j '):
            for waits in (False, True):
                with t.subTest(text, waits=waits):
                    source = source_dir(t)
                    long_source(source)
                    app = todo_app(t, source)

                    async with app.run_test(size=(40, 10)) as pilot:
                        await pilot.press('j', 'l')
                        app.post_message(Paste(text))
                        # A terminal without bracketed paste sends keys.
                        for place, name in enumerate(text):
                            time = start + place / 128
                            app.post_message(a_key(time, name))
                            if waits:
                                await pilot.pause()
                        await unchanged(pilot)

                    t.assertEqual(ticked(source), [])


class ClosedFormTests(IsolatedAsyncioTestCase):
    """End-to-end tests for a key that comes to a form right after its end."""

    async def test_key_of_closed_form(t) -> None:
        quick_tick(t)
        start = after_real_keys()
        for *closes, text in (
            ('q', ''),
            ('escape', ''),
            ('colon', 'x', 'enter', ''),
            ('ctrl+s', 'A title'),
        ):
            for name in ('j', 'space'):
                with t.subTest('no tick', closes=closes, key=name):
                    source = source_dir(t)
                    write(source, 'a-list', TASK, *THREE)
                    app = todo_app(t, source)

                    async with app.run_test(size=(80, 24)) as pilot:
                        await pilot.press('j', 'l', 'e')
                        await fill(pilot, text or 'A task')
                        for count, key in enumerate((*closes, name)):
                            app.post_message(key_at(start + count / 16, key))
                        await unchanged(pilot)
                        depth = len(app.screen_stack)
                        await press_at(pilot, start + 2.75, 'space')
                        await unchanged(pilot)
                        ret = (shown(app, '#message'), ticked(source))

                    t.assertEqual((depth, ret), (2, (SECOND, [])))

    async def test_enter_after_key(t) -> None:
        # The letter comes to the form right before the program ends it. The
        # Enter comes soon after the letter, and long after the save key.
        source, start = close_source(t), after_real_keys()
        app, show = todo_app(t, source), TodoApp._show_after

        def show_after_key(app: TodoApp, outcome: Outcome) -> None:
            form: Any = app.screen
            form.focused.post_message(key_at(start + 2, 'j'))
            show(app, outcome)

        spy = patch.object(
            TodoApp, '_show_after', autospec=True, side_effect=show_after_key
        )
        t.enterContext(spy)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('enter', 'd')
            await press_at(pilot, start, 'ctrl+s')
            await unchanged(pilot)
            before = pages(app)[-1]
            await press_at(pilot, start + 2.25, 'l')
            ret = (before, pages(app)[-1], len(written(source)))

        t.assertEqual(ret, ('list', 'task', 1))


async def press_at(pilot: Pilot[None], time: float, name: str) -> None:
    """Press a key at `time`, and wait for the end of a write."""
    pilot.app.post_message(a_key(time, name))
    await pilot.pause()
    await settled(pilot)


async def click_key(pilot: Pilot[None], name: str) -> None:
    """Click a key of the footer, and wait for the end of a write."""
    (key,) = [
        each
        for each in pilot.app.screen.query('FooterKey')
            if getattr(each, 'key', '') == name
    ]  # fmt: skip
    await pilot.click(key)
    await settled(pilot)


def ticked(source: Path) -> list[object]:
    """The stream of each task that the journal completes."""
    return [
        event['stream_id']
        for event in recorded(source)
            if event['type'] == 'TaskCompleted'
    ]  # fmt: skip


def a_key(time: float, character: str) -> Key:
    """The press of a letter or of the space bar at `time`."""
    return key_at(time, 'space' if character == ' ' else character)


def events(source: Path) -> list[dict[str, object]]:
    """Each event of the journal, without what differs between two writers."""
    return [
        {key: event[key] for key in event.keys() - {'metadata'}}
        for event in recorded(source)
    ]
