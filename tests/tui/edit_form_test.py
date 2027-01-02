"""End-to-end tests of the form that changes the task of the page."""

from asyncio import get_running_loop
from os import environ
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.widgets import Input

from battodo.lib import update_item
from battodo.lock import SourceLock
from tests.cli.cli_runner import run_cli
from tests.environment import ACTOR_VAR, SOURCE_VAR
from tests.pinned_keys import quick_tick
from tests.sources import file_texts, source_dir, write

from .apps import painted, rendered, shown, todo_app
from .closes import (
    after_real_keys,
    no_burst_time,
    no_quiet_time,
    no_text_pause,
    press_with_pause,
    settled,
    unchanged,
    until,
    written,
)
from .form_fields import (
    edit,
    fill,
    focused,
    form_rows,
    forms,
    in_field,
    labels,
    no_burst,
    send,
    typed,
)
from .managing_test import lines as lines_after
from .outline_test import THREE, long_source, under_cursor
from .subtask_form_test import GONE
from .task_test import scroll
from .tick_test import SIZES, events, press_at

SESSION = 'battodo.tui.session'
LINE = 'A line [b]of text'
TASK = (
    '- [ ] A [b]task [P:3] [LOE:2] [DUE:2026-08-31] [REPEAT:7d] '
    f'[TAGS:home,,yard] [ID:ab12cd]\n      {LINE}'
)
STORED = ['A [b]task', '2026-08-31', '3', 'home,,yard', '2', '7d', LINE]
LABELS = [
    'Title',
    'Due',
    'Priority',
    'Tags',
    'Effort',
    'Repeat',
    'Description',
]
TARGET = """\
Edit task
Task         A [b]task
List         a-list"""
NO_ID = (
    "'A task' takes no change here: it has no id. On the command line, a "
    "note gives it one: btodo task '<a part of its title>' note '<a note>'"
)
NO_CHANGE = 'no change to save: change a field, or press escape to go back'
OPEN = ('j', 'l', 'e')


class EditFormTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the form of an edit on the task screen."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        no_quiet_time(t)

    async def test_fields(t) -> None:
        for size in ((80, 25), (40, 11)):
            with t.subTest(size=size):
                app = todo_app(t, t.source)

                async with app.run_test(size=size) as pilot:
                    await pilot.press(*OPEN)
                    target = shown(app, '#target')
                    rows = [
                        [rendered(part)[0].strip() for part in row.children]
                        for row in form_rows(app)
                    ]
                    texts, focus = typed(app), focused(app)
                    edits = in_field(app)
                    screen = painted(app, 'FormScroll')

                t.assertEqual(target, TARGET)
                t.assertEqual(rows, [list(row) for row in zip(LABELS, STORED)])
                t.assertEqual((texts, focus), (STORED, 0))
                t.assertFalse(edits)
                t.assertIn('Repeat       7d', screen)

    async def test_long_title(t) -> None:
        title = 'A long title ' * 500
        write(t.source, 'a-list', f'- [ ] {title} [P:3] [ID:ab12cd]')
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 10)) as pilot:
            await pilot.press(*OPEN)
            lines = painted(app, 'FormScroll').splitlines()

        t.assertEqual(
            [line.strip() for line in lines[:3]],
            [
                'Edit task',
                'Task         A long title A long ti…',
                'List         a-list',
            ],
        )
        t.assertEqual([line.split()[0] for line in lines[3:7]], LABELS[:4])

    async def test_no_form(t) -> None:
        no_text_pause(t)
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
                        await pilot.press('r', 'e')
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

        t.assertEqual(ret[0], 0)
        t.assertIn("'A [b]task' is not changed: actor: ", ret[1])

    async def test_leave(t) -> None:
        before = file_texts(t.source)
        for label, texts, expected in (
            ('no change', STORED, (0, '')),
            (
                'an emptied field',
                [STORED[0], ''],
                (1, 'press escape again to drop what you typed'),
            ),
            ('a change that is taken back', [STORED[0], ''], (0, '')),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*OPEN)
                    await fill(pilot, *texts)
                    if label == 'a change that is taken back':
                        await fill(pilot, *STORED)
                    await pilot.press('escape')
                    await unchanged(pilot)
                    ret = (forms(app), shown(app, '#message'))

                t.assertEqual(ret, expected)
                t.assertEqual(file_texts(t.source), before)

    async def test_texts(t) -> None:
        no_burst_time(t)
        t.enterContext(patch('battodo.tui.keys._BURST', 60.0))
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN)
            await edit(pilot)
            await pilot.press('a', 'enter')
            ret = shown(app, '#message')

        t.assertEqual(ret, 'Press enter again to end the edit.')


class EditWriteTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the write of an edit."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        no_burst(t)
        no_quiet_time(t)

    async def test_record(t) -> None:
        for label, texts, options, changes in (
            (
                'every field',
                [
                    *('A new [b]title', '2026-09-12', '4', 'a,b'),
                    *('5', '1w', 'A text'),
                ],
                [
                    *('--title', 'A new [b]title', '--due', '2026-09-12'),
                    *('-p', '4', '--tags', 'a,b'),
                    *('--loe', '5', '--repeat', '1w'),
                    *('--description', 'A text'),
                ],
                (
                    "title 'A new [b]title', due '2026-09-12', priority '4', "
                    "tags 'a,b', effort '5', repeat '1w', description "
                    "'A text'"
                ),
            ),
            (
                'one field',
                [STORED[0], '2026-09-12'],
                ['--due', '2026-09-12'],
                "due '2026-09-12'",
            ),
            (
                'emptied fields',
                [STORED[0], '', '3', '', '', '', ''],
                [
                    *('--due', 'None', '--tags', 'None'),
                    *('--loe', 'None', '--repeat', 'None'),
                    *('--description', ''),
                ],
                'no due, no tags, no effort, no repeat, no description',
            ),
            (
                'the word that clears a field',
                [STORED[0], 'None'],
                ['--due', 'None'],
                'no due',
            ),
        ):
            with t.subTest(label):
                source, twin = source_dir(t), source_dir(t)
                for each in (source, twin):
                    write(each, 'a-list', TASK, *THREE)
                app = todo_app(t, source)
                # The debug mode refuses a call from the thread of a write.
                get_running_loop().set_debug(True)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*OPEN)
                    await fill(pilot, *texts)
                    await send(pilot)
                    banner = ' '.join(shown(app, '#banner').split())
                    depth = len(app.screen_stack)
                    heading, *_ = shown(app, '#task').splitlines()
                *_, code = run_cli(
                    ['task', 'ab12cd', 'update', *options],
                    {SOURCE_VAR: str(twin)},
                )

                t.assertEqual(banner, f"'A [b]task' is changed: {changes}")
                t.assertEqual((depth, heading), (2, texts[0]))
                t.assertEqual(
                    written(source),
                    [('TaskUpdated', 'task/ab12cd', 'agent', 'tui')],
                )
                t.assertEqual(code, 0)
                t.assertEqual(events(source), events(twin))
                t.assertEqual(
                    file_texts(source)['a-list.md'],
                    file_texts(twin)['a-list.md'],
                )

    async def test_reading_place(t) -> None:
        # The banner takes a line from the text. The text follows a cursor that
        # stands on its last line.
        for label, keys, moves in (
            ('at the start', '', (0, 1)),
            ('on a later line', 'jjjjj', (0, 1)),
            ('in the notes', 'GG', (0, 0)),
        ):
            for size, move in zip(SIZES, moves):
                with t.subTest(label, size=size):
                    source = source_dir(t)
                    long_source(source)
                    app = todo_app(t, source)

                    async with app.run_test(size=size) as pilot:
                        await pilot.press('j', 'l', *keys)
                        await pilot.pause()
                        before = (scroll(app) + move, under_cursor(app))
                        await pilot.press('e')
                        await fill(pilot, 'B task')
                        await send(pilot)
                        after = (scroll(app), under_cursor(app))
                        heading, *_ = shown(app, '#task').splitlines()

                    t.assertEqual(heading, 'B task')
                    t.assertEqual(after, before)

    async def test_reading_place_after_move(t) -> None:
        # The first Enter names the new list, and the second one counts at once.
        t.enterContext(patch('battodo.tui.keys.REPEAT', 0.0))
        for size in SIZES:
            with t.subTest(size=size):
                source = source_dir(t)
                long_source(source)
                app = todo_app(t, source)

                async with app.run_test(size=size) as pilot:
                    await pilot.press('j', 'l', *'GG')
                    await pilot.pause()
                    before = (scroll(app), under_cursor(app))
                    await pilot.press('e')
                    await fill(pilot, 'B task')
                    (source / 'a-list.md').rename(source / 'b-list.md')
                    await send(pilot)
                    target = shown(app, '#target').splitlines()[-1]
                    await send(pilot)
                    after = (scroll(app), under_cursor(app))
                    heading, *_ = shown(app, '#task').splitlines()

                t.assertEqual(target, 'List         b-list')
                t.assertEqual(heading, 'B task')
                t.assertEqual(after, before)

    async def test_tick_after_edit(t) -> None:
        quick_tick(t)
        # A tick names the titles above its subtask, so it needs the new one.
        no_burst_time(t)
        no_text_pause(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN)
            await fill(pilot, 'A new title')
            await send(pilot)
            await pilot.press('j', 'space')
            await settled(pilot)
            ret = shown(app, '#banner')
            heading, *_ = shown(app, '#task').splitlines()

        t.assertEqual((ret, heading), ("'Two' is completed", 'A new title'))

    async def test_no_change(t) -> None:
        before = file_texts(t.source)
        edit = t.enterContext(patch(f'{SESSION}.Session.edit', autospec=True))
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN)
            await send(pilot)
            await unchanged(pilot)
            ret = (shown(app, '#message'), forms(app), labels(app))

        t.assertEqual(ret, (NO_CHANGE, 1, LABELS))
        edit.assert_not_called()
        t.assertEqual(file_texts(t.source), before)

    async def test_no_title(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN)
            await fill(pilot, ' ')
            await pilot.press('down')
            await send(pilot)
            await unchanged(pilot)
            ret = (focused(app), labels(app))
            banner = shown(app, '#message')

        t.assertEqual(ret, (0, ['Title !', *LABELS[1:]]))
        t.assertEqual(banner, 'a title is needed: type one, then press ctrl+s')
        t.assertEqual(written(t.source), [])

    async def test_refused_fields(t) -> None:
        # The first Enter names a field, and the second one counts at once.
        t.enterContext(patch('battodo.tui.keys.REPEAT', 0.0))
        for position, name, text, reason in (
            (
                0,
                'title',
                'A [DUE:x] task',
                "title must hold no field marker '[DUE:', not 'A [DUE:x] task'",
            ),
            (1, 'due', 'soon', "DUE must be an ISO date, not 'soon'"),
            (2, 'priority', '', "P must be a whole number, not ''"),
            (2, 'priority', '1.5', "P must be a whole number, not '1.5'"),
            (3, 'tags', 'a]', "TAGS must hold no ']', not 'a]'"),
            (
                4,
                'effort',
                '0',
                "LOE must be a whole number of 1 or more, not '0'",
            ),
            (5, 'repeat', 'often', "unrecognised REPEAT value: 'often'"),
            (
                6,
                'description',
                '- [ ] A step',
                "description line '- [ ] A step' reads as a task line",
            ),
        ):
            with t.subTest(name, text=text):
                source = source_dir(t)
                write(source, 'a-list', TASK, *THREE)
                before = file_texts(source)
                app = todo_app(t, source)
                texts = [
                    *('A title', '2026-09-12', '4', 'a,b', '5', '1w'),
                    'A text',
                ]
                fixed, marked = list(texts), list(LABELS)
                texts[position] = text
                marked[position] += ' !'

                async with app.run_test(size=(120, 24)) as pilot:
                    await pilot.press(*OPEN)
                    await fill(pilot, *texts)
                    await send(pilot)
                    await unchanged(pilot)
                    ret = (typed(app), focused(app), labels(app))
                    banner = shown(app, '#banner')
                    refused = file_texts(source)
                    await fill(pilot, *fixed)
                    await send(pilot, 'ctrl+s')
                    depth = len(app.screen_stack)

                t.assertEqual(ret, (texts, position, marked))
                t.assertEqual(
                    banner, f"'A [b]task' is not changed: {name}: {reason}"
                )
                t.assertEqual(refused, before)
                t.assertEqual((depth, len(written(source))), (2, 1))

    async def test_refusal_taken_back(t) -> None:
        # The first Enter names a field, and the second one counts at once.
        t.enterContext(patch('battodo.tui.keys.REPEAT', 0.0))
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN)
            title = app.screen.query(Input)[0]
            title.cursor_position = 2
            await fill(pilot, STORED[0], 'soon')
            await send(pilot)
            refused = (labels(app), title.cursor_position)
            await fill(pilot, *STORED)
            await send(pilot)
            ret = labels(app)

        t.assertEqual(refused, (['Title', 'Due !', *LABELS[2:]], 2))
        t.assertEqual(ret, LABELS)

    async def test_gone(t) -> None:
        texts = ['A title', '2026-09-12', '4', 'a,b', '5', '1w', 'A text']
        for label, lines in (
            ('closed', [TASK.replace('[ ]', '[x]'), *THREE]),
            ('removed', ['- [ ] Another task [ID:cd34ef]']),
        ):
            with t.subTest(label):
                write(t.source, 'a-list', TASK, *THREE)
                app = todo_app(t, t.source)

                async with app.run_test(size=(120, 24)) as pilot:
                    await pilot.press(*OPEN)
                    await fill(pilot, *texts)
                    write(t.source, 'a-list', *lines)
                    before = file_texts(t.source)
                    await send(pilot)
                    ret = (typed(app), labels(app))
                    banner = shown(app, '#banner')
                    await fill(pilot, *STORED)
                    await pilot.press('escape')
                    await unchanged(pilot)
                    page = shown(app, '#banner')

                t.assertEqual(ret, (texts, LABELS))
                t.assertEqual(
                    banner,
                    "'A [b]task' is not changed: id: no open task has the id "
                    "'ab12cd'",
                )
                t.assertIn(GONE, page)
                t.assertEqual(file_texts(t.source), before)

    async def test_hidden_characters(t) -> None:
        task = '- [ ] A \x1b[2Jtask\u202e [TAGS:a\u200bb] [ID:ab12cd]'
        write(t.source, 'a-list', task)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN)
            title, _, _, tags, *_ = [
                rendered(field)[0].strip()
                for field in app.screen.query('FormField')
            ]
            target = shown(app, '#target').splitlines()[1]
            replaced = app.screen.query_one('#replaced').display
            texts = typed(app)
            await fill(pilot, texts[0], '2026-09-12')
            await send(pilot)
            banner = shown(app, '#banner')

        t.assertEqual((title, tags), ('A \ufffd[2Jtask\ufffd', 'a\ufffdb'))
        t.assertEqual(target, 'Task         A \ufffd[2Jtask\ufffd')
        t.assertTrue(replaced)
        t.assertEqual(
            banner, "'A \ufffd[2Jtask\ufffd' is changed: due '2026-09-12'"
        )
        text = file_texts(t.source)['a-list.md']
        t.assertIn('- [ ] A \x1b[2Jtask\u202e ', text)
        t.assertIn('[TAGS:a\u200bb]', text)

    async def test_locked(t) -> None:
        app = todo_app(t, t.source)
        t.enterContext(patch('battodo.lock.WAIT', 0.05))

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press(*OPEN)
            await fill(pilot, 'A title')
            with SourceLock(t.source):
                await send(pilot)
            await unchanged(pilot)
            ret = (typed(app), labels(app))
            banner = shown(app, '#banner')

        t.assertEqual(ret, (['A title', *STORED[1:]], LABELS))
        t.assertIn("'A [b]task' is not changed: ", banner)
        t.assertIn('is in use by another btodo: try again', banner)
        t.assertEqual(written(t.source), [])

    async def test_unknown(t) -> None:
        def written_and_lost(*args: Any, **kwargs: Any) -> None:
            update_item(*args, **kwargs)
            raise OSError('[b]why[/b]\x1b')

        call = t.enterContext(patch(f'{SESSION}.update_item', autospec=True))
        call.side_effect = written_and_lost
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN)
            await fill(pilot, 'A title')
            await send(pilot)
            await unchanged(pilot)
            banner = ' '.join(shown(app, '#banner').split())
            ret = (typed(app)[0], forms(app), banner)
            refused, *_, command = await lines_after(
                pilot, 'q', *':q', 'enter'
            )
            hints = await lines_after(pilot, 'ctrl+q', 'escape')
            await press_at(pilot, after_real_keys(), 'escape')
            left = (forms(app), app.return_code)

        message = (
            "'A [b]task' can be changed or not: [b]why[/b]\ufffd; look at "
            'the task before you send the form again'
        )
        known = 'A save has no known result. Look at the task.'
        quits = (1, f'{known} :q! quits.')
        leaves = (1, f'{known} escape again drops the form.')
        t.assertEqual(ret, ('A title', 1, message))
        t.assertEqual(refused, (1, f'{known} escape goes back.'))
        t.assertEqual(command, quits)
        t.assertEqual(hints, [quits, leaves])
        t.assertEqual(left, (0, None))
        call.assert_called_once()

    async def test_running(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press(*OPEN)
            await edit(pilot)
            await fill(pilot, 'A title')
            with SourceLock(t.source):
                await pilot.press('ctrl+s')
                await until(lambda: app._session.writes)
                await pilot.press('x', 'escape', 'enter', 'ctrl+c')
                ret = (typed(app)[0], app.return_code)
                banner = shown(app, '#banner')
                held = written(t.source)
            await settled(pilot)

        t.assertEqual(ret, ('A title', None))
        t.assertIn("changing 'A [b]task': ", banner)
        t.assertEqual((held, len(written(t.source))), ([], 1))
        t.assertEqual(app.return_code, 0)

    async def test_during_tick(t) -> None:
        quick_tick(t)
        no_burst_time(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            with SourceLock(t.source):
                await press_with_pause(pilot, 'j', 'l', 'g', 'space', 'e')
                banner = shown(app, '#banner')
            await unchanged(pilot)
            ret = forms(app)

        t.assertEqual(ret, 0)
        t.assertIn("closing 'One': ", banner)
