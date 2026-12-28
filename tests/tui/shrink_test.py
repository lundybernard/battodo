"""End-to-end tests of the first key after a text gets shorter."""

from functools import partial
from unittest import IsolatedAsyncioTestCase

from textual.app import App, ComposeResult
from textual.containers import VerticalScroll
from textual.widgets import Static

from battodo.tui.app import TodoApp
from battodo.tui.form_box import FormBox
from battodo.tui.page_screen import TextScroll
from tests.sources import source_dir, write

from .apps import todo_app, use_wait
from .closes import no_quiet_time, no_text_pause, until
from .form_fields import no_burst, send
from .outline_test import TASK, THREE, under_cursor
from .quiet import quiet
from .task_test import scroll, write_notes


class TextScrollTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.page_screen.TextScroll."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)

    async def test_another_writer(t) -> None:
        for label, before, after in (('shorter', 60, 1), ('longer', 1, 60)):
            with t.subTest(label):
                app = task_app(t, before, notes=40)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter', *['pagedown'] * 5)
                    write_task(t, after)
                    await pilot.press('r')
                    start = scroll(app)
                    await pilot.press('k')
                    ret = scroll(app)

                t.assertEqual((start, ret), (36, 35))

    async def test_edit_form(t) -> None:
        no_quiet_time(t)
        no_text_pause(t)
        no_burst(t)
        app = task_app(t, 60, notes=40)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter', *['pagedown'] * 5, 'e')
            app.screen.query_one(FormBox).text = 'A line'
            await send(pilot, 'ctrl+s')
            start = scroll(app)
            await pilot.press('k')
            ret = scroll(app)

        # The banner of the write takes one line from the text.
        t.assertEqual((start, ret), (37, 36))

    async def test_cursor_in_view(t) -> None:
        app = task_app(t, 60, notes=15)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter', 'G', 'pagedown')
            write_task(t, 14)
            await pilot.press('r')
            start = (scroll(app), under_cursor(app))
            await pilot.press('k')
            ret = (scroll(app), under_cursor(app))

        t.assertEqual(start, (24, ('[ ] Three', 'painted')))
        t.assertEqual(ret, (24, ('[ ] Two', 'painted')))

    async def test_taller_terminal(t) -> None:
        app = task_app(t, 1, notes=1)

        async with app.run_test(size=(80, 12)) as pilot:
            await pilot.press('?', 'G')
            text = app.screen.query_one(TextScroll)
            await pilot.resize_terminal(80, 14)
            start = text.scroll_offset.y
            await pilot.press('k')
            ret = text.scroll_offset.y

        t.assertEqual((start, ret), (1, 0))

    async def test_running_scroll(t) -> None:
        for label, count, place in (('shorter', 50, 26), ('same', 100, 76)):
            with t.subTest(label):
                ret = await place_after_key(t, count)
                t.assertEqual(ret, place)


# Workaround for a fault of Textual, in `TextScroll.watch_scroll_y`.
class PlainScrollTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the keys of textual.containers.VerticalScroll."""

    async def test_shorter_text(t) -> None:
        app = PlainApp(VerticalScroll)
        app.animation_level = 'none'
        use_wait(t, partial(quiet, app))

        async with app.run_test(size=(80, 24)) as pilot:
            text = app.query_one(VerticalScroll)
            await pilot.press('end')
            app.query_one(Static).update('A line\n' * 50)
            await pilot.pause()
            start = text.scroll_offset.y
            await pilot.press('up')
            ret = text.scroll_offset.y

        t.assertEqual(
            (start, ret),
            (27, 27),
            'Textual holds the fix: remove `TextScroll.watch_scroll_y` and '
            'this test',
        )


class PlainApp(App[None]):
    """A program with a text in a scroll area of `kind`, and no page."""

    def __init__(self, kind: type[VerticalScroll]) -> None:
        super().__init__()
        self._kind = kind

    def compose(self) -> ComposeResult:
        """Give the text: its container takes the focus."""
        with self._kind():
            yield Static('A line\n' * 100)


async def place_after_key(t: TextScrollTests, count: int) -> int:
    """Where `up` takes a text that gets `count` lines during a scroll."""
    app = PlainApp(TextScroll)
    app.animation_level = 'full'
    use_wait(t, partial(quiet, app))

    async with app.run_test(size=(80, 24)) as pilot:
        text = app.query_one(TextScroll)
        text.scroll_to(y=77, duration=0.2, immediate=True)
        await until(lambda: text.scroll_y > 0)
        app.query_one(Static).update('A line\n' * count)
        await until(lambda: text.virtual_size.height == count + 1)
        await pilot.press('up')
        return text.scroll_offset.y


def task_app(t: TextScrollTests, count: int, notes: int) -> TodoApp:
    """The application on a task with `count` lines, and `notes` below them."""
    write_task(t, count)
    write_notes(t.source, 'A line\n' * notes)
    return todo_app(t, t.source)


def write_task(t: TextScrollTests, count: int) -> None:
    """Write the task with a description of `count` lines, as a writer does."""
    write(t.source, 'a-list', TASK, *['      A line'] * count, *THREE)
