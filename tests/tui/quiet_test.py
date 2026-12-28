"""Tests of the wait that the driven tests use."""

from asyncio import Event, sleep
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import partial
from operator import attrgetter
from threading import Event as ThreadEvent
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual import app as textual_app
from textual import pilot as textual_pilot
from textual import screen as textual_screen
from textual.app import App
from textual.events import Key, Resize
from textual.geometry import Size
from textual.message_pump import MessagePump
from textual.screen import Screen
from textual.widget import Widget

from tests.sources import source_dir

from .apps import _REPAINT_PERIOD, table_app
from .quiet import quiet

# The runner can import the module by one of two names.
SRC = quiet.__module__


class QuietTests(IsolatedAsyncioTestCase):
    """Tests for tests.tui.quiet.quiet."""

    def setUp(t) -> None:
        t.app = KeyApp()
        t.done: list[str] = []

    async def test_names(t) -> None:
        async with t.app.run_test():
            names = (
                (textual_app, 'wait_for_idle'),
                (textual_pilot, 'wait_for_idle'),
                (textual_screen, 'UPDATE_PERIOD'),
                (t.app, '_resize_timer'),
                (t.app, 'animator._complete_event'),
                (t.app, '_message_queue.ready_event._waiters'),
                (t.app, 'screen._update_timer._active'),
            )
            ret = [name for owner, name in names if not has(owner, name)]

        t.assertEqual(ret, [], 'a new Textual: adapt tests/tui/quiet.py')

    async def test_message(t) -> None:
        async with at_rest(t.app):
            below = t.app.screen
            await t.app.push_screen(Screen())
            widget = Widget()
            await t.app.screen.mount(widget)
            for label, pump in (
                ('the application', t.app),
                ('the screen on the top', t.app.screen),
                ('a widget of it', widget),
                ('a screen below it', below),
            ):
                with t.subTest(label):
                    pump.call_later(work, t.done, label)
                    await quiet(t.app)
                    t.assertEqual(t.done[-1:], [label])

    async def test_message_chain(t) -> None:
        async with at_rest(t.app):
            pass_on(t.app, t.app.screen, 40, t.done)
            await quiet(t.app)
            ret = list(t.done)

        t.assertEqual(ret, ['the last message'])

    async def test_key(t) -> None:
        async with at_rest(t.app):
            driver = t.app._driver
            assert driver is not None
            # A key of the terminal takes this way to the application.
            driver.send_message(Key('a', 'a'))
            await quiet(t.app)
            ret = list(t.app.keys)

        t.assertEqual(ret, ['a'])

    async def test_repaint(t) -> None:
        async with at_rest(t.app):
            t.app.screen.refresh()
            t.app.call_after_refresh(t.done.append, 'painted')
            await quiet(t.app)
            ret = list(t.done)

        t.assertEqual(ret, ['painted'])

    async def test_resize(t) -> None:
        async with at_rest(t.app):
            t.app.post_message(Resize(Size(40, 10), Size(40, 10)))
            await quiet(t.app)
            ret = t.app.screen.outer_size

        t.assertEqual(ret, (40, 10))

    async def test_animation(t) -> None:
        async with at_rest(t.app):
            t.app.screen.styles.animate('opacity', 0.0, duration=0.1)
            await quiet(t.app)
            ret = t.app.screen.styles.opacity

        t.assertEqual(ret, 0.0)

    async def test_thread(t) -> None:
        release = ThreadEvent()

        async with at_rest(t.app):
            write = t.app.run_worker(partial(release.wait, 10), thread=True)
            await quiet(t.app)
            ret = write.is_finished
            release.set()

        t.assertFalse(ret)

    async def test_ended(t) -> None:
        t.enterContext(patch(f'{SRC}._LIMIT', 0.05))
        async with t.app.run_test():
            t.app.exit()

        await quiet(t.app)

        t.assertFalse(t.app.is_running)

    async def test_limit(t) -> None:
        release = Event()

        async with at_rest(t.app):
            t.enterContext(patch(f'{SRC}._LIMIT', 0.05))
            t.app.call_later(release.wait)
            try:
                with t.assertRaises(TimeoutError) as caught:
                    await quiet(t.app)
            finally:
                # The application does not end before its handler.
                release.set()

        t.assertEqual(
            str(caught.exception),
            f'still open after 0.05 s: a message of {t.app}',
        )


class TableAppTests(IsolatedAsyncioTestCase):
    """Tests for tests.tui.apps.table_app."""

    async def test_repaint_period(t) -> None:
        app = table_app(t, source_dir(t))

        async with app.run_test():
            ret = app.screen._update_timer._interval

        t.assertEqual(
            ret,
            _REPAINT_PERIOD,
            'the patch in tests/tui/apps.py no longer sets the period',
        )


class KeyApp(App[None]):
    """An application that keeps the names of its keys."""

    def __init__(self) -> None:
        super().__init__()
        self.keys: list[str] = []

    def on_key(self, event: Key) -> None:
        """Keep the name of a key."""
        self.keys.append(event.key)


@asynccontextmanager
async def at_rest(app: KeyApp) -> AsyncIterator[None]:
    """Run `app` past its start: the work of the start hides any other."""
    async with app.run_test():
        await quiet(app)
        yield


def has(owner: object, names: str) -> bool:
    """Whether `owner` has each of `names`, which points join to a path."""
    try:
        attrgetter(names)(owner)
    except AttributeError:
        return False
    return True


async def work(done: list[str], label: str) -> None:
    """Take longer than a wait that does not see this work."""
    await sleep(0.05)
    done.append(label)


def pass_on(
    pump: MessagePump, other: MessagePump, count: int, done: list[str]
) -> None:
    """Send `count` messages, each one from the handler of the one before."""
    if count:
        pump.call_later(pass_on, other, pump, count - 1, done)
    else:
        done.append('the last message')
