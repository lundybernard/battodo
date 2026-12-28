"""End-to-end tests of the form that adds a note to the subtask of the cursor."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from battodo.lock import SourceLock
from tests.cli.cli_runner import run_cli
from tests.environment import SOURCE_VAR
from tests.sources import file_texts, source_dir, write

from .apps import shown, todo_app
from .closes import after_real_keys, no_quiet_time, unchanged, until, written
from .form_fields import (
    fill,
    focused,
    forms,
    labels,
    no_burst,
    rest,
    send,
    typed,
)
from .message_line_test import cut
from .note_test import NOTE, attributes
from .outline_test import TASK, THREE, under_cursor
from .subtask_form_test import GONE
from .tick_test import SIZES, events, press_at

TARGET = """\
New note
Subtask      Two
List         a-list"""
NO_ID = (
    "'Two' takes no note here: it has no id. On the command line, a note "
    "gives it one: btodo task '<a part of its title>' note '<a note>'"
)
NO_SUBTASK = (
    'this task has no subtask: press n to add a note to the task itself'
)
WAIT = 'Wait 1 second without a key, then press N again.'
MOVED = (
    'the list changed, and the cursor stands on another subtask: look at it, '
    'then wait a moment and press N again.'
)
OPEN = ('j', 'enter', 'j', 'N')


class NoteSubtaskFormTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the form of a note on a subtask."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        no_burst(t)
        no_quiet_time(t)

    async def test_fields(t) -> None:
        for size in SIZES:
            with t.subTest(size=size):
                app = todo_app(t, t.source)

                async with app.run_test(size=size) as pilot:
                    await pilot.press(*OPEN)
                    ret = (labels(app), typed(app), focused(app))
                    target = shown(app, '#target')

                t.assertEqual(ret, (['Note'], [''], 0))
                t.assertEqual(target, TARGET)

    async def test_no_form(t) -> None:
        one, two, three = THREE
        for label, lines, message, row in (
            (
                'a ticked subtask',
                (TASK, one, two.replace('[ ]', '[x]'), three),
                "'Two' is ticked already: this page adds no note to it",
                '',
            ),
            (
                'a subtask without an id',
                (TASK, one, '  - [ ] Two', three),
                NO_ID,
                '',
            ),
            ('no subtask', (TASK,), '', NO_SUBTASK),
            ('a task that is gone', (TASK.replace('[ ]', '[x]'),), GONE, ''),
        ):
            for size in SIZES:
                with t.subTest(label, size=size):
                    write(t.source, 'a-list', TASK, *lines[1:])
                    app = todo_app(t, t.source)

                    async with app.run_test(size=size) as pilot:
                        await pilot.press('j', 'enter', 'j')
                        write(t.source, 'a-list', *lines)
                        await pilot.press('r', 'N')
                        await unchanged(pilot)
                        ret = ' '.join(shown(app, '#banner').split())
                        line = shown(app, '#message')
                        count = forms(app)

                    expected = (message, cut(row, size[0]), 0)
                    t.assertEqual((ret, line, count), expected)

    async def test_no_text(t) -> None:
        for text in ('', '  '):
            with t.subTest(text=text):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*OPEN)
                    await fill(pilot, text)
                    await send(pilot)
                    await unchanged(pilot)
                    ret = (typed(app), labels(app))
                    banner = shown(app, '#message')

                t.assertEqual(ret, ([text], ['Note !']))
                t.assertEqual(
                    banner, 'a note is needed: type one, then press ctrl+s'
                )
                t.assertEqual(written(t.source), [])

    async def test_leave(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN)
            await fill(pilot, NOTE)
            await rest(pilot)
            await pilot.press('escape')
            await unchanged(pilot)
            ret = (forms(app), typed(app), shown(app, '#message'))

        t.assertEqual(
            ret, (1, [NOTE], 'press escape again to drop what you typed')
        )


class NoteSubtaskAddTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the write of a note on a subtask."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        no_burst(t)
        no_quiet_time(t)

    async def test_record(t) -> None:
        for size in SIZES:
            with t.subTest(size=size):
                source, twin = source_dir(t), source_dir(t)
                for each in (source, twin):
                    write(each, 'a-list', TASK, *THREE)
                before = file_texts(source)['a-list.md']
                app = todo_app(t, source)

                async with app.run_test(size=size) as pilot:
                    await pilot.press(*OPEN, *NOTE)
                    await send(pilot)
                    banner = shown(app, '#banner')
                    ret = (len(app.screen_stack), under_cursor(app))
                *_, code = run_cli(
                    ['task', 'st02ab', 'note', NOTE], {SOURCE_VAR: str(twin)}
                )

                t.assertEqual(banner, "a note is added to 'Two'")
                t.assertEqual(ret, (2, ('[ ] Two', 'painted')))
                t.assertEqual(
                    written(source),
                    [('TaskAnnotated', 'task/st02ab', 'agent', 'tui')],
                )
                t.assertEqual(
                    attributes(source), [{'note': 'Called [b]home: 5 left '}]
                )
                t.assertEqual(code, 0)
                t.assertEqual(events(source), events(twin))
                t.assertEqual(file_texts(source)['a-list.md'], before)

    async def test_subtask_gone(t) -> None:
        one, two, three = THREE
        for label, lines in (
            ('ticked', (TASK, one, two.replace('[ ]', '[x]'), three)),
            ('removed', (TASK, one, three)),
        ):
            with t.subTest(label):
                write(t.source, 'a-list', TASK, *THREE)
                app = todo_app(t, t.source)

                async with app.run_test(size=(120, 24)) as pilot:
                    await pilot.press(*OPEN)
                    await fill(pilot, NOTE)
                    write(t.source, 'a-list', *lines)
                    await send(pilot)
                    await unchanged(pilot)
                    ret = (typed(app), labels(app))
                    banner = shown(app, '#banner')

                t.assertEqual(ret, ([NOTE], ['Note']))
                t.assertEqual(
                    banner,
                    "the note is not added to 'Two': id: no open task has "
                    "the id 'st02ab'",
                )
                t.assertEqual(written(t.source), [])

    async def test_subtask_changed(t) -> None:
        # A second save counts at once.
        t.enterContext(patch('battodo.tui.keys.REPEAT', 0.0))
        one, two, three = THREE
        for label, name, line, title in (
            (
                'another title',
                'a-list',
                two.replace('Two', 'A [b]step'),
                'A [b]step',
            ),
            ('a top-level task of another list', 'b-list', two.strip(), 'Two'),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', TASK, *THREE)
                app = todo_app(t, source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await pilot.press(*OPEN)
                    await fill(pilot, NOTE)
                    write(source, 'a-list', TASK, one, three)
                    if name == 'a-list':
                        write(source, name, TASK, one, line, three)
                    else:
                        write(source, name, line)
                    await send(pilot)
                    await unchanged(pilot)
                    banner = shown(app, '#banner')
                    target = shown(app, '#target')
                    ret = typed(app)
                    refused = written(source)
                    await send(pilot)
                    count = forms(app)

                t.assertEqual(
                    banner,
                    'the note is not added: the title or the list of its '
                    'subtask changed. Press ctrl+s again to add it to the '
                    f"subtask '{title}' of the list '{name}'",
                )
                t.assertEqual(
                    target,
                    f'New note\nSubtask      {title}\nList         {name}',
                )
                t.assertEqual((ret, refused, count), ([NOTE], [], 0))
                t.assertEqual(attributes(source), [{'note': NOTE}])

    async def test_running(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press(*OPEN)
            await fill(pilot, NOTE)
            with SourceLock(t.source):
                await pilot.press('ctrl+s')
                await until(lambda: app._session.writes)
                await pilot.press('enter', 'ctrl+s')
                banner = shown(app, '#banner')
            await unchanged(pilot)
            ret = (len(app.screen_stack), under_cursor(app))

        t.assertIn("adding a note to 'Two': ", banner)
        t.assertEqual(ret, (2, ('[ ] Two', 'painted')))
        t.assertEqual(attributes(t.source), [{'note': NOTE}])


class NoteSubtaskGuardTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the guard of the key, by the real key times."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        t.start = after_real_keys()

    async def test_open(t) -> None:
        for label, time, expected in (
            ('too soon', 0.4375, (0, WAIT)),
            ('after half a second', 0.5, (1, '')),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter')
                    await press_at(pilot, t.start, 'j')
                    await press_at(pilot, t.start + time, 'N')
                    await unchanged(pilot)
                    ret = (forms(app), shown(app, '#message'))

                t.assertEqual(ret, expected)

    async def test_moved_cursor(t) -> None:
        one, _, three = THREE
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter', 'j')
            write(t.source, 'a-list', TASK, one, three)
            await press_at(pilot, t.start, 'r')
            await press_at(pilot, t.start + 1, 'N')
            await unchanged(pilot)
            first = (forms(app), ' '.join(shown(app, '#banner').split()))
            await press_at(pilot, t.start + 2, 'N')
            second = shown(app, '#target') if forms(app) else 'no form'

        t.assertEqual(first, (0, MOVED))
        t.assertEqual(
            second, 'New note\nSubtask      Three\nList         a-list'
        )
