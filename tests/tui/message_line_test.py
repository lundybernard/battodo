"""End-to-end tests of the lines that a key puts in the message row.

Each key has a time of its own, so no test waits for one.
"""

from typing import NamedTuple
from unittest import IsolatedAsyncioTestCase

from textual.geometry import Offset, Region

from battodo.tui.app import TodoApp
from tests.sources import source_dir, write

from .apps import painted, todo_app
from .closes import after_real_keys
from .message_row_test import SIZES
from .tick_test import press_at


class Case(NamedTuple):
    """The key that gives a line, and the key that takes the line away.

    `opens` are the keys before it, and `cursor` is a text of the page that
    stays in view. A question keeps its line, so its `clears` is empty.
    """

    opens: tuple[str, ...]
    cursor: str
    key: str
    line: str
    clears: str


CASES = {
    'the home page': Case(
        ('G',), 'Task 49', 'q', 'Press ctrl+q to quit.', 'G'
    ),
    'a list': Case(
        ('enter', 'G'),
        'Task 49',
        'o',
        'Wait 1 second without a key, then press o again.',
        'r',
    ),
    'a task': Case(
        ('j', 'enter', 'G'),
        'Step 49',
        'e',
        'Wait 2 seconds without a key, then press e again.',
        'G',
    ),
    'a tick': Case(
        ('j', 'enter', 'G', 'r'),
        'Step 49',
        'space',
        'Wait 2 seconds without a key, then press space again.',
        'G',
    ),
    'a question': Case(
        ('j', 'enter', 'd'),
        'Press y to confirm, or n to go back.',
        'y',
        'Wait 1 second without a key, then press y again.',
        '',
    ),
    'a leave of a form': Case(
        ('j', 'enter', 'e', 'a'),
        'Title',
        'escape',
        'press escape again to drop what you typed',
        'end',
    ),
    'a quit in a form': Case(
        ('j', 'enter', 'e', 'a'),
        'Title',
        'ctrl+q',
        'a change is not saved: press ctrl+q again to quit without it',
        'end',
    ),
}


class MessageLineTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the lines of battodo.tui.page_screen.MessageRow."""

    maxDiff = None

    async def test_page_stays(t) -> None:
        source = source_dir(t)
        write(
            source,
            'a-list',
            '- [ ] A task [P:99] [ID:ab12cd]',
            *(f'  - [ ] Step {n} [ID:st{n}ab]' for n in range(10, 50)),
            *(
                f'- [ ] Task {n} [P:{98 - n}] [ID:ab12{n}]'
                for n in range(10, 50)
            ),
        )
        for name, case in CASES.items():
            for size in SIZES:
                with t.subTest(name, size=size):
                    app = todo_app(t, source, top='60')
                    time = after_real_keys()

                    async with app.run_test(size=size) as pilot:
                        for key in case.opens:
                            time += 3
                            await press_at(pilot, time, key)
                        before = content(app)
                        await press_at(pilot, time + 0.125, case.key)
                        during = content(app)
                        line = painted(app, '#message').strip()
                        if case.clears:
                            await press_at(pilot, time + 3, case.clears)
                        after = content(app)
                        last = painted(app, '#message').strip()

                    t.assertEqual(line, cut(case.line, size[0]))
                    t.assertEqual(last, '' if case.clears else line)
                    t.assertEqual((during, after), (before, before))
                    t.assertIn(case.cursor, before[0])


def content(app: TodoApp) -> tuple[str, list[tuple[Region, Offset]]]:
    """The painted rows above the message row, and where each widget stands."""
    strips = app.screen._compositor.render_strips()[:-1]
    places = [
        (widget.region, widget.scroll_offset)
        for widget in app.screen.query('*')
    ]
    return '\n'.join(strip.text for strip in strips), places


def cut(line: str, width: int) -> str:
    """The line on a screen of this width, less the two edges of the row."""
    room = width - 2
    return line if len(line) <= room else f'{line[: room - 1]}…'
