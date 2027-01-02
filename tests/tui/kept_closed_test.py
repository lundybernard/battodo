"""End-to-end tests for the keys of a write behind the end of their form.

A test holds the lock of the source, so a real write waits for it.
"""

from time import monotonic, sleep
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.app import App

from battodo.lib import update_item
from battodo.lock import SourceLock
from battodo.receipt import TaskReceipt
from tests.pinned_keys import quick_tick
from tests.sources import write

from .apps import shown, todo_app
from .closes import (
    after_real_keys,
    key_at,
    no_burst_time,
    no_quiet_time,
    press_with_pause,
    unchanged,
    until,
    written,
)
from .command_guard_test import FORM
from .command_line_test import HOME, TASK_PAGE, state
from .form_command_test import LINES
from .form_screen_test import LOST, mark
from .kept_cut_test import UPDATE
from .kept_fields import (
    DROPPED,
    GAP,
    begin_write,
    names_of,
    open_form,
    send,
    stand,
    take,
    timed,
)
from .last_tick_test import CLOSED, TWO
from .outline_test import TASK
from .save_command_test import three_steps

# The task after the one of `TASK`, with two subtasks to tick.
NEXT = (
    '- [ ] Next task [ID:ne01ab]',
    '    - [ ] Three [ID:ne02ab]',
    '    - [ ] Four [ID:ne03ab]',
)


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
                        said = shown(app, '#banner')

                    t.assertIn(ret, [(below, 1), (below[:1], 1)])
                    t.assertIn(DROPPED, said)

    async def test_row_of_page(t) -> None:
        # The page says what its form lost, until it takes another key.
        for save, keys, count in (
            (':w\n', 'qj', 1),
            (':w\n', 'qQ', 1),
            (':w\n', ':x\nj', 1),
            (':x\n', 'j', 1),
            ('\x13', 'j', 1),
            (':w\n', 'q', 0),
            (':x\n', '', 0),
        ):
            with t.subTest(save=save, keys=keys):
                t.source = three_steps(t)
                app = todo_app(t, t.source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await open_form(t, pilot)
                    with SourceLock(t.source):
                        await begin_write(t, pilot, names_of(save))
                        late = timed(t.start + 1, names_of(keys))
                        await send(pilot, *late)
                    await unchanged(pilot)
                    ret = (state(app).pages, page_line(app))
                    await send(pilot, key_at(t.start + 9, 'j'))
                    await unchanged(pilot)
                    after = page_line(app)

                t.assertEqual(ret, (FORM[:-1], count))
                t.assertEqual(after, 0)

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
            (':x\n', 'j', None),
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
                    lines = page_line(app) if app.is_running else 0
                    records = len(written(t.source))

                pages = FORM[:-1] if code is None else ret.pages
                t.assertEqual(
                    (ret.code, ret.pages, ret.command), (code, pages, '')
                )
                t.assertEqual((records, lines), (1, int(code is None)))

    async def test_repeat_at_end(t) -> None:
        # A repeat of the key that saves is no lost key, also at the end.
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await open_form(t, pilot)
            type_at_end(app, 'ctrl+s')
            with SourceLock(t.source):
                await begin_write(t, pilot, ('ctrl+s',))
            await unchanged(pilot)
            ret = (state(app).pages, page_line(app), len(written(t.source)))

        t.assertEqual(ret, (FORM[:-1], 0, 1))

    async def test_pause_after_repeat(t) -> None:
        # A repeat shows no line, but the page still waits: the user can mean
        # the key for the page.
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await open_form(t, pilot)
            type_at_end(app, 'ctrl+s')
            end = t.start + 3
            with patch('battodo.tui.app.monotonic', return_value=end):
                with SourceLock(t.source):
                    await begin_write(t, pilot, ('ctrl+s',))
                await unchanged(pilot)
            line = page_line(app)
            await send(pilot, key_at(end + 0.25, 'd'))
            await unchanged(pilot)
            soon = state(app).pages
            await send(pilot, key_at(end + 2, 'd'))
            await unchanged(pilot)
            ret = state(app).pages

        t.assertEqual((line, soon, ret), (0, FORM[:-1], FORM))

    async def test_tick_after_repeat(t) -> None:
        # The pause without a line holds for a tick too, also behind a key that
        # moves the cursor.
        quick_tick(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await open_form(t, pilot)
            type_at_end(app, 'ctrl+s')
            end = t.start + 3
            with patch('battodo.tui.app.monotonic', return_value=end):
                with SourceLock(t.source):
                    await begin_write(t, pilot, ('ctrl+s',))
                await unchanged(pilot)
            line = page_line(app)
            await send(pilot, *timed(end + 0.0625, ('j', 'space')))
            await unchanged(pilot)
            soon = len(written(t.source))
            await send(pilot, key_at(end + 2, 'space'))
            await unchanged(pilot)
            ret = (state(app).pages, len(written(t.source)))

        t.assertEqual((line, soon, ret), (0, 1, (TASK_PAGE, 2)))

    async def test_end_of_page(t) -> None:
        # A task page that closes by its own write names no form.
        quick_tick(t)
        no_quiet_time(t)
        no_burst_time(t)
        write(t.source, 'a-list', TASK, CLOSED, TWO)
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await press_with_pause(pilot, 'j', 'l', 'k', 'j', 'space')
            await unchanged(pilot)
            type_at_end(app, 'j')
            await pilot.press('y')
            await unchanged(pilot)
            ret = (state(app).pages, page_line(app))

        t.assertEqual(ret, (HOME, 0))
        t.assertNotEqual(written(t.source), [])

    async def test_page_after_line(t) -> None:
        # The page waits from its line on, not from the last key.
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await open_form(t, pilot)
            t.start = monotonic() + 0.125
            with SourceLock(t.source):
                await begin_write(t, pilot)
                await send(pilot, *timed(t.start + 0.5, ('q', 'j')))
                await until(lambda: monotonic() > t.start + 1)
                before = monotonic()
            await unchanged(pilot)
            after = monotonic()
            await send(pilot, key_at(before + 0.125, 'd'))
            await unchanged(pilot)
            soon = state(app).pages
            await send(pilot, key_at(after + 0.625, 'd'))
            await unchanged(pilot)
            ret = state(app).pages

        t.assertEqual((soon, ret), (FORM[:-1], FORM))

    async def test_next_page(t) -> None:
        # The pause after the line holds on a page that opens within it.
        quick_tick(t)
        for name, pages, records in (('d', FORM, 1), ('space', TASK_PAGE, 2)):
            with t.subTest(key=name):
                t.source = three_steps(t)
                write(t.source, 'a-list', TASK, *NEXT)
                app = todo_app(t, t.source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await pilot.press('enter', 'x')
                    await unchanged(pilot)
                    t.start = after_real_keys()
                    # The time of the line. Each page stands painted before it.
                    end = t.start + 3
                    with patch('battodo.tui.app.monotonic', return_value=end):
                        with SourceLock(t.source):
                            await begin_write(t, pilot, ('ctrl+s',))
                            await send(pilot, key_at(t.start + 0.5, 'j'))
                        await unchanged(pilot)
                    below = (state(app).pages, page_line(app))
                    # A click is no key, and a tick can follow the `j`.
                    await pilot.click('LineList', offset=(5, 0))
                    await unchanged(pilot)
                    await send(pilot, key_at(end + 0.0625, 'j'))
                    await unchanged(pilot)
                    await send(pilot, key_at(end + 0.25, name))
                    await unchanged(pilot)
                    soon = (state(app).pages, len(written(t.source)))
                    await send(pilot, key_at(end + 2.25, name))
                    await unchanged(pilot)
                    ret = (state(app).pages, len(written(t.source)))

                t.assertEqual(below, (['home', 'list'], 1))
                t.assertEqual(soon, (['home', 'list', 'task'], 1))
                t.assertEqual(ret, (['home', 'list', *pages[1:]], records))

    async def test_next_write(t) -> None:
        # The line of one write does not come again after the next one.
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await open_form(t, pilot)
            with SourceLock(t.source):
                await begin_write(t, pilot)
                await take(pilot, 'paste', t.start + 1)
            await unchanged(pilot)
            lost = state(app).message
            await send(pilot, *timed(t.start + 3, names_of('iz~:x\n')))
            await unchanged(pilot)
            ret = (state(app).pages, page_line(app), len(written(t.source)))

        t.assertEqual((lost, ret), (LOST, (FORM[:-1], 0, 2)))

    async def test_held_save(t) -> None:
        # A repeat of the key that saves is no lost key.
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await open_form(t, pilot)
            with SourceLock(t.source):
                await begin_write(t, pilot, names_of(':x\n'))
                times = (0.875, 0.90625, 0.9375)
                await send(
                    pilot, *(key_at(t.start + n, 'enter') for n in times)
                )
            await unchanged(pilot)
            ret = (state(app).pages, page_line(app), len(written(t.source)))

        t.assertEqual(ret, (FORM[:-1], 0, 1))

    async def test_copy(t) -> None:
        # A copy during the write does something.
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await open_form(t, pilot)
            await send(pilot, *timed(t.start, ('i', 'end', 'shift+home')))
            await unchanged(pilot)
            t.start += 3
            with SourceLock(t.source):
                await begin_write(t, pilot, ('ctrl+s',))
                await send(pilot, key_at(t.start + 1, 'ctrl+c'))
                copied = app.clipboard
            await unchanged(pilot)
            ret = (state(app).pages, page_line(app), len(written(t.source)))

        t.assertEqual((copied, ret), ('A taskx', (FORM[:-1], 0, 1)))

    async def test_closing_write(t) -> None:
        # The row promises no key behind a save that closes the form.
        rows: list[str] = []

        def save(*args: Any, **given: Any) -> TaskReceipt:
            if written(t.source):
                form: Any = app.screen
                # Only a failure takes this time. It ends before the limit of
                # `settled`.
                end = monotonic() + 5
                while mark(form, 'kept').is_open and monotonic() < end:
                    sleep(1 / 256)
                rows.append(form._message_row.line)
            return update_item(*args, **given)

        t.enterContext(patch(UPDATE, autospec=True, side_effect=save))
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await open_form(t, pilot)
            with SourceLock(t.source):
                await begin_write(t, pilot)
                await send(pilot, *timed(t.start + 1, names_of('iz~:x\nj')))
            await unchanged(pilot)
            ret = (state(app).pages, page_line(app), len(written(t.source)))

        t.assertEqual(rows, [LOST])
        t.assertEqual(ret, (FORM[:-1], 1, 2))


def page_line(app: App[None]) -> int:
    """How often the page says that the last keys did nothing."""
    return shown(app, '#banner').count(DROPPED)


def type_at_end(app: Any, name: str) -> None:
    """Type a key right before the program shows the end of the next write."""
    show_after = app._show_after

    def type_then_show(outcome: object) -> None:
        app.post_message(key_at(monotonic(), name))
        show_after(outcome)

    app._show_after = type_then_show
