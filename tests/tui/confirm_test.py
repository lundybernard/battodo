"""End-to-end tests of the keys that answer a question, or end the program."""

from functools import partial
from threading import Event
from time import monotonic
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.events import Key, Paste

from battodo.lib import complete_item
from battodo.lock import SourceLock
from battodo.receipt import TaskReceipt
from battodo.tui.forms import QuestionScreen

from .apps import shown, todo_app
from .closes import (
    close_source,
    ended,
    no_quiet_time,
    questions,
    settled,
    until,
    written,
)

SESSION = 'battodo.tui.session'


class QuietTimeTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the time without a key before a `y`."""

    def setUp(t) -> None:
        t.source = close_source(t)
        t.start = after_real_keys()

    async def test_confirm(t) -> None:
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=(40, 10)) as pilot:
            await pilot.press('j', 'enter', 'd')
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
                await settled(pilot)
                ret.append((questions(app), len(written(t.source))))

        t.assertEqual(ret, [(1, 0)] * 7 + [(0, 1)])

    async def test_hint(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 10)) as pilot:
            await pilot.press('j', 'enter', 'd')
            await pilot.pause()
            ret = []
            for time, name in ((0.0, 'j'), (0.125, 'y'), (0.25, 'j')):
                app.post_message(key_at(t.start + time, name))
                await settled(pilot)
                ret.append(shown(app, '#keys'))

        again = 'Wait a moment, then press y again.'
        t.assertEqual(
            ret, ['Press y to confirm, or n to go back.', again, again]
        )


class ConfirmTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the keys that a question does not take."""

    def setUp(t) -> None:
        t.source = close_source(t)
        no_quiet_time(t)

    async def test_early_key(t) -> None:
        for key in ('y', 'n'):
            with t.subTest(key):
                app = todo_app(t, t.source)

                async with app.run_test() as pilot:
                    await pilot.press('j', 'enter')
                    early = Key(key, key)
                    await pilot.press('d')
                    app.post_message(early)
                    await settled(pilot)
                    ret = questions(app)

                t.assertEqual(ret, 1)
                t.assertEqual(written(t.source), [])

    async def test_unpainted(t) -> None:
        t.enterContext(
            patch.object(QuestionScreen, 'call_after_refresh', autospec=True)
        )
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('j', 'enter', 'd', 'y')
            await settled(pilot)
            ret = questions(app)

        t.assertEqual(ret, 1)
        t.assertEqual(written(t.source), [])

    def test_ended(t) -> None:
        # A key can arrive after the program has closed its last screen.
        app = todo_app(t, t.source)
        key = Key('y', 'y')

        app.on_key(key)

        t.assertTrue(key._no_default_action)

    async def test_burst(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('j', 'enter')
            app.post_message(Key('d', 'd'))
            await until(lambda: questions(app) == 1)
            # The question is on the stack, and it is not painted yet.
            for key in 'yxynxyd':
                app.post_message(Key(key, key))
            await settled(pilot)
            ret = questions(app)

        t.assertEqual(ret, 1)
        t.assertEqual(written(t.source), [])

    async def test_held_key(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('j', 'enter', 'd')
            await pilot.pause()
            question = app.screen
            assert isinstance(question, QuestionScreen)
            start = after_real_keys()
            question._shown_at = start
            ret = []
            # The first press is early, and each repeat counts from the one
            # before it.
            for time in (0.0, 0.5, 1.25, 2.25):
                app.post_message(key_at(start + time, 'y'))
                await settled(pilot)
                ret.append(questions(app))

        t.assertEqual(ret, [1, 1, 1, 0])
        t.assertEqual(len(written(t.source)), 1)

    async def test_paste(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('j', 'enter')
            app.post_message(Paste('dy\nxy'))
            await settled(pilot)
            asked = questions(app)
            await pilot.press('d')
            app.post_message(Paste('y\ny'))
            await settled(pilot)
            ret = questions(app)

        t.assertEqual((asked, ret), (0, 1))
        t.assertEqual(written(t.source), [])


class QuitTests(IsolatedAsyncioTestCase):
    """End-to-end tests for a quit while a write runs."""

    def setUp(t) -> None:
        t.source = close_source(t)
        no_quiet_time(t)

    async def test_queued(t) -> None:
        for name in ('q', 'ctrl+c', 'ctrl+q'):
            with t.subTest(name):
                source = close_source(t)
                app = todo_app(t, source)

                async with app.run_test() as pilot:
                    await pilot.press('j', 'enter', 'd')
                    for key in ('y', name):
                        app.post_message(Key(key, None))
                    await until(partial(ended, app))

                t.assertEqual(app.return_code, 0)
                t.assertEqual(len(written(source)), 1)

    async def test_written(t) -> None:
        for key in ('q', 'ctrl+c', 'ctrl+q'):
            with t.subTest(key):
                source = close_source(t)
                app = todo_app(t, source)

                async with app.run_test() as pilot:
                    with SourceLock(source):
                        await pilot.press('j', 'enter', 'd', 'y', key, key)
                        during = app.return_code
                    await app.workers.wait_for_complete()
                    await pilot.pause()

                t.assertEqual((during, app.return_code), (None, 0))
                t.assertEqual(len(written(source)), 1)

    async def test_refused(t) -> None:
        app = todo_app(t, t.source)
        quit_pressed = Event()

        def after_quit(*args: Any, **kwargs: Any) -> TaskReceipt:
            quit_pressed.wait(10)
            return complete_item(*args, **kwargs)

        call = t.enterContext(patch(f'{SESSION}.complete_item', autospec=True))
        call.side_effect = after_quit
        t.enterContext(patch('battodo.lock.WAIT', 0.05))

        async with app.run_test(size=(200, 24)) as pilot:
            with SourceLock(t.source):
                await pilot.press('j', 'enter', 'd', 'y', 'q')
                quit_pressed.set()
                await settled(pilot)
            ret = app.return_code
            banner = shown(app, '#banner')
            # The quit is over: the next write does not end the program.
            await pilot.press('d', 'y')
            await settled(pilot)
            after = app.return_code
            await pilot.press('q')

        t.assertIn("'A [b]task[/b]' is not closed: ", banner)
        t.assertEqual((ret, after, app.return_code), (None, None, 0))
        t.assertEqual(len(written(t.source)), 1)


def after_real_keys() -> float:
    """A time later than each key that a test presses, in whole seconds.

    A whole number plus an eighth of a second is exact as a float.
    """
    return round(monotonic()) + 60.0


def key_at(time: float, name: str) -> Key:
    """The press of a key at `time`, on the clock of `monotonic`."""
    key = Key(name, name)
    key.time = time
    return key
