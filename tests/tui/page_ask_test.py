"""End-to-end tests of what a page of lines can ask the program to write.

No key of these pages asks for a close, a tick or an edit. A test sends the
message that such a key would send.
"""

from unittest import IsolatedAsyncioTestCase

from battodo.tui.app import TodoApp
from battodo.tui.models import TaskKey
from battodo.tui.page_screen import PageScreen
from battodo.tui.task_page import TaskPage
from tests.sources import source_dir, write

from .apps import todo_app
from .closes import no_quiet_time, questions, settled, unchanged, written
from .form_fields import forms
from .lines import cursor_title

STEPS = ('  - [ ] A step [ID:st01ab]', '  - [ ] Another step [ID:st02ab]')
# The keys put the cursor on the first task.
PAGES = (('the home page', 1, 'j'), ('the page of a list', 2, 'enter'))


class PageAskTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the messages of battodo.tui.page_screen."""

    def setUp(t) -> None:
        no_quiet_time(t)
        t.source = source_dir(t)

    def open_app(t, *steps: str) -> TodoApp:
        """The application on a list with two tasks: `steps` below the first."""
        write(
            t.source,
            'a-list',
            '- [ ] A task [P:3] [ID:ab12cd]',
            *steps,
            '- [ ] Another task [P:2] [ID:cd34ef]',
        )
        (t.source / '.journal' / 'log.jsonl').write_text('')
        return todo_app(t, t.source)

    async def test_close(t) -> None:
        for label, depth, key in PAGES:
            with t.subTest(label):
                app = t.open_app(*STEPS)

                async with app.run_test() as pilot:
                    await pilot.press(key)
                    page = page_of(app)
                    closing = task_page(app).closing(scratch=True)
                    assert closing
                    page.post_message(page.Asked(page, closing))
                    await settled(pilot)
                    await pilot.press('y')
                    await unchanged(pilot)
                    ret = (len(app.screen_stack), cursor_title(app))

                events = [event[:2] for event in written(t.source)]
                t.assertEqual(events, [('TaskScratched', 'task/ab12cd')])
                t.assertEqual(ret, (depth, 'Another task'))

    async def test_last_tick(t) -> None:
        for label, depth, key in PAGES:
            with t.subTest(label):
                app = t.open_app('  - [ ] A step [ID:st01ab]')

                async with app.run_test() as pilot:
                    await pilot.press(key)
                    page = page_of(app)
                    step = task_page(app).outline[0]
                    page.post_message(page.Ticked(page, step.closing))
                    await unchanged(pilot)
                    ret = (len(app.screen_stack), questions(app))

                t.assertEqual(ret, (depth + 1, 1))
                t.assertEqual(written(t.source), [])

    async def test_yes_to_last_tick(t) -> None:
        for label, depth, key in PAGES:
            with t.subTest(label):
                app = t.open_app('  - [ ] A step [ID:st01ab]')

                async with app.run_test() as pilot:
                    await pilot.press(key)
                    page = page_of(app)
                    step = task_page(app).outline[0]
                    page.post_message(page.Ticked(page, step.closing))
                    await settled(pilot)
                    await pilot.press('y')
                    await unchanged(pilot)
                    ret = (len(app.screen_stack), cursor_title(app))

                events = [event[:2] for event in written(t.source)]
                closed = ['task/st01ab', 'task/ab12cd']
                t.assertEqual(
                    events, [('TaskCompleted', each) for each in closed]
                )
                t.assertEqual(ret, (depth, 'Another task'))

    async def test_tick(t) -> None:
        for label, depth, key in PAGES:
            with t.subTest(label):
                app = t.open_app(*STEPS)

                async with app.run_test() as pilot:
                    await pilot.press(key)
                    page = page_of(app)
                    step = task_page(app).outline[0]
                    page.post_message(page.Ticked(page, step.closing))
                    await unchanged(pilot)
                    ret = (len(app.screen_stack), cursor_title(app))

                events = [event[:2] for event in written(t.source)]
                t.assertEqual(events, [('TaskCompleted', 'task/st01ab')])
                t.assertEqual(ret, (depth, 'A task (+1)'))

    async def test_edit(t) -> None:
        for label, depth, key in PAGES:
            with t.subTest(label):
                app = t.open_app(*STEPS)

                async with app.run_test() as pilot:
                    await pilot.press(key)
                    page = page_of(app)
                    edit = task_page(app).edit
                    assert edit
                    page.post_message(page.EditAsked(page, edit))
                    await settled(pilot)
                    ret = (len(app.screen_stack), forms(app))

                t.assertEqual(ret, (depth + 1, 1))


def page_of(app: TodoApp) -> PageScreen:
    """The page on the screen."""
    assert isinstance(app.screen, PageScreen)
    return app.screen


def task_page(app: TodoApp) -> TaskPage:
    """The page of the first task, which no screen shows."""
    key = TaskKey('a-list', 'ab12cd', None, 0)
    return TaskPage(app._session.view, key, app._session.notes('ab12cd'))
