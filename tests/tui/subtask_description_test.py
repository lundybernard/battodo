"""Tests of the description of a subtask on the task screen."""

from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import Mock, patch

from textual.content import Content

from battodo.tui.app import TodoApp
from battodo.tui.task_text import Entry, SubtaskRow
from tests.pinned_keys import quick_tick
from tests.sources import source_dir, write

from .apps import painted, todo_app
from .closes import no_burst_time, no_quiet_time, settled
from .form_fields import fill, send
from .outline_test import TASK, under_cursor
from .task_test import scroll

LINES = (
    '  - [ ] One [ID:st01ab]',
    '        The first line of a text that is wider than the screen',
    '        A second line',
    '  - [x] Two [ID:st02ab]',
    '        A text of a ticked one',
    '  - [ ] Three [ID:st03ab]',
    '    - [ ] Part [ID:st04ab]',
    '          A text of a part',
    '  - [ ] Four [ID:st05ab]',
)


class SubtaskRowTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.task_text.SubtaskRow."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        no_burst_time(t)

    async def test_place(t) -> None:
        write(t.source, 'a-list', TASK, *LINES)
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 30)) as pilot:
            await pilot.press('j', 'enter')
            ret = subtasks(app)

        t.assertEqual(
            ret,
            [
                '[ ] One',
                '    The first line of a text that is',
                '    wider than the screen',
                '    A second line',
                '[x] Two',
                '    A text of a ticked one',
                '[ ] Three',
                '  [ ] Part',
                '      A text of a part',
                '[ ] Four',
            ],
        )

    async def test_plain_text(t) -> None:
        write(
            t.source,
            'a-list',
            TASK,
            '  - [ ] One [ID:st01ab]',
            '        [ ] not a subtask',
            '        a \x07 and a \u202e',
            '        [red]a colour[/red] ][',
            '  - [ ] Two [ID:st02ab]',
        )
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter')
            ret = subtasks(app)

        t.assertEqual(
            ret,
            [
                '[ ] One',
                '    [ ] not a subtask',
                '    a \ufffd and a \ufffd',
                '    [red]a colour[/red] ][',
                '[ ] Two',
            ],
        )

    async def test_new_subtask(t) -> None:
        write(t.source, 'a-list', TASK, '  - [ ] One [ID:st01ab]')
        no_quiet_time(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter', 'o')
            await fill(pilot, 'New', *[''] * 4, 'text')
            await send(pilot)
            ret = subtasks(app)

        t.assertEqual(ret, ['[ ] One', '[ ] New', '    text'])

    async def test_read_again(t) -> None:
        one, two = '  - [ ] One [ID:st01ab]', '  - [ ] Two [ID:st02ab]'
        turns = (
            ((one, two), ['[ ] One', '[ ] Two']),
            ((one, '        A', two), ['[ ] One', '    A', '[ ] Two']),
            ((one, '        B', two), ['[ ] One', '    B', '[ ] Two']),
            ((two, '        B'), ['[ ] Two', '    B']),
            ((one, two, '        C'), ['[ ] One', '[ ] Two', '    C']),
            ((one,), ['[ ] One']),
        )
        write(t.source, 'a-list', TASK)
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter')
            for lines, _ in turns:
                write(t.source, 'a-list', TASK, *lines)
                await pilot.press('r')
                ret.append(subtasks(app))

        t.assertEqual(ret, [expected for _, expected in turns])

    async def test_cursor(t) -> None:
        write(t.source, 'a-list', TASK, *LINES)
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=(40, 30)) as pilot:
            await pilot.press('j', 'enter')
            ret.append(under_cursor(app))
            for key in ('j', 'down', 'j', 'k', 'up', 'G', 'g'):
                await pilot.press(key)
                ret.append(under_cursor(app))

        t.assertEqual(
            ret,
            [
                ('[ ] One', 'painted'),
                ('[x] Two', 'painted'),
                ('[ ] Three', 'painted'),
                ('[ ] Part', 'painted'),
                ('[ ] Three', 'painted'),
                ('[x] Two', 'painted'),
                ('[ ] Four', 'painted'),
                ('[ ] One', 'painted'),
            ],
        )

    async def test_long(t) -> None:
        text = [f'        Line {n}' for n in range(40)]
        write(
            t.source,
            'a-list',
            TASK,
            '  - [ ] One [ID:st01ab]',
            *text,
            '  - [ ] Two [ID:st02ab]',
            *text,
        )
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=(80, 25)) as pilot:
            await pilot.press('j', 'enter')
            for key in ('j', 'j', 'k', 'k'):
                await pilot.press(key)
                ret.append((*under_cursor(app), scroll(app)))

        t.assertEqual(
            ret,
            [
                ('[ ] Two', 'painted', 29),
                # Past the last subtask, `j` scrolls to its description.
                ('[ ] Two', 'painted', 30),
                ('[ ] One', 'painted', 9),
                ('[ ] One', 'painted', 8),
            ],
        )

    async def test_tick(t) -> None:
        quick_tick(t)
        write(t.source, 'a-list', TASK, *LINES)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 30)) as pilot:
            await pilot.press('j', 'enter', *'jjjj', 'space')
            await settled(pilot)
            ret = [line for line in subtasks(app) if '] ' in line]

        t.assertEqual(
            ret,
            ['[ ] One', '[x] Two', '[ ] Three', '  [ ] Part', '[x] Four'],
        )

    async def test_click(t) -> None:
        write(t.source, 'a-list', TASK, *LINES)
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 30)) as pilot:
            await pilot.press('j', 'enter')
            # The description of `Two`.
            text = app.screen.query('#task > Static')[4]
            await pilot.click(text, offset=(8, 0))
            ret = under_cursor(app)

        t.assertEqual(ret, ('[ ] One', 'painted'))


class ShowTests(TestCase):
    """Unit tests for battodo.tui.task_text.SubtaskRow.show."""

    @patch('battodo.tui.task_text.marked_line', autospec=True)
    def test_show(t, marked_line: Mock) -> None:
        marked_line.return_value = Content('a marked line')
        row = SubtaskRow()
        line = Mock(spec=['entry', 'description'])
        line.entry = Entry('  [ ] ', 'a subtask')
        for name, text, is_shown in (
            ('a description', 'a [red]description', True),
            ('no description', '', False),
        ):
            with t.subTest(name):
                marked_line.reset_mock()
                line.description = text
                row.description.display = not is_shown

                row.show(line)

                t.assertEqual(row.content, Content('a marked line'))
                marked_line.assert_called_once_with(line.entry)
                t.assertEqual(row.description.visual, Content(text))
                t.assertIs(row.description.display, is_shown)
                # The description starts in the column of the subtask text.
                t.assertEqual(row.description.styles.padding, (0, 0, 0, 6))


def subtasks(app: TodoApp) -> list[str]:
    """Each line below the title `Subtasks`, as the screen shows it."""
    lines = [line[1:].rstrip() for line in painted(app, '#task').splitlines()]
    below = lines[lines.index('Subtasks') + 1 :]
    return [line for line in below if line]
