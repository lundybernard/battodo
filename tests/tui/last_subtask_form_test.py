"""End-to-end tests of the form that closes the last open subtask of a task."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from tests.cli.cli_runner import run_cli
from tests.environment import SOURCE_VAR
from tests.sources import source_dir, write

from .apps import shown, todo_app
from .closes import after_real_keys, paint_after_write, unchanged, written
from .form_fields import manage, no_burst, send
from .go_up_test import pages
from .manage_test import HOME, TASK
from .managing_test import put
from .outline_test import TASK as A_TASK
from .outline_test import THREE
from .stray_save_test import ASKS
from .tick_test import press_at

ONE, TWO, _ = THREE
CLOSED = ONE.replace('[ ]', '[x]')
BELOW = '    - [ ] Below [ID:be01ab]'
REPEATS = f'{A_TASK} [DUE:2026-08-05] [REPEAT:7d]'
ALSO = "is not closed: its close also completes the parent task 'A task'"
AGAIN = 'Press ctrl+s again to close both'
BETWEEN = 'and each subtask between the two'
ALL = 'Press ctrl+s again to close them all'
QUESTION = f"'Two' {ALSO}. {AGAIN}"


class LastSubtaskFormTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the second save of a last subtask."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', A_TASK, CLOSED, TWO)
        no_burst(t)

    async def test_second_save(t) -> None:
        # A second save counts at once.
        t.enterContext(patch('battodo.tui.keys.REPEAT', 0.0))
        done = "'Two' is completed, and with it 'A task'"
        for label, lines, question, streams, below, message in (
            (
                'a task that does not repeat',
                (A_TASK, CLOSED, TWO),
                QUESTION,
                ['ab12cd', 'st02ab'],
                [HOME],
                done,
            ),
            (
                'a task that repeats',
                (REPEATS, CLOSED, TWO),
                (
                    f"'Two' {ALSO}. The parent task opens again with its next "
                    f'due date, and its 2 subtasks are removed. {AGAIN}'
                ),
                ['ab12cd', 'st02ab'],
                [HOME, TASK],
                (
                    f"{done}\n'A task' repeats: it is open again, and due "
                    '2026-08-12'
                ),
            ),
            (
                'an open subtask below a ticked one',
                (A_TASK, CLOSED, BELOW, TWO),
                (
                    f"'Two' {ALSO}. 1 open subtask below a ticked one is "
                    f'removed too. {AGAIN}'
                ),
                ['ab12cd', 'st02ab'],
                [HOME],
                done,
            ),
            (
                'a subtask of an open subtask',
                (A_TASK, TWO, BELOW),
                f"'Below' {ALSO}, {BETWEEN}: 'Two'. {ALL}",
                ['ab12cd', 'be01ab', 'st02ab'],
                [HOME],
                "'Below' is completed, and with it 'Two', 'A task'",
            ),
            (
                'a subtask of a ticked subtask',
                (A_TASK, CLOSED, BELOW),
                f"'Below' {ALSO}, {BETWEEN}: 'One'. {ALL}",
                # The library records the ticked one again.
                ['ab12cd', 'be01ab', 'st01ab'],
                [HOME],
                "'Below' is completed, and with it 'One', 'A task'",
            ),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', *lines)
                app = todo_app(t, source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await manage(t, pilot, 'j', 'enter', 'G', 'D')
                    await send(pilot)
                    first = (pages(app)[2:], shown(app, '#banner'))
                    before = written(source)
                    await send(pilot)
                    ret = (pages(app), shown(app, '#banner'))

                t.assertEqual(first, (['FormScreen'], question))
                t.assertEqual(before, [])
                t.assertEqual(ret, (below, message))
                closed = [
                    (kind, stream.removeprefix('task/'))
                    for kind, stream, *_ in written(source)
                ]
                expected = [('TaskCompleted', each) for each in streams]
                t.assertEqual(sorted(closed), expected)

    async def test_scratch(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await manage(t, pilot, 'j', 'enter', 'D')
            await put(pilot, outcome='scratched')
            await send(pilot)
            ret = (pages(app), shown(app, '#banner'))

        t.assertEqual(ret, ([HOME, TASK], "'Two' is scratched"))
        streams = [stream for _, stream, *_ in written(t.source)]
        t.assertEqual(streams, ['task/st02ab'])

    async def test_changed_question(t) -> None:
        t.enterContext(patch('battodo.tui.keys.REPEAT', 0.0))
        renamed = QUESTION.replace("'A task'", "'Renamed'")
        changed = f'The task changed: read this question again.\n{renamed}'
        for label, change, first, second in (
            (
                'another title of the parent',
                ['update', '--title', 'Renamed'],
                ([HOME, TASK, 'FormScreen'], changed),
                ([HOME], "'Two' is completed, and with it 'Renamed'"),
            ),
            (
                'another subtask',
                ['add', 'Four'],
                ([HOME, TASK], "'Two' is completed"),
                None,
            ),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', A_TASK, CLOSED, TWO)
                app = todo_app(t, source)
                ret = []

                async with app.run_test(size=(200, 24)) as pilot:
                    await manage(t, pilot, 'j', 'enter', 'D')
                    await send(pilot)
                    question = shown(app, '#banner')
                    run_cli(
                        ['task', 'ab12cd', *change], {SOURCE_VAR: str(source)}
                    )
                    for _ in filter(None, (first, second)):
                        await send(pilot)
                        ret.append((pages(app), shown(app, '#banner')))

                t.assertEqual(question, QUESTION)
                t.assertEqual(ret, [each for each in (first, second) if each])

    async def test_lost_question(t) -> None:
        t.enterContext(patch('battodo.tui.keys.REPEAT', 0.0))
        for label, changes in (
            (
                'a refused save',
                ({'date': 'no day'}, {'date': '2026-08-05'}),
            ),
            ('a changed line', ({'note': 'Later'},)),
            (
                'a save that the form refuses',
                ({'outcome': 'open'}, {'outcome': 'done'}),
            ),
            (
                'a due date typed and erased',
                ({'due': '2026-08-20'}, {'due': ''}),
            ),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', A_TASK, CLOSED, TWO)
                app = todo_app(t, source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await manage(t, pilot, 'j', 'enter', 'D')
                    await send(pilot)
                    for texts in changes:
                        await put(pilot, **texts)
                        await send(pilot)
                    ret = (pages(app)[2:], shown(app, '#banner'))
                    before = written(source)
                    await send(pilot)
                    count = len(written(source))

                t.assertEqual(before, [])
                t.assertEqual(ret, (['FormScreen'], QUESTION))
                t.assertEqual(count, 2)

    async def test_leave(t) -> None:
        # The save key does nothing on the task page, so no line there asks for
        # it. A refusal asks for nothing, and stays.
        rename = ['task', 'st02ab', 'update', '--title', 'New']
        renamed = (
            "'New' is not closed: another writer changed it: title 'Two' is "
            "now 'New'. Press ctrl+s again to save this form"
        )
        refused = (
            "'Two' is not closed: date: completion date must be an ISO date, "
            "not 'no day'"
        )
        drop = (*':q!', 'enter')
        for label, change, texts, keys, asked, expected in (
            ('escape', [], {}, ('escape',), QUESTION, ''),
            (':q', [], {}, (*':q', 'enter'), QUESTION, ''),
            (':q!', [], {}, drop, QUESTION, ''),
            (
                'a question taken back',
                [],
                {},
                ('right', 'left', 'escape'),
                QUESTION,
                '',
            ),
            ('another writer', rename, {}, ('escape',), renamed, ''),
            ('a refusal', [], {'date': 'no day'}, drop, refused, refused),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', A_TASK, CLOSED, TWO)
                app = todo_app(t, source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await manage(t, pilot, 'j', 'enter', 'D')
                    if change:
                        run_cli(change, {SOURCE_VAR: str(source)})
                    await put(pilot, **texts)
                    await send(pilot)
                    before = shown(app, '#banner')
                    await pilot.press(*keys)
                    await unchanged(pilot)
                    ret = (pages(app), shown(app, '#banner'))

                t.assertEqual(before, asked)
                t.assertEqual(ret, ([HOME, TASK], expected))

    async def test_change_taken_back(t) -> None:
        t.enterContext(patch('battodo.tui.keys.REPEAT', 0.0))
        done = "'Two' is completed, and with it 'A task'"
        for label, keys in (
            ('another choice', ('right', 'left')),
            (
                'a note',
                ('j', 'j', 'enter', 'a', 'backspace', 'escape'),
            ),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', A_TASK, CLOSED, TWO)
                app = todo_app(t, source)
                ret = []

                async with app.run_test(size=(200, 24)) as pilot:
                    await manage(t, pilot, 'j', 'enter', 'D')
                    await send(pilot)
                    await pilot.press(*keys)
                    await unchanged(pilot)
                    ret.append((len(written(source)), shown(app, '#banner')))
                    for _ in range(2):
                        await send(pilot)
                        banner = shown(app, '#banner')
                        ret.append((len(written(source)), banner))

                t.assertEqual(ret, [(0, ''), (0, QUESTION), (2, done)])

    async def test_key_after_save(t) -> None:
        # The `j` shows that the save before it was a part of a paste.
        t.enterContext(patch('battodo.tui.keys._BURST', 0.5))
        start = after_real_keys()
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('j', 'enter')
            for keys in (
                ((0, 'D'), (1, 'ctrl+s')),
                ((3, 'ctrl+s'), (3.03125, 'j')),
                ((5, 'ctrl+s'),),
                ((7, 'ctrl+s'),),
            ):
                for time, key in keys:
                    await press_at(pilot, start + time, key)
                await unchanged(pilot)
                ret.append((len(written(t.source)), shown(app, '#banner')))

        done = "'Two' is completed, and with it 'A task'"
        question = (0, QUESTION)
        t.assertEqual(ret, [question, (0, ''), question, (2, done)])

    async def test_save_after_text(t) -> None:
        # A save that the form holds back does not answer the question. The
        # next save asks again.
        t.enterContext(patch('battodo.tui.keys._BURST', 0.05))
        start = after_real_keys()
        question = (0, '', QUESTION)
        done = (2, '', "'Two' is completed, and with it 'A task'")
        held = 'press ctrl+s again to save the subtask'
        for label, letter, saves, expected in (
            (
                'a letter before the first save',
                (0.25, 't'),
                (0.5, 0.75, 2),
                [(0, ASKS, ''), question, done],
            ),
            (
                'a letter after the question',
                (0.5, 't'),
                (0.25, 1.5, 1.75, 3),
                [question, (0, ASKS, ''), question, done],
            ),
            (
                'a save right after another key',
                (1.5, 'j'),
                (0.25, 1.53125, 2.75, 4),
                [question, (0, held, ''), question, done],
            ),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', A_TASK, CLOSED, TWO)
                app = todo_app(t, source)
                keys = sorted([letter, *((time, 'ctrl+s') for time in saves)])
                ret = []

                async with app.run_test(size=(200, 24)) as pilot:
                    await pilot.press('j', 'enter')
                    for time, key in ((0, 'D'), *keys):
                        await press_at(pilot, start + time, key)
                        await unchanged(pilot)
                        if key == 'ctrl+s':
                            texts = (
                                shown(app, '#message'),
                                shown(app, '#banner'),
                            )
                            ret.append((len(written(source)), *texts))

                t.assertEqual(ret, expected)

    async def test_new_group(t) -> None:
        t.enterContext(patch('battodo.tui.keys.REPEAT', 0.0))
        group = '  - [ ] New [ID:ne01ab]'
        for label, line in (
            ('an open one', group),
            ('a ticked one', group.replace('[ ]', '[x]')),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', A_TASK, CLOSED, TWO)
                app = todo_app(t, source)
                ret = []

                async with app.run_test(size=(200, 24)) as pilot:
                    await manage(t, pilot, 'j', 'enter', 'D')
                    await send(pilot)
                    # Another writer puts a group above the subtask.
                    write(source, 'a-list', A_TASK, CLOSED, line, f'  {TWO}')
                    for _ in range(2):
                        await send(pilot)
                        banner = shown(app, '#banner')
                        ret.append((len(written(source)), banner))

                question = (
                    'The task changed: read this question again.\n'
                    f"'Two' {ALSO}, {BETWEEN}: 'New'. {ALL}"
                )
                done = "'Two' is completed, and with it 'New', 'A task'"
                t.assertEqual(ret, [(0, question), (3, done)])

    async def test_pause(t) -> None:
        start = after_real_keys()
        paint_after_write(t, start + 1)
        app = todo_app(t, t.source)
        counts = []

        async with app.run_test(size=(200, 24)) as pilot:
            await manage(t, pilot, 'j', 'enter', 'D')
            # The question shows one second after the first save.
            for time in (0, 1.875, 2.875):
                await press_at(pilot, start + time, 'ctrl+s')
                await unchanged(pilot)
                counts.append(len(written(t.source)))

        t.assertEqual(counts, [0, 0, 2])
