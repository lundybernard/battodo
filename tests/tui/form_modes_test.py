"""End-to-end tests of the two modes of a form: on a line, and in a field."""

from unittest import IsolatedAsyncioTestCase

from textual.events import Paste

from tests.sources import source_dir, write

from .apps import shown, todo_app
from .closes import after_real_keys, key_at, no_quiet_time, unchanged
from .form_fields import focused, no_burst, typed
from .outline_test import TASK, THREE

FORMS = {
    'the form of a task': ('j', 'enter', 'e'),
    'the form of a subtask': ('j', 'enter', 'E'),
}
EDIT_FIRST = 'Press enter to edit this line.'


class LineTests(IsolatedAsyncioTestCase):
    """End-to-end tests for a form with the focus on a line."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        no_quiet_time(t)
        no_burst(t)

    async def test_letters(t) -> None:
        for form, keys in FORMS.items():
            with t.subTest('no key changes a field', form=form):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*keys)
                    before = typed(app)
                    await pilot.press('backspace', 'delete', 'x', 'space')
                    await unchanged(pilot)
                    ret = (typed(app), shown(app, '#message').strip())

                t.assertEqual(ret, (before, EDIT_FIRST))

    async def test_queued(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*FORMS['the form of a task'])
            before, start = typed(app), after_real_keys()
            # No key waits for the end of the one before it.
            for count, name in enumerate(('x', 'j', 'backspace', 'tab', 'y')):
                app.post_message(key_at(start + count, name))
            await unchanged(pilot)
            ret = typed(app)

        t.assertEqual(ret, before)

    async def test_paste(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*FORMS['the form of a task'])
            before = typed(app)
            app.post_message(Paste('pasted\ntext'))
            await unchanged(pilot)
            ret = (typed(app), shown(app, '#message').strip())

        line = 'Nothing is pasted. Press enter to edit this line first.'
        t.assertEqual(ret, (before, line))

    async def test_moves(t) -> None:
        for keys, expected in (
            (('j',), 1),
            (('down',), 1),
            (('tab',), 1),
            (('j', 'k'), 0),
            (('j', 'up'), 0),
            (('j', 'shift+tab'), 0),
            (('k',), 6),
            (('G',), 6),
            (('end',), 6),
            (('G', 'j'), 0),
            (('G', 'g'), 0),
            (('G', 'home'), 0),
        ):
            with t.subTest('a key goes to a line', keys=keys):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*FORMS['the form of a task'])
                    before = typed(app)
                    # The letter shows that the focus is not in the field.
                    await pilot.press(*keys, 'x')
                    ret = (focused(app), typed(app))

                t.assertEqual(ret, (expected, before))

    async def test_starts(t) -> None:
        for key in ('enter', 'e', 'i'):
            with t.subTest('a key starts an edit', key=key):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*FORMS['the form of a task'])
                    before = typed(app)
                    await pilot.press(key)
                    await unchanged(pilot)
                    await pilot.press('e', 'i', 'j')
                    ret = typed(app)

                t.assertEqual(ret, [f'{before[0]}eij', *before[1:]])
