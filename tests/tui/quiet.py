"""The wait of the driven tests, in place of the idle wait of Textual.

Textual waits until the process is idle, in steps of 20 ms. This wait reads
the queues of the application, so it ends soon after the last piece of work.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from asyncio import sleep
from time import monotonic
from typing import Any

from textual.app import App
from textual.message_pump import MessagePump

# The turns of the event loop without open work that end the wait. A key takes
# a few turns to its queue, and no queue shows it on the way.
_TURNS = 10
# The time between two looks at open work, in seconds.
_STEP = 0.0005
# Only a failure takes this time, in seconds.
_LIMIT = 10.0


async def quiet(app: App[Any], *_: float) -> None:
    """Wait until `app` handles nothing, moves nothing and has to paint nothing.

    A write in a thread does not count, and neither does a plain timer of the
    event loop, such as the one that holds an Enter in a form. So a test of an
    absence waits with `unchanged` of `closes.py`. The times that Textual
    gives to its own wait have no effect.

    Raises
    ------
    TimeoutError
        If work is still open at the limit.
    """
    end = monotonic() + _LIMIT
    turns = 0
    while turns < _TURNS:
        work = _open_work(app)
        if work and monotonic() > end:
            raise TimeoutError(f'still open after {_LIMIT} s: {work}')
        turns = 0 if work else turns + 1
        await sleep(_STEP if work else 0)


def _open_work(app: App[Any]) -> str:
    """The first piece of open work of `app`, or an empty text."""
    if not app.is_running:
        return ''
    if not _rests(app):
        return f'a message of {app}'
    # A timer delays each resize.
    if app._resize_timer is not None:
        return f'a resize of {app}'
    if not app.animator._complete_event.is_set():
        return f'a scroll or another animation of {app}'
    for screen in app.screen_stack:
        for widget in screen.walk_children(with_self=True):
            if not _rests(widget):
                return f'a message of {widget}'
        # The timer runs from a change of the screen to its repaint.
        if screen._update_timer._active.is_set():
            return f'a repaint of {screen}'
    return ''


def _rests(pump: MessagePump) -> bool:
    """Whether `pump` waits at its queue. It does not while a handler runs."""
    ready = pump._message_queue.ready_event
    return bool(ready._waiters) and not ready.is_set()
