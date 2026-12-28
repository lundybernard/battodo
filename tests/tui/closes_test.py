"""Tests of the waits that the driven tests of a write share."""

from asyncio import Queue, get_running_loop, timeout
from functools import partial
from threading import Event
from time import sleep
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.app import App
from textual.worker import Worker, WorkerState

from .apps import use_wait
from .closes import settled, unchanged
from .quiet import quiet

# The runner can import the module by one of two names.
SRC = settled.__module__


class SettledTests(IsolatedAsyncioTestCase):
    """Tests for tests.tui.closes.settled."""

    def setUp(t) -> None:
        t.app = WriteApp()
        use_wait(t, partial(quiet, t.app))

    async def test_write_after_write(t) -> None:
        async with t.app.run_test() as pilot:
            t.app.start(3)
            await settled(pilot)
            ret = t.app.ended

        t.assertEqual(ret, 3)

    async def test_limit(t) -> None:
        t.enterContext(patch(f'{SRC}._LIMIT', 0.05))
        release = Event()

        async with t.app.run_test() as pilot:
            t.app.run_worker(partial(release.wait, 10), thread=True)
            try:
                with t.assertRaises(TimeoutError) as caught:
                    await settled(pilot)
            finally:
                # The application does not end before its write.
                release.set()

        t.assertEqual(str(caught.exception), 'a write still runs after 0.05 s')


class UnchangedTests(IsolatedAsyncioTestCase):
    """Tests for tests.tui.closes.unchanged."""

    def setUp(t) -> None:
        t.app = WriteApp()
        use_wait(t, partial(quiet, t.app))

    async def test_late_write(t) -> None:
        async with t.app.run_test() as pilot:
            # An Enter waits a shorter time before it sends a form.
            get_running_loop().call_later(0.3, t.app.start, 1)
            await unchanged(pilot)
            ret = t.app.ended

        t.assertEqual(ret, 1)

    async def test_cancelled(t) -> None:
        t.enterContext(patch(f'{SRC}._LIMIT', 1.0))

        # The loop keeps a cancelled timer behind an open one of asyncio.
        async with t.app.run_test() as pilot, timeout(30):
            get_running_loop().call_later(60, t.app.start, 1).cancel()
            await unchanged(pilot)
            ret = t.app.ended

        t.assertEqual(ret, 0)

    async def test_chain(t) -> None:
        async with t.app.run_test() as pilot:
            loop = get_running_loop()
            loop.call_later(0.1, lambda: loop.call_later(0.1, t.app.start, 1))
            await unchanged(pilot)
            ret = t.app.ended

        t.assertEqual(ret, 1)

    async def test_asyncio_callback(t) -> None:
        queue: Queue[int] = Queue()

        async with t.app.run_test() as pilot:
            get_running_loop().call_later(0.1, queue.put_nowait, 1)
            await unchanged(pilot)
            ret = queue.qsize()

        t.assertEqual(ret, 1)

    async def test_builtin_callback(t) -> None:
        calls: list[int] = []

        async with t.app.run_test() as pilot:
            # A method of a built-in type has no module name.
            get_running_loop().call_later(0.1, calls.append, 1)
            await unchanged(pilot)
            ret = calls.copy()

        t.assertEqual(ret, [1])

    async def test_limit(t) -> None:
        t.enterContext(patch(f'{SRC}._LIMIT', 0.05))

        async with t.app.run_test() as pilot:
            timer = get_running_loop().call_later(60, t.app.start, 1)
            text = repr(timer)
            with t.assertRaises(TimeoutError) as caught:
                await unchanged(pilot)
            timer.cancel()

        t.assertEqual(
            str(caught.exception), f'still open after 0.05 s: [{text}]'
        )


class WriteApp(App[None]):
    """An application that starts its next write at the end of the last."""

    def __init__(self) -> None:
        super().__init__()
        self.ended = 0
        self._left = 0

    def start(self, count: int) -> None:
        """Start the first of `count` writes."""
        self._left = count - 1
        self.run_worker(partial(sleep, 0.05), thread=True)

    def on_worker_state_changed(self, event: Worker.StateChanged) -> None:
        """Count a write that ended, and start the next one."""
        if event.state is WorkerState.SUCCESS:
            self.ended += 1
            if self._left:
                self.start(self._left)
