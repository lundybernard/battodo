"""End-to-end tests of the form that adds a note to a task."""

from os import environ
from pathlib import Path
from time import monotonic
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.events import Paste

from battodo.lib import annotate_item
from battodo.lock import SourceLock
from tests.behavioral.mutate.last_subtask_test import recorded
from tests.cli.cli_runner import run_cli
from tests.environment import ACTOR_VAR, SOURCE_VAR
from tests.sources import file_texts, source_dir, write

from .apps import shown, todo_app
from .closes import (
    after_real_keys,
    exact_paint_time,
    key_at,
    no_quiet_time,
    settled,
    unchanged,
    until,
    written,
)
from .form_fields import (
    fill,
    focused,
    forms,
    in_field,
    labels,
    no_burst,
    rest,
    send,
    typed,
)
from .outline_test import TASK, THREE, under_cursor
from .subtask_form_test import GONE
from .tick_test import SIZES, events, press_at

SESSION = 'battodo.tui.session'
NOTE = 'Called [b]home: 5 left '
TARGET = """\
New note
Task         A task
List         a-list"""
NO_ID = (
    "'A task' takes no note here: it has no id. On the command line, a note "
    "gives it one: btodo task '<a part of its title>' note '<a note>'"
)
NO_NAME = (
    "the note is not added to 'A task': actor: actor must hold 1 to 64 ASCII "
    "letters, digits or ._@+-, and not start with one of .@+-: 'a writer'"
)
OPEN = ('j', 'l', 'n')


class NoteFormTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the form of a note above the task screen."""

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
                    row = shown(app, 'FormRow')
                    edits = in_field(app)

                t.assertEqual(ret, (['Note'], [''], 0))
                t.assertEqual(target, TARGET)
                t.assertIn('needed', row)
                t.assertTrue(edits)

    async def test_no_form(t) -> None:
        for label, task, message in (
            ('a task without an id', '- [ ] A task', NO_ID),
            ('a task that is gone', '- [x] A task [ID:ab12cd]', GONE),
        ):
            for size in SIZES:
                with t.subTest(label, size=size):
                    write(t.source, 'a-list', task.replace('[x]', '[ ]'))
                    app = todo_app(t, t.source)

                    async with app.run_test(size=size) as pilot:
                        await pilot.press('j', 'l')
                        write(t.source, 'a-list', task)
                        await pilot.press('r', 'n')
                        await unchanged(pilot)
                        ret = ' '.join(shown(app, '#banner').split())
                        count = forms(app)

                    t.assertEqual((ret, count), (message, 0))

    async def test_refused_name(t) -> None:
        app = todo_app(t, t.source)
        environ[ACTOR_VAR] = 'a writer'

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press(*OPEN)
            await unchanged(pilot)
            ret = (forms(app), shown(app, '#banner'))

        t.assertEqual(ret, (0, NO_NAME))

    async def test_no_text(t) -> None:
        for text in ('', '  '):
            with t.subTest(text=text):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*OPEN)
                    await fill(pilot, text)
                    await send(pilot)
                    await unchanged(pilot)
                    ret = (typed(app), focused(app), labels(app))
                    banner = shown(app, '#message')

                t.assertEqual(ret, ([text], 0, ['Note !']))
                t.assertEqual(
                    banner, 'a note is needed: type one, then press ctrl+s'
                )
                t.assertEqual(written(t.source), [])


class NoteAddTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the write of a note."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        no_burst(t)
        no_quiet_time(t)

    async def test_record(t) -> None:
        for size in SIZES:
            for on_line in (False, True):
                with t.subTest(size=size, on_line=on_line):
                    source, twin = source_dir(t), source_dir(t)
                    for each in (source, twin):
                        write(each, 'a-list', TASK, *THREE)
                    before = file_texts(source)['a-list.md']
                    app = todo_app(t, source)

                    async with app.run_test(size=size) as pilot:
                        # The note is on the task of the page, wherever the
                        # cursor stands.
                        await pilot.press('j', 'l', 'j', 'n', *NOTE)
                        if on_line:
                            await rest(pilot)
                        await send(pilot)
                        banner = shown(app, '#banner')
                        ret = (len(app.screen_stack), under_cursor(app))
                        page = shown(app, '#task').splitlines()
                        await pilot.press('i')
                        history = shown(app, '#events').splitlines()
                    *_, code = run_cli(
                        ['task', 'ab12cd', 'note', NOTE],
                        {SOURCE_VAR: str(twin)},
                    )

                    t.assertEqual(banner, "a note is added to 'A task'")
                    t.assertEqual(ret, (2, ('[ ] Two', 'painted')))
                    t.assertEqual(
                        written(source),
                        [('TaskAnnotated', 'task/ab12cd', 'agent', 'tui')],
                    )
                    t.assertEqual(
                        attributes(source),
                        [{'note': 'Called [b]home: 5 left '}],
                    )
                    t.assertEqual(code, 0)
                    t.assertEqual(events(source), events(twin))
                    t.assertEqual(file_texts(source)['a-list.md'], before)
                    # The first 12 cells hold the day of the write.
                    t.assertEqual(
                        [page[-2], page[-1][12:]],
                        ['Notes', 'Called [b]home: 5 left'],
                    )
                    t.assertEqual(
                        [history[0][12:], *history[1:]],
                        ['Note · agent, tui', 'Called [b]home: 5 left'],
                    )

    async def test_paste(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN)
            app.post_message(Paste('One\ntwo\n'))
            await pilot.pause()
            await send(pilot)
            ret = forms(app)

        t.assertEqual(ret, 0)
        t.assertEqual(attributes(t.source), [{'note': 'One two'}])

    async def test_control_character(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(120, 24)) as pilot:
            await pilot.press(*OPEN)
            app.post_message(Paste('A\x1b note'))
            await pilot.pause()
            replaced = ' '.join(shown(app, '#replaced').split())
            await send(pilot)
            await unchanged(pilot)
            ret = (typed(app), labels(app))
            banner = shown(app, '#banner')
            refused = written(t.source)
            # The next save counts after another key.
            await fill(pilot, 'A note')
            await pilot.press('end')
            await send(pilot)
            depth = len(app.screen_stack)

        t.assertEqual(
            replaced,
            'A field shows \ufffd for each character that a screen cannot '
            'show. The text of the note keeps the character itself, unless '
            'btodo refuses it: then delete the \ufffd.',
        )
        t.assertEqual(ret, (['A\x1b note'], ['Note !']))
        t.assertEqual(
            banner,
            "the note is not added to 'A task': note: attribute 'note' must "
            "hold no control character U+001B, not 'A\\x1b note'",
        )
        t.assertEqual((refused, depth), ([], 2))
        t.assertEqual(attributes(t.source), [{'note': 'A note'}])

    async def test_task_gone(t) -> None:
        for label, lines in (
            ('closed', [TASK.replace('[ ]', '[x]'), *THREE]),
            ('removed', ['- [ ] Another task [ID:cd34ef]']),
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
                    "the note is not added to 'A task': id: no open task has "
                    "the id 'ab12cd'",
                )
                t.assertEqual(written(t.source), [])

    async def test_task_changed(t) -> None:
        # A second save counts at once.
        t.enterContext(patch('battodo.tui.keys.REPEAT', 0.0))
        renamed = TASK.replace('A task', 'A [b]chore')
        for label, name, task, title in (
            ('another title', 'a-list', renamed, 'A [b]chore'),
            ('another list', 'b-list', TASK, 'A task'),
        ):
            for size in SIZES:
                with t.subTest(label, size=size):
                    source = source_dir(t)
                    write(source, 'a-list', TASK, *THREE)
                    app = todo_app(t, source)

                    async with app.run_test(size=size) as pilot:
                        await pilot.press(*OPEN)
                        await fill(pilot, NOTE)
                        write(source, 'a-list')
                        write(source, name, task, *THREE)
                        await send(pilot)
                        await unchanged(pilot)
                        banner = ' '.join(shown(app, '#banner').split())
                        target = shown(app, '#target')
                        ret = (typed(app), labels(app))
                        refused = written(source)
                        await send(pilot)
                        heading = shown(app, '#task').splitlines()[0]

                    t.assertEqual(
                        banner,
                        'the note is not added: the title or the list of its '
                        'task changed. Press ctrl+s again to add it to the '
                        f"task '{title}' of the list '{name}'",
                    )
                    t.assertEqual(
                        target,
                        f'New note\nTask         {title}\nList         {name}',
                    )
                    t.assertEqual(ret, ([NOTE], ['Note']))
                    t.assertEqual(refused, [])
                    t.assertEqual(heading, title)
                    t.assertEqual(attributes(source), [{'note': NOTE}])

    async def test_locked(t) -> None:
        app = todo_app(t, t.source)
        t.enterContext(patch('battodo.lock.WAIT', 0.05))

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press(*OPEN)
            await fill(pilot, NOTE)
            with SourceLock(t.source):
                await send(pilot)
            await unchanged(pilot)
            ret = (typed(app), labels(app))
            banner = shown(app, '#banner')
            refused = written(t.source)
            # The next save counts after another key.
            await pilot.press('end')
            await send(pilot)

        t.assertEqual(ret, ([NOTE], ['Note']))
        t.assertIn("the note is not added to 'A task': ", banner)
        t.assertIn('is in use by another btodo: try again', banner)
        t.assertEqual(refused, [])
        t.assertEqual(attributes(t.source), [{'note': NOTE}])

    async def test_unknown(t) -> None:
        def written_and_lost(*args: Any, **kwargs: Any) -> None:
            annotate_item(*args, **kwargs)
            raise OSError('[b]why[/b]\x1b')

        call = t.enterContext(patch(f'{SESSION}.annotate_item', autospec=True))
        call.side_effect = written_and_lost
        for keys, title, place, look in (
            (OPEN, 'A task', 'the task', 'Look at the task'),
            # Only the history of a subtask shows its notes.
            (
                ('j', 'l', 'j', 'N'),
                *('Two', 'the history of the subtask', 'See the history'),
            ),
        ):
            with t.subTest(title):
                call.reset_mock()
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*keys)
                    await fill(pilot, NOTE)
                    await send(pilot)
                    await unchanged(pilot)
                    ret = (typed(app), labels(app))
                    banner = ' '.join(shown(app, '#banner').split())
                    await pilot.press('escape')
                    question = shown(app, '#message').strip()

                t.assertEqual(ret, ([NOTE], ['Note']))
                t.assertEqual(
                    banner,
                    f"the note on '{title}' can be in the journal or not: "
                    f'[b]why[/b]\ufffd; look at {place} before you send the '
                    'form again',
                )
                t.assertEqual(
                    question,
                    f'A save has no known result. {look}. escape again drops '
                    'the form.',
                )
                call.assert_called_once()

    async def test_running(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press(*OPEN)
            await fill(pilot, NOTE)
            with SourceLock(t.source):
                await pilot.press('ctrl+s')
                await until(lambda: app._session.writes)
                await pilot.press('x', 'escape', 'enter', 'q')
                ret = (typed(app), app.return_code)
                banner = shown(app, '#banner')
            await unchanged(pilot)
            depth = len(app.screen_stack)

        t.assertEqual(ret, ([NOTE], None))
        t.assertIn("adding a note to 'A task': ", banner)
        t.assertEqual(depth, 2)
        t.assertEqual(attributes(t.source), [{'note': NOTE}])


class NoteGuardTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the guard of the form, by the real key times."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        t.start = after_real_keys()

    async def test_open(t) -> None:
        for label, keys, expected in (
            (
                'right after another key',
                ((0, 'j'), (0.0625, 'n')),
                (1, ''),
            ),
            (
                'right after the key that leaves a form',
                ((0, 'd'), (2, 'escape'), (4, 'escape'), (4.0625, 'n')),
                (1, ''),
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'l')
                    for time, name in keys:
                        await press_at(pilot, t.start + time, name)
                    await unchanged(pilot)
                    ret = (forms(app), shown(app, '#message'))

                t.assertEqual(ret, expected)

    async def test_unpainted_page(t) -> None:
        exact_paint_time(t, t.start)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j')
            app.post_message(key_at(monotonic() - 1, 'l'))
            await pilot.pause()
            await settled(pilot)
            painted_at = t.start
            await press_at(pilot, painted_at, 'n')
            await unchanged(pilot)
            early = (forms(app), shown(app, '#message'))
            await press_at(pilot, painted_at + 0.0625, 'n')
            late = forms(app)

        t.assertEqual((early, late), ((0, ''), 1))


def attributes(source: Path) -> list[object]:
    """The attributes of each event that the journal of a source holds."""
    return [event['payload']['attrs'] for event in recorded(source)]
