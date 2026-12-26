"""End-to-end tests of the Escape that leaves the form for a new task.

Each key has a time of its own, so no test waits for one.
"""

from unittest import IsolatedAsyncioTestCase

from textual.events import Paste

from .apps import shown, todo_app
from .closes import after_real_keys, close_source, key_at, settled
from .form_fields import added, fill, forms, labels, no_burst, send, typed

AGAIN = 'press escape again to drop what you typed'
WAIT = 'wait a moment, then press escape again'
NO_TITLE = 'a title is needed: type one, then press enter'


class LeaveTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the Escape in battodo.tui.forms.FormScreen."""

    def setUp(t) -> None:
        t.source = close_source(t)
        no_burst(t)

    async def test_keys(t) -> None:
        start = after_real_keys()
        for label, text, keys, expected in (
            ('an empty form', '', [(0, 'escape')], (0, '')),
            ('a first Escape', 'A', [(0, 'escape')], (1, AGAIN)),
            (
                'a second Escape',
                'A',
                [(0, 'escape'), (1, 'escape')],
                (0, ''),
            ),
            (
                'a held Escape',
                'A',
                [(0, 'escape'), (0.75, 'escape'), (1.5, 'escape')],
                (1, WAIT),
            ),
            (
                'an Escape after a held one',
                'A',
                [(0, 'escape'), (0.75, 'escape'), (1.75, 'escape')],
                (0, ''),
            ),
            (
                'a letter in between',
                'A',
                [(0, 'escape'), (1, 'b'), (2, 'escape')],
                (1, AGAIN),
            ),
            (
                'a letter after an Escape',
                'A',
                [(0, 'escape'), (1, 'b')],
                (1, ''),
            ),
            (
                'two Escapes in an empty form',
                '',
                [(0, 'escape'), (2, 'escape')],
                (0, ''),
            ),
            (
                'a held Enter without a title',
                '',
                [(0, 'enter'), (0.5, 'enter')],
                (1, NO_TITLE),
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(100, 24)) as pilot:
                    await pilot.press('o')
                    await fill(pilot, '', '', text)
                    for time, name in keys:
                        app.post_message(key_at(start + time, name))
                    await settled(pilot)
                    await pilot.pause(0)
                    ret = (forms(app), shown(app, '#banner'))

                t.assertEqual(ret, expected)
                t.assertEqual(added(t.source), [])
                t.assertIsNone(app.return_code)

    async def test_paste_between(t) -> None:
        start = after_real_keys()
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('o', 'A')
            app.post_message(key_at(start, 'escape'))
            paste = Paste('b')
            paste.time = start + 1
            app.post_message(paste)
            app.post_message(key_at(start + 2, 'escape'))
            await settled(pilot)
            ret = (forms(app), typed(app)[0], shown(app, '#banner'))

        t.assertEqual(ret, (1, 'Ab', AGAIN))

    async def test_no_focus(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('o')
            await fill(pilot, 'A')
            app.screen.set_focus(None)
            await pilot.press('escape', 'escape')
            ret = (forms(app), shown(app, '#banner'))
            app.screen.set_focus(None)
            await pilot.press('ctrl+q')

        t.assertEqual(ret, (1, AGAIN))
        t.assertEqual(app.return_code, 0)

    async def test_send_after_escape(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(100, 24)) as pilot:
            await pilot.press('o')
            await fill(pilot, 'A', '', 'x')
            await pilot.press('escape')
            await send(pilot)
            ret = shown(app, '#banner')

        t.assertEqual(
            ret,
            "'A' is not added: priority: P must be a whole number, not 'x'",
        )

    async def test_long_refusal(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 10)) as pilot:
            await pilot.press('o')
            await fill(pilot, 'A [DUE:x] task ' * 30)
            await send(pilot)
            banner = app.screen.query_one('Banner')
            ret = [banner.scroll_y]
            for key in ('ctrl+down', 'ctrl+down', 'ctrl+up'):
                await pilot.press(key)
                ret.append(banner.scroll_y)
            marks = labels(app)

        t.assertEqual(ret, [0, 1, 2, 1])
        t.assertEqual(marks[0], 'Title !')
