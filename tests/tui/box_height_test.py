"""End-to-end tests of the height of a description box."""

from asyncio import create_task
from unittest import IsolatedAsyncioTestCase

from textual.app import App, ComposeResult
from textual.containers import VerticalScroll
from textual.events import Paste
from textual.geometry import Size
from textual.widgets import Static, TextArea

from battodo.tui.form_box import FormBox
from tests.sources import source_dir, write

from .apps import todo_app
from .closes import no_quiet_time, until
from .description_test import OPEN
from .form_box_test import opened
from .form_fields import edit, no_burst
from .quiet import quiet

TASK = '- [ ] A task [ID:ab12cd]'
HALF = 'x' * 42
# On a screen of 60 columns, this takes two lines of the box, and three lines
# next to the scroll bar of the form.
LINE = f'{HALF} {HALF}\n'


class BoxHeightTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.form_box.FormBox.get_content_height."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK)
        no_quiet_time(t)
        no_burst(t)

    async def test_pasted_lines(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(60, 20)) as pilot:
            await pilot.press(*OPEN, 'shift+tab')
            await edit(pilot)
            box = app.screen.query_one(FormBox)
            for part in (HALF, ' ', HALF, '\n') * 2:
                app.post_message(Paste(part))
                # A layout that never settles gives a TimeoutError.
                await pilot.pause()
            ret = (box.raw_text, box.size.height)

        # Without a scroll bar of its own, the box would show the text in 7
        # lines. That bar comes on during the paste and stays, and next to it
        # the text fills the maximum height of 8.
        t.assertEqual(ret, (LINE * 2, 8))

    async def test_typed_lines(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(60, 18)) as pilot:
            await pilot.press('o', 'shift+tab')
            box = app.screen.query_one(FormBox)
            for _ in range(2):
                await pilot.press(*HALF, 'space', *HALF, 'enter')
            ret = (box.raw_text, box.size.height)

        t.assertEqual(ret, (LINE * 2, 7))

    async def test_narrow_screen(t) -> None:
        app = todo_app(t, t.source)

        # The box is three columns wide, and its scroll bar takes two.
        async with app.run_test(size=(20, 16)) as pilot:
            box = await opened(pilot, '')
            for part in ('xx ', 'xx '):
                app.post_message(Paste(part))
                await pilot.pause()
            ret = (box.size.height, box.show_vertical_scrollbar)

        t.assertEqual(ret, (4, False))

    async def test_get_content_height(t) -> None:
        app = todo_app(t, t.source)
        size = Size(60, 24)

        async with app.run_test(size=size) as pilot:
            box = await opened(pilot, '')
            for label, text, width, expected in (
                ('without the scroll bar of the form', LINE, 45, 3),
                ('with the scroll bar of the form', LINE, 43, 4),
                ('with no room for a letter', LINE, 0, 2),
                ('with a scroll bar of its own', LINE * 9, 44, 37),
                ('with no room next to its scroll bar', 'xxx\n' * 20, 3, 41),
                ('narrower than its scroll bar', 'xx x\n' * 20, 2, 81),
            ):
                with t.subTest(label):
                    box.fill(text)
                    await pilot.pause()

                    ret = box.get_content_height(size, size, width)

                    t.assertEqual(ret, expected)


# Workaround for a fault of Textual:
# https://github.com/Textualize/textual/issues/6785
class PlainBoxTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the height of textual.widgets.TextArea."""

    async def test_paste(t) -> None:
        app = PlainApp()
        bars: list[bool] = []

        async with app.run_test(size=(60, 20)):
            # Textual takes no builtin as a watcher.
            app.watch(
                app.query_one(VerticalScroll),
                'show_vertical_scrollbar',
                lambda bar: bars.append(bar),
                init=False,
            )
            app.query_one(TextArea).focus()
            # Each line fills the box, without the scroll bar of the page.
            app.post_message(Paste(f'{"x" * 55}\n' * 3))
            rest = create_task(quiet(app))
            await until(lambda: rest.done() or len(bars) > 20)
            ret = rest.done()
            rest.cancel()

        t.assertFalse(
            ret,
            'Textual holds the fix: remove `FormBox.get_content_height` and '
            'this test',
        )


class PlainApp(App[None]):
    """A program with a box of Textual alone, in a page that scrolls."""

    CSS = 'TextArea { height: auto; }'

    def compose(self) -> ComposeResult:
        """Give the box, below the thirteen lines that nearly fill the page."""
        with VerticalScroll():
            yield Static('\n' * 12)
            yield TextArea()
