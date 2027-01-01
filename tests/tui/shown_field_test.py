"""End-to-end tests of what a field shows, and of what the task gets."""

from unittest import IsolatedAsyncioTestCase

from textual.app import App, ComposeResult
from textual.events import Paste
from textual.widgets import Input
from textual.widgets.input import Selection

from tests.sources import source_dir, write

from .apps import painted, rendered, shown, todo_app
from .closes import close_source, no_quiet_time, settled, unchanged
from .form_fields import added, edit, fill, forms, no_burst, send

TITLE = 'A\u202e[b]\u200bé文 task'
SHOWN = 'A\ufffd[b]\ufffdé文 task'
NOTE = (
    'A field shows \ufffd for each character that a screen cannot show. '
    'The text of the task keeps the character itself, unless btodo refuses '
    'it: then delete the \ufffd.'
)
LONG = (
    'word00 word01 word02 word03 word04 word05 word06 word07 word08 word09 '
    'word10 word11 word12 word13 word14 word15 word16'
)
# The end of `LONG` in a field of 65 columns. The cursor takes the last one.
END = '7 word08 word09 word10 word11 word12 word13 word14 word15 word16 '
TAGS = (
    'tag00-tag01-tag02-tag03-tag04-tag05-tag06-tag07-'
    'tag08-tag09-tag10-tag11-tag12-tag13-tag14-tag15'
)
# The position of the tags in a form, after the title, the date and the
# priority.
TAGS_PLACE = 3
# The start of `TAGS` in a field of 65 columns, and in one of 55.
TAGS_START = (
    'tag00-tag01-tag02-tag03-tag04-tag05-tag06-tag07-tag08-tag09-tag10'
)
TAGS_NARROW = 'tag00-tag01-tag02-tag03-tag04-tag05-tag06-tag07-tag08-t'


class ShownFieldTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.form_field.FormField."""

    def setUp(t) -> None:
        t.source = close_source(t)
        no_burst(t)

    async def test_text(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(160, 24)) as pilot:
            await pilot.press('o')
            before = app.screen.query_one('#replaced').display
            await fill(pilot, TITLE)
            # The cursor stands on the `b`, after a replaced character.
            await pilot.press('home', 'right', 'right', 'right')
            await pilot.pause()
            field = app.screen.query(Input).first()
            text = rendered(field)[0].rstrip()
            cursor = field.cursor_screen_offset.x - field.content_region.x
            await pilot.press('end')
            end = field.cursor_screen_offset.x - field.content_region.x
            note = shown(app, '#replaced')
            await send(pilot)
            await settled(pilot)

        t.assertFalse(before)
        t.assertEqual(text, SHOWN)
        # A wide character takes two cells.
        t.assertEqual((cursor, end), (3, len(SHOWN) + 2))
        t.assertEqual(note, NOTE)
        t.assertEqual([each['title'] for each in added(t.source)], [TITLE])

    async def test_note_goes(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('o')
            await fill(pilot, '', '', '', 'a\x1b')
            during = app.screen.query_one('#replaced').display
            await pilot.press(*['up'] * 4, 'end', 'backspace')
            after = app.screen.query_one('#replaced').display

        t.assertEqual((during, after), (True, False))

    async def test_click(t) -> None:
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test() as pilot:
            await pilot.press('o')
            await fill(pilot, 'a\u200b\u200b文bc')
            field = app.screen.query(Input).first()
            # The wide character takes the cells 3 and 4.
            for cell in (0, 2, 3, 4, 5, 20):
                await pilot.click(field, offset=(cell, 0))
                ret.append(field.cursor_position)
            await fill(pilot, 'a' * 200)
            await pilot.press('end')
            first = field.scroll_offset.x
            await pilot.click(field, offset=(0, 0))
            scrolled = field.cursor_position

        t.assertEqual(ret, [0, 2, 3, 3, 4, 6])
        t.assertGreater(first, 100)
        t.assertEqual(scrolled, first)

    async def test_cut(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('o')
            await fill(pilot, '👩\u200d👧')
            field = app.screen.query(Input).first()
            field.selection = Selection(0, 3)
            await pilot.press('ctrl+x', 'ctrl+v')
            ret = (field.value, app.screen.query_one('#replaced').display)

        # The text shows what the paste holds, so the note has no reason.
        t.assertEqual(ret, ('👩\ufffd👧', False))

    async def test_surrogate(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('o')
            await fill(pilot, 'a\ud800b\x07')
            field = app.screen.query(Input).first()
            field.selection = Selection(0, 4)
            await pilot.press('ctrl+c')
            copied = app.clipboard
            text = rendered(field)[0].rstrip()
            field.selection = Selection(1, 4)
            await pilot.press('ctrl+x')
            cut = (app.clipboard, field.value)
            await fill(pilot, 'a\ud800b')
            await send(pilot)
            await unchanged(pilot)
            ret = (forms(app), field.value, app.return_code)

        t.assertEqual(copied, 'a\ufffdb\ufffd')
        t.assertEqual(text, 'a\ufffdb\ufffd')
        t.assertEqual(cut, ('\ufffdb\ufffd', 'a'))
        t.assertEqual(ret, (1, 'a\ud800b', None))
        t.assertEqual(added(t.source), [])


class FieldViewTests(IsolatedAsyncioTestCase):
    """End-to-end tests of the part of a text that a FormField shows."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', f'- [ ] {LONG} [TAGS:{TAGS}] [ID:ab12cd]')
        no_quiet_time(t)

    async def test_first_view(t) -> None:
        typed = ' word08 word09 word10 word11 word12 word13 word14 word15 '
        for size, expected in (
            ((80, 24), [(END, 78), (f'{typed}word16x ', 78)]),
            (
                (40, 10),
                [
                    ('3 word14 word15 word16 ', 36),
                    (' word14 word15 word16x ', 36),
                ],
            ),
        ):
            with t.subTest(size=size):
                app = todo_app(t, t.source)

                async with app.run_test(size=size) as pilot:
                    await pilot.press('j', 'enter', 'e')
                    await edit(pilot)
                    ret = [view(app)]
                    await pilot.press('x')
                    ret.append(view(app))

                t.assertEqual(ret, expected)

    async def test_first_paste(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('o')
            app.post_message(Paste(LONG))
            await unchanged(pilot)
            ret = view(app)

        t.assertEqual(ret, (END, 78))

    async def test_focus(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter', 'e')
            await edit(pilot)
            await unchanged(pilot)
            before = (view(app), tags(app))
            await pilot.press('tab', 'tab', 'tab')
            await unchanged(pilot)
            after = (view(app), tags(app), cursor(app, TAGS_PLACE))

        end = (
            'ag05-tag06-tag07-tag08-tag09-tag10-tag11-tag12-tag13-tag14-tag15 '
        )
        t.assertEqual(before, ((END, 78), TAGS_START))
        t.assertEqual(after, ((END, 78), end, 78))

    async def test_click(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter', 'e')
            field = app.screen.query(Input)[TAGS_PLACE]
            await pilot.click(field, offset=(3, 0))
            await unchanged(pilot)
            ret = (tags(app), cursor(app, TAGS_PLACE))

        t.assertEqual(ret, (TAGS_START, 17))

    async def test_narrower_terminal(t) -> None:
        end = 'ord09 word10 word11 word12 word13 word14 word15 word16 '
        inside = 'd08 word09 word10 word11 word12 word13 word14 word15 wo'
        for keys, expected in (((), end), (('left',) * 5, inside)):
            with t.subTest(keys=keys):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter', 'e')
                    await edit(pilot)
                    await pilot.press('home', 'end', *keys)
                    await pilot.resize_terminal(70, 24)
                    await unchanged(pilot)
                    ret = (view(app), tags(app))

                t.assertEqual(ret, ((expected, 68), TAGS_NARROW))

    async def test_terminal_cursor(t) -> None:
        app = todo_app(t, t.source)
        lefts = ('left',) * 5

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter', 'e')
            await edit(pilot)
            await pilot.press('home')
            await unchanged(pilot)
            start = app.cursor_position
            await pilot.press('end', *lefts)
            await pilot.resize_terminal(70, 24)
            await unchanged(pilot)
            narrower = app.cursor_position

        t.assertEqual((start, narrower), ((14, 3), (68, 3)))


# Workaround for a fault of Textual, in `_show_cursor` of `form_field.py`.
class PlainFieldTests(IsolatedAsyncioTestCase):
    """End-to-end tests for textual.widgets.Input, without a form."""

    async def test_first_text(t) -> None:
        app = PlainApp('')

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            app.query_one(Input).insert_text_at_cursor(LONG)
            await pilot.pause()
            ret = app.query_one(Input).scroll_offset.x

        t.assertEqual(
            ret,
            0,
            'Textual shows the cursor after a first text: remove this test, '
            'and `watch_selection` of `FormField` once '
            '`test_terminal_cursor` of `PlainFieldTests` fails too',
        )

    async def test_size(t) -> None:
        app = PlainApp(LONG)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('home', 'end')
            await pilot.resize_terminal(70, 24)
            await pilot.pause()
            ret = app.query_one(Input).scroll_offset.x

        t.assertEqual(
            ret,
            39,
            'Textual shows the cursor after a new size of a field: remove '
            'this test, and `on_resize` of `FormField` once '
            '`test_terminal_cursor` of `PlainFieldTests` fails too',
        )

    async def test_focus(t) -> None:
        app = PlainApp(LONG)

        async with app.run_test(size=(80, 24)) as pilot:
            field = app.query_one(Input)
            app.screen.set_focus(None)
            field.scroll_to(0, animate=False, force=True)
            await pilot.pause()
            field.focus()
            await pilot.pause()
            ret = (field.has_focus, field.scroll_offset.x)

        t.assertEqual(
            ret,
            (True, 0),
            'Textual shows the cursor of a field that gets the focus: remove '
            '`on_focus` of `FormField`, and this test',
        )

    async def test_terminal_cursor(t) -> None:
        app = PlainApp(LONG)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('home', 'end')
            await pilot.pause()
            ret = app.cursor_position.x

        t.assertEqual(
            ret,
            119,
            'Textual places the cursor of the terminal after a scroll: remove '
            'the last statement of `_show_cursor` of `FormField`, and this '
            'test',
        )


class PlainApp(App[None]):
    """A program with one field, and no form."""

    def __init__(self, text: str) -> None:
        super().__init__()
        self._text = text

    def compose(self) -> ComposeResult:
        """Give the field."""
        yield Input(self._text, compact=True, select_on_focus=False)


def view(app: App[None]) -> tuple[str, int]:
    """What the screen shows of the title, and the column of its cursor."""
    return painted(app, 'FormField'), cursor(app, 0)


def tags(app: App[None]) -> str:
    """What the field of the tags shows."""
    field = app.screen.query(Input)[TAGS_PLACE]
    # Textual renders one column more than the field has.
    return rendered(field)[0][: field.size.width]


def cursor(app: App[None], place: int) -> int:
    """The column of the cursor of the field at `place`."""
    field = app.screen.query(Input)[place]
    # At the end of a text, Textual counts the cell of the cursor twice.
    return field.cursor_screen_offset.x - field.cursor_at_end
