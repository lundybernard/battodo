"""End-to-end tests of the key that opens the form to close a subtask."""

from time import monotonic
from unittest import IsolatedAsyncioTestCase

from textual.events import Key

from tests.sources import source_dir, write

from .apps import shown, todo_app
from .closes import (
    after_real_keys,
    close_source,
    exact_paint_time,
    key_at,
    keys_of,
    settled,
    unchanged,
    written,
)
from .form_fields import forms, manage, no_burst, send, typed
from .go_up_test import pages
from .manage_test import HOME, TASK
from .managing_test import put
from .outline_test import TASK as A_TASK
from .outline_test import THREE, under_cursor
from .tick_test import press_at

ONE, TWO, LAST = THREE
BELOW = '    - [ ] Below [ID:be01ab]'
REPEATS = '  - [ ] Two [DUE:2026-08-05] [REPEAT:7d] [ID:st02ab]'
MOVED = (
    'the list changed, and the cursor stands on another subtask: look at it, '
    'then press D again.'
)
NO_ID = (
    "'A step' takes no change here: it has no id. On the command line, a note "
    "gives it one: btodo task '<a part of its title>' note '<a note>'"
)


class ManageSubtaskTests(IsolatedAsyncioTestCase):
    """End-to-end tests for a `D` on the page of a task."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', A_TASK, *THREE)
        no_burst(t)

    async def test_form(t) -> None:
        write(t.source, 'a-list', A_TASK, ONE, f'  {TWO}', LAST)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await manage(t, pilot, 'j', 'enter', 'j', 'D')
            ret = typed(app)
            target = shown(app, '#target').splitlines()

        t.assertEqual(ret, ['done', '2026-08-05', '', '', '', ''])
        t.assertEqual(
            target,
            [
                'Manage subtask. Nothing opens a scratched one again.',
                'Subtask      Two',
                'Parent       One',
                'List         a-list',
                'ID           st02ab',
                'Subtasks     0 open',
            ],
        )

    async def test_task_keys(t) -> None:
        for key, outcome in (('d', 'done'), ('x', 'scratched')):
            with t.subTest('the key manages the task of the page', key=key):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await manage(t, pilot, 'j', 'enter', 'j', key)
                    target = shown(app, '#target').splitlines()[:2]
                    ret = (typed(app)[0], target)

                task = ['Manage task', 'Task         A task']
                t.assertEqual(ret, (outcome, task))

    async def test_record(t) -> None:
        changed = {'outcome': 'open', 'due': '2026-08-20', 'note': 'Later'}
        for label, line, texts, kind, message, cursor in (
            (
                'done',
                TWO,
                {},
                'TaskCompleted',
                "'Two' is completed",
                '[x] Two',
            ),
            (
                'done, and it repeats',
                REPEATS,
                {},
                'TaskCompleted',
                (
                    "'Two' is completed\n'Two' repeats: it is open again, and "
                    'due 2026-08-12 (it was due 2026-08-05)'
                ),
                '[ ] Two [DUE:2026-08-12] [REPEAT:7d]',
            ),
            (
                'scratched',
                TWO,
                {'outcome': 'scratched'},
                'TaskScratched',
                "'Two' is scratched",
                '[ ] Three',
            ),
            (
                'open, with a new schedule and a note',
                TWO,
                changed,
                'TaskUpdated',
                "'Two' is changed: due '2026-08-20', and a note is added",
                '[ ] Two [DUE:2026-08-20]',
            ),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', A_TASK, ONE, line, LAST)
                app = todo_app(t, source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await manage(t, pilot, 'j', 'enter', 'j', 'D')
                    await put(pilot, **texts)
                    await send(pilot)
                    ret = (pages(app), under_cursor(app)[0])
                    banner = shown(app, '#banner')

                t.assertEqual(ret, ([HOME, TASK], cursor))
                t.assertEqual(banner, message)
                t.assertEqual(
                    written(source), [(kind, 'task/st02ab', 'agent', 'tui')]
                )

    async def test_done_group(t) -> None:
        write(t.source, 'a-list', A_TASK, ONE, BELOW, LAST)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await manage(t, pilot, 'j', 'enter', 'D')
            target = shown(app, '#target').splitlines()[-1]
            await send(pilot)
            ret = (forms(app), shown(app, '#message'), shown(app, '#banner'))

        refusal = "'One' has 1 open subtask: tick it first"
        t.assertEqual(ret, (1, '', f"'One' is not closed: {refusal}"))
        t.assertEqual(written(t.source), [])
        t.assertEqual(target, 'Subtasks     1 open. A scratch removes it too')

    async def test_scratched_group(t) -> None:
        write(t.source, 'a-list', A_TASK, ONE, BELOW, LAST)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await manage(t, pilot, 'j', 'enter', 'D')
            await put(pilot, outcome='scratched')
            await send(pilot)
            ret = (pages(app), under_cursor(app)[0], shown(app, '#banner'))

        scratched = "'One' is scratched"
        t.assertEqual(ret, ([HOME, TASK], '[ ] Three', scratched))
        t.assertEqual(
            written(t.source),
            [('TaskScratched', 'task/st01ab', 'agent', 'tui')],
        )

    async def test_refused(t) -> None:
        ticked = TWO.replace('[ ]', '[x]')
        for label, line, message in (
            (
                'a ticked subtask',
                ticked,
                "'Two' is ticked already: press space to open it again",
            ),
            ('a subtask without an id', '  - [ ] A step', NO_ID),
        ):
            with t.subTest(label):
                write(t.source, 'a-list', A_TASK, ONE, line)
                app = todo_app(t, t.source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await pilot.press('j', 'enter', 'G', 'D')
                    await unchanged(pilot)
                    ret = (pages(app), shown(app, '#banner'))
                    await pilot.press('k')
                    after = app.screen.query_one('#banner').display

                t.assertEqual(ret, ([HOME, TASK], message))
                t.assertFalse(after)

    async def test_no_subtask(t) -> None:
        app = todo_app(t, close_source(t))

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter', 'D')
            await unchanged(pilot)
            ret = (pages(app), shown(app, '#message'))

        message = 'this task has no subtask: press d to manage the task itself'
        t.assertEqual(ret, ([HOME, TASK], message))

    async def test_moved_cursor(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('j', 'enter', 'j')
            write(t.source, 'a-list', A_TASK, ONE, LAST)
            await pilot.press('r', 'D')
            await unchanged(pilot)
            ret = (forms(app), shown(app, '#banner'))
            await manage(t, pilot, 'D')
            subtask = shown(app, '#target').splitlines()[1]

        t.assertEqual(ret, (0, MOVED))
        t.assertEqual(subtask, 'Subtask      Three')


class ManageSubtaskGuardTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the keys that write nothing, by their real times."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', A_TASK, *THREE)
        t.start = after_real_keys()

    async def test_no_save(t) -> None:
        # No key of the line but the first one opens a form.
        line = keys_of('D: a small lamp at last\n')
        for label, keys, gap in (
            ('a typed line', line, 0.125),
            ('a paste without a mark', line, 0.001),
            ('a held D', ['D'] * 40, 0.03125),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test() as pilot:
                    await pilot.press('j', 'enter')
                    for n, key in enumerate(keys):
                        app.post_message(key_at(t.start + n * gap, key))
                    await unchanged(pilot)
                    ret = (forms(app), written(t.source), app.return_code)

                t.assertEqual(ret, (1, [], None))

    async def test_early_save(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('j', 'enter')
            # Both keys arrive in one turn of the event loop.
            for name, character in (('D', 'D'), ('ctrl+s', None)):
                app.post_message(Key(name, character))
            await unchanged(pilot)
            ret = (forms(app), written(t.source))

        t.assertEqual(ret, (1, []))

    async def test_unpainted_page(t) -> None:
        exact_paint_time(t, t.start)
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j')
            app.post_message(key_at(monotonic() - 1, 'enter'))
            await pilot.pause()
            await settled(pilot)
            for wait in (0, 0.0625):
                await press_at(pilot, t.start + wait, 'D')
                await unchanged(pilot)
                ret.append((forms(app), shown(app, '#message')))

        t.assertEqual(ret, [(0, ''), (1, '')])
