"""The source, the waits, and the counts that the tests of a close share.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from asyncio import TimerHandle, get_running_loop, sleep, timeout
from collections.abc import Callable
from json import loads
from pathlib import Path
from time import monotonic
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.events import Key
from textual.pilot import Pilot

from battodo.tui.app import TodoApp
from battodo.tui.forms import FormScreen
from battodo.tui.outcome import Outcome
from battodo.tui.question_screen import QuestionScreen
from tests.cli.cli_runner import run_cli
from tests.environment import SOURCE_VAR
from tests.sources import source_dir, write

# Why a tick writes nothing after another writer changed its subtask.
CHANGED = (
    'its title, its list, a date or the count of open subtasks changed after '
    'the UI last read the task'
)
# Only a failure takes this time, in seconds.
_LIMIT = 10.0
# The modules whose callbacks end a sleep and a time limit of asyncio.
_SLEEPS = ('asyncio.futures', 'asyncio.timeouts')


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

    `settled` does not see a timer, such as the one that holds an Enter in a
    form. `tests/integration/timer_test.py` pins each delay of the program.

    Raises
    ------
    TimeoutError
        If a timer is still open at the limit.
    """
    end = monotonic() + _LIMIT
    busy = True
    # A timer that is due can still have to run, and can start a write or
    # another timer.
    while busy or _timers():
        timers = _timers()
        if timers and monotonic() > end:
            raise TimeoutError(f'still open after {_LIMIT} s: {timers}')
        busy = bool(timers)
        await settled(pilot)


def _timers() -> list[TimerHandle]:
    """Each open timer of the loop, but for the sleeps and the time limits.

    Textual sleeps by asyncio, so no timer of Textual counts.
    """
    loop: Any = get_running_loop()
    return [
        each
        for each in loop._scheduled
            if not each.cancelled()
            and each._callback.__module__ not in _SLEEPS
    ]  # fmt: skip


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


def question_source(t: IsolatedAsyncioTestCase) -> Path:
    """A source whose first task has one subtask, a ticked one.

    A `space` on the subtask asks whether to open it again. The journal holds
    one record, that of the tick.
    """
    source = source_dir(t)
    task = '- [ ] A [b]task[/b] [P:3] [ID:ab12cd]'
    step = '  - [ ] A step [ID:st01ab]'
    write(source, 'a-list', task, step, '  - [ ] Another step')
    run_cli(['task', 'st01ab', 'done'], {SOURCE_VAR: str(source)})
    ticked = step.replace('[ ]', '[x]')
    write(source, 'a-list', task, ticked, '- [ ] Another task')
    return source


def no_quiet_time(t: IsolatedAsyncioTestCase) -> None:
    """Take a `y`, or an Enter after a save, right after another key.

    A click on the save key of a form then counts as soon as the form shows.
    """
    t.enterContext(patch('battodo.tui.app.QUIET', 0.0))


def no_burst_time(t: IsolatedAsyncioTestCase) -> None:
    """Take a `space` right after another key: a test types at any speed."""
    t.enterContext(patch('battodo.tui.keys._BURST', 0.0))


def no_text_pause(t: IsolatedAsyncioTestCase) -> None:
    """Take a `space` soon after a letter, for the rest of a test."""
    t.enterContext(patch('battodo.tui.keys._TEXT_PAUSE', 0.0))


async def press_with_pause(pilot: Pilot[None], *keys: str) -> None:
    """Press `keys`, as if 3 seconds went by after each `l`.

    An `l` opens the page of a task, and the quick tick counts it as a text.
    """
    for key in keys:
        if key == 'l':
            pilot.app.post_message(key_at(monotonic() - 3, key))
            await pilot.pause()
        else:
            await pilot.press(key)


def exact_paint_time(t: IsolatedAsyncioTestCase, time: float) -> None:
    """Paint each page at `time`: a whole number of seconds sums exactly."""
    clock = patch('battodo.tui.fresh_screen.monotonic', autospec=True)
    t.enterContext(clock).return_value = time


def paint_after_write(t: IsolatedAsyncioTestCase, time: float) -> None:
    """Paint each page at 0.0, and at `time` after a write of a form.

    The clock moves right after the form follows the write, so no paint can
    come between the two.
    """
    patched = patch('battodo.tui.fresh_screen.monotonic', autospec=True)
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
    names = {'space': ' ', 'colon': ':', 'question_mark': '?'}
    character = names.get(name, name)
    key = Key(name, character if len(character) == 1 else None)
    key.time = time
    return key


def keys_of(text: str) -> list[str]:
    """The name of the key for each character of `text`."""
    keys = {' ': 'space', '\n': 'enter', ':': 'colon'}
    return [keys.get(each, each) for each in text]
