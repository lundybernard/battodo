"""End-to-end tests of the history of the subtask under the cursor."""

from functools import partial
from unittest import IsolatedAsyncioTestCase

from battodo.tui.app import TodoApp
from tests.sources import source_dir, write

from .apps import action_of, shown, todo_app
from .closes import unchanged
from .history_test import event_lines, write_events
from .outline_test import TASK, THREE, under_cursor
from .subtask_form_test import GONE

NOTE = ('TaskAnnotated', {'attrs': {'note': 'A saved note'}})
EDIT = ('TaskUpdated', {'delta': {'DUE': ['2026-10-02', '2026-10-09']}})
TICK = (
    'TaskCompleted',
    {'delta': {'done': [False, True]}, 'completed_on': '2026-10-03'},
)
EVENTS = """\
2026-10-03  Completed
2026-10-02  Changed
            Due  2026-10-02 → 2026-10-09
2026-10-02  Note
            A saved note"""
NOTE_LINES = '2026-10-02  Note\n            A saved note'
HEADING = 'History of the subtask: Two'
NO_ID = 'This subtask has no id, so the journal holds no history of it.'
NO_SUBTASK = (
    'this task has no subtask: press i to open the history of the task itself'
)
MOVED = (
    'the list changed, and the cursor stands on another subtask: look at it, '
    'then press I again.'
)
OPEN = ('j', 'enter', 'j', 'I')
write_step = partial(write_events, task_id='st02ab', title='Two')


class HistorySubtaskTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the history of a subtask."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)

    async def test_open(t) -> None:
        one, two, three = THREE
        for label, line in (
            ('an open subtask', two),
            ('a ticked subtask', two.replace('[ ]', '[x]')),
        ):
            with t.subTest(label):
                write(t.source, 'a-list', TASK, one, line, three)
                write_step(t.source, NOTE, EDIT, TICK)
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter', 'j')
                    page = app.screen
                    action = action_of(page, 'history_subtask')
                    # A second key can arrive below the new screen.
                    for _ in range(2):
                        await page.run_action(action)
                    await unchanged(pilot)
                    ret = history(app)
                    banner = app.screen.query_one('#banner').display
                    depth = len(app.screen_stack)

                t.assertEqual(ret, (HEADING, EVENTS))
                t.assertEqual((banner, depth), (False, 3))

    async def test_heading(t) -> None:
        write_step(t.source, NOTE, title='A \x1b[b]step')
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN)
            await unchanged(pilot)
            heading, _ = history(app)

        t.assertEqual(heading, 'History of the subtask: A \ufffd[b]step')

    async def test_no_history(t) -> None:
        one, _, three = THREE
        for label, lines, message, row in (
            (
                'a subtask without an id',
                (TASK, one, '  - [ ] Two', three),
                '',
                NO_ID,
            ),
            ('no subtask', (TASK,), '', NO_SUBTASK),
            ('a task that is gone', (TASK.replace('[ ]', '[x]'),), GONE, ''),
        ):
            with t.subTest(label):
                write(t.source, 'a-list', TASK, *lines[1:])
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter', 'j')
                    write(t.source, 'a-list', *lines)
                    await pilot.press('r', 'I')
                    await unchanged(pilot)
                    ret = ' '.join(shown(app, '#banner').split())
                    line = shown(app, '#message')
                    depth = len(app.screen_stack)

                t.assertEqual((ret, line, depth), (message, row, 2))

    async def test_moved_cursor(t) -> None:
        one, _, three = THREE
        write_events(t.source, NOTE, task_id='st03ab', title='Three')
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter', 'j')
            write(t.source, 'a-list', TASK, one, three)
            await pilot.press('r', 'I')
            await unchanged(pilot)
            depth = len(app.screen_stack)
            banner = ' '.join(shown(app, '#banner').split())
            await pilot.press('I')
            await unchanged(pilot)
            ret = history(app)

        t.assertEqual((depth, banner), (2, MOVED))
        t.assertEqual(ret, ('History of the subtask: Three', NOTE_LINES))

    async def test_back(t) -> None:
        write_step(t.source, NOTE)
        for key in ('h', 'escape'):
            with t.subTest(key):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*OPEN)
                    await unchanged(pilot)
                    before = history(app)
                    await pilot.press(key)
                    await unchanged(pilot)
                    line = under_cursor(app) if on_task(app) else 'no task'

                t.assertEqual(before, (HEADING, NOTE_LINES))
                t.assertEqual(line, ('[ ] Two', 'painted'))

    async def test_read_again(t) -> None:
        one, _, three = THREE
        nothing = 'The journal holds no history of this subtask.'
        write_step(t.source, NOTE)
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN)
            for change in (
                partial(write_step, t.source, NOTE, EDIT, TICK),
                # The journal keeps the events of a subtask that is gone from
                # the list, as it does for a task.
                partial(write, t.source, 'a-list', TASK, one, three),
                partial(write_events, t.source, NOTE),
            ):
                change()
                await pilot.press('r')
                await unchanged(pilot)
                ret.append(history(app))

        t.assertEqual(
            ret,
            [
                (HEADING, EVENTS),
                (HEADING, EVENTS),
                ('History of the subtask', nothing),
            ],
        )


def history(app: TodoApp) -> tuple[str, str]:
    """The heading and the lines of the history on the screen, if any."""
    if not app.screen.query('#events'):
        return 'no history', ''
    return shown(app, '#heading'), '\n'.join(event_lines(app))


def on_task(app: TodoApp) -> bool:
    """Whether the page of a task is on the screen."""
    return bool(app.screen.query('#task'))
