"""End-to-end tests of a line with a choice, in a form of any kind."""

from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.events import AppBlur, AppFocus, Key, Paste
from textual.pilot import Pilot

from battodo.tui.addition import Addition
from battodo.tui.form_page import AdditionPage, Field
from battodo.tui.forms import FormScreen
from tests.sources import source_dir, write

from .apps import footer, painted, shown, todo_app
from .closes import after_real_keys, unchanged
from .form_fields import edit, focused, forms, in_field, no_burst, typed
from .outline_test import TASK
from .tick_test import press_at

CHOICES = (('a', 'first'), ('b', 'second'), ('c', 'third'))
CHOICE = Field('outcome', 'Outcome', '', 'b', 'b', CHOICES)
CHOOSE = 'Press right or left to choose. ctrl+s saves.'
UNDONE = 'The edit of Outcome is undone. ctrl+r redoes it.'
REDONE = 'The edit of Outcome is redone. u undoes it.'


class ChoicePage(AdditionPage):
    """The page of a form whose first line has a choice."""

    @property
    def starts_in_edit(self) -> bool:
        """No: the first line has no field to edit."""
        return False

    @property
    def fields(self) -> tuple[Field, ...]:
        """The choice, then the fields of a new task."""
        return (CHOICE, *super().fields)


class FormChoiceTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.form_field.FormChoice."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK)
        no_burst(t)

    async def test_choose(t) -> None:
        for keys, expected in (
            (('right',), 'c'),
            (('l',), 'c'),
            (('left',), 'a'),
            (('h',), 'a'),
            (('left', 'right'), 'b'),
            # No key goes round from one end to the other.
            (('right',) * 6, 'c'),
            (('left',) * 6, 'a'),
        ):
            with t.subTest(keys=keys):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await open_form(pilot)
                    await pilot.press(*keys)
                    ret = (typed(app)[0], message(pilot))

                t.assertEqual(ret, (expected, ''))

    async def test_other_keys(t) -> None:
        for key in ('enter', 'e', 'i', 'space', 'x'):
            with t.subTest('a key that chooses nothing', key=key):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await open_form(pilot)
                    await pilot.press(key)
                    ret = await state(pilot)

                t.assertEqual(ret, ('b', False, 0, CHOOSE))

        with t.subTest('a paste'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await open_form(pilot)
                app.post_message(Paste('hello'))
                await pilot.pause()
                ret = await state(pilot)

            t.assertEqual(ret, ('b', False, 0, CHOOSE))

        for key in ('right', 'l', 'left', 'h'):
            with t.subTest('a line without a choice', key=key):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await open_form(pilot)
                    await pilot.press('j', key)
                    choice, *_ = await state(pilot)

                t.assertEqual(choice, 'b')

    async def test_refused_after_undo(t) -> None:
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=(80, 24)) as pilot:
            await open_form(pilot)
            # An event takes its time when it is made.
            for new in (lambda: Key('enter', '\r'), lambda: Paste('hello')):
                await pilot.press('left', 'u')
                app.post_message(new())
                await unchanged(pilot)
                ret.append(message(pilot))

        t.assertEqual(ret, [CHOOSE, CHOOSE])

    async def test_look(t) -> None:
        for width, expected in (
            (80, ['Outcome      ( ) first  (x) second  ( ) third']),
            (
                40,
                [
                    'Outcome      ( ) first  (x) second',
                    '             ( ) third',
                ],
            ),
        ):
            with t.subTest('each choice stands on one line', width=width):
                app = todo_app(t, t.source)

                async with app.run_test(size=(width, 24)) as pilot:
                    await open_form(pilot)
                    lines = painted(app, 'FormRow').splitlines()

                ret = [line.rstrip() for line in lines]
                t.assertEqual(ret, expected)

        with t.subTest('the mark follows the keys'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await open_form(pilot)
                await pilot.press('right')
                line = painted(app, 'FormRow').rstrip()

            t.assertEqual(
                line, 'Outcome      ( ) first  ( ) second  (x) third'
            )

    async def test_undo(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await open_form(pilot)
            # The second `left` changes nothing, so it is no step.
            await pilot.press('left', 'left', 'right')
            ret = []
            for key in ('u', 'u', 'u', 'ctrl+r'):
                await pilot.press('G', key)
                ret.append((typed(app)[0], message(pilot)))
            line = focused(app)

        t.assertEqual(
            ret,
            [
                ('a', UNDONE),
                ('b', UNDONE),
                ('b', 'This form has no edit to undo.'),
                ('a', REDONE),
            ],
        )
        t.assertEqual(line, 0)

    @patch('battodo.tui.keys._BURST', 0.05)
    async def test_text(t) -> None:
        app, start = todo_app(t, t.source), after_real_keys()
        ret = []

        async with app.run_test(size=(80, 24)) as pilot:
            await open_form(pilot)
            # A `u` right behind another key is a letter of a text.
            for time, key in ((0, 'right'), (1, 'm'), (1.01, 'u'), (2, 'u')):
                await press_at(pilot, start + time, key)
                ret.append(typed(app)[0])

        t.assertEqual(ret, ['c', 'c', 'c', 'b'])

    async def test_lost_focus(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await open_form(pilot)
            await pilot.press('right')
            # The user presses the `u`, and leaves the terminal.
            app.post_message(Key('u', 'u'))
            app.post_message(AppBlur())
            await unchanged(pilot)
            ret = [typed(app)[0]]
            app.post_message(AppFocus())
            await unchanged(pilot)
            await pilot.press('u')
            ret.append(typed(app)[0])

        t.assertEqual(ret, ['c', 'b'])

    async def test_leave(t) -> None:
        for keys, expected in (
            (('q',), 0),
            (('escape',), 0),
            (('right', 'left', 'q'), 0),
            (('right', 'q'), 1),
            (('right', 'escape'), 1),
        ):
            with t.subTest('only a changed choice keeps the form', keys=keys):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await open_form(pilot)
                    await pilot.press(*keys)
                    await unchanged(pilot)
                    ret = forms(app)

                t.assertEqual(ret, expected)

    async def test_focus(t) -> None:
        with t.subTest('a move from field to field passes the choice'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await open_form(pilot)
                await pilot.press('j')
                await edit(pilot)
                await pilot.press('shift+tab')
                ret = (focused(app), in_field(app))
                last = len(typed(app)) - 1

            t.assertEqual(ret, (last, True))

        with t.subTest('a click on a choice'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await open_form(pilot)
                await pilot.click('FormRow', offset=(16, 0))
                edits, text = in_field(app), typed(app)[0]

            t.assertEqual((edits, text), (False, 'b'))

    async def test_footer(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await open_form(pilot)
            ret = await footer(pilot)

        t.assertEqual(ret, ['→ Next', '← Previous', '^s Save', 'esc Back'])


async def open_form(pilot: Pilot[None]) -> None:
    """Show a form of `ChoicePage`: no key of the program opens one."""
    app: Any = pilot.app
    page = ChoicePage(Addition('a-list'), 'agent', app._session.add)
    await app.push_screen(
        FormScreen(page, app._session, app.screen, app._note)
    )
    await unchanged(pilot)


def message(pilot: Pilot[None]) -> str:
    """The text of the last row."""
    return shown(pilot.app, '#message').strip()


async def state(pilot: Pilot[None]) -> tuple[str, bool, int, str]:
    """The choice, whether a field has the focus, its row and the last row."""
    await unchanged(pilot)
    app: Any = pilot.app
    return typed(app)[0], in_field(app), focused(app), message(pilot)
