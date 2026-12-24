"""End-to-end tests of the screens: keys in, text out, demo lists below."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import MagicMock, patch

from textual.events import Key
from textual.widgets import DataTable, Input, Static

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

    async def test_markup_in_a_row(t) -> None:
        for path in t.source.glob('*.md'):
            path.unlink()
        # A field ends at its first closing bracket, so a due value holds
        # no tag. An emoji code is the markup that it can hold.
        (t.source / '[word].md').write_text(
            '## Open\n\n- [ ] Read [word] and [/] now [DUE::x:]\n'
        )

        async with t.app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            row = t.app.screen.query_one(DataTable).render_line(1).text

        t.assertEqual(
            ' '.join(row.split()), '[word] 1.0 :x: Read [word] and [/] now'
        )

    async def test_refusal(t) -> None:
        async with t.app.run_test(size=SIZE) as pilot:
            for path in t.source.glob('*.md'):
                path.unlink()

            await pilot.press('r')

            t.assertIn('no todo lists', t.app.screen.sub_title or '')


class RankingTableTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.app.RankingTable."""

    def setUp(t) -> None:
        t.app, t.source = start_app(t)

    async def test_movement_keys(t) -> None:
        moves = (
            ('j moves down', ('j', 'j'), 2),
            ('k moves up', ('k',), 1),
            ('G moves to the last task', ('G',), len(SHORT_VIEW) - 1),
            ('g moves to the first task', ('g',), 0),
            ('the arrow keys still move', ('down', 'down', 'up'), 1),
        )

        async with t.app.run_test(size=SIZE) as pilot:
            table = t.app.screen.query_one(DataTable)
            for label, keys, row in moves:
                with t.subTest(label):
                    await pilot.press(*keys)
                    t.assertEqual(table.cursor_row, row)

    async def test_footer(t) -> None:
        async with t.app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            parts = list(t.app.screen.query('FooterKey, FooterLabel'))
            texts = [str(part.render()).strip() for part in parts]
            right = max(part.region.right for part in parts)

        t.assertEqual(
            ' '.join(texts),
            'j k g G Move a Add d Done or scratch v Short or full '
            'r Refresh q Quit',
        )
        t.assertLessEqual(right, 80)

    async def test_letters_in_an_input(t) -> None:
        async with t.app.run_test(size=SIZE) as pilot:
            table = t.app.screen.query_one(DataTable)
            await pilot.press('down')
            for label, key, count in (('add', 'a', 7), ('close', 'd', 1)):
                with t.subTest(label):
                    await pilot.press(key)
                    await pilot.pause()
                    inputs = list(t.app.screen.query(Input))
                    for each in inputs:
                        each.focus()
                        await pilot.press('j', 'k', 'g', 'G')
                    values = [each.value for each in inputs]
                    await pilot.press('escape')
                    await pilot.pause()

                    t.assertEqual(values, ['jkgG'] * count)
                    t.assertEqual(table.cursor_row, 1)


class AddFormTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.forms.AddForm."""

    def setUp(t) -> None:
        t.app, t.source = start_app(t)
        t.work = t.source / 'work.md'

    async def test_add(t) -> None:
        async with t.app.run_test(size=SIZE) as pilot:
            await pilot.press('a', *'Buy a quiet fan', 'tab', *'2026-08-05')
            await pilot.press('enter')
            await pilot.pause()

            line = t.work.read_text().splitlines()[-1]
            status, titles = shown(t.app, '#status'), rows(t.app)

        t.assertRegex(
            line,
            r'^- \[ \] Buy a quiet fan \[DUE:2026-08-05\] '
            r'\[ADDED:2026-08-05\] \[ID:\w{6}\]$',
        )
        t.assertEqual(status, line)
        t.assertIn(('work', 'TODAY', 'Buy a quiet fan'), titles)

    async def test_layout(t) -> None:
        async with t.app.run_test(size=(80, 24)) as pilot:
            await pilot.press('a')
            await pilot.pause()
            dialog = t.app.screen.query_one('#dialog').region

        t.assertEqual((dialog.x, dialog.width), (5, 70))

    async def test_every_field(t) -> None:
        async with t.app.run_test(size=SIZE) as pilot:
            await pilot.press('a', *'A title', 'tab', *'2026-08-05')
            for value in ('7d', '3', '2', 'one,two', 'A description'):
                await pilot.press('tab', *value)
            await pilot.click('#save')
            await pilot.pause()
            lines = t.work.read_text().splitlines()[-2:]

        t.assertRegex(
            lines[0],
            r'^- \[ \] A title \[P:3\] \[LOE:2\] \[DUE:2026-08-05\] '
            r'\[REPEAT:7d\] \[TAGS:one,two\]',
        )
        t.assertEqual(lines[1].strip(), 'A description')

    async def test_list(t) -> None:
        async with t.app.run_test(size=SIZE) as pilot:
            with t.subTest('the list of the task at the cursor'):
                await pilot.press(*['down'] * 5, 'a', *'Sweep', 'enter')
                await pilot.pause()
                t.assertIn('Sweep', (t.source / 'chores.md').read_text())

            with t.subTest('another list, chosen in the form'):
                await pilot.press('a', *'Take notes', 'shift+tab')
                await pilot.press('enter', 'down', 'enter')
                await pilot.click('#save')
                await pilot.pause()
                t.assertIn('Take notes', (t.source / 'study.md').read_text())

    async def test_refusal(t) -> None:
        before = t.work.read_text()

        async with t.app.run_test(size=SIZE) as pilot:
            with t.subTest('the form stays open and shows the reason'):
                await pilot.press('a', *'Call', 'tab', *'soon', 'enter')
                await pilot.pause()
                t.assertEqual(
                    shown(t.app, '#refusal'),
                    "DUE must be an ISO date, not 'soon'",
                )
                t.assertEqual(t.work.read_text(), before)

            with t.subTest('a corrected input saves'):
                await pilot.press(*['backspace'] * 4, *'2026-08-06', 'enter')
                await pilot.pause()
                t.assertIn('Call [DUE:2026-08-06]', t.work.read_text())

    async def test_refusal_as_text(t) -> None:
        async with t.app.run_test(size=SIZE) as pilot:
            await pilot.press('a', *'Call', 'tab', *'[/]', 'enter')
            await pilot.pause()
            refusal = shown(t.app, '#refusal')

        t.assertEqual(refusal, "DUE must be an ISO date, not '[/]'")

    async def test_list_name_as_text(t) -> None:
        for path in t.source.glob('*.md'):
            path.unlink()
        (t.source / '[word].md').write_text('## Open\n')

        async with t.app.run_test(size=SIZE) as pilot:
            await pilot.press('a')
            await pilot.pause()
            name = shown(t.app, 'SelectCurrent #label')

        t.assertEqual(name, '[word]')

    async def test_enter_twice(t) -> None:
        async with t.app.run_test(size=SIZE) as pilot:
            await pilot.press('a', *'Only once')
            queue(t.app, 'enter', 'enter')
            await pilot.pause(0.2)
            running = t.app.is_running

        t.assertTrue(running)
        t.assertEqual(t.work.read_text().count('Only once'), 1)

    async def test_list_gone(t) -> None:
        async with t.app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            t.work.rename(t.source / 'home.md')
            await pilot.press('a')
            await pilot.pause()
            name = shown(t.app, 'SelectCurrent #label')

        t.assertEqual(name, 'chores')

    async def test_cancel(t) -> None:
        before = t.work.read_text()

        async with t.app.run_test(size=SIZE) as pilot:
            await pilot.press('a', *'Nothing', 'escape')
            await pilot.pause()

            t.assertEqual(rows(t.app), SHORT_VIEW)
        t.assertEqual(t.work.read_text(), before)

    async def test_no_list(t) -> None:
        for path in t.source.glob('*.md'):
            path.unlink()

        async with t.app.run_test(size=SIZE) as pilot:
            await pilot.press('a')
            await pilot.pause()

            t.assertEqual(shown(t.app, '#status'), 'There is no list.')


class CloseFormTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.forms.CloseForm."""

    def setUp(t) -> None:
        t.app, t.source = start_app(t)
        t.work = t.source / 'work.md'
        t.log = t.source / 'completed.md'

    async def test_done(t) -> None:
        async with t.app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            await pilot.press('d')
            await pilot.pause()
            asked = shown(t.app, '#task-title')
            await pilot.press('enter')
            await pilot.pause()
            status, view = shown(t.app, '#status'), rows(t.app)

        record = (
            '2026-08-05 | work | DONE | Send the invoice [P:5] [LOE:1] '
            '[DUE:2026-08-04]'
        )
        t.assertEqual(asked, 'Send the invoice')
        t.assertEqual(status, record)
        t.assertIn(record, t.log.read_text())
        t.assertNotIn(SHORT_VIEW[0], view)

    async def test_scratch(t) -> None:
        async with t.app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            await pilot.press('d', 'shift+tab', *'Paid in cash')
            await pilot.click('#scratch')
            await pilot.pause()

        t.assertIn(
            '| SCRATCHED | Send the invoice [P:5] [LOE:1] [DUE:2026-08-04] '
            '[attrs:{"note": "Paid in cash"}]',
            t.log.read_text(),
        )

    async def test_stale_task(t) -> None:
        chores = t.source / 'chores.md'

        async with t.app.run_test(size=SIZE) as pilot:
            await pilot.press(*['down'] * 6, 'd')
            await pilot.pause()
            asked = shown(t.app, '#task-title')
            # Another writer closes the task, which sets its next date.
            text = chores.read_text().replace(
                '[DUE:2026-08-05] [REPEAT:7d]', '[DUE:2026-08-12] [REPEAT:7d]'
            )
            chores.write_text(text)
            await pilot.press('enter')
            await pilot.pause()
            refusal = shown(t.app, '#refusal')

        t.assertEqual(asked, 'Water the plants')
        t.assertEqual(
            refusal, "'Water the plants' changed since this page was read"
        )
        t.assertEqual(chores.read_text(), text)
        t.assertFalse(t.log.exists())

    async def test_cursor(t) -> None:
        async with t.app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            queue(t.app, 'down', 'd')
            await pilot.pause(0.2)
            asked = shown(t.app, '#task-title')

        t.assertEqual(asked, 'Review the budget')

    async def test_cancel(t) -> None:
        async with t.app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            await pilot.press('d', 'escape')
            await pilot.pause()

            t.assertEqual(rows(t.app), SHORT_VIEW)
        t.assertFalse(t.log.exists())

    async def test_title_as_text(t) -> None:
        title = "[@click=app.simulate_key('x')]Press[/] [word][/]"
        write_title(t.source, title)

        async with t.app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            await pilot.press('d')
            await pilot.pause()
            asked = shown(t.app, '#task-title')
            await pilot.press('enter')
            await pilot.pause()
            status = shown(t.app, '#status')

        t.assertEqual(asked, title)
        t.assertEqual(status, f'2026-08-05 | work | DONE | {title}')

    async def test_no_task(t) -> None:
        for path in t.source.glob('*.md'):
            path.write_text('## Open\n')

        async with t.app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            await pilot.press('d')
            await pilot.pause()

            t.assertEqual(shown(t.app, '#page'), 'No open task.')
            t.assertEqual(
                shown(t.app, '#status'), 'There is no task to close.'
            )


@patch('battodo.tui.app.REFRESH_SECONDS', 0.05)
class RefreshTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the timer of battodo.tui.app.RankedScreen."""

    def setUp(t) -> None:
        t.app, t.source = start_app(t)
        t.work = t.source / 'work.md'

    def write_urgent(t) -> None:
        """Add a task at the head of the view, as another writer does."""
        text = t.work.read_text()
        urgent = '- [ ] Call back [P:5] [DUE:2026-08-04] [ADDED:2026-07-01]'
        t.work.write_text(
            text.replace('## Open\n\n', f'## Open\n\n{urgent}\n')
        )

    async def test_view(t) -> None:
        async with t.app.run_test(size=SIZE) as pilot:
            await pilot.press('down', 'down')
            await pilot.pause()
            t.write_urgent()
            await pilot.pause(0.5)
            first, page = rows(t.app)[0], shown(t.app, '#page')

        with t.subTest('the new task shows'):
            t.assertEqual(first, ('work', 'OVERDUE', 'Call back'))
        with t.subTest('the cursor stays on its task'):
            t.assertEqual(page.partition('\n')[0], 'Prepare the workshop')

    async def test_page(t) -> None:
        async with t.app.run_test(size=SIZE) as pilot:
            await pilot.press('down', 'down')
            await pilot.pause()
            text = t.work.read_text()
            t.work.write_text(text.replace('Two hours', 'Three hours'))
            await pilot.pause(0.5)
            page = shown(t.app, '#page')

        t.assertIn('Three hours, for about ten people.', page)

    @patch.object(
        DataTable, 'clear', autospec=True, side_effect=DataTable.clear
    )
    async def test_no_change(t, clear: MagicMock) -> None:
        async with t.app.run_test(size=SIZE) as pilot:
            await pilot.pause(0.5)

        clear.assert_called_once()

    async def test_open_form(t) -> None:
        async with t.app.run_test(size=SIZE) as pilot:
            await pilot.press('a', *'Half a ti')
            t.write_urgent()
            await pilot.pause(0.5)
            await pilot.press(*'tle')
            text = t.app.screen.query_one('#title', Input).value
            await pilot.press('escape')
            await pilot.pause()
            first = rows(t.app)[0]

        t.assertEqual(text, 'Half a title')
        t.assertEqual(first, ('work', 'OVERDUE', 'Call back'))
