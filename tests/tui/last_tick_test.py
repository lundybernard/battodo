"""End-to-end tests of the tick that also completes the task of the page."""

from unittest import IsolatedAsyncioTestCase

from battodo.lock import SourceLock
from tests.behavioral.mutate.last_subtask_test import log_text
from tests.cli.cli_runner import run_cli
from tests.environment import SOURCE_VAR
from tests.pinned_keys import quick_tick
from tests.sources import file_texts, source_dir, write

from .apps import shown, todo_app
from .closes import (
    after_real_keys,
    no_burst_time,
    no_quiet_time,
    press_with_pause,
    settled,
    unchanged,
    written,
)
from .outline_test import TASK, THREE, under_cursor
from .tick_test import SIZES, events, press_at

ONE, TWO, _ = THREE
CLOSED = ONE.replace('[ ]', '[x]')
REPEATS = f'{TASK} [DUE:2026-08-05] [REPEAT:7d]'
BELOW = '    - [ ] Below [ID:be01ab]'
QUESTION = (
    'This is the last open subtask. Tick it and complete the parent task?'
)
AGAIN = 'The parent task opens again with its next due date, and its'
OPENS_AGAIN = f'{QUESTION} {AGAIN} 2 subtasks are removed.'
MORE_OPEN = (
    'Tick this subtask and complete the parent task? 1 open subtask below a '
    'ticked one is removed too.'
)
CHANGED = 'The task changed: read this question again.'
DONE = "'Two' is completed, and with it 'A task'"


class LastTickTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the question of a last subtask."""

    maxDiff = None

    def setUp(t) -> None:
        quick_tick(t)
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, CLOSED, TWO)
        no_quiet_time(t)
        no_burst_time(t)

    async def test_question(t) -> None:
        for task, question in ((TASK, QUESTION), (REPEATS, OPENS_AGAIN)):
            write(t.source, 'a-list', task, CLOSED, TWO)
            before = file_texts(t.source)
            for size in SIZES:
                for leave in ('n', 'escape'):
                    with t.subTest(question, size=size, leave=leave):
                        app = todo_app(t, t.source)

                        async with app.run_test(size=size) as pilot:
                            await press_with_pause(
                                pilot, 'j', 'l', 'k', 'j', 'space'
                            )
                            await settled(pilot)
                            text = ' '.join(shown(app, '#question').split())
                            # No other key confirms.
                            await pilot.press('space', 'enter', 'd', 'x')
                            await pilot.press(leave)
                            await unchanged(pilot)
                            banner = shown(app, '#banner')
                            depth = len(app.screen_stack)
                            line = under_cursor(app)

                        t.assertTrue(text.startswith(question), text)
                        t.assertIn('Title Two', text)
                        t.assertEqual((depth, banner), (2, ''))
                        t.assertEqual(line, ('[ ] Two', 'painted'))
                        t.assertEqual(file_texts(t.source), before)

    async def test_yes(t) -> None:
        again = (
            f"{DONE} 'A task' repeats: it is open again, and due 2026-08-12"
        )
        for task, message in ((TASK, DONE), (REPEATS, again)):
            for size in SIZES:
                with t.subTest(message, size=size):
                    source, twin = source_dir(t), source_dir(t)
                    for each in (source, twin):
                        write(each, 'a-list', task, CLOSED, TWO)
                    app = todo_app(t, source)

                    async with app.run_test(size=size) as pilot:
                        await press_with_pause(
                            pilot, 'j', 'l', 'k', 'j', 'space'
                        )
                        await settled(pilot)
                        await pilot.press('y', 'y')
                        await settled(pilot)
                        banner = ' '.join(shown(app, '#banner').split())
                        depth = len(app.screen_stack)
                    _, _, code = run_cli(
                        ['task', 'st02ab', 'done'], {SOURCE_VAR: str(twin)}
                    )

                    t.assertEqual((depth, banner), (1, message))
                    t.assertEqual(code, 0)
                    t.assertEqual(events(source), events(twin))
                    t.assertEqual(log_text(source), log_text(twin))
                    t.assertEqual(
                        (source / 'a-list.md').read_text(encoding='utf-8'),
                        (twin / 'a-list.md').read_text(encoding='utf-8'),
                    )

    async def test_changed_after_question(t) -> None:
        gone = "'Two' is not closed: id: no open task has the id 'st02ab'"
        for label, args, streams, ret in (
            (
                'a new subtask',
                ['ab12cd', 'add', 'Three'],
                ['task/st02ab'],
                (2, "'Two' is completed"),
            ),
            (
                'the same tick',
                ['st02ab', 'done'],
                [],
                (2, f'{gone}\nthis task is not open in the list any more'),
            ),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', TASK, CLOSED, TWO)
                app = todo_app(t, source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await press_with_pause(pilot, 'j', 'l', 'k', 'j', 'space')
                    await settled(pilot)
                    run_cli(['task', *args], {SOURCE_VAR: str(source)})
                    await pilot.press('y')
                    await unchanged(pilot)
                    banner = shown(app, '#banner')
                    depth = len(app.screen_stack)

                t.assertEqual((depth, banner), ret)
                ticks = [
                    stream
                    for _, stream, _, front_end in written(source)
                        if front_end == 'tui'
                ]  # fmt: skip
                t.assertEqual(ticks, streams)

    async def test_changed_question(t) -> None:
        ticked = BELOW.replace('[ ]', '[x]')
        other = '- [ ] Another task [ID:ef56ab]'
        renamed = TASK.replace('A task', 'A renamed task')
        with_it = "'Two' is completed, and with it"
        again = "'A task' repeats: it is open again, and due 2026-08-12"
        parent = ('Parent       A task', 'Parent ID    ab12cd')
        for label, lines, asks, message in (
            (
                'moved below another task',
                (TASK, THREE[2], other, TWO),
                (
                    QUESTION,
                    'Parent       Another task',
                    'Parent ID    ef56ab',
                ),
                f"{with_it} 'Another task'",
            ),
            (
                'the parent repeats',
                (REPEATS, CLOSED, ticked, TWO),
                (f'{QUESTION} {AGAIN} 3 subtasks are removed.', *parent),
                f'{DONE}\n{again}',
            ),
            (
                'the parent has another title',
                (renamed, CLOSED, ticked, TWO),
                (QUESTION, 'Parent       A renamed task', parent[1]),
                f"{with_it} 'A renamed task'",
            ),
            (
                'another subtask is open',
                (TASK, CLOSED, BELOW, TWO),
                (MORE_OPEN, *parent),
                DONE,
            ),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', TASK, CLOSED, ticked, TWO)
                start = after_real_keys()
                app = todo_app(t, source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await press_with_pause(pilot, 'j', 'l', 'k', 'j', 'space')
                    await settled(pilot)
                    write(source, 'a-list', *lines)
                    before = file_texts(source)
                    await press_at(pilot, start, 'y')
                    await unchanged(pilot)
                    question = shown(app, '#question').splitlines()[:4]
                    after = file_texts(source)
                    await press_at(pilot, start + 2, 'y')
                    banner = shown(app, '#banner')

                t.assertEqual(question, [CHANGED, *asks])
                t.assertEqual(after, before)
                t.assertEqual(banner, message)

    async def test_change_not_in_question(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await press_with_pause(pilot, 'j', 'l', 'k', 'j', 'space')
            await settled(pilot)
            ticked = BELOW.replace('[ ]', '[x]')
            write(t.source, 'a-list', TASK, CLOSED, ticked, TWO)
            await pilot.press('y')
            await settled(pilot)
            ret = (len(app.screen_stack), shown(app, '#banner'))

        t.assertEqual(ret, (1, DONE))

    async def test_ticked_twin(t) -> None:
        # A ticked line of the first task has the id of the subtask too.
        other = '- [ ] Another task [P:5] [ID:ef56ab]'
        twin = TWO.replace('[ ]', '[x]')
        for label, beside, lines, question in (
            ('beside an open subtask', (THREE[2],), (BELOW,), MORE_OPEN),
            ('alone', (), (), QUESTION),
        ):
            with t.subTest(label):
                source = source_dir(t)
                items = (other, twin, *beside, TASK, CLOSED, *lines, TWO)
                write(source, 'a-list', *items)
                app = todo_app(t, source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await press_with_pause(pilot, 'j', 'j', 'l', 'G', 'space')
                    await settled(pilot)
                    asked = shown(app, '#question').splitlines()[:2]
                    await pilot.press('y')
                    await settled(pilot)
                    banner = shown(app, '#banner')

                t.assertEqual(asked, [question, 'Parent       A task'])
                t.assertEqual(banner, DONE)

    async def test_moved_to_top_level(t) -> None:
        write(t.source, 'a-list', REPEATS, CLOSED, TWO)
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await press_with_pause(pilot, 'j', 'l', 'k', 'j', 'space')
            await settled(pilot)
            write(t.source, 'a-list', REPEATS, CLOSED, TWO.strip())
            await pilot.press('y')
            await settled(pilot)
            ret = (len(app.screen_stack), shown(app, '#banner'))

        t.assertEqual(ret, (2, "'Two' is completed"))

    async def test_open_below_ticked(t) -> None:
        write(t.source, 'a-list', TASK, CLOSED, BELOW, TWO)
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await press_with_pause(pilot, 'j', 'l', 'j', 'space')
            await settled(pilot)
            ret = shown(app, '#question').splitlines()[0]

        t.assertEqual(ret, MORE_OPEN)

    async def test_open_group(t) -> None:
        group = '  - [ ] Group [ID:gr01ab]'
        write(t.source, 'a-list', TASK, group, BELOW)
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await press_with_pause(pilot, 'j', 'l', 'j', 'space')
            await settled(pilot)
            ret = shown(app, '#question').splitlines()[0]

        t.assertEqual(ret, QUESTION)

    async def test_hostile_title(t) -> None:
        answer = "A'? No: this ticks the subtask alone. 'B"
        codes = 'A \x1b[31m[b]b[/b]\u202e [@click=app.quit]c[/]'
        filtered = 'A \ufffd[31m[b]b[/b]\ufffd [@click=app.quit]c[/]'
        for title, expected in ((answer, answer), (codes, filtered)):
            with t.subTest(title):
                write(t.source, 'a-list', f'- [ ] {title} [ID:ab12cd]', TWO)
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await press_with_pause(pilot, 'j', 'l', 'g', 'space')
                    await settled(pilot)
                    ret = shown(app, '#question').splitlines()[:3]

                t.assertEqual(
                    ret,
                    [
                        QUESTION,
                        f'Parent       {expected}',
                        'Parent ID    ab12cd',
                    ],
                )

    async def test_last_by_another(t) -> None:
        write(t.source, 'a-list', TASK, ONE, TWO)
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await press_with_pause(pilot, 'j', 'l', 'j')
            run_cli(['task', 'st01ab', 'done'], {SOURCE_VAR: str(t.source)})
            before = written(t.source)
            await pilot.press('space')
            await unchanged(pilot)
            ret = shown(app, '#question').splitlines()[0]

        t.assertEqual(ret, QUESTION)
        t.assertEqual(written(t.source), before)

    async def test_left_page(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            with SourceLock(t.source):
                await press_with_pause(
                    pilot, 'j', 'l', 'k', 'j', 'space', 'escape'
                )
            await unchanged(pilot)
            depth = len(app.screen_stack)
            banner = shown(app, '#banner')

        t.assertEqual(depth, 1)
        t.assertEqual(
            banner,
            "'Two' is not closed: its close also completes 'A task'",
        )
        t.assertEqual(written(t.source), [])
