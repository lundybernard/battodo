"""End-to-end tests of a click on the save key in the footer of a form."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from battodo.tui.app import TodoApp
from tests.pinned_keys import show_entries

from .apps import shown, todo_app
from .closes import (
    after_real_keys,
    close_source,
    exact_paint_time,
    key_at,
    unchanged,
    written,
)
from .form_fields import forms, manage
from .tick_test import click_key, press_at

CLOSED = [('TaskCompleted', 'task/ab12cd', 'agent', 'tui')]


class FormClickTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.app.TodoApp.simulate_key."""

    def setUp(t) -> None:
        t.source = close_source(t)

    async def test_time(t) -> None:
        start = after_real_keys()
        exact_paint_time(t, start)
        wait = 'This form just opened. Wait, then press ctrl+s again.'
        for label, time, clicks, expected in (
            ('an early click', 0.1, True, (1, wait, [])),
            ('a later click', 0.6, True, (0, '', CLOSED)),
            ('the key itself', 0.1, False, (0, '', CLOSED)),
        ):
            with t.subTest(label):
                source = close_source(t)
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter')
                    # The form stands painted at `start` too.
                    await press_at(pilot, start + 0.03125, 'd')
                    if clicks:
                        click_at(app, start + time, 'ctrl+s')
                    else:
                        app.post_message(key_at(start + time, 'ctrl+s'))
                    await unchanged(pilot)
                    line = shown(app, '#message')
                    ret = (forms(app), line, written(source))

                t.assertEqual(ret, expected)

    async def test_footer(t) -> None:
        show_entries(t, 'save')
        # Each page stands painted long before the click.
        exact_paint_time(t, 0.0)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await manage(t, pilot, 'j', 'enter', 'd')
            await click_key(pilot, 'ctrl+s')
            await unchanged(pilot)
            ret = written(t.source)

        t.assertEqual(ret, CLOSED)


def click_at(app: TodoApp, time: float, name: str) -> None:
    """Do what the footer does for a click on the key `name` at `time`."""
    with patch('battodo.tui.app.Key', autospec=True) as new_key:
        new_key.return_value = key_at(time, name)
        app.simulate_key(name)
