"""The parts of Textual that the screens build on, run without a terminal."""

from pathlib import Path
from typing import ClassVar
from unittest import IsolatedAsyncioTestCase, TestCase

from rich.text import Text
from textual.app import App, ComposeResult
from textual.screen import ModalScreen
from textual.widgets import Button, DataTable, Input


class TitleForm(ModalScreen[str]):
    """A dialog that returns the text of its one input."""

    def compose(self) -> ComposeResult:
        yield Input()
        yield Button('Add', id='add')

    def on_button_pressed(self) -> None:
        self.dismiss(self.query_one(Input).value)


class TitlesApp(App[None]):
    """A table of titles, with a key that opens the form."""

    BINDINGS: ClassVar = [('a', 'add', 'Add')]

    def __init__(self) -> None:
        super().__init__()
        self.ticks = 0

    def compose(self) -> ComposeResult:
        yield DataTable[Text]()

    def on_mount(self) -> None:
        self.query_one(DataTable).add_column('title')
        self.set_interval(0.01, self.tick)

    def tick(self) -> None:
        self.ticks += 1

    def action_add(self) -> None:
        self.push_screen(TitleForm(), self.show)

    def show(self, title: str | None) -> None:
        self.query_one(DataTable).add_row(Text(title or ''))


class TextualTests(IsolatedAsyncioTestCase):
    """End-to-end tests for textual.app.App, under unittest alone."""

    async def test_run_test(t) -> None:
        app = TitlesApp()

        async with app.run_test() as pilot:
            await pilot.press('a', *'milk')
            await pilot.click('#add')
            await pilot.pause(0.1)
            cells = list(app.query_one(DataTable).get_column_at(0))

        with t.subTest('a key, a form and a click add a row'):
            t.assertEqual(cells, [Text('milk')])
        with t.subTest('a timer runs'):
            t.assertGreater(app.ticks, 0)


class LockTests(TestCase):
    """Tests for the packages that pixi.lock gives each environment."""

    def test_developer_packages(t) -> None:
        lock = (Path(__file__).parents[2] / 'pixi.lock').read_text()

        for name in ('dev', 'serve', 'web', 'speedups'):
            with t.subTest(name):
                t.assertNotRegex(lock, f'textual[-_]{name}')
