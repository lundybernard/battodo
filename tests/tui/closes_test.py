"""Tests of the waits that the driven tests of a write share."""

from asyncio import get_running_loop
from functools import partial
from threading import Event
from time import sleep
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.app import App
from textual.worker import Worker, WorkerState

from battodo.tui.keys import FormKeys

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

    async def test_late_write(t) -> None:
        app = WriteApp()
        use_wait(t, partial(quiet, app))

        async with app.run_test() as pilot:
            # An Enter waits this time before it sends a form.
            get_running_loop().call_later(FormKeys().wait, app.start, 1)
            await unchanged(pilot)
            ret = app.ended

        t.assertEqual(ret, 1)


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
