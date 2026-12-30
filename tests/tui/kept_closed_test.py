"""End-to-end tests for the keys of a write behind the end of their form.

A test holds the lock of the source, so a real write waits for it.
"""

from time import monotonic
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from battodo.lock import SourceLock
from tests.pinned_keys import quick_tick

from .apps import todo_app
from .closes import after_real_keys, key_at, unchanged, written
from .command_guard_test import FORM
from .command_line_test import state
from .form_command_test import LINES
from .kept_fields import (
    GAP,
    begin_write,
    names_of,
    open_form,
    send,
    stand,
    timed,
)
from .save_command_test import three_steps


class ClosedFormTests(IsolatedAsyncioTestCase):
    """End-to-end tests for keys that come before the form closes."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = three_steps(t)
        t.start = 0.0

    async def test_closed(t) -> None:
        # No key behind a write that closes the form acts on the page.
        for form, (steps, change, below) in LINES.items():
            # The first outcome of a close needs no change.
            keys = () if form.startswith('the close') else change
            for save in (':w\n', ':x\n', ':wq\n', '\x13'):
                if save == ':w\n' and form.startswith('an edit'):
                    continue
                with t.subTest(form, save=save):
                    t.source = three_steps(t)
                    app = todo_app(t, t.source)

                    async with app.run_test(size=(200, 24)) as pilot:
                        with patch('battodo.tui.keys._BURST', 0.0):
                            await pilot.press(*steps, *keys)
                            await unchanged(pilot)
                        t.start = after_real_keys()
                        with SourceLock(t.source):
                            await begin_write(t, pilot, names_of(save))
                            late = timed(t.start + 1, names_of('dx o\nq'))
                            await send(pilot, *late)
                        await unchanged(pilot)
                        ret = (state(app).pages, len(written(t.source)))

                    t.assertIn(ret, [(below, 1), (below[:1], 1)])

    async def test_leave(t) -> None:
        # The keys behind the one that closes the form are a text for the
        # page: a tick right after them asks for the key again.
        quick_tick(t)
        for keys in ('qj', '~j', ':x\nj', 'q '):
            with t.subTest('no key acts on the page', keys=keys):
                t.source = three_steps(t)
                app = todo_app(t, t.source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await open_form(t, pilot)
                    with SourceLock(t.source):
                        await begin_write(t, pilot)
                        names = names_of(keys)
                        await send(pilot, *timed(t.start + 1, names))
                    await unchanged(pilot)
                    ret = stand(app, t.source, t.start)
                    end = t.start + 1 + GAP * len(names)
                    await send(pilot, key_at(end + 2.5, 'space'))
                    await unchanged(pilot)
                    records = len(written(t.source))

                t.assertEqual(ret.state.pages, FORM[:-1])
                t.assertEqual(ret.last_key[0], names[-1])
                t.assertEqual((ret.records, records), (1, 1))

    async def test_key_before_end(t) -> None:
        # The program takes the key behind the form that it was typed for.
        for save, name, code in (
            (':x\n', 'd', None),
            (':x\n', 'q', None),
            ('\x13', 'question_mark', None),
            ('\x13', 'colon', None),
            (':x\n', 'ctrl+q', 0),
        ):
            with t.subTest(save=save, key=name):
                t.source = three_steps(t)
                app = todo_app(t, t.source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await open_form(t, pilot)
                    type_at_end(app, name)
                    with SourceLock(t.source):
                        await begin_write(t, pilot, names_of(save))
                    await unchanged(pilot)
                    ret = state(app)
                    records = len(written(t.source))

                pages = FORM[:-1] if code is None else ret.pages
                t.assertEqual(
                    (ret.code, ret.pages, ret.command), (code, pages, '')
                )
                t.assertEqual(records, 1)


def type_at_end(app: Any, name: str) -> None:
    """Type a key right before the program shows the end of the next write."""
    show_after = app._show_after

    def type_then_show(outcome: object) -> None:
        app.post_message(key_at(monotonic(), name))
        show_after(outcome)

    app._show_after = type_then_show
