"""What the tests of the keys of a write do with a form.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from collections.abc import Awaitable, Callable, Iterable, Sequence
from pathlib import Path
from typing import Any, NamedTuple, Protocol
from unittest.mock import patch

from textual.events import AppBlur, AppFocus, Key, MouseDown, MouseUp, Paste
from textual.pilot import Pilot

from battodo.lock import SourceLock

from .apps import todo_app
from .closes import after_real_keys, key_at, keys_of, unchanged, written
from .command_line_test import State, state
from .form_command_test import EDIT, TEXT
from .form_fields import focused, in_field, key_wait, typed
from .save_command_test import three_steps

# The keys of the command that saves the form and keeps it open.
WRITE = keys_of(':w\n')
# What the row says while keys wait.
WAITS = 'A write runs. Your keys act after it, if the form stays open.'
# What the page says of keys behind the end of a form.
DROPPED = 'The form is closed. The last keys did nothing.'
# The time between two keys of a test.
GAP = 0.125


class Stand(NamedTuple):
    """What stands after some keys."""

    state: State
    focus: int
    in_field: bool
    texts: list[str]
    selection: object
    records: int
    last_key: tuple[str, float]
    text_time: float

    @property
    def place(self) -> tuple[int, bool, str]:
        """The line with the focus, whether it is edited, and the title."""
        return self.focus, self.in_field, ''.join(self.texts[:1])


def stand(app: Any, source: Path, start: float) -> Stand:
    """What stands now. Each time counts from `start`."""
    shows = app.is_running and 'form' in state(app).pages
    return Stand(
        state(app),
        focused(app) if shows else -1,
        shows and in_field(app),
        typed(app) if shows else [],
        getattr(app.focused, 'selection', None) if shows else None,
        len(written(source)),
        (app._last_key.key, app._last_key.time - start),
        app._tick_keys._last.time - start,
    )


def timed(start: float, names: Iterable[str]) -> list[Key]:
    """The press of each key, one gap after the other."""
    return [key_at(start + GAP * n, name) for n, name in enumerate(names)]


async def send(pilot: Pilot[None], *keys: Key) -> None:
    """Give each key to the program, and let it take the key."""
    for key in keys:
        pilot.app.post_message(key)
        await pilot.pause()


class Sourced(Protocol):
    """A test that has a source, and a time for its first key."""

    source: Path
    start: float


async def open_form(t: Sourced, pilot: Pilot[None]) -> None:
    """Open the edit form with a change that is not saved."""
    await pilot.press(*EDIT)
    with patch('battodo.tui.keys._BURST', 0.0):
        await pilot.press(*TEXT)
        await unchanged(pilot)
    t.start = after_real_keys()


async def begin_write(
    t: Sourced, pilot: Pilot[None], keys: Sequence[str] = WRITE
) -> None:
    """Give the keys that write. The caller holds the lock.

    Raises
    ------
    TimeoutError
        If no write starts.
    """
    await send(pilot, *timed(t.start, keys))
    form: Any = pilot.app.screen
    # The timer of the last key does the same later.
    key_wait(form).act()
    if not form._session.writes:
        raise TimeoutError('no write runs')


async def kept(
    t: Any,
    *names: str,
    also: Callable[[Pilot[None]], Awaitable[None]] | None = None,
) -> Stand:
    """What stands after keys that come during the write of a `:w`.

    `also` runs behind them, also during the write.
    """
    app = todo_app(t, t.source)
    async with app.run_test(size=(200, 24)) as pilot:
        await open_form(t, pilot)
        with SourceLock(t.source):
            await begin_write(t, pilot)
            await send(pilot, *timed(t.start + 1, names))
            if also:
                await also(pilot)
        await unchanged(pilot)
        return stand(app, t.source, t.start)


async def like(t: Any, names: Sequence[str]) -> tuple[Stand, Stand]:
    """What stands after keys during the write, and after it.

    After it, each key waits for the end of what the one before it started,
    such as another write.
    """
    t.source = three_steps(t)
    during = await kept(t, *names)
    t.source = three_steps(t)
    app = todo_app(t, t.source)
    async with app.run_test(size=(200, 24)) as pilot:
        await open_form(t, pilot)
        await send(pilot, *timed(t.start, WRITE))
        await unchanged(pilot)
        for key in timed(t.start + 1, names):
            await send(pilot, key)
            await unchanged(pilot)
        return during, stand(app, t.source, t.start)


def names_of(text: str) -> list[str]:
    """The name of the key for each character of `text`.

    A few characters stand for a key that types no character.
    """
    keys = {'~': 'escape', '<': 'backspace', '\t': 'tab', 'Q': 'ctrl+q'}
    keys['\x13'] = 'ctrl+s'
    keys['?'] = 'question_mark'
    return [keys.get(each, *keys_of(each)) for each in text]


async def take(pilot: Pilot[None], step: Any, time: float) -> None:
    """Give a key, a paste, a report of the focus, or a click on a widget."""
    events: list[Any]
    if isinstance(step, tuple):
        name, place = step
        x, y = pilot.app.screen.query(name)[place].region.offset
        events = [
            kind(None, x, y, 0, 0, 1, False, False, False)
            for kind in (MouseDown, MouseUp)
        ]
    else:
        reports: dict[str, Callable[[], Any]] = {
            'blur': AppBlur,
            'focus': AppFocus,
            'paste': lambda: Paste('pasted'),
        }
        events = [reports.get(step, lambda: key_at(time, step))()]
    for event in events:
        if not isinstance(event, Key):
            event.time = time
        pilot.app.post_message(event)
        await pilot.pause()
