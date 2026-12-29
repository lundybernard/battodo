"""End-to-end tests of a click on the bottom row of a form."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from battodo.tui.app import TodoApp
from tests.pinned_keys import show_entries

from .apps import painted, shown, todo_app
from .closes import (
    after_real_keys,
    close_source,
    exact_paint_time,
    key_at,
    unchanged,
    written,
)
from .command_line_test import command
from .form_fields import forms, manage
from .tick_test import click_key, press_at

EARLY = 'Too soon. Wait, then click again.'
CLOSED = [('TaskCompleted', 'task/ab12cd', 'agent', 'tui')]


class FormClickTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.app.TodoApp.simulate_key."""

    def setUp(t) -> None:
        t.source = close_source(t)

    async def test_time(t) -> None:
        start = after_real_keys()
        exact_paint_time(t, start)
        for label, name, time, clicks, expected in (
            ('an early click', 'ctrl+s', 0.1, True, (1, EARLY, [])),
            ('a later click', 'ctrl+s', 0.6, True, (0, '', CLOSED)),
            ('the key itself', 'ctrl+s', 0.1, False, (0, '', CLOSED)),
            ('an early click', 'escape', 0.1, True, (1, EARLY, [])),
            ('a later click', 'escape', 0.6, True, (0, '', [])),
            ('the key itself', 'escape', 0.1, False, (0, '', [])),
        ):
            with t.subTest(label, key=name):
                source = close_source(t)
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter')
                    # The form stands painted at `start` too.
                    await press_at(pilot, start + 0.03125, 'd')
                    if clicks:
                        click_at(app, start + time, name)
                    else:
                        app.post_message(key_at(start + time, name))
                    await unchanged(pilot)
                    line = shown(app, '#message')
                    ret = (forms(app), line, written(source))

                t.assertEqual(ret, expected)

    async def test_narrow(t) -> None:
        start = after_real_keys()
        exact_paint_time(t, start)
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 10)) as pilot:
            await pilot.press('j', 'enter')
            await press_at(pilot, start + 0.03125, 'd')
            click_at(app, start + 0.125, 'question_mark')
            await unchanged(pilot)
            ret = painted(app, '#message').strip()

        t.assertEqual(ret, EARLY)

    async def test_no_wait(t) -> None:
        start = after_real_keys()
        exact_paint_time(t, start)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter')
            click_at(app, start + 0.0625, 'd')
            await unchanged(pilot)
            opened = (forms(app), helps(app))
            await press_at(pilot, start + 0.125, 'question_mark')
            during = (forms(app), helps(app))
            click_at(app, start + 0.25, 'escape')
            await unchanged(pilot)
            closed = (forms(app), helps(app))
            await press_at(pilot, start + 0.3125, 'colon')
            lines = [command(app) != '']
            click_at(app, start + 0.4375, 'click')
            await unchanged(pilot)
            lines.append(command(app) != '')

        for label, ret, expected in (
            ('a click on a page', opened, (1, False)),
            ('the key of the help', during, (1, True)),
            ('a click in the help', closed, (1, False)),
            ('a click with an open command line', lines, [True, False]),
        ):
            with t.subTest(label):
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


def helps(app: TodoApp) -> bool:
    """Whether the help of a form shows."""
    return any(each.display for each in app.screen.query('FormHelp'))


def click_at(app: TodoApp, time: float, name: str) -> None:
    """Do what the footer does for a click on the key `name` at `time`."""
    with patch('battodo.tui.app.Key', autospec=True) as new_key:
        new_key.return_value = key_at(time, name)
        app.simulate_key(name)
