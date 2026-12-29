"""End-to-end tests of the question before the tick of a last subtask.

Each test shows the question by itself, so the size of the screen can be one
that has no room for the page below it.
"""

from dataclasses import replace
from unittest import IsolatedAsyncioTestCase

from textual._wait import wait_for_idle
from textual.pilot import Pilot

from battodo.lib import LastSubtaskError
from battodo.tui.closing import Closing
from battodo.tui.question_page import QuestionPage
from battodo.tui.question_screen import QuestionScreen
from tests.sources import source_dir

from .apps import footer, shown, styles, todo_app, use_wait
from .closes import unchanged

LAST = LastSubtaskError(
    'A [b]task[/b]', 'ab12cd', repeats=False, subtask_count=1
)
CLOSING = Closing('a-list', 'st01ab', 'A [b]step[/b]', False, last=LAST)
HEADING = (
    'This is the last open subtask. Tick it and complete the parent task?'
)
FIELDS = """\
Parent       A [b]task[/b]
Parent ID    ab12cd
List         a-list
ID           st01ab
Title        A [b]step[/b]
Due          -
Subtasks     0 open
Recorded as  agent
             The name is a label that the writing program supplied.
             It does not prove who wrote the record."""


class QuestionScreenTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.question_screen.QuestionScreen."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)

    async def test_question(t) -> None:
        for leave in ('n', 'escape'):
            with t.subTest(leave):
                app = todo_app(t, t.source)

                async with app.run_test(size=(120, 24)) as pilot:
                    await ask(pilot)
                    ret = shown(app, '#question')
                    keys = shown(app, '#keys')
                    in_footer = await footer(pilot)
                    title = styles(app.screen.query_one('#question'), 0)
                    marks = styles(app.screen.query_one('#question'), 2)
                    await pilot.press(leave)
                    await unchanged(pilot)
                    depth = len(app.screen_stack)

                t.assertEqual(ret, f'{HEADING}\n{FIELDS}')
                t.assertEqual(keys, 'Press y to confirm, or n to go back.')
                t.assertEqual(
                    in_footer, ['j Down', 'k Up', 'g First', 'G Last', 'n No']
                )
                t.assertEqual(title, ['bold underline'])
                t.assertEqual(marks, ['dim', ''])
                t.assertEqual(depth, 1)

    async def test_long_title(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(60, 16)) as pilot:
            await ask(pilot, 'word ' * 100 + 'end')
            first = app.screen.query_one('#question').region.y
            keys = shown(app, '#keys')
            await pilot.press('G')
            last = app.screen.query_one('#question').region.y

        t.assertLess(last, first)
        t.assertEqual(keys, 'Press y to confirm, or n to go back.')

    async def test_wrapped_lines(t) -> None:
        # A line that starts with these words reads as another list and id.
        title = 'Move the boxes List other-list ID ef56ab ' * 5 + 'end'
        for size in ((80, 24), (40, 10)):
            with t.subTest(size=size):
                app = todo_app(t, t.source)

                async with app.run_test(size=size) as pilot:
                    await ask(pilot, title)
                    lines = shown(app, '#question').splitlines()

                fields = lines[lines.index('Parent       A [b]task[/b]') :]
                marks = [line[:13].strip() for line in fields]
                text = ' '.join(line[13:] for line in fields)
                t.assertEqual(
                    [mark for mark in marks if mark],
                    [
                        'Parent',
                        'Parent ID',
                        'List',
                        'ID',
                        'Title',
                        'Due',
                        'Subtasks',
                        'Recorded as',
                    ],
                )
                t.assertGreater(marks.index('Due'), 6)
                t.assertIn(f'st01ab {title} - 0 open agent The name', text)

    async def test_narrow_screen(t) -> None:
        with t.subTest('a screen as wide as a label'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(12, 8)) as pilot:
                await ask(pilot)
                words = shown(app, '#question').split()
                ret = words[words.index('Title') :][:8]

            # Two cells stay for the text, beside the label.
            t.assertEqual(
                ret, ['Title', 'A', '[b', ']s', 'te', 'p[', '/b', ']']
            )

        with t.subTest('one cell for the text'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(5, 8)) as pilot:
                await ask(pilot)
                text = app.screen.query_one('#question')
                width, height = text.size
                end = text.render_line(height - 1).text

            # The last line holds the end of the last sentence.
            t.assertEqual((width, end), (1, '.'))

        for label, start, width in (
            ('a resize', 120, 1),
            ('a resize', 120, 4),
            ('a start', 1, 1),
            ('a start', 4, 4),
        ):
            with t.subTest(label, width=width):
                app = todo_app(t, t.source)
                if width == 4:
                    # The page below repeats its layout without an end.
                    use_wait(t, wait_for_idle)

                async with app.run_test(size=(start, 8)) as pilot:
                    await ask(pilot)
                    await pilot.resize_terminal(width, 8)
                    await pilot.resize_terminal(120, 24)
                    question = shown(app, '#question')

                t.assertEqual(question, f'{HEADING}\n{FIELDS}')

    async def test_copy(t) -> None:
        hidden = '\u200b\u2060\U000e0041\U00013430🏽'
        app = todo_app(t, t.source)

        async with app.run_test(size=(120, 24)) as pilot:
            await ask(pilot, f'a\x1b[2Jb \u202e[@click=quit]c[/]{hidden}')
            app.screen.query_one('#question').text_select_all()
            await pilot.press('ctrl+c')
            await unchanged(pilot)
            ret = app.clipboard.splitlines()
            code = app.return_code

        shown_title = 'a\ufffd[2Jb \ufffd[@click=quit]c[/]' + '\ufffd' * 5
        t.assertIn(f'Title        {shown_title}', ret)
        t.assertIsNone(code)


async def ask(pilot: Pilot[None], title: str = CLOSING.title) -> None:
    """Show the question before the tick of a subtask with this title."""
    page = QuestionPage(replace(CLOSING, title=title), 'agent')
    pilot.app.push_screen(QuestionScreen(page))
    await pilot.pause()
