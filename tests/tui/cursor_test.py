"""End-to-end tests of the cursor on a list that is longer than the screen."""

from pathlib import Path
from unittest import IsolatedAsyncioTestCase

from tests.sources import write

from .apps import painted, shown, todo_app
from .closes import (
    after_real_keys,
    close_source,
    key_at,
    no_quiet_time,
    settled,
)
from .form_fields import fill, manage, no_burst, send


class CursorTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.line_list.LineList."""

    def setUp(t) -> None:
        no_burst(t)
        no_quiet_time(t)

    async def test_add(t) -> None:
        for label, keys in (('the home screen', []), ('a list', ['enter'])):
            with t.subTest(label):
                app = todo_app(t, long_source(t), top='60')

                async with app.run_test() as pilot:
                    await pilot.press(*keys, 'o')
                    # The line of the new task comes after the one of Task 40.
                    await fill(pilot, 'A new task', '', '59')
                    await send(pilot)
                    await pilot.pause()
                    ret = painted(app, 'LineList')

                t.assertIn('A new task', ret)

    async def test_close(t) -> None:
        for label, key in (('the home screen', 'j'), ('a list', 'enter')):
            with t.subTest(label):
                app = todo_app(t, long_source(t), top='60')

                async with app.run_test() as pilot:
                    # The cursor goes from Task 40 to the task after it.
                    await pilot.press(key, *'j' * 30, 'enter')
                    await manage(t, pilot, 'd')
                    await send(pilot)
                    await pilot.pause()
                    ret = painted(app, 'LineList')

                t.assertNotIn('Task 40', ret)
                t.assertIn('Task 41', ret)

    async def test_resize(t) -> None:
        for label, keys in (('the home screen', []), ('a list', ['enter'])):
            with t.subTest(label):
                app = todo_app(t, long_source(t), top='60')

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*keys, 'G')
                    before = painted(app, 'LineList')
                    await pilot.resize_terminal(80, 23)
                    await pilot.pause()
                    ret = painted(app, 'LineList')

                t.assertIn('Task 49', before)
                t.assertIn('Task 49', ret)

    async def test_scrolled_away(t) -> None:
        app = todo_app(t, long_source(t), top='60')

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('G')
            app.screen.query_one('LineList').scroll_home(animate=False)
            await pilot.pause()
            away = painted(app, 'LineList')
            await pilot.resize_terminal(80, 23)
            await pilot.pause()
            ret = painted(app, 'LineList')

        t.assertNotIn('Task 49', away)
        t.assertIn('Task 49', ret)


class HintTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the cursor below the line of a key."""

    async def test_cursor(t) -> None:
        start = after_real_keys()
        app = todo_app(t, long_source(t), top='60')

        async with app.run_test() as pilot:
            app.post_message(key_at(start, 'G'))
            app.post_message(key_at(start + 0.125, 'q'))
            await settled(pilot)
            await pilot.pause()
            hint = shown(app, '#message')
            ret = painted(app, 'LineList')

        t.assertEqual(hint, 'Press ctrl+q to quit, or type :q.')
        t.assertIn('Task 49', ret)

    async def test_late_layout(t) -> None:
        app = todo_app(t, long_source(t), top='60')

        async with app.run_test() as pilot:
            await pilot.press('G')
            before = painted(app, 'LineList')
            # On a busy machine, the banner takes its line after the last
            # scroll.
            app.screen.query_one('#banner').display = True
            await pilot.pause()
            ret = painted(app, 'LineList')

        t.assertIn('Task 49', before)
        t.assertIn('Task 49', ret)


def long_source(t: IsolatedAsyncioTestCase) -> Path:
    """A source with a list of 40 tasks, from Task 10 to Task 49."""
    source = close_source(t)
    lines = (
        f'- [ ] Task {number} [P:{99 - number}] [ID:ab12{number}]'
        for number in range(10, 50)
    )
    write(source, 'a-list', *lines)
    return source
