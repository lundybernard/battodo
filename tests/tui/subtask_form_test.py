"""End-to-end tests of the form that adds a subtask on the task screen."""

from os import environ
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from battodo.lib import add_subtask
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
    press_with_pause,
    unchanged,
    until,
    written,
)
from .form_fields import (
    fill,
    focused,
    form_rows,
    forms,
    in_field,
    labels,
    no_burst,
    rest,
    send,
    typed,
)
from .managing_test import lines as lines_after
from .outline_test import TASK, THREE, long_source, under_cursor
from .task_test import write_notes
from .tick_test import SIZES, events, press_at

SESSION = 'battodo.tui.session'
# `add_description_test.py` fills the last field.
FULL = ('A new [b]step', '2026-08-31', 'home,garden', '5', '1w', '')
# The same fields on the command line.
OPTIONS = [
    *('--due', '2026-08-31', '--tags', 'home,garden'),
    *('--loe', '5', '--repeat', '1w'),
]
LABELS = ['Title', 'Due', 'Tags', 'Effort', 'Repeat', 'Description']
TARGET = """\
New subtask
Parent       A task
List         a-list"""
GONE = 'this task is not open in the list any more'
NO_ID = (
    "'A task' takes no subtask here: it has no id. On the command line, a "
    "note gives it one: btodo task '<a part of its title>' note '<a note>'"
)
NO_NAME = (
    "a new subtask of the task 'A task' is not added: actor: actor must hold "
    '1 to 64 ASCII letters, digits or ._@+-, and not start with one of '
    ".@+-: 'a writer'"
)
OPEN = ('j', 'l', 'o')


class SubtaskFormTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the form above battodo.tui.task_pane."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        no_quiet_time(t)

    async def test_fields(t) -> None:
        # The hints of an effort and of a description wrap on the small screen.
        hints = (
            (
                'a whole number of 1 or more',
                'enter starts a line, ctrl+s saves',
            ),
            ('a whole number of 1 or', 'enter starts a line,'),
        )
        for size, (effort, hint) in zip(SIZES, hints):
            with t.subTest(size=size):
                app = todo_app(t, t.source)

                async with app.run_test(size=size) as pilot:
                    await pilot.press(*OPEN)
                    target = shown(app, '#target')
                    texts = [
                        [rendered(part)[0] for part in row.children]
                        for row in form_rows(app)
                    ]
                    edits = in_field(app)
                    screen = painted(app, 'FormScroll')

                rows = [
                    [text.splitlines()[0].strip() for text in row]
                    for row in texts
                ]
                t.assertEqual(target, TARGET)
                t.assertEqual(
                    rows,
                    [
                        ['Title', 'needed'],
                        ['Due', 'such as 2026-08-31'],
                        ['Tags', 'such as home,garden'],
                        ['Effort', effort],
                        ['Repeat', 'such as 7d or weekly:mon'],
                        ['Description', hint],
                    ],
                )
                t.assertTrue(edits)
                t.assertIn('Tags         such as home,garden', screen)

    async def test_target(t) -> None:
        task = '- [ ] A [b]task[/b] \x1b[2J\u202e [ID:ab12cd]'
        write(t.source, 'a-list', task)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN)
            ret = shown(app, '#target').splitlines()

        t.assertEqual(ret[1], 'Parent       A [b]task[/b] \ufffd[2J\ufffd')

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
                        await pilot.press('r', 'o')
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

    async def test_leave(t) -> None:
        before = file_texts(t.source)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'l', 'j', 'o')
            await rest(pilot)
            await pilot.press('escape')
            empty = (len(app.screen_stack), under_cursor(app))
            await pilot.press('o', 'a')
            await rest(pilot)
            await pilot.press('escape')
            await unchanged(pilot)
            asked = (forms(app), shown(app, '#message'))

        t.assertEqual(empty, (2, ('[ ] Two', 'painted')))
        t.assertEqual(asked, (1, 'press escape again to drop what you typed'))
        t.assertEqual(file_texts(t.source), before)

    async def test_texts(t) -> None:
        no_burst_time(t)
        t.enterContext(patch('battodo.tui.keys._BURST', 60.0))
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN, 'a', 'enter')
            again = shown(app, '#message')
            await fill(pilot, 'a\x1b')
            replaced = ' '.join(shown(app, '#replaced').split())

        t.assertEqual(again, 'Press enter again to end the edit.')
        t.assertEqual(
            replaced,
            'A field shows \ufffd for each character that a screen cannot '
            'show. The text of the subtask keeps the character itself, unless '
            'btodo refuses it: then delete the \ufffd.',
        )


class SubtaskAddTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the write of a new subtask."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        no_burst(t)
        no_quiet_time(t)

    async def test_record(t) -> None:
        # The id of a new task is random.
        new_task_id = t.enterContext(
            patch('battodo.lists.new_task_id', autospec=True)
        )
        new_task_id.return_value = 'nw01ab'
        for size in SIZES:
            for texts, options in (
                (FULL, OPTIONS),
                (FULL[:1], []),
            ):
                with t.subTest(texts, size=size):
                    source, twin = source_dir(t), source_dir(t)
                    for each in (source, twin):
                        write(each, 'a-list', TASK, *THREE)
                    app = todo_app(t, source)

                    async with app.run_test(size=size) as pilot:
                        await pilot.press(*OPEN)
                        await fill(pilot, *texts)
                        await send(pilot)
                        line, place = under_cursor(app)
                        banner = shown(app, '#banner')
                        depth = len(app.screen_stack)
                    *_, code = run_cli(
                        ['task', 'ab12cd', 'add', texts[0], *options],
                        {SOURCE_VAR: str(twin)},
                    )

                    t.assertTrue(line.startswith('[ ] A new [b]step'), line)
                    t.assertEqual((place, depth), ('painted', 2))
                    t.assertEqual(
                        ' '.join(banner.split()),
                        "'A new [b]step' is added to the task 'A task' with "
                        'the id nw01ab',
                    )
                    t.assertEqual(
                        written(source),
                        [('TaskAdded', 'task/nw01ab', 'agent', 'tui')],
                    )
                    t.assertEqual(code, 0)
                    t.assertEqual(events(source), events(twin))
                    t.assertEqual(
                        file_texts(source)['a-list.md'],
                        file_texts(twin)['a-list.md'],
                    )

    async def test_reading_place(t) -> None:
        for label, keys in (('at the start', ()), ('in the notes', 'GG')):
            for size in SIZES:
                with t.subTest(label, size=size):
                    source = source_dir(t)
                    long_source(source)
                    app = todo_app(t, source)

                    async with app.run_test(size=size) as pilot:
                        await pilot.press('j', 'l', *keys)
                        await pilot.pause()
                        await pilot.press('o')
                        await fill(pilot, 'A new step')
                        await send(pilot)
                        line = under_cursor(app)
                        await pilot.press('k')
                        await pilot.pause()
                        above = under_cursor(app)

                    t.assertEqual(line, ('[ ] A new step', 'painted'))
                    t.assertEqual(above, ('[x] Step 47', 'painted'))

    async def test_first_subtask(t) -> None:
        write(t.source, 'a-list', TASK)
        write_notes(t.source, 'A line\n' * 20)
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 10)) as pilot:
            await pilot.press(*OPEN)
            await fill(pilot, 'A new step')
            await send(pilot)
            ret = under_cursor(app)

        t.assertEqual(ret, ('[ ] A new step', 'painted'))

    async def test_no_title(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN)
            await fill(pilot, ' ', '2026-08-31')
            await pilot.press('down')
            await send(pilot)
            await unchanged(pilot)
            ret = (typed(app), focused(app), labels(app))
            banner = shown(app, '#message')

        t.assertEqual(
            ret,
            ([' ', '2026-08-31', *[''] * 4], 0, ['Title !', *LABELS[1:]]),
        )
        t.assertEqual(banner, 'a title is needed: type one, then press ctrl+s')
        t.assertEqual(written(t.source), [])

    async def test_refused_fields(t) -> None:
        for position, name, text, reason in (
            (
                0,
                'title',
                'A [DUE:x] step',
                "title must hold no field marker '[DUE:', not 'A [DUE:x] step'",
            ),
            (1, 'due', 'soon', "DUE must be an ISO date, not 'soon'"),
            (2, 'tags', 'a]', "TAGS must hold no ']', not 'a]'"),
            (
                3,
                'effort',
                'x',
                "LOE must be a whole number of 1 or more, not 'x'",
            ),
            (4, 'repeat', 'x', "unrecognised REPEAT value: 'x'"),
        ):
            with t.subTest(name):
                source = source_dir(t)
                write(source, 'a-list', TASK, *THREE)
                app = todo_app(t, source)
                texts, marked = list(FULL), list(LABELS)
                texts[position] = text
                marked[position] += ' !'

                async with app.run_test(size=(120, 24)) as pilot:
                    await pilot.press(*OPEN)
                    await fill(pilot, *texts)
                    await send(pilot)
                    await unchanged(pilot)
                    ret = (typed(app), focused(app), labels(app))
                    banner = shown(app, '#banner')
                    refused = written(source)
                    # The next save counts after another key.
                    await fill(pilot, *FULL)
                    await pilot.press('end')
                    await send(pilot)
                    depth = len(app.screen_stack)

                t.assertEqual(ret, (texts, position, marked))
                t.assertEqual(
                    banner, f"'{texts[0]}' is not added: {name}: {reason}"
                )
                t.assertEqual((refused, depth), ([], 2))
                t.assertEqual(len(written(source)), 1)

    async def test_parent_gone(t) -> None:
        for label, lines in (
            ('closed', [TASK.replace('[ ]', '[x]'), *THREE]),
            ('removed', ['- [ ] Another task [ID:cd34ef]']),
        ):
            with t.subTest(label):
                write(t.source, 'a-list', TASK, *THREE)
                app = todo_app(t, t.source)

                async with app.run_test(size=(120, 24)) as pilot:
                    await pilot.press(*OPEN)
                    await fill(pilot, *FULL)
                    write(t.source, 'a-list', *lines)
                    await send(pilot)
                    ret = (typed(app), labels(app))
                    banner = shown(app, '#banner')
                    await fill(pilot, *[''] * len(FULL))
                    await rest(pilot)
                    await pilot.press('escape')
                    await unchanged(pilot)
                    page = shown(app, '#banner')

                t.assertEqual(ret, (list(FULL), LABELS))
                t.assertEqual(
                    banner,
                    "'A new [b]step' is not added: parent 'A task': no open "
                    "task has the id 'ab12cd'",
                )
                t.assertIn(GONE, page)
                t.assertEqual(written(t.source), [])

    async def test_parent_changed(t) -> None:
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
                        await fill(pilot, *FULL)
                        write(source, 'a-list')
                        write(source, name, task, *THREE)
                        await send(pilot)
                        await unchanged(pilot)
                        banner = ' '.join(shown(app, '#banner').split())
                        target = shown(app, '#target')
                        ret = (typed(app), labels(app))
                        refused = written(source)
                        await send(pilot)
                        line = under_cursor(app)

                    t.assertEqual(
                        banner,
                        "'A new [b]step' is not added: the title or the list "
                        'of its parent task changed. Press ctrl+s again to '
                        f"add it to the task '{title}' of the list '{name}'",
                    )
                    t.assertEqual(
                        target,
                        f'New subtask\nParent       {title}\n'
                        f'List         {name}',
                    )
                    t.assertEqual(ret, (list(FULL), LABELS))
                    t.assertEqual(refused, [])
                    t.assertEqual(line[1], 'painted')
                    t.assertEqual(len(written(source)), 1)
                    text = file_texts(source)[f'{name}.md']
                    t.assertIn('  - [ ] A new [b]step', text)

    async def test_longer_parent(t) -> None:
        # A second save counts at once.
        t.enterContext(patch('battodo.tui.keys.REPEAT', 0.0))
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 10)) as pilot:
            await pilot.press(*OPEN)
            await fill(pilot, *FULL)
            # The banner takes its most lines after each of the two changes.
            for title in ('A chore', 'A task with a title of two lines'):
                task = TASK.replace('A task', title)
                write(t.source, 'a-list', task, *THREE)
                await send(pilot)
            ret = shown(app, '#target')

        t.assertEqual(
            ret,
            'New subtask\nParent       A task with a title of\n'
            '             two lines\nList         a-list',
        )

    async def test_moved_page(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(120, 24)) as pilot:
            await pilot.press(*OPEN)
            await fill(pilot, 'A new step')
            write(t.source, 'a-list')
            write(t.source, 'b-list', TASK, *THREE)
            await send(pilot)
            await fill(pilot, '')
            await rest(pilot)
            await pilot.press('escape')
            ret = shown(app, '#task')

        t.assertIn('A task\nFields\nList      b-list', ret)

    async def test_locked(t) -> None:
        app = todo_app(t, t.source)
        t.enterContext(patch('battodo.lock.WAIT', 0.05))

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press(*OPEN)
            await fill(pilot, *FULL)
            with SourceLock(t.source):
                await send(pilot)
            await unchanged(pilot)
            ret = (typed(app), labels(app))
            banner = shown(app, '#banner')

        t.assertEqual(ret, (list(FULL), LABELS))
        t.assertIn("'A new [b]step' is not added: ", banner)
        t.assertIn('is in use by another btodo: try again', banner)
        t.assertEqual(written(t.source), [])

    async def test_unknown(t) -> None:
        def written_and_lost(*args: Any, **kwargs: Any) -> None:
            add_subtask(*args, **kwargs)
            raise OSError('[b]why[/b]\x1b')

        call = t.enterContext(patch(f'{SESSION}.add_subtask', autospec=True))
        call.side_effect = written_and_lost
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN)
            await fill(pilot, *FULL)
            await send(pilot)
            await unchanged(pilot)
            ret = (typed(app), labels(app))
            banner = ' '.join(shown(app, '#banner').split())
            hints = await lines_after(pilot, 'ctrl+q', 'escape')
            await press_at(pilot, after_real_keys(), 'escape')
            left = (forms(app), app.return_code)

        known = 'A save has no known result. Look at the task.'
        quits = (1, f'{known} :q! quits.')
        leaves = (1, f'{known} escape again drops the form.')
        t.assertEqual(ret, (list(FULL), LABELS))
        t.assertEqual(
            banner,
            "'A new [b]step' can be in the task 'A task' or not: "
            '[b]why[/b]\ufffd; look at the task before you send the form '
            'again',
        )
        t.assertEqual(hints, [quits, leaves])
        t.assertEqual(left, (0, None))
        call.assert_called_once()

    async def test_running(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press(*OPEN)
            await fill(pilot, *FULL)
            with SourceLock(t.source):
                await pilot.press('ctrl+s')
                await until(lambda: app._session.writes)
                await pilot.press('x', 'escape', 'enter', 'q')
                ret = (typed(app), app.return_code)
                banner = shown(app, '#banner')
                held = written(t.source)
            await unchanged(pilot)
            depth = len(app.screen_stack)

        t.assertEqual(ret, (list(FULL), None))
        t.assertIn("adding 'A new [b]step': ", banner)
        t.assertEqual((held, depth), ([], 2))
        t.assertEqual(len(written(t.source)), 1)

    async def test_during_tick(t) -> None:
        quick_tick(t)
        no_burst_time(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            with SourceLock(t.source):
                await press_with_pause(pilot, 'j', 'l', 'g', 'space', 'o')
                banner = shown(app, '#banner')
            await unchanged(pilot)
            ret = forms(app)

        t.assertEqual(ret, 0)
        t.assertIn("closing 'One': ", banner)
