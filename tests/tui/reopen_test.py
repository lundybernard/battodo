"""End-to-end tests of the reopen of a ticked subtask on the task screen."""

from pathlib import Path
from unittest import IsolatedAsyncioTestCase, TestCase

from textual.events import Paste

from battodo.lock import SourceLock
from tests.cli.cli_runner import run_cli
from tests.environment import SOURCE_VAR
from tests.pinned_keys import quick_tick
from tests.sources import file_texts, source_dir, write

from .apps import shown, todo_app
from .closes import (
    after_real_keys,
    no_burst_time,
    no_quiet_time,
    no_text_pause,
    press_with_pause,
    questions,
    unchanged,
    written,
)
from .outline_test import TASK, THREE, under_cursor
from .tick_test import MOVED, SIZES, WAIT, a_key, events, press_at

ONE, TWO, LAST = THREE
TICKED = TWO.replace('[ ]', '[x]')
NO_ID = 'it has no id, and a reopen needs one: add a new subtask instead'
NOT_OPEN = "'Two' is not open again: "
NOT_TICKED = (
    f'{NOT_OPEN}it is not a ticked subtask of an open task any more, or '
    'another line has its id'
)


class ReopenTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the reopen of battodo.tui.task_pane."""

    maxDiff = None

    def setUp(t) -> None:
        quick_tick(t)
        t.source = ticked_source(t, ONE, TWO, LAST)
        no_quiet_time(t)
        no_burst_time(t)

    async def test_yes(t) -> None:
        plain = ('task/st02ab',)
        for label, lines, keys, question, streams, message in (
            (
                'a direct subtask',
                (ONE, TWO, LAST),
                'j',
                'Open this subtask again?',
                plain,
                "'Two' is open again",
            ),
            (
                'below a ticked group',
                (ONE, f'  {TWO}', LAST),
                'gj',
                'Open this subtask again, and the ticked task above it?',
                ('task/st01ab', *plain),
                "'Two' is open again, and with it 'One'",
            ),
        ):
            for size in SIZES:
                with t.subTest(label, size=size):
                    source = ticked_source(t, *lines)
                    twin = ticked_source(t, *lines)
                    before = written(source)
                    app = todo_app(t, source)

                    async with app.run_test(size=size) as pilot:
                        await press_with_pause(pilot, 'j', 'l', *keys, 'space')
                        text = ' '.join(shown(app, '#question').split())
                        await pilot.press('y', 'y')
                        await unchanged(pilot)
                        banner = ' '.join(shown(app, '#banner').split())
                        line = under_cursor(app)
                        depth = len(app.screen_stack)
                    _, _, code = run_cli(
                        ['task', 'st02ab', 'update'], {SOURCE_VAR: str(twin)}
                    )

                    t.assertTrue(text.startswith(question), text)
                    t.assertIn('Title Two', text)
                    t.assertEqual('Also opens One' in text, len(streams) == 2)
                    t.assertIn('Recorded as agent', text)
                    t.assertEqual((depth, banner), (2, message))
                    t.assertEqual(line, ('[ ] Two', 'painted'))
                    t.assertEqual(
                        written(source)[len(before) :],
                        [
                            ('TaskUpdated', stream, 'agent', 'tui')
                            for stream in streams
                        ],
                    )
                    t.assertEqual(code, 0)
                    t.assertEqual(events(source), events(twin))
                    t.assertEqual(
                        (source / 'a-list.md').read_text(encoding='utf-8'),
                        (twin / 'a-list.md').read_text(encoding='utf-8'),
                    )

    async def test_back(t) -> None:
        before = file_texts(t.source)
        start = after_real_keys()
        for size in SIZES:
            for leave in ('n', 'escape'):
                with t.subTest(size=size, leave=leave):
                    app = todo_app(t, t.source)

                    async with app.run_test(size=size) as pilot:
                        await pilot.press('j', 'l', 'j')
                        # The second key arrives below the first question.
                        for time in (start, start + 2):
                            app.post_message(a_key(time, ' '))
                        await unchanged(pilot)
                        asked = questions(app)
                        # No other key confirms.
                        await pilot.press('space', 'enter', 'd', 'x')
                        await unchanged(pilot)
                        still = questions(app)
                        await pilot.press(leave)
                        await unchanged(pilot)
                        left = questions(app)
                        banner = shown(app, '#banner')
                        message = shown(app, '#message')
                        line = under_cursor(app)

                    t.assertEqual((asked, still, left), (1, 1, 0))
                    t.assertEqual((banner, message), ('', ''))
                    t.assertEqual(line, ('[x] Two', 'painted'))
                    t.assertEqual(file_texts(t.source), before)

    async def test_running(t) -> None:
        no_text_pause(t)
        before = written(t.source)
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('j', 'l', 'j', 'space')
            with SourceLock(t.source):
                # The last space ticks no other subtask during the write.
                await pilot.press('y', 'j', 'space')
                banner = shown(app, '#banner')
                held = written(t.source)
            await unchanged(pilot)

        t.assertEqual(
            banner,
            "opening 'Two' again: a quit waits for the end of this write, and "
            'no other write starts before it',
        )
        t.assertEqual(held, before)
        t.assertEqual(
            written(t.source)[len(before) :],
            [('TaskUpdated', 'task/st02ab', 'agent', 'tui')],
        )

    async def test_refused(t) -> None:
        for label, line, asked, message in (
            (
                'no id',
                '  - [x] Two',
                0,
                NO_ID,
            ),
            (
                'no recorded close',
                TICKED,
                1,
                "id: no closed task in the journal has the id 'st02ab'",
            ),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', TASK, ONE, line, LAST)
                before = file_texts(source)
                app = todo_app(t, source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await press_with_pause(pilot, 'j', 'l', 'j', 'space')
                    await unchanged(pilot)
                    ret = questions(app)
                    await pilot.press('y')
                    await unchanged(pilot)
                    banner = shown(app, '#banner')

                t.assertEqual((ret, banner), (asked, f'{NOT_OPEN}{message}'))
                t.assertEqual(file_texts(source), before)

    async def test_changed_after_question(t) -> None:
        for label, args, message in (
            ('the subtask is open', ['st02ab', 'update'], NOT_TICKED),
            (
                'the parent is closed',
                ['ab12cd', 'done'],
                f'{NOT_TICKED}\nthis task is not open in the list any more',
            ),
        ):
            with t.subTest(label):
                source = ticked_source(t, ONE, TWO, LAST)
                app = todo_app(t, source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await press_with_pause(pilot, 'j', 'l', 'j', 'space')
                    asked = questions(app)
                    _, _, code = run_cli(
                        ['task', *args], {SOURCE_VAR: str(source)}
                    )
                    before = file_texts(source)
                    await pilot.press('y')
                    await unchanged(pilot)
                    banner = shown(app, '#banner')

                t.assertEqual((asked, code, banner), (1, 0, message))
                t.assertEqual(file_texts(source), before)

    async def test_renamed_after_question(t) -> None:
        app = todo_app(t, t.source)
        renamed = TICKED.replace('Two', 'Second')

        async with app.run_test(size=(200, 24)) as pilot:
            await press_with_pause(pilot, 'j', 'l', 'j', 'space')
            write(t.source, 'a-list', TASK, ONE, renamed, LAST)
            before = file_texts(t.source)
            await pilot.press('y')
            await unchanged(pilot)
            banner = shown(app, '#banner')

        t.assertEqual(
            banner,
            "'Second' is not open again: its title, its list or a ticked task "
            'above it changed after the UI last read the line',
        )
        t.assertEqual(file_texts(t.source), before)


class ReopenGuardTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the keys that open no subtask again."""

    maxDiff = None

    async def test_after_text(t) -> None:
        quick_tick(t)
        source = ticked_source(t, ONE, TWO, LAST)
        before = file_texts(source)
        start = after_real_keys()
        asks = 'Press y to confirm, or n to go back.'
        soon = 'Wait 1 second without a key, then press y again.'

        with t.subTest('keys at their own times'):
            app = todo_app(t, source)
            ret = []

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press('j', 'l', 'j')
                for time, name in (
                    (0.0, 'a'),
                    (0.125, ' '),
                    (1.5, 'j'),
                    (1.625, 'k'),
                    (1.875, ' '),
                    (3.0, ' '),
                    (3.25, 'y'),
                ):
                    await press_at(pilot, start + time, name)
                    await unchanged(pilot)
                    line = '#keys' if questions(app) else '#banner'
                    ret.append((shown(app, line), shown(app, '#message')))

            quiet, early = ('', ''), ('', WAIT)
            question = [(asks, ''), (asks, soon)]
            t.assertEqual(ret, [quiet, early, quiet, quiet, early, *question])
            t.assertEqual(file_texts(source), before)

        for text, pause in (
            ('jam snack y y ', 1 / 128),
            ('j k j k y y ', 1 / 128),
            ('jam snack y y ', 0.25),
        ):
            with t.subTest(text, pause=pause):
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'l', 'j')
                    app.post_message(Paste(text))
                    # A terminal without bracketed paste sends keys.
                    for place, name in enumerate(text):
                        app.post_message(a_key(start + place * pause, name))
                        await pilot.pause()
                    await unchanged(pilot)
                    asked = questions(app)

                t.assertEqual(asked, 0)
                t.assertEqual(file_texts(source), before)

    async def test_moved_cursor(t) -> None:
        quick_tick(t)
        source = ticked_source(t, ONE, TWO, LAST)
        ticked_last = LAST.replace('[ ]', '[x]')
        app = todo_app(t, source)
        start = after_real_keys()

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('j', 'l', 'j')
            write(source, 'a-list', TASK, ONE, ticked_last)
            await press_at(pilot, start, 'r')
            # The first space waits, because no cursor key comes before it.
            for time in (2, 4):
                await press_at(pilot, start + time, ' ')
            await unchanged(pilot)
            ret = (questions(app), shown(app, '#banner'))
            line = under_cursor(app)
            await press_at(pilot, start + 6, ' ')
            again = questions(app)

        t.assertEqual(ret, (0, MOVED))
        t.assertEqual(line, ('[x] Three', 'painted'))
        t.assertEqual(again, 1)


def ticked_source(t: TestCase, *lines: str) -> Path:
    """A source whose second subtask is ticked, with the record of it."""
    source = source_dir(t)
    write(source, 'a-list', TASK, *lines)
    run_cli(['task', 'st02ab', 'done'], {SOURCE_VAR: str(source)})
    return source
