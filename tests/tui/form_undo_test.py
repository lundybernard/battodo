"""End-to-end tests of an undo and a redo of an edit, on a line of a form."""

from threading import Event
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.events import AppBlur, AppFocus, Key, Paste
from textual.pilot import Pilot

from battodo.tui.form_page import FormPage
from battodo.tui.outcome import Outcome
from tests.sources import source_dir, write

from .apps import painted, shown, todo_app
from .closes import after_real_keys, no_quiet_time, unchanged, until
from .form_fields import (
    edit,
    focused,
    forms,
    in_field,
    labels,
    no_burst,
    not_saved,
    send,
    typed,
)
from .form_modes_test import DESCRIPTIONS, FIELDS
from .outline_test import TASK
from .tick_test import press_at

TASK_FORM = FIELDS['an edit of a task']
DESCRIPTION = DESCRIPTIONS['a description']
EDIT_FIRST = 'Press enter to edit this line.'
TITLE_UNDONE = 'The edit of Title is undone. ctrl+r redoes it.'
TITLE_REDONE = 'The edit of Title is redone. u undoes it.'
DUE_UNDONE = 'The edit of Due is undone. ctrl+r redoes it.'
TEXT_UNDONE = 'The edit of Description is undone. ctrl+r redoes it.'
TEXT_REDONE = 'The edit of Description is redone. u undoes it.'
NO_UNDO = 'This form has no edit to undo.'
NO_REDO = 'This form has no edit to redo.'
# The task after a change of its title and its due date by another writer.
THEIRS = '- [ ] A chore [ID:ab12cd] [DUE:2026-10-01]'


class UndoTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the `u` and the `ctrl+r` of a form."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, '      One')
        no_quiet_time(t)
        no_burst(t)

    async def test_undo(t) -> None:
        with t.subTest('each edit of a line is one step'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*TASK_FORM)
                await change(pilot, 'x', 'y')
                await change(pilot, 'z')
                ret = [await after(pilot, 'u') for _ in range(3)]

            t.assertEqual(
                ret,
                [
                    ('A taskxy', TITLE_UNDONE),
                    ('A task', TITLE_UNDONE),
                    ('A task', NO_UNDO),
                ],
            )

        with t.subTest('a form that opens in its first field'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*FIELDS['a new task'], 'x', 'escape')
                first = await after(pilot, 'u')

            t.assertEqual(first, ('', TITLE_UNDONE))

    async def test_refused_paste(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*TASK_FORM)
            await change(pilot, 'x')
            await pilot.press('u')
            app.post_message(Paste('hello'))
            await unchanged(pilot)
            ret = shown(app, '#message').strip()

        t.assertEqual(
            ret, 'Nothing is pasted. Press enter to edit this line first.'
        )

    async def test_redo(t) -> None:
        with t.subTest('a redo gives each undone edit back'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*TASK_FORM)
                await change(pilot, 'x')
                await change(pilot, 'y')
                await pilot.press('u', 'u')
                ret = [await after(pilot, 'ctrl+r') for _ in range(3)]
                ret.append(await after(pilot, 'u'))

            t.assertEqual(
                ret,
                [
                    ('A taskx', TITLE_REDONE),
                    ('A taskxy', TITLE_REDONE),
                    ('A taskxy', NO_REDO),
                    ('A taskx', TITLE_UNDONE),
                ],
            )

        for label, keys, expected in (
            ('a new edit ends the redo', ('y',), ('A tasky', NO_REDO)),
            (
                'an edit without a change keeps the redo',
                ('y', 'backspace'),
                ('A taskx', TITLE_REDONE),
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*TASK_FORM)
                    await change(pilot, 'x')
                    await pilot.press('u')
                    await change(pilot, *keys)
                    redone = await after(pilot, 'ctrl+r')

                t.assertEqual(redone, expected)

        with t.subTest('the next edit starts at the end of the text'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*TASK_FORM)
                await change(pilot, 'home', 'x')
                await pilot.press('u', 'ctrl+r')
                await change(pilot, 'y')
                title = typed(app)[0]

            t.assertEqual(title, 'xA tasky')

    async def test_second_keys(t) -> None:
        for label, ends, expected in (
            (
                'on a line',
                ('escape',),
                [('A task', TITLE_UNDONE), ('A taskx', TITLE_REDONE)],
            ),
            ('in a field of one line', (), [('A taskx', '')] * 2),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*TASK_FORM)
                    await edit(pilot)
                    await pilot.press('x', *ends)
                    ret = [
                        await after(pilot, key) for key in ('ctrl+z', 'ctrl+y')
                    ]

                t.assertEqual(ret, expected)

    async def test_raw(t) -> None:
        with t.subTest('a control character in a title'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*TASK_FORM)
                await edit(pilot)
                app.post_message(Paste('\x07'))
                await pilot.press('escape')
                await change(pilot, 'x')
                ret = [await after(pilot, key) for key in ('u', 'u', 'ctrl+r')]

            t.assertEqual(
                ret,
                [
                    ('A task\x07', TITLE_UNDONE),
                    ('A task', TITLE_UNDONE),
                    ('A task\x07', TITLE_REDONE),
                ],
            )

        with t.subTest('a form feed in a stored description'):
            source = source_dir(t)
            write(source, 'a-list', TASK, '      One\x0ctwo')
            app = todo_app(t, source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*DESCRIPTION)
                before = typed(app)[-1]
                await change(pilot, 'x')
                changed = typed(app)[-1]
                ret = [await after(pilot, key, -1) for key in ('u', 'ctrl+r')]

            t.assertEqual((before, changed), ('One\x0ctwo', 'One\ntwox'))
            t.assertEqual(
                ret, [('One\x0ctwo', TEXT_UNDONE), ('One\ntwox', TEXT_REDONE)]
            )

    async def test_place(t) -> None:
        with t.subTest('the focus goes to the line that changed'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*TASK_FORM)
                await change(pilot, 'x')
                ret = []
                for key in ('u', 'ctrl+r'):
                    await pilot.press('G', key)
                    ret.append((focused(app), in_field(app)))

            t.assertEqual(ret, [(0, False), (0, False)])

        with t.subTest('the form scrolls to a line that has the focus'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 10)) as pilot:
                await pilot.press(*TASK_FORM)
                await change(pilot, 'x')
                in_view = []
                for key in ('u', 'ctrl+r'):
                    for each in ('pagedown', key):
                        await pilot.press(each)
                        await unchanged(pilot)
                        in_view.append('Title' in painted(app, 'FormScroll'))

            t.assertEqual(in_view, [False, True, False, True])

        with t.subTest('a note takes the last row of the form from the line'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 12)) as pilot:
                await pilot.press(*DESCRIPTION)
                # The note says that a save drops the empty line.
                await change(pilot, 'enter', 'x', 'enter', 'enter', 'y')
                in_view = []
                for key in ('u', 'ctrl+r'):
                    await pilot.press('g', key)
                    await unchanged(pilot)
                    in_view.append('Description' in painted(app, 'FormScroll'))
                note = shown(app, '#reduced').strip()

            t.assertEqual(in_view, [True, True])
            t.assertEqual(
                note,
                'The list keeps no blank line, no indent and no tab of a '
                'description.',
            )

    async def test_ends(t) -> None:
        one_step = [('A task', TITLE_UNDONE), ('A task', NO_UNDO)]
        for name in ('enter', 'escape', 'tab', 'shift+tab', 'down', 'up'):
            with t.subTest('a key ends the edit', key=name):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*TASK_FORM)
                    await edit(pilot)
                    await pilot.press('x', name)
                    await unchanged(pilot)
                    ret = await undone(pilot)

                t.assertEqual(ret, one_step)

        for widget in ('LineLabel', 'FormField'):
            with t.subTest('a click ends the edit', widget=widget):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*TASK_FORM)
                    await edit(pilot)
                    await pilot.press('x')
                    await pilot.click(app.screen.query(widget)[1])
                    ret = await undone(pilot)

                t.assertEqual(ret, one_step)

        with t.subTest('a refused save ends the edit'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*TASK_FORM)
                await edit(pilot)
                await pilot.press('ctrl+u')
                await send(pilot)
                ret = await undone(pilot)

            t.assertEqual(ret, one_step)

        with t.subTest('the edit goes on after a terminal without the focus'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*TASK_FORM)
                await edit(pilot)
                await pilot.press('x')
                app.post_message(AppBlur())
                await pilot.pause()
                app.post_message(AppFocus())
                await pilot.pause()
                await pilot.press('y')
                ret = await undone(pilot)

            t.assertEqual(ret, one_step)

        with t.subTest('each field that `tab` leaves is one step'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*TASK_FORM)
                await edit(pilot)
                await pilot.press('x', 'tab', 'y', 'tab', 'z', 'escape')
                texts = [typed(app)[:3]]
                for _ in range(3):
                    await pilot.press('u')
                    texts.append(typed(app)[:3])

            t.assertEqual(
                texts,
                [
                    ['A taskx', 'y', 'z'],
                    ['A taskx', 'y', ''],
                    ['A taskx', '', ''],
                    ['A task', '', ''],
                ],
            )

    async def test_lost_focus(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*TASK_FORM)
            await change(pilot, 'x')
            await pilot.press('j')
            await edit(pilot)
            await pilot.press('a', 'b')
            # The user types the `u` in a field, and leaves the terminal.
            app.post_message(Key('u', 'u'))
            app.post_message(AppBlur())
            await unchanged(pilot)
            app.post_message(AppFocus())
            await unchanged(pilot)
            ret = [typed(app)[:2]]
            await pilot.press('escape')
            for key in ('ctrl+r', 'u', 'u'):
                _, line = await after(pilot, key)
                ret.append([*typed(app)[:2], line])

        t.assertEqual(
            ret,
            [
                ['A taskx', 'ab'],
                ['A taskx', 'ab', NO_REDO],
                ['A taskx', '', DUE_UNDONE],
                ['A task', '', TITLE_UNDONE],
            ],
        )

    @patch('battodo.tui.keys._BURST', 0.05)
    async def test_text(t) -> None:
        # Each case has its keys with their times, and the title after them
        # and after one more undo.
        for label, keys, expected in (
            (
                'a `u` between two letters',
                ((0, 'm'), (0.01, 'u'), (0.02, 's')),
                ['A taskxy', 'A taskx'],
            ),
            (
                'a `u` after a pause',
                ((0, 'm'), (0.06, 'u')),
                ['A taskx', 'A task'],
            ),
            (
                'the repeats of a held `u`',
                ((0, 'u'), (0.03, 'u'), (0.06, 'u')),
                ['A taskx', 'A task'],
            ),
            (
                'a `ctrl+r` right after a key',
                ((0, 'u'), (0.01, 'ctrl+r')),
                ['A taskx', 'A task'],
            ),
            (
                'a `ctrl+r` after a pause',
                ((0, 'u'), (0.06, 'ctrl+r')),
                ['A taskxy', 'A taskx'],
            ),
            (
                'a `ctrl+z` right after a key, and one after a pause',
                ((0, 'm'), (0.01, 'ctrl+z'), (0.1, 'ctrl+z')),
                ['A taskx', 'A task'],
            ),
        ):
            with t.subTest(label):
                ret = await titles(t, keys)
                t.assertEqual(ret, expected)

    async def test_line(t) -> None:
        app, start = todo_app(t, t.source), after_real_keys()
        keys = ('u', 's', 'u', 's', 'ctrl+r', 's', 'j', 's')

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*TASK_FORM)
            await change(pilot, 'x')
            ret = []
            for time, key in enumerate(keys):
                await press_at(pilot, start + time, key)
                ret.append(shown(app, '#message').strip())

        t.assertEqual(
            ret,
            [
                *[TITLE_UNDONE] * 2,
                *[NO_UNDO] * 2,
                *[TITLE_REDONE] * 2,
                '',
                EDIT_FIRST,
            ],
        )

    async def test_field(t) -> None:
        for label, opens, position, before, left, line in (
            (
                'a field of one line',
                TASK_FORM,
                0,
                'A task',
                not_saved('Title'),
                TITLE_UNDONE,
            ),
            (
                'a description',
                DESCRIPTION,
                -1,
                'One',
                not_saved('Description'),
                TEXT_UNDONE,
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*opens)
                    await edit(pilot)
                    ret = [
                        await after(pilot, key, position)
                        for key in ('u', 'ctrl+r', 'escape', 'u')
                    ]

                text = f'{before}u'
                t.assertEqual(
                    ret,
                    [(text, ''), (text, ''), (text, left), (before, line)],
                )

    async def test_box(t) -> None:
        with t.subTest('an edit that adds only a space'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*DESCRIPTION)
                await change(pilot, 'space')
                ret = [typed(app)[-1]]
                for key in ('u', 'ctrl+r'):
                    await pilot.press(key)
                    ret.append(typed(app)[-1])

            t.assertEqual(ret, ['One ', 'One', 'One '])

        with t.subTest('a user takes a redone edit back by hand'):
            source = source_dir(t)
            write(source, 'a-list', TASK, '      One\x0ctwo')
            app = todo_app(t, source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*DESCRIPTION)
                await change(pilot, 'x')
                ret = []
                for key in ('u', 'ctrl+r'):
                    await pilot.press(key)
                    ret.append(typed(app)[-1])
                await change(pilot, 'backspace')
                ret.append(typed(app)[-1])
                # The form is unchanged, so `q` goes back.
                await pilot.press('q')
                await unchanged(pilot)
                count = forms(app)

            t.assertEqual(ret, ['One\x0ctwo', 'One\ntwox', 'One\x0ctwo'])
            t.assertEqual(count, 0)

        with t.subTest('the undo of the box stops at the text of the `u`'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*DESCRIPTION)
                await change(pilot, 'home', 'x')
                await change(pilot, 'y')
                await pilot.press('u')
                await edit(pilot)
                texts = []
                for key in ('z', 'ctrl+z', 'ctrl+z'):
                    await pilot.press(key)
                    texts.append(typed(app)[-1])

            t.assertEqual(texts, ['xOnez', 'xOne', 'xOne'])


class NewTextTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the edits of a form after a refused save."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, '      One')
        no_quiet_time(t)
        no_burst(t)

    async def test_steps(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*TASK_FORM)
            await change(pilot, 'x')
            await pilot.press('j')
            await change(pilot, 'y')
            # An edit of the title is left to undo, and one of `Due` to redo.
            await pilot.press('u')
            write(t.source, 'a-list', THEIRS, '      One')
            await send(pilot)
            await unchanged(pilot)
            ret = [typed(app)[:2]]
            for key in ('ctrl+r', 'u'):
                _, line = await after(pilot, key)
                ret.append([*typed(app)[:2], line])

        texts = ['A taskx', '2026-10-01']
        t.assertEqual(ret, [texts, [*texts, NO_REDO], [*texts, NO_UNDO]])

    async def test_click(t) -> None:
        clicked = Event()
        send_page = FormPage.write

        def send_after_click(page: FormPage[Any]) -> Outcome:
            clicked.wait(10)
            return send_page(page)

        t.enterContext(
            patch.object(
                FormPage, 'write', autospec=True, side_effect=send_after_click
            )
        )
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*TASK_FORM)
            await change(pilot, 'x')
            write(t.source, 'a-list', THEIRS, '      One')
            await pilot.press('ctrl+s')
            await until(lambda: app._session.writes)
            await pilot.click(app.screen.query('FormField')[1])
            edits = in_field(app)
            clicked.set()
            await unchanged(pilot)
            due = await after(pilot, 'u', 1)

        t.assertTrue(edits)
        t.assertEqual(due, ('2026-10-01', NO_UNDO))

    async def test_box(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*DESCRIPTION)
            await change(pilot, 'x')
            write(t.source, 'a-list', TASK, '      Two')
            await send(pilot)
            await unchanged(pilot)
            await edit(pilot)
            texts = []
            for key in ('ctrl+z', 'y', 'ctrl+z'):
                await pilot.press(key)
                texts.append(typed(app)[-1])

        t.assertEqual(texts, ['Onex', 'Onexy', 'Onex'])

    async def test_parent(t) -> None:
        for name in ('a new subtask', 'a note'):
            with t.subTest(name):
                write(t.source, 'a-list', TASK, '      One')
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*FIELDS[name], 'x', 'escape')
                    write(t.source, 'a-list', THEIRS, '      One')
                    await send(pilot)
                    await unchanged(pilot)
                    ret = await after(pilot, 'u')

                t.assertEqual(ret, ('x', NO_UNDO))

    async def test_kept(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*TASK_FORM, 'j')
            await change(pilot, 'x')
            await send(pilot)
            await unchanged(pilot)
            refused = labels(app)[1]
            ret = [await after(pilot, key, 1) for key in ('u', 'ctrl+r')]

        t.assertEqual(refused, 'Due !')
        t.assertEqual(
            ret,
            [
                ('', DUE_UNDONE),
                ('x', 'The edit of Due is redone. u undoes it.'),
            ],
        )


async def change(pilot: Pilot[None], *keys: str) -> None:
    """Edit the line that has the focus by `keys`, and end the edit."""
    await edit(pilot)
    await pilot.press(*keys, 'escape')


async def titles(
    t: UndoTests, keys: tuple[tuple[float, str], ...]
) -> list[str]:
    """The title after two edits and `keys`, and after one more undo."""
    app, start = todo_app(t, t.source), after_real_keys()
    ret = []

    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.press(*TASK_FORM)
        await change(pilot, 'x')
        await change(pilot, 'y')
        for each in (keys, ((1, 'u'),)):
            for time, name in each:
                await press_at(pilot, start + time, name)
            ret.append(typed(app)[0])

    return ret


async def after(
    pilot: Pilot[None], key: str, position: int = 0
) -> tuple[str, str]:
    """The text of the field at `position` after `key`, and the last row."""
    await pilot.press(key)
    app: Any = pilot.app
    return typed(app)[position], shown(app, '#message').strip()


async def undone(pilot: Pilot[None]) -> list[tuple[str, str]]:
    """The title and the last row after each of two undos, on a line."""
    if in_field(pilot.app):
        await pilot.press('escape')
    return [await after(pilot, 'u') for _ in range(2)]
