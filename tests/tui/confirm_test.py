"""End-to-end tests of the keys that answer a question, or end the program."""

from functools import partial
from threading import Event
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.events import Key, Paste

from battodo.lib import update_item
from battodo.lock import SourceLock
from battodo.receipt import TaskReceipt
from battodo.tui.question_screen import QuestionScreen
from tests.sources import source_dir, write

from .apps import copied, shown, todo_app
from .closes import (
    after_real_keys,
    ended,
    exact_paint_time,
    key_at,
    no_burst_time,
    no_quiet_time,
    no_text_pause,
    press_with_pause,
    question_source,
    questions,
    settled,
    unchanged,
    until,
    written,
)
from .tick_test import press_at

SESSION = 'battodo.tui.session'


class QuietTimeTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the time without a key before a `y`."""

    def setUp(t) -> None:
        t.source = question_source(t)
        t.start = after_real_keys()
        no_burst_time(t)

    async def test_confirm(t) -> None:
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=(40, 10)) as pilot:
            await pilot.press('j', 'l')
            # The first one asks for a second one.
            for time in (-3, -1.5):
                await press_at(pilot, t.start + time, 'space')
            await pilot.pause()
            for time, name in (
                (0.0, 'j'),
                (0.125, 'y'),
                (0.25, 'x'),
                (0.4375, 'y'),
                (0.5625, 'k'),
                (1.0, 'y'),
                (1.125, 'j'),
                (1.625, 'y'),
            ):
                app.post_message(key_at(t.start + time, name))
                await unchanged(pilot)
                ret.append((questions(app), len(written(t.source))))

        t.assertEqual(ret, [(1, 1)] * 7 + [(0, 2)])

    async def test_hint(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 10)) as pilot:
            await pilot.press('j', 'l')
            # The first one asks for a second one.
            for time in (-3, -1.5):
                await press_at(pilot, t.start + time, 'space')
            await pilot.pause()
            ret = []
            for time, name in ((0.0, 'j'), (0.125, 'y'), (0.25, 'j')):
                app.post_message(key_at(t.start + time, name))
                await settled(pilot)
                ret.append((shown(app, '#keys'), shown(app, '#message')))

        prompt = 'Press y to confirm, or n to go back.'
        again = (prompt, 'Wait 1 second without a key, then pre…')
        t.assertEqual(ret, [(prompt, ''), again, again])


class ConfirmTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the keys that a question does not take."""

    def setUp(t) -> None:
        t.source = question_source(t)
        no_quiet_time(t)
        no_burst_time(t)

    async def test_early_key(t) -> None:
        start = after_real_keys()
        exact_paint_time(t, start)
        for key in ('y', 'n'):
            with t.subTest(key):
                app = todo_app(t, t.source)

                async with app.run_test() as pilot:
                    await press_with_pause(pilot, 'j', 'l', 'g')
                    app.post_message(key_at(start + 1, 'space'))
                    await unchanged(pilot)
                    # A `y` from before the `space` is also a hurried key.
                    app.post_message(key_at(start - 1, key))
                    await unchanged(pilot)
                    ret = questions(app)

                t.assertEqual(ret, 1)
                t.assertEqual(len(written(t.source)), 1)

    async def test_unpainted(t) -> None:
        t.enterContext(
            patch.object(QuestionScreen, 'call_after_refresh', autospec=True)
        )
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await press_with_pause(pilot, 'j', 'l', 'g', 'space', 'y')
            await unchanged(pilot)
            ret = questions(app)

        t.assertEqual(ret, 1)
        t.assertEqual(len(written(t.source)), 1)

    async def test_ended(t) -> None:
        # A key can arrive after the program has closed its last screen.
        app = todo_app(t, t.source)
        key = Key('y', 'y')

        await app.on_key(key)

        t.assertTrue(key._no_default_action)

    async def test_burst(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await press_with_pause(pilot, 'j', 'l', 'g')
            app.post_message(Key('space', ' '))
            await until(lambda: questions(app) == 1)
            # The question is on the stack, and it is not painted yet.
            for key in 'yxynxyd':
                app.post_message(Key(key, key))
            await unchanged(pilot)
            ret = questions(app)

        t.assertEqual(ret, 1)
        t.assertEqual(len(written(t.source)), 1)

    async def test_held_key(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await press_with_pause(pilot, 'j', 'l', 'g', 'space')
            await pilot.pause()
            question = app.screen
            assert isinstance(question, QuestionScreen)
            start = after_real_keys()
            question._painted.time = start
            ret = []
            # The first press is early, and each repeat counts from the one
            # before it.
            for time in (0.0, 0.5, 1.25, 2.25):
                app.post_message(key_at(start + time, 'y'))
                await unchanged(pilot)
                ret.append(questions(app))

        t.assertEqual(ret, [1, 1, 1, 0])
        t.assertEqual(len(written(t.source)), 2)

    async def test_paste(t) -> None:
        no_text_pause(t)
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('j', 'l')
            app.post_message(Paste(' y\n y'))
            await unchanged(pilot)
            asked = questions(app)
            await pilot.press('j', 'space')
            app.post_message(Paste('y\ny'))
            await unchanged(pilot)
            ret = questions(app)

        t.assertEqual((asked, ret), (0, 1))
        t.assertEqual(len(written(t.source)), 1)


class LineTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the lines of a question."""

    async def test_blank_start(t) -> None:
        # The blanks fill two rows before the name.
        no_burst_time(t)
        source = source_dir(t)
        write(
            source,
            f'{" " * 60}name',
            '- [ ] A task [ID:ab12cd]',
            '  - [x] A step [ID:st01ab]',
        )
        app = todo_app(t, source)

        async with app.run_test(size=(40, 24)) as pilot:
            await press_with_pause(pilot, 'j', 'l', 'g', 'space')
            await pilot.pause()
            ret = shown(app, '#question').splitlines()[1:4]

        t.assertEqual(ret, ['List', f'{" " * 23}name', 'ID           st01ab'])


class CopyTests(IsolatedAsyncioTestCase):
    """End-to-end tests for a copy of the text of a question."""

    async def test_copy(t) -> None:
        no_text_pause(t)
        # The screen shows four of these words on a line, or eleven at 80
        # columns. A text starts at x=13.
        no_burst_time(t)
        words = ' '.join(f'word{letter}' for letter in 'abcdefghijkl')
        source = source_dir(t)
        write(
            source,
            'a-list',
            '- [ ] A task [ID:ab12cd]',
            f'  - [x] {words} [ID:st01ab]',
        )
        for label, drag, widths, expected in (
            (
                'a whole line that wraps',
                ((0, 3), (37, 5)),
                [40],
                f'Title        {words}',
            ),
            ('a part of one row', ((19, 4), (23, 4)), [40], 'wordf'),
            (
                'across a wrap',
                ((16, 3), (16, 4)),
                [40],
                'da wordb wordc wordd word',
            ),
            (
                'from an indent to the next one',
                ((5, 4), (5, 5)),
                [40],
                'worde wordf wordg wordh ',
            ),
            (
                'across two lines of the text',
                ((13, 5), (20, 6)),
                [40],
                'wordi wordj wordk wordl\nRecorded as  agent',
            ),
            (
                'from the heading',
                ((9, 0), (17, 4)),
                [40],
                (
                    ' subtask again?\nList         a-list\n'
                    'ID           st01ab\n'
                    'Title        worda wordb wordc wordd worde'
                ),
            ),
            ('the last row', ((0, 11), (37, 11)), [40], 'wrote the record.'),
            (
                'to a place behind the end of a row',
                ((19, 3), (37, 4)),
                [40],
                'wordb wordc wordd worde wordf wordg wordh',
            ),
            (
                'rows that are gone from a wider screen',
                ((13, 10), (20, 11)),
                [40, 80],
                '',
            ),
            (
                'rows that hold another text on a wider screen',
                ((13, 3), (7, 6)),
                [40, 80],
                f'{words}\nRecorded as  agent\n{" " * 8}',
            ),
            (
                'from a place behind the end of a narrower row',
                ((70, 3), (15, 4)),
                [80, 40],
                ' wor',
            ),
            (
                'a screen that gets wider, then narrower',
                ((16, 3), (16, 4)),
                [40, 80, 40],
                'da wordb wordc wordd word',
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, source)

                ret = await copied(
                    app, ('j', 'l', 'g', 'space'), '#question', drag, widths
                )

                t.assertEqual(ret, (expected, None))


class QuitTests(IsolatedAsyncioTestCase):
    """End-to-end tests for a quit while a write runs."""

    def setUp(t) -> None:
        t.source = question_source(t)
        no_quiet_time(t)
        no_burst_time(t)
        no_text_pause(t)

    async def test_queued(t) -> None:
        for name in ('ctrl+c', 'ctrl+q'):
            with t.subTest(name):
                source = question_source(t)
                app = todo_app(t, source)

                async with app.run_test() as pilot:
                    await pilot.press('j', 'l', 'g', 'space')
                    for key in ('y', name):
                        app.post_message(Key(key, None))
                    await until(partial(ended, app))

                t.assertEqual(app.return_code, 0)
                t.assertEqual(len(written(source)), 2)

    async def test_written(t) -> None:
        for key in ('ctrl+c', 'ctrl+q'):
            with t.subTest(key):
                source = question_source(t)
                app = todo_app(t, source)

                async with app.run_test() as pilot:
                    with SourceLock(source):
                        await pilot.press('j', 'l', 'g', 'space', 'y')
                        await pilot.press(key, key)
                        during = app.return_code
                    await app.workers.wait_for_complete()
                    await pilot.pause()

                t.assertEqual((during, app.return_code), (None, 0))
                t.assertEqual(len(written(source)), 2)

    async def test_refused(t) -> None:
        app = todo_app(t, t.source)
        quit_pressed = Event()

        def after_quit(*args: Any, **kwargs: Any) -> TaskReceipt:
            quit_pressed.wait(10)
            return update_item(*args, **kwargs)

        call = t.enterContext(patch(f'{SESSION}.update_item', autospec=True))
        call.side_effect = after_quit
        t.enterContext(patch('battodo.lock.WAIT', 0.05))

        async with app.run_test(size=(200, 24)) as pilot:
            with SourceLock(t.source):
                await pilot.press('j', 'l', 'g', 'space', 'y', 'ctrl+q')
                quit_pressed.set()
                await settled(pilot)
            await unchanged(pilot)
            ret = app.return_code
            banner = shown(app, '#banner')
            # The quit is over: the next write does not end the program.
            await pilot.press('j', 'space', 'y')
            await unchanged(pilot)
            after = app.return_code
            await pilot.press('ctrl+q')

        t.assertIn("'A step' is not open again: ", banner)
        t.assertEqual((ret, after, app.return_code), (None, None, 0))
        t.assertEqual(len(written(t.source)), 2)
