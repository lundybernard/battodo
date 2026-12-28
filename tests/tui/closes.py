"""The source, the waits, and the counts that the tests of a close share.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from asyncio import sleep, timeout
from collections.abc import Callable
from json import loads
from pathlib import Path
from time import monotonic
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.events import Key
from textual.pilot import Pilot

from battodo.tui.app import TodoApp
from battodo.tui.forms import FormScreen
from battodo.tui.outcome import Outcome
from battodo.tui.question_screen import QuestionScreen
from tests.sources import source_dir, write

# Only a failure takes this time, in seconds.
_LIMIT = 10.0


async def settled(pilot: Pilot[None]) -> None:
    """Wait for the end of each write, and for the screen after it.

    Raises
    ------
    TimeoutError
        If a write still runs at the limit.
    """
    end = monotonic() + _LIMIT
    # A key that still waits in the queue can start the write.
    await pilot.pause()
    busy = True
    # The pause after the end of a write shows it, or starts another write.
    while busy or _writes(pilot):
        if monotonic() > end:
            raise TimeoutError(f'a write still runs after {_LIMIT} s')
        busy = _writes(pilot)
        await sleep(0.0005)
        await pilot.pause()


def _writes(pilot: Pilot[None]) -> bool:
    """Whether a write of the application runs."""
    return any(not each.is_finished for each in pilot.app.workers)


async def unchanged(pilot: Pilot[None]) -> None:
    """Wait for what a key can still start, before a test of an absence.

    `settled` does not see a timer. The 0.1 s is longer than the one timer
    of the program: an Enter in a form waits 0.05 s.
    """
    await settled(pilot)
    await sleep(0.1)
    await settled(pilot)


async def until(holds: Callable[[], bool]) -> None:
    """Wait until `holds`, for a time that only a failure takes."""
    async with timeout(_LIMIT):
        while not holds():
            await sleep(0)


def written(source: Path) -> list[tuple[str, str, str, str]]:
    """The type, the task, and the writer of each record of a journal."""
    text = (source / '.journal' / 'log.jsonl').read_text(encoding='utf-8')
    records = [loads(line) for line in text.splitlines()]
    return [
        (
            record['type'],
            record['stream_id'],
            record['metadata']['actor'],
            record['metadata']['front_end'],
        )
        for record in records
    ]


def close_source(t: IsolatedAsyncioTestCase) -> Path:
    """A source with a task that has an id, and one that has none."""
    source = source_dir(t)
    write(
        source,
        'a-list',
        '- [ ] A [b]task[/b] [P:3] [ID:ab12cd]',
        '- [ ] A third task [P:2] [ID:ef56ab]',
        '- [ ] Another task',
    )
    return source


def no_quiet_time(t: IsolatedAsyncioTestCase) -> None:
    """Take a `y`, an `o` or an `e` right after another key, in a test."""
    t.enterContext(patch('battodo.tui.app._QUIET', 0.0))


def no_burst_time(t: IsolatedAsyncioTestCase) -> None:
    """Take a `space` right after another key: a test types at any speed."""
    t.enterContext(patch('battodo.tui.keys._BURST', 0.0))


def no_text_pause(t: IsolatedAsyncioTestCase) -> None:
    """Take a `space` or an `e` soon after a letter, for the rest of a test."""
    t.enterContext(patch('battodo.tui.keys._TEXT_PAUSE', 0.0))


def exact_paint_time(t: IsolatedAsyncioTestCase, time: float) -> None:
    """Paint each page at `time`: a whole number of seconds sums exactly."""
    clock = patch('battodo.tui.page_screen.monotonic', autospec=True)
    t.enterContext(clock).return_value = time


def paint_after_write(t: IsolatedAsyncioTestCase, time: float) -> None:
    """Paint each page at 0.0, and at `time` after a write of a form.

    The clock moves right after the form follows the write, so no paint can
    come between the two.
    """
    patched = patch('battodo.tui.page_screen.monotonic', autospec=True)
    clock = t.enterContext(patched)
    clock.return_value = 0.0
    follow = FormScreen.follow

    def follow_then_move(form: FormScreen, outcome: Outcome) -> None:
        follow(form, outcome)
        clock.return_value = time

    spy = patch.object(
        FormScreen, 'follow', autospec=True, side_effect=follow_then_move
    )
    t.enterContext(spy)


def questions(app: TodoApp) -> int:
    """The count of the questions that stand on the stack of screens."""
    return sum(isinstance(each, QuestionScreen) for each in app.screen_stack)


def ended(app: TodoApp) -> bool:
    """Whether the program is over."""
    return app.return_code is not None


def after_real_keys() -> float:
    """A time later than each key that a test presses, in whole seconds.

    A whole number plus an eighth of a second is exact as a float.
    """
    return round(monotonic()) + 60.0


def key_at(time: float, name: str) -> Key:
    """The press of a key at `time`, on the clock of `monotonic`."""
    character = ' ' if name == 'space' else name
    key = Key(name, character if len(character) == 1 else None)
    key.time = time
    return key
