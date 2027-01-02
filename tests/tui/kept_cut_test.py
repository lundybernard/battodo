"""End-to-end tests for the keys of a write that a form does not do after it.

A test holds the lock of the source, so a real write waits for it.
"""

from dataclasses import replace
from time import monotonic
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.app import App
from textual.events import Paste
from textual.pilot import Pilot

from battodo.item import Item
from battodo.lib import get_item, update_item
from battodo.lock import SourceLock
from battodo.receipt import TaskReceipt
from battodo.tui import kept_keys
from tests.cli.cli_runner import run_cli
from tests.environment import SOURCE_VAR

from .apps import shown, todo_app
from .closes import key_at, unchanged, until
from .command_guard_test import FORM
from .command_line_test import state
from .form_fields import form_rows
from .form_screen_test import LOST
from .kept_fields import (
    GAP,
    WRITE,
    Stand,
    begin_write,
    kept,
    names_of,
    open_form,
    send,
    stand,
    take,
    timed,
)
from .save_command_test import three_steps

UPDATE = 'battodo.tui.session.update_item'
# The title of the changed form, on its line.
START = (0, False, 'A taskx')
WARNING = 'a warning of the write'
# Keys that drop the text, change it, or leave the form.
REFUSED = (':q!\n', 'iz\x13', 'jQ', 'q')


class CutKeysTests(IsolatedAsyncioTestCase):
    """End-to-end tests for keys that are lost during the write of `:w`."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = three_steps(t)
        t.start = 0.0

    async def test_grouped(t) -> None:
        # Two keys that come at once can be a paste.
        for label, names, gaps in (
            ('the first two keys', ('i', 'x'), (0, 0.03125)),
            ('later keys', ('j', 'i', 'x'), (0, 0.5, 0.53125)),
        ):
            with t.subTest('no key acts', fast=label):
                t.source = three_steps(t)
                app = todo_app(t, t.source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await open_form(t, pilot)
                    with SourceLock(t.source):
                        await begin_write(t, pilot)
                        times = [t.start + 1 + gap for gap in gaps]
                        await send(pilot, *map(key_at, times, names))
                    await unchanged(pilot)
                    ret = stand(app, t.source, t.start)

                t.assertEqual((ret.place, ret.state.message), (START, LOST))
                t.assertEqual(ret.last_key, (names[-1], 1 + gaps[-1]))
                t.assertEqual(ret.text_time, 1 + gaps[-1])

    async def test_paste(t) -> None:
        async def paste(pilot: Pilot[None]) -> None:
            event = Paste('pasted')
            event.time = t.start + 3
            pilot.app.post_message(event)
            await pilot.pause()

        for names in ((), ('i',)):
            with t.subTest('nothing acts', before=names):
                t.source = three_steps(t)

                ret = await kept(t, *names, also=paste)

                t.assertEqual((ret.place, ret.state.message), (START, LOST))

    async def test_limits(t) -> None:
        for name, value in (('_LIMIT', 1), ('_LONGEST', float('-inf'))):
            with (
                t.subTest('no key acts', limit=name),
                patch(f'battodo.tui.kept_keys.{name}', value),
            ):
                t.source = three_steps(t)

                ret = await kept(t, 'j', 'j')

                t.assertEqual((ret.place, ret.state.message), (START, LOST))

    async def test_chain(t) -> None:
        # The keys behind a second write can be too old at its end.
        writes = []

        def age(*args: Any, **given: Any) -> TaskReceipt:
            writes.append(args)
            if len(writes) == 2:
                kept_keys._LONGEST = float('-inf')
            return update_item(*args, **given)

        t.enterContext(patch.object(kept_keys, '_LONGEST', kept_keys._LONGEST))
        t.enterContext(patch(UPDATE, autospec=True, side_effect=age))

        ret = await kept(t, *names_of('iy~:w\niz~:w\nj'))

        t.assertEqual(ret.place, (0, False, 'A taskxy'))
        t.assertEqual((ret.records, ret.state.message), (2, LOST))

    async def test_message(t) -> None:
        # The user reads the message before another key acts.
        t.enterContext(patch(UPDATE, autospec=True, side_effect=warned))
        for keys in ('jQ', ':q\n', ':qa\n', 'iz~:w\n', ':q!\n', 'Q', 'Q:q!\n'):
            with t.subTest('the form stays', keys=keys):
                t.source = three_steps(t)
                app = todo_app(t, t.source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await open_form(t, pilot)
                    with SourceLock(t.source):
                        await begin_write(t, pilot)
                        await send(pilot, *timed(t.start + 1, names_of(keys)))
                    await unchanged(pilot)
                    top = shown(app, '#banner')
                    ret = stand(app, t.source, t.start)

                t.assertEqual((ret.state.code, ret.records), (None, 1))
                t.assertEqual((ret.place, ret.state.message), (START, LOST))
                t.assertIn(WARNING, top)

    async def test_refused(t) -> None:
        # No key acts on a text that is not saved.
        def read(*args: Any, **given: Any) -> Item:
            with SourceLock(t.source):
                return get_item(*args, **given)

        t.enterContext(
            patch(
                'battodo.tui.session.get_item', autospec=True, side_effect=read
            )
        )
        for keys in REFUSED:
            with t.subTest('the text stays', keys=keys):
                ret = await t.after_refusal(keys, other_writer=True)

                t.assertEqual((ret.state.pages, ret.place), (FORM, START))
                t.assertEqual((ret.state.message, ret.records), (LOST, 1))

    async def test_failure(t) -> None:
        # The form cannot know what the write did.
        def fail(*args: Any, **given: Any) -> None:
            with SourceLock(t.source):
                raise OSError(5, 'an error of the write')

        t.enterContext(patch(UPDATE, autospec=True, side_effect=fail))
        for keys in REFUSED:
            with t.subTest('the text stays', keys=keys):
                ret = await t.after_refusal(keys, other_writer=False)

                t.assertEqual((ret.state.pages, ret.place), (FORM, START))
                t.assertEqual((ret.state.message, ret.records), (LOST, 0))

    async def after_refusal(t, keys: str, *, other_writer: bool) -> Stand:
        """What stands after keys during a write that btodo refuses."""
        t.source = three_steps(t)
        app = todo_app(t, t.source)
        update = ['task', 'ab12cd', 'update', '--due', '2026-10-01']

        async with app.run_test(size=(200, 24)) as pilot:
            await open_form(t, pilot)
            if other_writer:
                run_cli(update, {SOURCE_VAR: str(t.source)})
            with SourceLock(t.source):
                await begin_write(t, pilot)
                await send(pilot, *timed(t.start + 1, names_of(keys)))
            await unchanged(pilot)
            return stand(app, t.source, t.start)

    async def test_other_text(t) -> None:
        # A field shows another text than the user left there.
        ret = await kept(t, 'j', 'i', *'20260912', 'escape', *WRITE, 'j')

        t.assertEqual(ret.texts[:2], ['A taskx', '2026-09-12'])
        t.assertEqual((ret.focus, ret.state.message), (1, LOST))

        with t.subTest('a title loses its outer space'):
            t.source = three_steps(t)

            ret = await kept(t, *names_of('iz ~:w\nid'))

            t.assertEqual(ret.place, (0, False, 'A taskxz'))
            t.assertEqual((ret.records, ret.state.message), (2, LOST))

    async def test_refused_save(t) -> None:
        # The form refuses an empty title, and the focus goes to its line.
        ret = await kept(t, *names_of('i<<<<<<<~jj:w\ni5~:w\n'))

        t.assertEqual(ret.place, (0, False, ''))
        t.assertEqual((ret.records, ret.state.message), (1, LOST))

    async def test_help_closes(t) -> None:
        # The rows show again first, and the user did not see them.
        ret = await kept(t, *names_of('j?~jj'))

        t.assertEqual(ret.place, (1, False, 'A taskx'))
        t.assertEqual(ret.state.message, LOST)

    async def test_focus(t) -> None:
        def click(name: str, place: int) -> list[Any]:
            return [(name, place)]

        there = [*click('FormField', 1), *'big']
        for label, steps, acts in (
            ('a click on another field', click('FormField', 1), False),
            ('a click and back', [*there, *click('LineLabel', 0)], False),
            ('a click on another line', click('LineLabel', 2), False),
            ('a click on the same line', click('LineLabel', 0), True),
            ('the terminal goes and comes back', ['blur', 'focus'], True),
            ('the terminal goes', ['blur'], False),
        ):
            with t.subTest(label, acts=acts):
                t.source = three_steps(t)
                app = todo_app(t, t.source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await open_form(t, pilot)
                    before = typed_title(app)
                    with SourceLock(t.source):
                        await begin_write(t, pilot)
                        await send(pilot, key_at(t.start + 1, 'u'))
                        for n, step in enumerate(steps):
                            await take(
                                pilot, step, t.start + 1 + GAP * (n + 1)
                            )
                    await unchanged(pilot)
                    ret = stand(app, t.source, t.start)

                # The key of the test takes the last edit back.
                expected = 'A task' if acts else before
                t.assertEqual(ret.texts[0], expected)
                t.assertEqual(ret.texts[1:3], ['', ''])
                t.assertEqual(ret.state.message == LOST, not acts)

    async def test_click_after_write(t) -> None:
        # The click comes behind the write, and before the first key acts.
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await open_form(t, pilot)
            form: Any = app.screen
            label = form.query('LineLabel')[2]
            follow = form.follow

            def follow_then_click(outcome: object) -> None:
                follow(outcome)
                form.set_focus(label)

            form.follow = follow_then_click
            with SourceLock(t.source):
                await begin_write(t, pilot)
                await send(pilot, *timed(t.start + 1, 'iz'))
            await unchanged(pilot)
            ret = stand(app, t.source, t.start)

        t.assertEqual(ret.place, (2, False, 'A taskx'))
        t.assertEqual(ret.state.message, LOST)

    async def test_no_focus(t) -> None:
        for label, last in (('keys', 'x'), ('a paste', 'paste')):
            with t.subTest('nothing acts', then=label):
                t.source = three_steps(t)
                app = todo_app(t, t.source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await open_form(t, pilot)
                    with SourceLock(t.source):
                        await begin_write(t, pilot)
                        app.screen.set_focus(None)
                        await send(pilot, key_at(t.start + 1, 'i'))
                        await take(pilot, last, t.start + 1 + GAP)
                    await unchanged(pilot)
                    ret = stand(app, t.source, t.start)

                t.assertEqual(ret.texts[0], 'A taskx')
                t.assertEqual((ret.in_field, ret.records), (False, 1))
                t.assertEqual(ret.state.message, LOST)

    async def test_paste_alone(t) -> None:
        # No key waits before the paste, and the focus comes back behind it.
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await open_form(t, pilot)
            with SourceLock(t.source):
                await begin_write(t, pilot)
                app.screen.set_focus(None)
                await take(pilot, 'paste', t.start + 1)
            await unchanged(pilot)
            ret = stand(app, t.source, t.start)

        t.assertEqual((ret.texts[0], ret.state.message), ('A taskx', LOST))

    async def test_question(t) -> None:
        # No kept key answers a question, and none leaves one open.
        for label, names in (
            ('the first key that asks', ('escape',)),
            ('two keys that go back', ('escape', 'escape')),
            ('two keys that quit', ('ctrl+q', 'ctrl+c')),
            ('the same, in turn', ('ctrl+c', 'ctrl+q')),
        ):
            with t.subTest(label):
                t.source = three_steps(t)
                app = todo_app(t, t.source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await open_form(t, pilot)
                    with SourceLock(t.source):
                        await begin_write(t, pilot)
                        await send(pilot, *timed(t.start + 1, names_of('iz~')))
                        for n, name in enumerate(names):
                            time = t.start + 3 + 1.25 * n
                            await send(pilot, key_at(time, name))
                    await unchanged(pilot)
                    ret = stand(app, t.source, t.start)
                    # The next key of the same action asks, and does not act.
                    await send(pilot, key_at(t.start + 6, names[-1]))
                    await unchanged(pilot)
                    last = state(app)

                title = 'A taskxz'
                t.assertEqual(ret.place, (0, False, title))
                t.assertEqual(ret.state.message, LOST)
                t.assertEqual((last.code, last.pages), (None, FORM))
                t.assertIn('again to', last.message)

    async def test_after_cut(t) -> None:
        # The pause counts from the end of the write, not from the last key.
        t.enterContext(patch(UPDATE, autospec=True, side_effect=warned))
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await open_form(t, pilot)
            t.start = monotonic() + 0.125
            with SourceLock(t.source):
                await begin_write(t, pilot)
                await send(pilot, key_at(t.start + 0.375, 'j'))
                await until(lambda: monotonic() > t.start + 1)
                before = monotonic()
            await unchanged(pilot)
            after = monotonic()
            await send(pilot, key_at(before + 0.125, 'i'))
            await unchanged(pilot)
            soon = stand(app, t.source, t.start)
            await send(pilot, key_at(after + 0.625, 'e'))
            await unchanged(pilot)
            ret = stand(app, t.source, t.start)

        t.assertEqual((soon.place, soon.state.message), (START, LOST))
        t.assertEqual(ret.place, (0, True, 'A taskx'))

    async def test_late_key(t) -> None:
        # A key from before the line does not make the pause shorter.
        t.enterContext(patch(UPDATE, autospec=True, side_effect=warned))
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await open_form(t, pilot)
            t.start = monotonic() + 0.125
            with SourceLock(t.source):
                await begin_write(t, pilot)
                await send(pilot, key_at(t.start + 0.375, 'j'))
                await until(lambda: monotonic() > t.start + 1)
                before = monotonic()
            await unchanged(pilot)
            await send(pilot, key_at(before - 0.25, 'k'))
            await send(pilot, key_at(before + 0.3125, 'i'))
            await unchanged(pilot)
            ret = stand(app, t.source, t.start)

        t.assertEqual((ret.place, ret.state.message), (START, LOST))

    async def test_click_on_bottom_row(t) -> None:
        # The row does not show yet what the key before the click does.
        for keys, click in ((':q', 'enter'), (':', 'u'), ('i', 'u')):
            with t.subTest('no key acts', keys=keys, click=click):
                t.source = three_steps(t)
                app = todo_app(t, t.source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await open_form(t, pilot)
                    t.start = monotonic() + 0.125
                    with SourceLock(t.source):
                        await begin_write(t, pilot)
                        late = timed(t.start + 0.5, names_of(keys))
                        await send(pilot, *late)
                        await until(lambda: monotonic() > t.start + 1)
                        app.simulate_key(click)
                        await pilot.pause()
                    await unchanged(pilot)
                    ret = stand(app, t.source, t.start)

                t.assertEqual((ret.place, ret.state.code), (START, None))
                t.assertEqual(ret.state.message, LOST)


def warned(*args: Any, **given: Any) -> TaskReceipt:
    """Write an edit, with a warning in its receipt."""
    return replace(update_item(*args, **given), warnings=(WARNING,))


def typed_title(app: App[None]) -> str:
    """The text of the first field."""
    text: str = form_rows(app).first().text
    return text
