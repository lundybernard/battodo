"""End-to-end tests of the screens: keys in, text out, demo lists below."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import MagicMock, patch

from textual.events import Key
from textual.widgets import DataTable, Static

from battodo.tui.app import TodoApp
from battodo.tui.demo import DemoLists
from tests.integration.session_test import NOW, start_session

SIZE = (120, 40)

SHORT_VIEW = [
    ('work', 'OVERDUE', 'Send the invoice'),
    ('work', '2026-08-06', 'Review the budget'),
    ('work', '2026-08-12', 'Prepare the workshop (+2)'),
    ('work', '', 'Plan the team lunch'),
    ('work', '', 'Answer the survey'),
    ('chores', 'TODAY', 'Buy groceries (+2)'),
    ('chores', 'TODAY', 'Water the plants'),
    ('chores', '', 'Repair the lamp'),
    ('study', '2026-08-06', 'Practice ten new words'),
    ('study', '2026-08-12', 'Read chapter four'),
]
WORKSHOP_PAGE = """Prepare the workshop

list      work
due       2026-08-12
effort    5
tags      talk
added     2026-07-29
rank      4.9
priority  4.0
id        dw02aa

Two hours, for about ten people.
The room has a projector.

[x] Book the room
[ ] Write the outline  2026-08-06
[ ] Print the handouts"""


def start_app(case: TestCase) -> tuple[TodoApp, Path]:
    """The app on new demo lists, and the directory that holds them."""
    home = case.enterContext(TemporaryDirectory())
    source = Path(home) / 'demo'
    session = start_session(case, source)
    DemoLists(source, NOW.date()).write()
    return TodoApp(session), source


def rows(app: TodoApp) -> list[tuple[str, str, str]]:
    """The list, the due label and the title of each row on the screen."""
    table = app.screen.query_one(DataTable)
    cells = [table.get_row_at(row) for row in range(table.row_count)]
    return [(str(name), str(due), str(title)) for name, _, due, title in cells]


def shown(app: TodoApp, selector: str) -> str:
    """The text that one part of the screen shows."""
    return str(app.screen.query_one(selector, Static).render())


def write_title(source: Path, title: str) -> None:
    """Make a task with `title` the only task of the first list."""
    (source / 'work.md').write_text(f'## Open\n\n- [ ] {title}\n')


def queue(app: TodoApp, *keys: str) -> None:
    """Send keys with no pause between them, as a fast typist does."""
    for key in keys:
        app.post_message(Key(key, key if len(key) == 1 else None))


def titles(app: TodoApp) -> tuple[str, str]:
    """The title of the first task: in the table, then on its page."""
    return rows(app)[0][2], shown(app, '#page').partition('\n')[0]


class TodoAppTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.app.TodoApp."""

    def setUp(t) -> None:
        t.app, t.source = start_app(t)

    async def test_view(t) -> None:
        async with t.app.run_test(size=SIZE) as pilot:
            with t.subTest('the short view opens first'):
                t.assertEqual(rows(t.app), SHORT_VIEW)
                t.assertEqual(t.app.screen.sub_title, '2 more: press v')

            with t.subTest('a key shows every task'):
                await pilot.press('v')
                t.assertEqual(len(rows(t.app)), 12)
                t.assertEqual(t.app.screen.sub_title, 'every task')

            with t.subTest('the same key returns to the short view'):
                await pilot.press('v')
                t.assertEqual(rows(t.app), SHORT_VIEW)

    async def test_page(t) -> None:
        async with t.app.run_test(size=SIZE) as pilot:
            with t.subTest('the first task'):
                await pilot.pause()
                title = shown(t.app, '#page').partition('\n')[0]
                t.assertEqual(title, 'Send the invoice')

            with t.subTest('the task that the arrow keys reach'):
                await pilot.press('down', 'down')
                await pilot.pause()
                t.assertEqual(shown(t.app, '#page'), WORKSHOP_PAGE)

            with t.subTest('the task that a click reaches'):
                await pilot.click(DataTable, offset=(30, 6))
                await pilot.pause()
                title = shown(t.app, '#page').partition('\n')[0]
                t.assertEqual(title, 'Buy groceries')

    async def test_layout(t) -> None:
        async with t.app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            table = t.app.screen.query_one('#ranking').region
            task = t.app.screen.query_one('#task').region

        t.assertEqual((table.x, table.width), (0, 48))
        t.assertEqual((task.x, task.width), (48, 32))

    async def test_short_view_of_every_task(t) -> None:
        write_title(t.source, 'The only task')
        for name in ('chores.md', 'study.md'):
            (t.source / name).unlink()

        async with t.app.run_test(size=SIZE):
            t.assertEqual(t.app.screen.sub_title, 'short view')

    async def test_markdown_in_a_description(t) -> None:
        text = '*word* [link](https://example.org)'
        write_title(t.source, f'A title\n      {text}')

        async with t.app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            page = shown(t.app, '#page')

        t.assertEqual(page.splitlines()[-1], text)

    async def test_closing_tag_in_a_title(t) -> None:
        title = 'Read this[/] and [/that]'
        write_title(t.source, title)

        async with t.app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            running, texts = t.app.is_running, titles(t.app)

        t.assertTrue(running)
        t.assertEqual(texts, (title, title))

    @patch.object(TodoApp, 'action_simulate_key', autospec=True)
    async def test_action_link_in_a_title(t, press: MagicMock) -> None:
        title = "[@click=app.simulate_key('x')]Press here[/]"
        write_title(t.source, title)

        async with t.app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            await pilot.click('#page', offset=(3, 0))
            await pilot.click('#ranking', offset=(35, 1))
            await pilot.pause()
            texts = titles(t.app)

        press.assert_not_called()
        t.assertEqual(texts, (title, title))

    async def test_word_in_brackets_in_a_title(t) -> None:
        title = 'Read [word] and [bold]this[/bold]'
        write_title(t.source, title)

        async with t.app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            texts = titles(t.app)

        t.assertEqual(texts, (title, title))

    async def test_refusal(t) -> None:
        async with t.app.run_test(size=SIZE) as pilot:
            for path in t.source.glob('*.md'):
                path.unlink()

            await pilot.press('r')

            t.assertIn('no todo lists', t.app.screen.sub_title or '')
