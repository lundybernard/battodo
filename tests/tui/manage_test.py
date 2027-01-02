"""End-to-end tests of the keys that open the form to close a task."""

from asyncio import get_running_loop
from os import environ
from time import monotonic
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock, patch

from textual.events import Key

from battodo.lib import complete_item, get_view
from battodo.lock import SourceLock
from battodo.receipt import TaskReceipt
from tests.cli.cli_runner import run_cli
from tests.environment import ACTOR_VAR, SOURCE_VAR
from tests.sources import fault_after_write, source_dir, write

from .apps import shown, todo_app
from .closes import (
    after_real_keys,
    close_source,
    exact_paint_time,
    key_at,
    keys_of,
    paint_after_write,
    settled,
    unchanged,
    written,
)
from .form_fields import forms, manage, no_burst, send, typed
from .go_up_test import pages
from .lines import cursor_title
from .managing_test import put
from .tick_test import press_at

SESSION = 'battodo.tui.session'
HOME, LIST, TASK = 'home', 'list', 'task'
REPEATS = '- [ ] A task [DUE:2026-08-05] [REPEAT:7d] [ID:ab12cd]'
NO_ID = (
    "'Another task' takes no change here: it has no id. On the command line, "
    "a note gives it one: btodo task '<a part of its title>' note '<a note>'"
)
NO_NAME = (
    "'A [b]task[/b]' is not closed: actor: actor must hold 1 to 64 ASCII "
    'letters, digits or ._@+-, and not start with one of .@+-: '
    "'a\\tname'"
)


class ManageKeyTests(IsolatedAsyncioTestCase):
    """End-to-end tests for a `d` and an `x` on the page of a task."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = close_source(t)
        no_burst(t)

    async def test_form(t) -> None:
        for key, outcome in (('d', 'done'), ('x', 'scratched')):
            with t.subTest(key):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await manage(t, pilot, 'j', 'l', key)
                    ret = typed(app)
                    target = shown(app, '#target').splitlines()

                t.assertEqual(ret, [outcome, '2026-08-05', '', '', '', ''])
                t.assertEqual(
                    target,
                    [
                        'Update task',
                        'Task         A [b]task[/b]',
                        'List         a-list',
                        'Subtasks     0 open',
                    ],
                )

    async def test_repeated_choice(t) -> None:
        for key in ('right', 'l'):
            with t.subTest('the choices do not wrap', key=key):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await manage(t, pilot, 'j', 'l', 'enter')
                    before = typed(app)[0]
                    await pilot.press(*[key] * 5)
                    ret = typed(app)[0]

                t.assertEqual((before, ret), ('open', 'scratched'))

    async def test_record(t) -> None:
        for key, kind, message in (
            ('d', 'TaskCompleted', "'A [b]task[/b]' is completed"),
            ('x', 'TaskScratched', "'A [b]task[/b]' is scratched"),
        ):
            for opener, below in (
                (['j', 'l'], [HOME]),
                (['enter', 'l'], [HOME, LIST]),
            ):
                with t.subTest(key, opener=opener):
                    source = close_source(t)
                    app = todo_app(t, source)
                    # The debug mode refuses a call from the thread of a write.
                    get_running_loop().set_debug(True)

                    async with app.run_test() as pilot:
                        await manage(t, pilot, *opener, key)
                        await send(pilot)
                        ret = (pages(app), cursor_title(app))
                        banner = shown(app, '#banner')

                    t.assertEqual(ret, (below, 'A third task'))
                    t.assertEqual(banner, message)
                    t.assertEqual(
                        written(source),
                        [(kind, 'task/ab12cd', 'agent', 'tui')],
                    )

    async def test_same_title(t) -> None:
        write(
            t.source,
            'a-list',
            *(f'- [ ] [x] "it\'s" [ID:{name}]' for name in ('aa', 'bb', 'cc')),
        )
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await manage(t, pilot, 'j', 'j', 'l', 'd')
            await send(pilot)

        streams = [stream for _, stream, *_ in written(t.source)]
        t.assertEqual(streams, ['task/bb'])

    async def test_repeating_task(t) -> None:
        write(t.source, 'a-list', REPEATS)
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test() as pilot:
            await pilot.press('j', 'l')
            for _ in range(2):
                await manage(t, pilot, 'd')
                await send(pilot)
                ret.append((pages(app), len(written(t.source))))

        t.assertEqual(ret, [([HOME, TASK], 1), ([HOME, TASK], 2)])

    async def test_refused_read(t) -> None:
        # A read that fails after the write does not prove that the task is
        # gone.
        view = patch(f'{SESSION}.get_view', autospec=True)
        read = t.enterContext(view)
        read.side_effect = get_view

        def close(*args: Any, **kwargs: Any) -> TaskReceipt:
            receipt = complete_item(*args, **kwargs)
            read.side_effect = OSError('why')
            return receipt

        call = t.enterContext(patch(f'{SESSION}.complete_item', autospec=True))
        call.side_effect = close
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await manage(t, pilot, 'j', 'l', 'd')
            await send(pilot)
            ret = (pages(app), shown(app, '#banner'))

        t.assertEqual(ret, ([HOME, TASK], "'A [b]task[/b]' is completed\nwhy"))
        t.assertEqual(len(written(t.source)), 1)

    async def test_warning(t) -> None:
        app = todo_app(t, t.source)
        fault = Mock(spec=['__call__'], side_effect=OSError('why'))

        async with app.run_test(size=(200, 24)) as pilot:
            await manage(t, pilot, 'j', 'l', 'd')
            with fault_after_write(fault):
                await send(pilot)
            ret = (pages(app), shown(app, '#banner'))

        message = (
            "'A [b]task[/b]' is completed\n"
            'warning: why; the change is written: do not repeat the change'
        )
        t.assertEqual(ret, ([HOME], message))
        t.assertEqual(len(written(t.source)), 1)

    async def test_locked(t) -> None:
        t.enterContext(patch('battodo.lock.WAIT', 0.05))
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await manage(t, pilot, 'j', 'l', 'd')
            with SourceLock(t.source):
                await send(pilot)
            ret = (pages(app), written(t.source))
            banner = shown(app, '#banner')

        t.assertEqual(ret, ([HOME, TASK, 'form'], []))
        t.assertIn("'A [b]task[/b]' is not closed: ", banner)
        t.assertIn('is in use by another btodo: try again', banner)

    async def test_refused(t) -> None:
        for label, keys, actor, message in (
            ('a task without an id', ['G', 'l', 'd'], 'agent', NO_ID),
            (
                'a name that no record can hold',
                ['j', 'l', 'x'],
                'a\tname',
                NO_NAME,
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)
                environ[ACTOR_VAR] = actor

                async with app.run_test(size=(200, 24)) as pilot:
                    await pilot.press(*keys)
                    await unchanged(pilot)
                    ret = (pages(app), shown(app, '#banner'))
                    await pilot.press('r')
                    after = app.screen.query_one('#banner').display

                t.assertEqual(ret, ([HOME, TASK], message))
                t.assertFalse(after)

    async def test_closed_task(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('j', 'l')
            write(t.source, 'a-list')
            await pilot.press('r', 'd', 'x')
            await unchanged(pilot)
            ret = pages(app)

        t.assertEqual((ret, app.return_code), ([HOME, TASK], None))

    async def test_two_keys(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('j', 'l')
            for key in ('d', 'x', 'd'):
                app.simulate_key(key)
            await unchanged(pilot)
            ret = pages(app)

        t.assertEqual(ret, [HOME, TASK, 'form'])

    async def test_unpainted_page(t) -> None:
        start = after_real_keys()
        exact_paint_time(t, start)
        for key in ('d', 'x'):
            with t.subTest(key):
                app = todo_app(t, t.source)
                ret = []

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j')
                    app.post_message(key_at(monotonic() - 1, 'l'))
                    await pilot.pause()
                    await settled(pilot)
                    for wait in (0, 0.0625):
                        await press_at(pilot, start + wait, key)
                        await unchanged(pilot)
                        ret.append(forms(app))

                t.assertEqual(ret, [0, 1])


class ManageWordsTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the words at the top after a save."""

    maxDiff = None

    def setUp(t) -> None:
        no_burst(t)

    async def test_close(t) -> None:
        for label, line, texts, below, expected in (
            (
                'a repeating task',
                REPEATS,
                {},
                [HOME, TASK],
                (
                    "'A task' is completed\n"
                    "'A task' repeats: it is open again, and due 2026-08-12 "
                    '(it was due 2026-08-05)'
                ),
            ),
            (
                'a repeating task, on a later day',
                REPEATS,
                {'date': '2062-12-28'},
                [HOME, TASK],
                (
                    "'A task' is completed for 2062-12-28, a day that lies "
                    "ahead\n'A task' repeats: it is open again, and due "
                    '2063-01-04 (it was due 2026-08-05)'
                ),
            ),
            (
                'a week date',
                '- [ ] A task [ID:ab12cd]',
                {'date': '2026-W51-5'},
                [HOME],
                "'A task' is completed for 2026-12-18, a day that lies ahead",
            ),
            (
                'an earlier day',
                '- [ ] A task [ID:ab12cd]',
                {'outcome': 'scratched', 'date': '2026-08-02'},
                [HOME],
                "'A task' is scratched for 2026-08-02",
            ),
        ):
            with t.subTest(label):
                ret = await t._after_save(line, texts)
                t.assertEqual(ret, (below, expected))

    async def test_open(t) -> None:
        for label, texts, expected in (
            (
                'a new schedule and a note',
                {'due': '2026-08-20', 'note': 'Later'},
                "'A task' is changed: due '2026-08-20', and a note is added",
            ),
            (
                'details alone',
                {'attrs': 'cost=4.50'},
                "details are added to 'A task'",
            ),
            (
                'a note for a later day, as a week date',
                {'note': 'Later', 'date': '2026-W51-5'},
                (
                    "a note is added to 'A task', recorded for 2026-12-18, a "
                    'day that lies ahead'
                ),
            ),
        ):
            with t.subTest(label):
                line = '- [ ] A task [ID:ab12cd]'
                ret = await t._after_save(line, {'outcome': 'open', **texts})
                t.assertEqual(ret, ([HOME, TASK], expected))

    async def test_control_character(t) -> None:
        day = {'date': '2026-08-20'}
        name = "'A \ufffdtask'"
        for label, fields, texts, expected in (
            (
                'a close',
                '',
                day,
                f'{name} is completed for 2026-08-20, a day that lies ahead',
            ),
            (
                'a repeating task',
                '[DUE:2026-08-05] [REPEAT:7d] ',
                {},
                (
                    f'{name} is completed\n{name} repeats: it is open again, '
                    'and due 2026-08-12 (it was due 2026-08-05)'
                ),
            ),
            (
                'details',
                '',
                {'outcome': 'open', 'attrs': 'cost=4.50'},
                f'details are added to {name}',
            ),
        ):
            with t.subTest(label):
                line = f'- [ ] A \u202etask {fields}[ID:ab12cd]'
                _, ret = await t._after_save(line, texts)
                t.assertEqual(ret, expected)

    async def _after_save(
        t, line: str, texts: dict[str, str]
    ) -> tuple[list[str], str]:
        """The pages and the top after a save of `texts` for the task."""
        source = source_dir(t)
        write(source, 'a-list', line)
        app = todo_app(t, source)
        async with app.run_test(size=(200, 24)) as pilot:
            await manage(t, pilot, 'j', 'l', 'd')
            await put(pilot, **texts)
            await send(pilot)
            return pages(app), shown(app, '#banner')


class ManageGuardTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the keys that close nothing, by their real times."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = close_source(t)
        t.start = after_real_keys()

    async def test_first_press(t) -> None:
        for before in ('r', 'z', 'j', 'enter'):
            with t.subTest('right after another key', before=before):
                app = todo_app(t, t.source)

                async with app.run_test() as pilot:
                    await pilot.press('j', 'l')
                    await press_at(pilot, t.start, before)
                    await press_at(pilot, t.start + 0.001, 'd')
                    await unchanged(pilot)
                    ret = forms(app)

                t.assertEqual(ret, 1)

    async def test_no_save(t) -> None:
        # The line opens the form, and goes on with keys of its lines.
        text = 'send the lamp back and do the last of the taxes\n'
        line = keys_of(text)
        for label, keys, gap in (
            ('a typed line', line, 0.125),
            ('a paste without a mark', line, 0.001),
            ('a held space', ['space'] * 40, 0.03125),
            ('a held d', ['d'] * 40, 0.03125),
            ('a held x', ['x'] * 40, 0.03125),
            ('a held space on the form', ['d', *['space'] * 40], 0.03125),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test() as pilot:
                    await pilot.press('j', 'l')
                    for n, key in enumerate(keys):
                        app.post_message(key_at(t.start + n * gap, key))
                    await unchanged(pilot)
                    ret = (written(t.source), app.return_code)
                    stands = forms(app)

                t.assertEqual(ret, ([], None))
                t.assertEqual(stands, 1)

    async def test_early_save(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('j', 'l')
            for name, character in (('d', 'd'), ('ctrl+s', None)):
                app.post_message(Key(name, character))
            await unchanged(pilot)
            ret = (forms(app), written(t.source))

        t.assertEqual(ret, (1, []))

    async def test_completed_by_another(t) -> None:
        ret = await t._saves(['task', 'ab12cd', 'done'])
        t.assertEqual(
            ret,
            (
                [0, 0, 1],
                (
                    "'A task' is not closed: another writer changed it: due "
                    "'2026-08-05' is now '2026-08-12'. Press ctrl+s again to "
                    'save this form'
                ),
                'Subtasks     0 open',
            ),
        )

    async def test_subtask_by_another(t) -> None:
        ret = await t._saves(['task', 'ab12cd', 'add', 'A step'])
        t.assertEqual(
            ret,
            (
                [0, 0, 1],
                (
                    "'A task' is not closed: another writer changed it: "
                    "subtasks '0 open' is now '1 open'. Press ctrl+s again to "
                    'save this form'
                ),
                'Subtasks     1 open',
            ),
        )

    async def _saves(t, change: list[str]) -> tuple[list[int], str, str]:
        """Three saves after a `change` on the command line.

        The answer holds the count of the records of the program after each
        save, and the message and the count of subtasks after the second one.
        The form shows the message at a whole second.
        """
        paint_after_write(t, t.start + 1)
        source = source_dir(t)
        write(source, 'a-list', REPEATS)
        app = todo_app(t, source)
        counts = []

        async with app.run_test(size=(200, 24)) as pilot:
            await manage(t, pilot, 'j', 'l', 'd')
            run_cli(change, {SOURCE_VAR: str(source)})
            for time in (0, 1.875, 2.875):
                message = ' '.join(shown(app, '#banner').split())
                subtasks = shown(app, '#target').splitlines()[-1]
                await press_at(pilot, t.start + time, 'ctrl+s')
                await unchanged(pilot)
                writers = [front_end for *_, front_end in written(source)]
                counts.append(writers.count('tui'))

        return counts, message, subtasks
