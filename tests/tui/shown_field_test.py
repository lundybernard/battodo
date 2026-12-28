"""End-to-end tests of what a field shows, and of what the task gets."""

from unittest import IsolatedAsyncioTestCase

from textual.widgets import Input
from textual.widgets.input import Selection

from .apps import rendered, shown, todo_app
from .closes import close_source, settled, unchanged
from .form_fields import added, fill, forms, no_burst, send

TITLE = 'A\u202e[b]\u200bé文 task'
SHOWN = 'A\ufffd[b]\ufffdé文 task'
NOTE = (
    'A field shows \ufffd for each character that a screen cannot show. '
    'The text of the task keeps the character itself, unless btodo refuses '
    'it: then delete the \ufffd.'
)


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
            await pilot.press('up', 'up', 'end', 'backspace')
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
