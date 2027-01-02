"""End-to-end tests of a save that follows a letter that did nothing.

Each key has a time of its own, so no test waits for one.
"""

from collections.abc import Callable
from time import monotonic
from unittest import IsolatedAsyncioTestCase

from textual.events import Paste
from textual.pilot import Pilot

from battodo.tui.app import TodoApp

from .apps import shown, todo_app
from .closes import (
    after_real_keys,
    close_source,
    key_at,
    keys_of,
    unchanged,
    written,
)
from .form_fields import fill, in_field, typed
from .tick_test import press_at

ASKS = 'A text came just before. Press ctrl+s again to save.'
NO_CHANGE = 'no change to save: change a field, or press escape to go back'


class StraySaveTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the save key of the form that closes a task."""

    maxDiff = None

    def setUp(t) -> None:
        t.start = after_real_keys()

    async def test_typed_text(t) -> None:
        # One letter of each text opens the form.
        for page, opens, text in (
            ('the home page', ('j',), 'fix the'),
            ('a list', ('enter',), 'fix the'),
            ('a task', ('j', 'enter'), 'fd the'),
        ):
            with t.subTest(page):
                source = close_source(t)
                app = todo_app(t, source)
                keys = keys_of(text)
                end = len(keys) / 16

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*opens)
                    for n, key in enumerate(keys):
                        await press_at(pilot, t.start + n / 16, key)
                    await t.press(pilot, (end + 0.25, 'ctrl+s'))
                    first = (len(written(source)), shown(app, '#message'))
                    await t.press(pilot, (end + 0.5625, 'ctrl+s'))
                    second = len(written(source))

                t.assertEqual(first, (0, ASKS))
                t.assertEqual(second, 1)

    async def test_saves_at_once(t) -> None:
        # The first `j` moves the cursor, so it is no stray letter.
        for label, *keys in (
            ('space', (0.125, 'space'), (0.28125, 'ctrl+s')),
            ('d', (0.125, 'd'), (0.28125, 'ctrl+s')),
            ('x', (0.125, 'x'), (0.28125, 'ctrl+s')),
            (
                'a letter on a line, and a pause',
                (1, 'd'),
                (1.25, 't'),
                (3.375, 'ctrl+s'),
            ),
            (
                'a letter that moves the cursor of the form',
                (1, 'd'),
                (1.25, 'j'),
                (1.5, 'ctrl+s'),
            ),
        ):
            with t.subTest(label):
                source = close_source(t)
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await t.press(pilot, (0, 'j'), *keys)
                    ret = len(written(source))

                t.assertEqual(ret, 1)

    async def test_refused_leave(t) -> None:
        # The line of an `escape` names the key that saves, so that key does
        # not ask again.
        for key, expected in (('q', (0, ASKS)), ('escape', (1, ''))):
            with t.subTest(key=key):
                source = close_source(t)
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await t.press(pilot, (0, 'j'), (0.25, 'd'), (0.5, key))
                    await t.press(pilot, (1, 'ctrl+s'))
                    first = (len(written(source)), shown(app, '#message'))
                    await t.press(pilot, (1.5, 'ctrl+s'))
                    second = len(written(source))

                t.assertEqual(first, expected)
                t.assertEqual(second, 1)

    async def test_field(t) -> None:
        note = ((0.5, 'j'), (0.75, 'j'), (1, 'enter'))
        types = ((1.125, 'a'), (1.25, 'b'), (1.375, 'c'))
        for label, before, after, expected in (
            ('letters in a field', (), ((1.5, 'escape'),), (1, False)),
            ('a stray letter before', ((0.375, 't'),), (), (0, True)),
        ):
            with t.subTest(label):
                source = close_source(t)
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await t.press(pilot, (0, 'j'), (0.25, 'd'), *before)
                    await t.press(pilot, *note, *types, *after)
                    text = typed(app)[2]
                    await t.press(pilot, (1.75, 'ctrl+s'))
                    ret = (len(written(source)), in_field(app))

                t.assertEqual((text, ret), ('abc', expected))

    async def test_letter_after_start(t) -> None:
        # The letter comes in one turn of the event loop with the key that
        # starts the edit.
        source = close_source(t)
        app = todo_app(t, source)

        async with app.run_test(size=(80, 24)) as pilot:
            await t.press(pilot, (0, 'j'), (0.25, 'd'), (0.5, 'j'), (1, 'j'))
            for time, key in ((1.5, 'i'), (1.5625, 't')):
                app.post_message(key_at(t.start + time, key))
            await unchanged(pilot)
            text = typed(app)[2]
            await t.press(pilot, (2, 'ctrl+s'))
            ret = (text, len(written(source)))

        t.assertEqual(ret, ('t', 1))

    async def test_letter_without_line(t) -> None:
        for label, send in WITHOUT_LINE.items():
            with t.subTest(label):
                source = close_source(t)
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'd')
                    await pilot.pause()
                    now = monotonic()
                    send(app, now)
                    await pilot.pause()
                    await press_at(pilot, now + 0.5, 'ctrl+s')
                    await unchanged(pilot)
                    ret = (len(written(source)), shown(app, '#message'))

                t.assertEqual(ret, (0, ASKS))

    async def test_letter_before_form(t) -> None:
        source = close_source(t)
        app = todo_app(t, source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j')
            # Both keys arrive in one turn of the event loop. On the page, the
            # second one moves the cursor.
            for time, key in ((0, 'd'), (0.0625, 'j')):
                app.post_message(key_at(t.start + time, key))
            await unchanged(pilot)
            await t.press(pilot, (0.5, 'ctrl+s'))
            ret = (len(written(source)), shown(app, '#message'))

        t.assertEqual(ret, (0, ASKS))

    async def test_letter_of_closed_form(t) -> None:
        # The letter comes to the edit form behind the key that closes it.
        command = ((0, 'colon'), (0.125, 'x'), (0.25, 'enter'))
        for label, title, keys, opens, expected in (
            ('a key', 'A', ((0, 'q'), (0.0625, 't')), 1, 0),
            ('a command long before it', 'A', (*command, (1.25, 't')), 2, 0),
            ('a save', 'B', ((0, 'ctrl+s'), (0.0625, 't')), 1, 1),
        ):
            with t.subTest('the next form asks', closes=label):
                source = close_source(t)
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter', 'e')
                    await fill(pilot, f'{title} [b]task[/b]')
                    for time, key in keys:
                        app.post_message(key_at(t.start + time, key))
                    await unchanged(pilot)
                    await t.press(pilot, (opens, 'd'), (opens + 0.5, 'ctrl+s'))
                    ret = (len(written(source)), shown(app, '#message'))

                t.assertEqual(ret, (expected, ASKS))

    async def test_edit_form(t) -> None:
        # A save without a change writes nothing there, so it does not ask.
        source = close_source(t)
        app = todo_app(t, source)
        keys = ((0, 'e'), (0.25, 't'), (0.5, 'ctrl+s'))

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter')
            await t.press(pilot, *keys)
            ret = (len(written(source)), shown(app, '#message'))

        t.assertEqual(ret, (0, NO_CHANGE))

    async def press(t, pilot: Pilot[None], *keys: tuple[float, str]) -> None:
        """Press each key, at its time after the start of the test."""
        for time, name in keys:
            await press_at(pilot, t.start + time, name)
            await unchanged(pilot)


def _before_paint(app: TodoApp, now: float) -> None:
    """Press a letter before the form shows."""
    app.post_message(key_at(now - 1, 't'))


def _below(app: TodoApp, now: float) -> None:
    """Press a letter that the page below gets after its form opened."""
    app.screen_stack[0].post_message(key_at(now, 't'))


def _no_focus(app: TodoApp, now: float) -> None:
    """Press a letter while no line has the focus."""
    app.screen.set_focus(None)
    app.post_message(key_at(now + 0.25, 't'))


def _paste(app: TodoApp, now: float) -> None:
    """Paste a text on a line."""
    app.post_message(Paste('text'))


# What sends a text that no line of an open form takes.
WITHOUT_LINE: dict[str, Callable[[TodoApp, float], None]] = {
    'before the form shows': _before_paint,
    'on the page below': _below,
    'without the focus': _no_focus,
    'a paste': _paste,
}
