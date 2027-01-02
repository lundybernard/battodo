"""End-to-end tests of the first step of a scroll after a change."""

from functools import partial
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.app import App, ComposeResult
from textual.containers import (
    HorizontalScroll,
    ScrollableContainer,
    VerticalScroll,
)
from textual.events import MouseScrollUp
from textual.pilot import Pilot
from textual.widget import Widget
from textual.widgets import OptionList, Static

from battodo.tui.app import TodoApp
from battodo.tui.form_box import FormBox
from battodo.tui.key_table import BOTTOM_ROWS
from battodo.tui.page_screen import TextScroll
from tests.sources import source_dir, write

from .apps import todo_app, use_wait
from .closes import no_quiet_time, no_text_pause, press_with_pause, until
from .cursor_test import long_source
from .form_fields import edit, no_burst, send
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

                async with app.run_test(size=(80, 25)) as pilot:
                    await pilot.press('j', 'l', *['pagedown'] * 5)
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

        async with app.run_test(size=(80, 25)) as pilot:
            await pilot.press('j', 'l', *['pagedown'] * 5, 'e')
            app.screen.query_one(FormBox).text = 'A line'
            await send(pilot, 'ctrl+s')
            start = scroll(app)
            await pilot.press('k')
            ret = scroll(app)

        # The banner of the write takes one line from the text.
        t.assertEqual((start, ret), (37, 36))

    async def test_cursor_in_view(t) -> None:
        app = task_app(t, 60, notes=15)

        async with app.run_test(size=(80, 25)) as pilot:
            await pilot.press('j', 'l', 'G', 'pagedown')
            write_task(t, 14)
            await pilot.press('r')
            start = (scroll(app), under_cursor(app))
            await pilot.press('k')
            ret = (scroll(app), under_cursor(app))

        t.assertEqual(start, (24, ('[ ] Three', 'painted')))
        t.assertEqual(ret, (24, ('[ ] Two', 'painted')))

    async def test_taller_terminal(t) -> None:
        app = task_app(t, 1, notes=1)

        async with app.run_test(size=(80, 13)) as pilot:
            await pilot.press('?', 'G')
            text = app.screen.query_one(TextScroll)
            await pilot.resize_terminal(80, 15)
            start, end = text.scroll_offset.y, text.max_scroll_y
            await pilot.press('k')
            ret = text.scroll_offset.y

        t.assertEqual((start, ret), (end, end - 1))

    async def test_running_scroll(t) -> None:
        for label, count, place in (('shorter', 50, 26), ('same', 100, 76)):
            with t.subTest(label):
                ret = await place_after_key(t, count)
                t.assertEqual(ret, place)


class BannerTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.page_screen.Banner."""

    async def test_wider_terminal(t) -> None:
        app = todo_app(t, source_dir(t), top='x' * 2000)

        async with app.run_test(size=(30, 25)) as pilot:
            banner = app.screen.query_one('Banner')
            banner.scroll_end(animate=False)
            await pilot.pause()
            await pilot.resize_terminal(60, 25)
            start = banner.scroll_offset.y
            await wheel_up(pilot, banner)
            ret = banner.scroll_offset.y

        t.assertEqual((start, ret), (26, 24))


class FormTests(IsolatedAsyncioTestCase):
    """End-to-end tests for FormScroll, FormBox and FormField."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *['      A line'] * 40)
        no_quiet_time(t)

    async def test_form_scroll(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 17)) as pilot:
            await pilot.press('j', 'l', 'e')
            form = app.screen.query_one('FormScroll')
            form.scroll_end(animate=False)
            await pilot.pause()
            app.screen.query_one(FormBox).text = 'A line'
            await pilot.pause()
            start = form.scroll_offset.y
            await wheel_up(pilot, form)
            ret = form.scroll_offset.y

        t.assertEqual((start, ret), (4, 2))

    async def test_form_box(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 30)) as pilot:
            await pilot.press('j', 'l', 'e', 'shift+tab')
            await edit(pilot)
            box = app.screen.query_one(FormBox)
            box.replace('', (20, 0), box.document.end)
            await pilot.pause()
            start = box.scroll_offset.y
            await wheel_up(pilot, box)
            ret = box.scroll_offset.y

        t.assertEqual((start, ret), (9, 7))

    async def test_form_field(t) -> None:
        write(t.source, 'a-list', f'- [ ] {"x" * 200} [ID:ab12cd]')
        app = todo_app(t, t.source)

        async with app.run_test(size=(60, 24)) as pilot:
            await pilot.press('j', 'l', 'e')
            await edit(pilot)
            await pilot.press('home', 'end')
            field = app.screen.query('FormField').first()
            await pilot.resize_terminal(76, 24)
            start = field.scroll_offset.x
            await wheel_up(pilot, field, shift=True)
            ret = field.scroll_offset.x

        t.assertEqual((start, ret), (140, 136))


class FooterTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.page_screen.KeyFooter."""

    async def test_wider_terminal(t) -> None:
        # Entries of 31 columns on each screen, whatever the shipped rows are.
        row = ('down', 'up', 'first', 'last')
        rows = dict.fromkeys(('home', 'form', 'question'), row)
        t.enterContext(patch.dict(BOTTOM_ROWS, rows))
        no_quiet_time(t)
        no_burst(t)
        source = source_dir(t)
        write(source, 'a-list', TASK, THREE[0].replace('[ ]', '[x]'))
        for label, keys in (
            ('page', ()),
            ('form', ('j', 'l', 'e')),
            ('question', ('j', 'l', 'g', 'space')),
        ):
            with t.subTest(label):
                app = todo_app(t, source)

                async with app.run_test(size=(12, 24)) as pilot:
                    await press_with_pause(pilot, *keys)
                    await pilot.pause()
                    footer = app.screen.query_one('Footer')
                    footer.scroll_to(x=100, animate=False)
                    await pilot.pause()
                    await pilot.resize_terminal(20, 24)
                    start = footer.scroll_offset.x
                    await wheel_up(pilot, footer)
                    ret = footer.scroll_offset.x
                    await wheel_up(pilot, footer)
                    again = footer.scroll_offset.x

                t.assertEqual((start, ret, again), (11, 7, 3))


class LineListTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.line_list.LineList."""

    async def test_read_again(t) -> None:
        app = todo_app(t, long_source(t), top='60')

        async with app.run_test(size=(80, 24)) as pilot:
            lines = app.screen.query_one('LineList')
            lines.scroll_end(animate=False)
            await pilot.pause()
            await pilot.press('r')
            start = lines.scroll_offset.y
            await wheel_up(pilot, lines)
            ret = lines.scroll_offset.y

        t.assertEqual((start, ret), (0, 0))

    async def test_taller_terminal(t) -> None:
        app = todo_app(t, long_source(t), top='60')

        async with app.run_test(size=(80, 25)) as pilot:
            await pilot.press('G')
            await pilot.resize_terminal(80, 31)
            lines = app.screen.query_one('LineList')
            start = lines.scroll_offset.y
            await wheel_up(pilot, lines)
            ret = lines.scroll_offset.y

        t.assertEqual((start, ret), (15, 13))


# Workaround for two faults of Textual, in `keep_target` of `page_screen.py`.
class PlainScrollTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the scroll areas of textual, without a page."""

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
            'Textual clamps the target up and down: remove `watch_scroll_y` '
            'of `ScrollArea` and of `FormBox`, and this test. When it also '
            'clamps the target sideways, remove the clamp of `keep_target`',
        )

    async def test_wider_view(t) -> None:
        app = PlainApp(HorizontalScroll)
        app.animation_level = 'none'
        use_wait(t, partial(quiet, app))

        async with app.run_test(size=(80, 24)) as pilot:
            text = app.query_one(HorizontalScroll)
            app.query_one(Static).styles.width = 100
            await pilot.pause()
            text.scroll_to(x=20, animate=False)
            await pilot.pause()
            await pilot.resize_terminal(90, 24)
            start = text.scroll_offset.x
            await pilot.press('left')
            ret = text.scroll_offset.x

        t.assertEqual(
            (start, ret),
            (10, 10),
            'Textual clamps the target sideways: remove `watch_scroll_x` of '
            '`KeyFooter` and of `FormField`, and this test. When it also '
            'clamps the target up and down, remove the clamp of `keep_target`',
        )

    async def test_options_again(t) -> None:
        app = PlainListApp()
        app.animation_level = 'none'
        use_wait(t, partial(quiet, app))

        async with app.run_test(size=(80, 24)) as pilot:
            options = app.query_one(OptionList)
            options.scroll_end(animate=False)
            await pilot.pause()
            options.set_options(LINES)
            await pilot.pause()
            start = options.scroll_offset.y
            await wheel_up(pilot, options)
            ret = options.scroll_offset.y

        t.assertEqual(
            (start, ret),
            (0, 76),
            'Textual resets the target of a list: let `keep_target` clamp '
            'the target in each case, and remove this test',
        )


class PlainApp(App[None]):
    """A program with a text in a scroll area of `kind`, and no page."""

    def __init__(self, kind: type[ScrollableContainer]) -> None:
        super().__init__()
        self._kind = kind

    def compose(self) -> ComposeResult:
        """Give the text: its container takes the focus."""
        with self._kind():
            yield Static('A line\n' * 100)


LINES = ('A line',) * 100


class PlainListApp(App[None]):
    """A program with a list of Textual, and no page."""

    def compose(self) -> ComposeResult:
        """Give the list."""
        yield OptionList(*LINES)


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


async def wheel_up(
    pilot: Pilot[None], area: Widget, *, shift: bool = False
) -> None:
    """Turn the mouse wheel up by one step over `area`.

    That is two lines up. In a footer, and in a field with `shift`, it is four
    columns to the left.
    """
    x, y = area.region.offset
    pilot.app.post_message(
        MouseScrollUp(None, x, y, 0, -1, 0, shift, False, False, x, y)
    )
    await pilot.pause()


def task_app(t: TextScrollTests, count: int, notes: int) -> TodoApp:
    """The application on a task with `count` lines, and `notes` below them."""
    write_task(t, count)
    write_notes(t.source, 'A line\n' * notes)
    return todo_app(t, t.source)


def write_task(t: TextScrollTests, count: int) -> None:
    """Write the task with a description of `count` lines, as a writer does."""
    write(t.source, 'a-list', TASK, *['      A line'] * count, *THREE)
