"""End-to-end tests of the command that saves a form and keeps it open.

A test of a time gives each key a time of its own, so it does not wait.
"""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from battodo.tui.addition import Addition
from battodo.tui.outcome import Change
from battodo.tui.session import Session
from tests.pinned_keys import quick_tick

from .apps import shown, todo_app
from .closes import no_burst_time, no_text_pause, unchanged, written
from .command_guard_test import FORM
from .command_line_test import TASK_PAGE, State, state
from .form_command_test import EDIT, TEXT
from .form_fields import no_burst, typed
from .save_command_test import three_steps


class SecondWriteTests(IsolatedAsyncioTestCase):
    """End-to-end tests for a change while another write runs."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = three_steps(t)
        begin = Session.begin

        def begin_after_another(session: Session, change: Change) -> bool:
            begin(session, Addition('a-list', 'Another'))
            return begin(session, change)

        t.enterContext(
            patch.object(
                Session,
                'begin',
                autospec=True,
                side_effect=begin_after_another,
            )
        )

    async def test_form(t) -> None:
        # The form keeps the text, and names the write that runs.
        no_burst(t)
        for label, keys in (
            ('the save key', ('ctrl+s',)),
            ('a command', (*':x', 'enter')),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await pilot.press(*EDIT, *TEXT)
                    before = typed(app)
                    await pilot.press(*keys)
                    await unchanged(pilot)
                    ret, after = state(app), typed(app)
                    top = shown(app, '#banner')

                t.assertEqual(ret, State(None, FORM, '', ''))
                t.assertEqual(after, before)
                t.assertEqual(top, RUNS)
                t.assertEqual(written(t.source), [])

    async def test_tick(t) -> None:
        quick_tick(t)
        no_burst_time(t)
        no_text_pause(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('j', 'enter', 'j', 'space')
            await unchanged(pilot)
            ret, top = state(app).pages, shown(app, '#banner')

        t.assertEqual((ret, top), (TASK_PAGE, RUNS))
        t.assertEqual(written(t.source), [])


# What the top says while the other write runs.
RUNS = (
    "adding 'Another': a quit waits for the end of this write, and no other"
    ' write starts before it'
)
