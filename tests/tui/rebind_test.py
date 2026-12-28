"""End-to-end tests of a change of the key table.

Each test changes rows of the table, as a user of the repository does.
"""

from functools import partial
from pathlib import Path
from time import monotonic
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from battodo.lock import SourceLock
from battodo.tui.app import TodoApp
from battodo.tui.task_screen import TaskScreen
from tests.pinned_keys import PINNED, pin_keys
from tests.sources import source_dir, write

from .add_test import LOOP, writes
from .apps import footer, shown, table_app
from .closes import (
    after_real_keys,
    key_at,
    no_quiet_time,
    settled,
    unchanged,
    until,
    written,
)
from .form_fields import fill, forms, no_burst, send, typed
from .outline_test import TASK, THREE
from .tick_test import click_key, press_at

SWAPPED = {
    **PINNED,
    'done': ('x',),
    'scratch': ('d',),
    'edit': ('m',),
    'edit_subtask': ('e',),
    'note_subtask': ('w',),
    'add': ('c',),
    'tick': ('t',),
    'yes': ('o',),
    'save': ('f2',),
    'leave': ('f3',),
}
SECOND = {**PINNED, 'add': ('o', 'n'), 'save': ('ctrl+s', 'f2')}


class RebindTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.key_table.TABLE with other keys."""

    maxDiff = None

    async def asyncSetUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        no_burst(t)

    async def test_swap(t) -> None:
        no_quiet_time(t)
        pin_keys(t, SWAPPED)
        for label, key, selector, expected in (
            ('done', 'x', '#question', 'Complete this task?'),
            (
                'scratch',
                'd',
                '#question',
                'Scratch this task? It then closes without a completion.',
            ),
            (
                'the text that names a key',
                'x',
                '#keys',
                'Press o to confirm, or n to go back.',
            ),
            ('edit', 'm', '#target', 'Edit task'),
            ('edit_subtask', 'e', '#target', 'Edit subtask'),
        ):
            with t.subTest(label):
                app = table_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter', key)
                    await pilot.pause()
                    ret = first_line(app, selector)

                t.assertEqual(ret, expected)

        with t.subTest('the footer, and a key that the table leaves out'):
            app = table_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press('j', 'enter')
                keys = await footer(pilot)
                await pilot.press('o')
                await unchanged(pilot)
                count = forms(app)

            t.assertEqual(
                keys,
                [
                    't Tick',
                    'm/e Edit',
                    'c New',
                    'x Done',
                    'd Scratch',
                    'i Info',
                    'h Back',
                    '? Help',
                    'q Quit',
                ],
            )
            t.assertEqual(count, 0)

        with t.subTest('a form'):
            app = table_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press('c')
                keys = await footer(pilot)
                await fill(pilot, 'A title')
                await pilot.press('ctrl+s')
                await unchanged(pilot)
                before = len(written(t.source))
                await send(pilot, 'f2')
                after = len(written(t.source))

            t.assertEqual(keys, ['⏎ f2 Save', 'f3 Back'])
            t.assertEqual((before, after), (0, 1))

    async def test_leave(t) -> None:
        start = after_real_keys()
        pin_keys(t, SWAPPED)
        app = table_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('c')
            await fill(pilot, 'A title')
            await press_at(pilot, start, 'f3')
            await unchanged(pilot)
            before = forms(app)
            await press_at(pilot, start + 3, 'f3')
            await unchanged(pilot)
            after = forms(app)

        # The first press asks for a second one: the form holds a text.
        t.assertEqual((before, after), (1, 0))

    async def test_tick_before_the_page_shows(t) -> None:
        pin_keys(t, SWAPPED)
        app = table_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j')
            app.post_message(key_at(monotonic() - 1, 'enter'))
            await pilot.pause()
            await settled(pilot)
            page = app.screen
            assert isinstance(page, TaskScreen)
            await press_at(pilot, page._shown_at, 't')
            await unchanged(pilot)
            ret = (shown(app, '#banner'), len(written(t.source)))

        t.assertEqual(
            ret, ('Press t a second time, after 1 second without a key.', 0)
        )

    async def test_guard(t) -> None:
        start = after_real_keys()
        pin_keys(t, SWAPPED)
        # The hint after an early key, then the count of the records and of
        # the forms after the same key at a later time. A key of an edit is
        # early for longer than the other keys.
        for label, before, wait, key, selector, expected in (
            (
                'add',
                'j',
                0.125,
                'c',
                '#banner',
                ('Wait 1 second without a key, then press c again.', 0, 1),
            ),
            (
                'edit',
                'r',
                1,
                'm',
                '#banner',
                ('Wait 2 seconds without a key, then press m again.', 0, 1),
            ),
            (
                'note_subtask',
                'j',
                0.125,
                'w',
                '#banner',
                ('Wait 1 second without a key, then press w again.', 0, 1),
            ),
            (
                'tick',
                'r',
                0.125,
                't',
                '#banner',
                ('Wait 2 seconds without a key, then press t again.', 1, 0),
            ),
            (
                'yes',
                'x',
                0.125,
                'o',
                '#keys',
                ('Wait 1 second without a key, then press o again.', 1, 0),
            ),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', TASK, *THREE)
                app = table_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter')
                    await press_at(pilot, start, before)
                    await press_at(pilot, start + wait, key)
                    await unchanged(pilot)
                    hint = shown(app, selector)
                    await press_at(pilot, start + wait + 3, key)
                    await unchanged(pilot)
                    ret = (hint, len(written(source)), forms(app))

                t.assertEqual(ret, expected)

    async def test_tick(t) -> None:
        start = after_real_keys()
        # A key that types no character, and one that types its own name.
        for key in ('f5', 't'):
            hint = (
                f'Wait 2 seconds without a key, then press {key} again.',
                0,
            )
            second = (
                f'Press {key} a second time, after 1 second without a key.'
            )
            pin_keys(t, {**PINNED, 'tick': (key,)})

            with t.subTest(
                'a press ticks, but not soon after a text', key=key
            ):
                source = source_dir(t)
                write(source, 'a-list', TASK, *THREE)
                app = table_app(t, source)
                ret = []

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter')
                    for time, name in (
                        (0.0, 'r'),
                        (1.0, 'j'),
                        (1.875, key),
                        (3.0, key),
                    ):
                        await press_at(pilot, start + time, name)
                        await unchanged(pilot)
                        ret.append(
                            (shown(app, '#banner'), len(written(source)))
                        )

                ticked = ("'Two' is completed", 1)
                t.assertEqual(ret, [('', 0), ('', 0), hint, ticked])

            with t.subTest('a click on the footer never ticks', key=key):
                source = source_dir(t)
                write(source, 'a-list', TASK, *THREE)
                app = table_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter', 'j')
                    await click_key(pilot, key)
                    await unchanged(pilot)
                    clicked = (shown(app, '#banner'), len(written(source)))

                t.assertEqual(clicked, (second, 0))

            with t.subTest('two clicks that wait together', key=key):
                source = source_dir(t)
                write(source, 'a-list', TASK, *THREE)
                app = table_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter', 'j')
                    # What a click on the footer calls.
                    app.simulate_key(key)
                    app.simulate_key(key)
                    await unchanged(pilot)
                    clicked = (shown(app, '#banner'), len(written(source)))

                t.assertEqual(clicked, (f'{second} 2 keys refused.', 0))

    async def test_character(t) -> None:
        start = after_real_keys()
        pin_keys(t, {**PINNED, 'add': ('question_mark',), 'yes': ('slash',)})
        app = table_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            page_keys = await footer(pilot)
            await press_at(pilot, start, 'j')
            await press_at(pilot, start + 0.125, 'question_mark')
            await unchanged(pilot)
            page_hint = shown(app, '#hint')
            await press_at(pilot, start + 3, 'enter')
            await press_at(pilot, start + 6, 'd')
            await unchanged(pilot)
            prompt = shown(app, '#keys')
            await press_at(pilot, start + 6.125, 'slash')
            await unchanged(pilot)
            question_hint = shown(app, '#keys')

        t.assertIn('? New', page_keys)
        t.assertEqual(
            page_hint, 'Wait 1 second without a key, then press ? again.'
        )
        t.assertEqual(prompt, 'Press / to confirm, or n to go back.')
        t.assertEqual(
            question_hint, 'Wait 1 second without a key, then press / again.'
        )

    async def test_quit(t) -> None:
        start = after_real_keys()
        # A `q` is a letter of a title too, so it ends no form.
        pin_keys(t, {**PINNED, 'quit': ('f10', 'q')})
        with t.subTest('during a write'):
            app = f10_app(t, t.source)

            async with app.run_test() as pilot:
                await pilot.press('o')
                await fill(pilot, 'A title')
                with SourceLock(t.source):
                    await pilot.press('enter')
                    await until(partial(writes, app))
                    await pilot.press('f10')
                    during = app.return_code
                await unchanged(pilot)
                after = app.return_code

            t.assertEqual((during, after), (None, 0))
            t.assertEqual(len(written(t.source)), 1)

        with t.subTest('soon after an Enter'):
            app = f10_app(t, t.source)

            # The timer of the wait never ends here.
            with patch(LOOP, autospec=True):
                async with app.run_test() as pilot:
                    await pilot.press('o')
                    await fill(pilot, 'A title')
                    with patch('battodo.tui.keys._BURST', 0.25):
                        await press_at(pilot, start, 'enter')
                        await press_at(pilot, start + 0.125, 'f10')
                        await unchanged(pilot)
                    ret = (forms(app), typed(app)[0], app.return_code)

            t.assertEqual(ret, (1, 'A title', None))

        with t.subTest('from a changed form'):
            app = f10_app(t, t.source)

            async with app.run_test() as pilot:
                await pilot.press('o')
                await fill(pilot, 'A title')
                await press_at(pilot, start, 'f10')
                await unchanged(pilot)
                during = app.return_code
                hint = shown(app, '#banner')
                await press_at(pilot, start + 1, 'f10')
                after = app.return_code

            t.assertEqual(
                hint,
                'a change is not saved: press f10 again to quit without it',
            )
            t.assertEqual((during, after), (None, 0))

        with t.subTest('without a focus'):
            app = f10_app(t, t.source)

            async with app.run_test() as pilot:
                await pilot.press('o')
                app.screen.set_focus(None)
                await pilot.press('q', 'q')
                await unchanged(pilot)
                before = (typed(app)[0], app.return_code)
                await fill(pilot, '')
                app.screen.set_focus(None)
                await pilot.press('f10')
                after = app.return_code

            t.assertEqual((before, after), (('q', None), 0))

    async def test_second_key(t) -> None:
        start = after_real_keys()
        pin_keys(t, SECOND)
        for add, save in (('o', 'ctrl+s'), ('n', 'f2')):
            with t.subTest('each key acts', add=add, save=save):
                source = source_dir(t)
                write(source, 'a-list', TASK, *THREE)
                app = table_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    page_keys = await footer(pilot)
                    await press_at(pilot, start, 'j')
                    await press_at(pilot, start + 0.125, add)
                    await unchanged(pilot)
                    hint = shown(app, '#hint')
                    await press_at(pilot, start + 3, add)
                    form_keys = await footer(pilot)
                    await fill(pilot, 'A title')
                    await press_at(pilot, start + 6, save)
                    await unchanged(pilot)
                    count = len(written(source))

                # The footer and the hint name the first key.
                t.assertIn('o New', page_keys)
                t.assertEqual(
                    hint, 'Wait 1 second without a key, then press o again.'
                )
                t.assertEqual(form_keys, ['⏎ ^s Save', 'esc Back'])
                t.assertEqual(count, 1)


def f10_app(t: IsolatedAsyncioTestCase, source: Path) -> TodoApp:
    """The application of a table that holds `f10` as a key of `quit`.

    The class got its `q` at its import. In a form, Textual drops that binding
    before it reads the new keys, so the test binds `f10` itself.
    """
    app = table_app(t, source)
    app.bind('f10', 'quit')
    return app


def first_line(app: TodoApp, selector: str) -> str:
    """The first line of the widget that `selector` names."""
    return shown(app, selector).split('\n')[0].strip()
