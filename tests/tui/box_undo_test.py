"""End-to-end tests of an undo and a redo in a description box."""

from contextlib import redirect_stderr
from io import StringIO
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.app import App, ComposeResult
from textual.events import Paste
from textual.widgets import TextArea

from battodo.tui.form_box import FormBox
from tests.sources import source_dir, write

from .apps import todo_app
from .closes import no_quiet_time, no_text_pause, unchanged, until
from .description_test import OPEN
from .form_fields import edit, no_burst, send
from .tick_test import events

TASK = '- [ ] A task [ID:ab12cd]'
# A box on this screen shows nine lines, and a longer text scrolls in it.
SIZE = (80, 24)
TEN = 'a\nb\nc\nd\ne\nf\ng\nh\ni\nj'
THIRTY = '\n'.join(f'Line {number}' for number in range(30))


class BoxUndoTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the undo of battodo.tui.form_box.FormBox."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK)
        no_quiet_time(t)
        no_burst(t)

    async def test_paste(t) -> None:
        three = ['One', 'Two', 'Three']
        eight = 'a\nb\nc\nd\ne\nf\ng\nh'
        for label, keys, stored, pasted, expected in (
            ('a new task', ('o',), [], TEN, ('', (0, 0))),
            ('a new subtask', ('j', 'enter', 'o'), [], TEN, ('', (0, 0))),
            ('an edit', OPEN, three, eight, ('One\nTwo\nThree', (2, 5))),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', TASK, *[f'      {x}' for x in stored])
                app = todo_app(t, source)

                async with app.run_test(size=SIZE) as pilot:
                    await pilot.press(*keys, 'shift+tab')
                    if keys == OPEN:
                        await edit(pilot)
                    box = app.screen.query_one(FormBox)
                    app.post_message(Paste(pasted))
                    await unchanged(pilot)
                    scrolls = [box.show_vertical_scrollbar]
                    await pilot.press('ctrl+z')
                    scrolls.append(box.show_vertical_scrollbar)
                    ret = held(box)
                    await pilot.press('x')
                    after = box.raw_text

                t.assertEqual(scrolls, [True, False])
                t.assertEqual(ret, expected)
                t.assertEqual(after, f'{expected[0]}x')

    async def test_paste_without_pause(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=SIZE) as pilot:
            await pilot.press('o', 'shift+tab')
            box = app.screen.query_one(FormBox)
            app.post_message(Paste(TEN))
            await pilot.press('ctrl+z')
            ret = [held(box)]
            # The redo shows that the paste came before the undo.
            await pilot.press('ctrl+y')
            ret.append(held(box))
            await pilot.press('ctrl+z')
            ret.append(held(box))
            await pilot.press('x')
            after = box.raw_text

        t.assertEqual(ret, [('', (0, 0)), (TEN, (9, 1)), ('', (0, 0))])
        t.assertEqual(after, 'x')

    async def test_typed_lines(t) -> None:
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=SIZE) as pilot:
            await pilot.press('o', 'shift+tab')
            box = app.screen.query_one(FormBox)
            await pilot.press('a')
            for letter in 'bcdefghijkl':
                await pilot.press('enter', letter)
            ret.append(held(box))
            # Each line break and each letter between two of them is one step.
            for undos in (4, 1, 1, 16, 1):
                await pilot.press(*['ctrl+z'] * undos)
                ret.append(held(box))
            await pilot.press('x')
            after = box.raw_text

        t.assertEqual(
            ret,
            [
                ('a\nb\nc\nd\ne\nf\ng\nh\ni\nj\nk\nl', (11, 1)),
                (TEN, (9, 1)),
                ('a\nb\nc\nd\ne\nf\ng\nh\ni\n', (9, 0)),
                ('a\nb\nc\nd\ne\nf\ng\nh\ni', (8, 1)),
                ('a', (0, 1)),
                ('', (0, 0)),
            ],
        )
        t.assertEqual(after, 'x')

    async def test_redo(t) -> None:
        lines = [f'      {line}' for line in THIRTY.split('\n')]
        write(t.source, 'a-list', TASK, *lines)
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=SIZE) as pilot:
            await pilot.press(*OPEN, 'shift+tab')
            await edit(pilot)
            box = app.screen.query_one(FormBox)
            # The first key selects the whole text.
            await pilot.press('f7')
            for key in ('delete', 'ctrl+z', 'ctrl+y', 'ctrl+z'):
                await pilot.press(key)
                ret.append(held(box))
            await pilot.press('end', 'x')
            after = box.raw_text

        full, empty = (THIRTY, (29, 7)), ('', (0, 0))
        t.assertEqual(ret, [empty, full, empty, full])
        t.assertEqual(after, f'{THIRTY}x')

    async def test_save(t) -> None:
        no_text_pause(t)
        # The id of a new task is random.
        new_task_id = t.enterContext(
            patch('battodo.lists.new_task_id', autospec=True)
        )
        new_task_id.return_value = 'nw01ab'
        app = todo_app(t, t.source)

        async with app.run_test(size=SIZE) as pilot:
            await pilot.press('o', *'New', 'shift+tab', *'One')
            box = app.screen.query_one(FormBox)
            app.post_message(Paste(TEN))
            await unchanged(pilot)
            await pilot.press('ctrl+z')
            ret = held(box)
            await send(pilot, 'ctrl+s')
            # The cursor stands on the new task.
            await pilot.press('enter', 'e', 'shift+tab')
            await edit(pilot)
            await pilot.press('x')
            after = app.screen.query_one(FormBox).raw_text

        t.assertEqual((ret, after), (('One', (0, 3)), 'Onex'))
        t.assertEqual(
            [event['payload'] for event in events(t.source)],
            [
                {
                    'delta': {
                        'ADDED': [None, '2026-08-05'],
                        'ID': [None, 'nw01ab'],
                    },
                    'snapshot': {
                        'title': 'New',
                        'done': False,
                        'fields': {'ADDED': '2026-08-05', 'ID': 'nw01ab'},
                        'list': 'a-list',
                        'description': 'One',
                    },
                }
            ],
        )


def held(box: FormBox) -> tuple[str, tuple[int, int]]:
    """The text of a box, and its cursor."""
    return box.raw_text, box.cursor_location


# Workaround for a fault of Textual:
# https://github.com/Textualize/textual/issues/6686
class PlainBoxTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the undo of textual.widgets.TextArea."""

    async def test_paste(t) -> None:
        app = PlainApp()
        # Textual prints the traceback of the error.
        t.enterContext(redirect_stderr(StringIO()))

        # The error of a message handler leaves `run_test` at its end.
        with t.assertRaises(
            ValueError,
            msg='Textual holds the fix: remove '
            '`FormBox._recompute_cursor_offset` and this test',
        ) as caught:
            async with app.run_test(size=SIZE) as pilot:
                box = app.query_one(TextArea)
                app.post_message(Paste(TEN))
                await until(lambda: box.show_vertical_scrollbar)
                await pilot.press('ctrl+z')

        t.assertRegex(str(caught.exception), '^The document line index 1 is ')


class PlainApp(App[None]):
    """A program with a box of Textual alone, which scrolls as a `FormBox`."""

    CSS = 'TextArea { height: auto; max-height: 9; }'

    def compose(self) -> ComposeResult:
        """Give the box: it takes the focus as the one widget."""
        yield TextArea()
