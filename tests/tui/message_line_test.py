"""End-to-end tests of the lines that a key puts in the message row.

Each key has a time of its own, so no test waits for one.
"""

from typing import NamedTuple
from unittest import IsolatedAsyncioTestCase

from textual.geometry import Offset, Region

from battodo.lock import SourceLock
from battodo.tui.app import TodoApp
from battodo.tui.line_list import LineList
from tests.pinned_keys import quick_tick
from tests.sources import source_dir, write

from .apps import painted, todo_app
from .closes import after_real_keys, unchanged, written
from .form_fields import no_burst, rest
from .message_row_test import SIZES
from .outline_test import TASK, THREE
from .tick_test import press_at


class Case(NamedTuple):
    """The key that gives a line, and the key that takes the line away.

    `opens` are the keys before it, and `cursor` is a text of the page that
    stays in view. The line of a wait stays on a question, so `clears` is empty
    there.
    """

    opens: tuple[str, ...]
    cursor: str
    key: str
    line: str
    clears: str


CASES = {
    'the home page': Case(
        ('G',), 'Task 49', 'q', 'Press ctrl+q to quit, or type :q.', 'G'
    ),
    'every list': Case(('G',), 'Task 49', 'a', 'Every list shows.', 'G'),
    'a new read of the home page': Case(
        ('G',), 'Task 49', 'r', 'The source is read again.', 'G'
    ),
    'a new read of a list': Case(
        ('enter', 'G'), 'Task 49', 'r', 'The source is read again.', 'G'
    ),
    'a new read of a task': Case(
        ('j', 'enter', 'G'), 'Step 49', 'r', 'The source is read again.', 'G'
    ),
    'a new read of a history': Case(
        ('j', 'enter', 'i'), 'History', 'r', 'The source is read again.', 'G'
    ),
    'a line that names no task': Case(
        ('g',), 'A list', 'space', 'Put the cursor on a task first.', 'g'
    ),
    'a tick': Case(
        ('j', 'enter', 'G', 'r'),
        'Step 49',
        'space',
        'Wait 2 seconds without a key, then press space again.',
        'G',
    ),
    'a question': Case(
        ('j', 'enter', 'g', 'space'),
        'Press y to confirm, or n to go back.',
        'y',
        'Wait 1 second without a key, then press y again.',
        '',
    ),
    'a leave of a form': Case(
        ('j', 'enter', 'e', 'enter', 'a'),
        'Title',
        'escape',
        'press escape again to drop what you typed',
        'home',
    ),
    'a quit in a form': Case(
        ('j', 'enter', 'e', 'enter', 'a'),
        'Title',
        'ctrl+q',
        'a change is not saved: press ctrl+q again to quit without it',
        'end',
    ),
}


class MessageLineTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the lines of battodo.tui.fresh_screen.MessageRow."""

    maxDiff = None

    async def test_page_stays(t) -> None:
        quick_tick(t)
        # The Enter that starts an edit does it at once.
        no_burst(t)
        source = source_dir(t)
        write(
            source,
            'a-list',
            '- [ ] A task [P:99] [ID:ab12cd]',
            '  - [x] A ticked step [ID:st00ab]',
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
                        if case.key == 'escape':
                            await rest(pilot)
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

    async def test_next_key(t) -> None:
        # A page of lines keeps the line for a key without a list or a task.
        source, empty = source_dir(t), source_dir(t)
        write(source, 'a-list', TASK, '- [ ] Another task')
        write(empty, 'a-list')
        quit_line = CASES['the home page'].line
        read_line = CASES['a new read of a list'].line
        no_line = 'No list or task is under the cursor.'
        for label, lists, opens, key, line, expected in (
            ('the home page', source, (), 'q', quit_line, ''),
            ('a home page without a line', empty, (), 'o', no_line, no_line),
            ('a list', source, ('enter',), 'r', read_line, ''),
            (
                'a list without a line',
                empty,
                ('a', 'enter'),
                'enter',
                no_line,
                no_line,
            ),
            ('a task', source, ('j', 'enter'), 'r', read_line, ''),
            (
                'a task without a subtask',
                source,
                ('j', 'enter'),
                'E',
                (
                    'this task has no subtask to change: press e to change '
                    'the task itself'
                ),
                '',
            ),
            (
                'a task without an id',
                source,
                ('j', 'j', 'enter'),
                'i',
                'This task has no id, so the journal holds no history of it.',
                '',
            ),
            ('a history', source, ('j', 'enter', 'i'), 'r', read_line, ''),
            (
                'a help',
                source,
                ('?', ':', 'h'),
                'enter',
                'This page is the help. h goes back.',
                '',
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, lists)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*opens, key)
                    before = painted(app, '#message').strip()
                    await pilot.press('j')
                    ret = painted(app, '#message').strip()

                t.assertEqual((before, ret), (line, expected))

    async def test_space_out_of_view(t) -> None:
        quick_tick(t)
        # The line goes away at the `g`, and the text goes to its title.
        source = source_dir(t)
        text = ['      A line of the description'] * 10
        write(source, 'a-list', TASK, *text, *THREE)
        app = todo_app(t, source)
        start = after_real_keys()

        async with app.run_test(size=(60, 15)) as pilot:
            for time, key in ((0, 'j'), (3, 'enter'), (6, 'r')):
                await press_at(pilot, start + time, key)
            await press_at(pilot, start + 6.125, 'space')
            line = painted(app, '#message').strip()
            await press_at(pilot, start + 9, 'g')
            title, _ = content(app)
            await press_at(pilot, start + 12, 'space')
            ret, _ = content(app)
            count = len(written(source))

        t.assertEqual(line, CASES['a tick'].line)
        t.assertNotIn('[ ] One', title)
        t.assertIn('[ ] One', ret)
        t.assertEqual(count, 0)

    async def test_down_after_line(t) -> None:
        quick_tick(t)
        tick = CASES['a tick']
        # The line moved no text, so the next keys act as they do without it.
        text = ['      A line of the description'] * 10
        tall = THREE[0].replace('One', ' '.join(['x' * 47] * 12))
        for label, lines, keys, expected in (
            (
                'a long description',
                (*text, *THREE),
                ('g', 'j', 'space', 'space'),
                ['task/st01ab'],
            ),
            (
                'the first subtask is as tall as the page',
                (tall, *THREE[1:]),
                ('j', 'space', 'space'),
                ['task/st02ab'],
            ),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', TASK, *lines)
                app = todo_app(t, source)
                start = after_real_keys()

                async with app.run_test(size=(60, 15)) as pilot:
                    for time, key in ((0, 'j'), (3, 'enter'), (6, 'r')):
                        await press_at(pilot, start + time, key)
                    await press_at(pilot, start + 6.125, tick.key)
                    line = painted(app, '#message').strip()
                    for time, key in enumerate(keys, 3):
                        await press_at(pilot, start + time * 3, key)
                    ret = [task for _, task, *_ in written(source)]

                t.assertEqual(line, tick.line)
                t.assertEqual(ret, expected)

    async def test_write_end(t) -> None:
        quick_tick(t)
        no_burst(t)
        quit_line = CASES['the home page'].line
        every_line = CASES['every list'].line
        read_line = CASES['a new read of a list'].line
        home = ('j', 'enter', 'space', 'q')
        a_list = ('enter', 'enter', 'space', 'q')
        for label, keys, expected in (
            ('the key to quit', (*home, 'q'), quit_line),
            ('every list', (*home, 'a'), every_line),
            ('a new read of the home page', (*home, 'r'), read_line),
            ('a new read of a list', (*a_list, 'r'), read_line),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', TASK, *THREE)
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    with SourceLock(source):
                        await pilot.press(*keys)
                        before = painted(app, '#message').strip()
                        count = len(written(source))
                    await unchanged(pilot)
                    ret = painted(app, '#message').strip()
                    end = len(written(source))

                t.assertEqual((before, count), (expected, 0))
                t.assertEqual(end, 1)
                t.assertEqual(ret, expected)

    async def test_line_after_click(t) -> None:
        source = source_dir(t)
        write(source, 'a-list', TASK, *THREE)
        app = todo_app(t, source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('q')
            await pilot.click(LineList, offset=(5, 1))
            opened = len(app.screen_stack)
            await pilot.press('q')
            ret = painted(app, '#message').strip()

        t.assertEqual((opened, ret), (2, ''))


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
