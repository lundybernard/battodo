"""End-to-end tests of a paste into the form for a new task."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.events import Paste

from battodo.lock import SourceLock

from .apps import todo_app
from .closes import close_source, unchanged, until
from .form_fields import (
    added,
    fill,
    focused,
    forms,
    in_field,
    no_burst,
    send,
    typed,
)

LINES = 'a [b]\nb\r\n\nc\n'


class PasteTests(IsolatedAsyncioTestCase):
    """End-to-end tests for a text that the terminal marks as a paste."""

    def setUp(t) -> None:
        t.source = close_source(t)
        no_burst(t)

    async def test_text(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('o', 'x', 'y', 'left')
            app.post_message(Paste(LINES))
            await pilot.press('down')
            app.post_message(Paste('q'))
            await unchanged(pilot)
            ret = (forms(app), typed(app), focused(app))

        t.assertEqual(ret, (1, ['xa [b] b  cy', 'q', *[''] * 5], 1))
        t.assertEqual(added(t.source), [])

    async def test_clipboard(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('o')
            app.copy_to_clipboard('a [b]\nb\n\nc\n')
            await pilot.press('ctrl+v')
            await unchanged(pilot)
            ret = (forms(app), typed(app)[0])

        t.assertEqual(ret, (1, 'a [b] b  c'))
        t.assertEqual(added(t.source), [])

    async def test_stored(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('o')
            app.post_message(Paste(LINES))
            await pilot.pause()
            await send(pilot)

        t.assertEqual(
            [record['title'] for record in added(t.source)], ['a [b] b  c']
        )

    async def test_early(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            early = Paste('a')
            await pilot.press('o')
            app.post_message(early)
            await unchanged(pilot)
            ret = (in_field(app), typed(app))

        t.assertEqual(ret, (True, [''] * 7))

    async def test_no_focus(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            app.post_message(Paste('oq\n'))
            await pilot.press('o')
            app.screen.set_focus(None)
            app.post_message(Paste('a\n'))
            await unchanged(pilot)
            ret = (forms(app), typed(app), app.return_code)

        t.assertEqual(ret, (1, [''] * 7, None))
        t.assertEqual(added(t.source), [])

    async def test_running(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('o')
            await fill(pilot, 'A new task')
            with SourceLock(t.source):
                await pilot.press('ctrl+s')
                await until(lambda: app._session.writes)
                app.post_message(Paste('a'))
                await pilot.pause()
                await pilot.pause()
                ret = (in_field(app), typed(app)[0])
            await unchanged(pilot)

        t.assertEqual(ret, (True, 'A new task'))
        t.assertEqual(len(added(t.source)), 1)

    async def test_after_enter(t) -> None:
        # The wait is longer than any test, so only the paste can end it.
        t.enterContext(patch('battodo.tui.keys._BURST', 60.0))
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('o')
            await fill(pilot, 'A new task')
            await pilot.press('enter')
            app.post_message(Paste('a'))
            await unchanged(pilot)
            ret = (forms(app), typed(app)[0])

        t.assertEqual(ret, (1, 'A new task a'))
        t.assertEqual(added(t.source), [])
