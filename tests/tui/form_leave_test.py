"""End-to-end tests of a key that leaves a field of a form."""

from unittest import IsolatedAsyncioTestCase

from tests.sources import source_dir, write

from .apps import shown, todo_app
from .closes import no_quiet_time, unchanged
from .form_fields import edit, no_burst, not_saved, send
from .form_modes_test import DESCRIPTIONS, FIELDS, edit_field
from .outline_test import TASK, THREE

TASK_FORM = FIELDS['an edit of a task']
DESCRIPTION = DESCRIPTIONS['a description']
NOTE = FIELDS['a note']


class LeftFieldTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the line of a changed field that a key leaves."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        no_quiet_time(t)
        no_burst(t)

    async def _line_after(t, opens: tuple[str, ...], *keys: str) -> str:
        """What the form says after `keys` in the field that `opens` reach."""
        app = todo_app(t, t.source)
        async with app.run_test(size=(80, 24)) as pilot:
            await edit_field(pilot, *opens)
            await pilot.press(*keys)
            await unchanged(pilot)
            return shown(app, '#message').strip()

    async def test_changed(t) -> None:
        for name in ('enter', 'escape', 'tab', 'shift+tab', 'down', 'up'):
            with t.subTest('each key that leaves a field', key=name):
                ret = await t._line_after(TASK_FORM, 'x', name)
                t.assertEqual(ret, not_saved('Title'))

        for name in ('escape', 'tab', 'shift+tab', 'up'):
            with t.subTest('each key that leaves a description', key=name):
                ret = await t._line_after(DESCRIPTION, 'x', name)
                t.assertEqual(ret, not_saved('Description'))

        for form, label in (
            ('a new task', 'Title'),
            ('a new subtask', 'Title'),
            ('an edit of a subtask', 'Title'),
            ('a note', 'Note'),
        ):
            with t.subTest('each form', form=form):
                ret = await t._line_after(FIELDS[form], 'x', 'escape')
                t.assertEqual(ret, not_saved(label))

    async def test_unchanged(t) -> None:
        for label, opens, keys in (
            ('no text', TASK_FORM, ()),
            ('a text that is gone again', TASK_FORM, ('x', 'backspace')),
            ('a space that a save drops', TASK_FORM, ('space',)),
            ('a space in a new title', FIELDS['a new task'], ('space',)),
            ('a line that a save drops', DESCRIPTION, ('enter', 'space')),
        ):
            for name in ('escape', 'tab'):
                with t.subTest(label, key=name):
                    ret = await t._line_after(opens, *keys, name)
                    t.assertEqual(ret, '')

        with t.subTest('the only field of a form keeps the focus'):
            ret = await t._line_after(NOTE, 'x', 'tab')
            t.assertEqual(ret, '')

    async def test_again(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await edit_field(pilot, *TASK_FORM)
            await pilot.press('x', 'escape')
            ret = [shown(app, '#message').strip()]
            await edit(pilot)
            ret.append(shown(app, '#message').strip())
            await pilot.press('escape')
            ret.append(shown(app, '#message').strip())

        line = not_saved('Title')
        t.assertEqual(ret, [line, '', line])

    async def test_changed_parent(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*FIELDS['a new subtask'], 'a')
            write(t.source, 'a-list', TASK.replace('task', 'chore'), *THREE)
            await send(pilot)
            ret = shown(app, '#message').strip()

        # The refusal names no field, and stands in the banner.
        t.assertEqual(ret, '')

    async def test_refusal(t) -> None:
        for label, keys, expected in (
            (
                'a line of the form',
                ('tab', 'x'),
                'a title is needed: type one, then press ctrl+s',
            ),
            ('a banner', ('a', 'tab', 'tab', 'x'), ''),
        ):
            with t.subTest('a refused save keeps its words', refusal=label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*FIELDS['a new task'], *keys)
                    await send(pilot)
                    ret = shown(app, '#message').strip()

                t.assertEqual(ret, expected)
