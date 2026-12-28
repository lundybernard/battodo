"""End-to-end tests of the form that changes the subtask under the cursor."""

from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.events import Paste

from battodo.lock import SourceLock
from tests.cli.cli_runner import run_cli
from tests.environment import SOURCE_VAR
from tests.sources import file_texts, source_dir, write

from .apps import painted, shown, todo_app
from .closes import (
    after_real_keys,
    no_quiet_time,
    no_text_pause,
    unchanged,
    written,
)
from .edit_form_test import NO_CHANGE
from .form_fields import fill, focused, forms, labels, no_burst, send, typed
from .message_line_test import cut
from .outline_test import TASK, THREE, long_source, under_cursor
from .subtask_form_test import GONE
from .tick_test import SIZES, events, press_at

STEP = (
    '    - [ ] A [b]step [LOE:2] [DUE:2026-08-31] [REPEAT:7d] '
    '[TAGS:home,,yard] [ID:st02ab]'
)
LINES = (
    '- [ ] A task [P:3] [ID:ab12cd]',
    '  - [ ] One [ID:st01ab]',
    STEP,
    '  - [ ] Three [ID:st03ab]',
)
STORED = ['A [b]step', '2026-08-31', 'home,,yard', '2', '7d', '']
LABELS = ['Title', 'Due', 'Tags', 'Effort', 'Repeat', 'Description']
TARGET = """\
Edit subtask
Subtask      A [b]step
List         a-list"""
NO_ID = (
    "'Two' takes no change here: it has no id. On the command line, a note "
    "gives it one: btodo task '<a part of its title>' note '<a note>'"
)
NO_SUBTASK = (
    'this task has no subtask to change: press e to change the task itself'
)
WAIT = 'Wait 2 seconds without a key, then press E again.'
MOVED = (
    'the list changed, and the cursor stands on another subtask: look at it, '
    'then wait two seconds and press E again.'
)
OPEN = ('j', 'enter', 'j', 'E')


class EditSubtaskTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the edit of a subtask on the task screen."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', *LINES)
        no_burst(t)
        no_quiet_time(t)

    async def test_form(t) -> None:
        *above, three = LINES
        lines = ('          One [b]line', '          Two')
        write(t.source, 'a-list', *above, *lines, three)
        stored = [*STORED[:-1], 'One [b]line\nTwo']
        before = file_texts(t.source)
        for size in ((80, 25), (40, 11)):
            with t.subTest(size=size):
                app = todo_app(t, t.source)

                async with app.run_test(size=size) as pilot:
                    await pilot.press(*OPEN)
                    target = shown(app, '#target')
                    ret = (labels(app), typed(app), focused(app))
                    screen = painted(app, 'FormScroll')
                    await send(pilot)
                    await unchanged(pilot)
                    hint = shown(app, '#message')
                    await pilot.press('escape')
                    left = (forms(app), under_cursor(app)[1])

                t.assertEqual(target, TARGET)
                t.assertEqual(ret, (LABELS, stored, 0))
                rows = [line.strip() for line in screen.splitlines()]
                t.assertIn(f'{LABELS[-1]:<13}One [b]line', rows)
                t.assertEqual(' '.join(hint.split()), cut(NO_CHANGE, size[0]))
                t.assertEqual(left, (0, 'painted'))
                t.assertEqual(file_texts(t.source), before)

    async def test_long_title(t) -> None:
        title = 'A long step ' * 500
        write(t.source, 'a-list', LINES[0], f'  - [ ] {title} [ID:st01ab]')
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 10)) as pilot:
            await pilot.press('j', 'enter', 'E')
            lines = painted(app, 'FormScroll').splitlines()

        t.assertEqual(
            [line.strip() for line in lines[:3]],
            [
                'Edit subtask',
                'Subtask      A long step A long ste…',
                'List         a-list',
            ],
        )
        t.assertEqual(lines[3].split()[0], LABELS[0])

    async def test_leave(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN)
            await fill(pilot, 'A new step')
            await pilot.press('escape')
            await unchanged(pilot)
            ret = (forms(app), shown(app, '#message'))

        t.assertEqual(ret, (1, 'press escape again to drop what you typed'))

    async def test_no_form(t) -> None:
        no_text_pause(t)
        one, two, three = THREE
        for label, lines, message, row in (
            (
                'a ticked subtask',
                (TASK, one, two.replace('[ ]', '[x]'), three),
                "'Two' is ticked already: this page does not edit it",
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
                        await pilot.press('r', 'E')
                        await unchanged(pilot)
                        ret = ' '.join(shown(app, '#banner').split())
                        line = shown(app, '#message')
                        count = forms(app)

                    expected = (message, cut(row, size[0]), 0)
                    t.assertEqual((ret, line, count), expected)

    async def test_record(t) -> None:
        text = 'Text\nMore'
        for size in SIZES:
            for label, texts, options, changes in (
                (
                    'every field',
                    ['A [i]new step', '2026-09-12', 'a,b', '5', '1w', text],
                    [
                        *('--title', 'A [i]new step', '--due', '2026-09-12'),
                        *('--tags', 'a,b', '--loe', '5', '--repeat', '1w'),
                        *('--description', text),
                    ],
                    (
                        "title 'A [i]new step', due '2026-09-12', "
                        "tags 'a,b', effort '5', repeat '1w', description "
                        "'Text…'"
                    ),
                ),
                (
                    'emptied fields',
                    [STORED[0], '', '', '', '', ''],
                    [
                        *('--due', 'None', '--tags', 'None'),
                        *('--loe', 'None', '--repeat', 'None'),
                    ],
                    'no due, no tags, no effort, no repeat',
                ),
            ):
                with t.subTest(label, size=size):
                    source, twin = source_dir(t), source_dir(t)
                    for each in (source, twin):
                        write(each, 'a-list', *LINES)
                        # The journal then holds the tasks around the subtask.
                        for name in ('ab12cd', 'st01ab', 'st03ab'):
                            command(each, name, 'note', 'a note')
                    before = journal(source)
                    app = todo_app(t, source)

                    async with app.run_test(size=size) as pilot:
                        await pilot.press(*OPEN)
                        await fill(pilot, *texts)
                        await send(pilot, 'ctrl+s')
                        banner = ' '.join(shown(app, '#banner').split())
                        line, place = under_cursor(app)
                        depth = len(app.screen_stack)
                    code = command(twin, 'st02ab', 'update', *options)

                    t.assertEqual(banner, f"'A [b]step' is changed: {changes}")
                    t.assertTrue(line.startswith(f'[ ] {texts[0]}'), line)
                    t.assertEqual((place, depth, code), ('painted', 2, 0))
                    # One new record stands behind the old ones.
                    after = journal(source)
                    t.assertEqual(after[: len(before)], before)
                    t.assertEqual(
                        written(source)[3:],
                        [('TaskUpdated', 'task/st02ab', 'agent', 'tui')],
                    )
                    t.assertEqual(events(source), events(twin))
                    stored = file_texts(source)['a-list.md']
                    t.assertEqual(stored, file_texts(twin)['a-list.md'])
                    for other in (LINES[0], LINES[1], LINES[3]):
                        t.assertIn(f'{other}\n', stored)

    async def test_refused_field(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press(*OPEN)
            await fill(pilot, *STORED[:3], '0')
            await send(pilot)
            await unchanged(pilot)
            ret = (labels(app), focused(app))
            banner = shown(app, '#banner')

        t.assertEqual(ret, ([*LABELS[:3], 'Effort !', *LABELS[4:]], 3))
        t.assertEqual(
            banner,
            "'A [b]step' is not changed: effort: LOE must be a whole number "
            "of 1 or more, not '0'",
        )
        t.assertEqual(written(t.source), [])

    async def test_changed(t) -> None:
        # A second Enter counts at once.
        t.enterContext(patch('battodo.tui.keys.REPEAT', 0.0))
        task, one, _, three = LINES
        changed = (
            "'A chore' is not changed: another writer changed it. The fields "
            'that you did not change show the new values. Save again to '
            'write yours'
        )
        gone = (
            "'A [b]step' is not changed: id: no open task has the id 'st02ab'"
        )
        chore = STEP.replace('A [b]step', 'A chore')
        for label, lines, message, title, count in (
            (
                'another title',
                (task, one, chore, three),
                changed,
                'A chore',
                1,
            ),
            (
                'a top-level task, whose priority the form does not show',
                (task, chore.strip().replace('[DUE', '[P:4] [DUE'), one),
                changed,
                'A chore',
                1,
            ),
            (
                'a ticked subtask',
                (task, one, STEP.replace('[ ]', '[x]'), three),
                gone,
                STORED[0],
                0,
            ),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', *LINES)
                app = todo_app(t, source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await pilot.press(*OPEN)
                    await fill(pilot, STORED[0], '2026-09-12')
                    write(source, 'a-list', *lines)
                    before = file_texts(source)
                    await send(pilot)
                    await unchanged(pilot)
                    banner = shown(app, '#banner')
                    ret = (typed(app), labels(app))
                    refused = file_texts(source)
                    await send(pilot)
                    await unchanged(pilot)
                text = file_texts(source)['a-list.md']

                t.assertEqual(banner, message)
                texts = [title, '2026-09-12', *STORED[2:]]
                t.assertEqual(ret, (texts, LABELS))
                t.assertEqual(refused, before)
                t.assertEqual(len(written(source)), count)
                expected = '\n'.join(lines)
                if count:
                    expected = expected.replace('2026-08-31', '2026-09-12')
                t.assertIn(expected, text)

    async def test_moved(t) -> None:
        # A second Enter counts at once.
        t.enterContext(patch('battodo.tui.keys.REPEAT', 0.0))
        task, one, step, three = LINES
        for label, left, moved, title in (
            (
                'the subtask alone',
                (task, one, three),
                (step.strip(),),
                '[ ] Three',
            ),
            (
                'the task with its subtasks, and a new one above them',
                ('- [ ] Another [ID:ef34ab]',),
                (task, '  - [ ] Zero [ID:st00ab]', one, step, three),
                f'[ ] {STORED[0]}',
            ),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', *LINES)
                app = todo_app(t, source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await pilot.press(*OPEN)
                    await fill(pilot, STORED[0], '2026-09-12')
                    write(source, 'a-list', *left)
                    write(source, 'b-list', *moved)
                    await send(pilot)
                    await send(pilot)
                    banner = shown(app, '#banner')
                    line, place = under_cursor(app)

                t.assertEqual(
                    banner, "'A [b]step' is changed: due '2026-09-12'"
                )
                t.assertTrue(line.startswith(title), line)
                t.assertEqual(place, 'painted')

    async def test_reading_place(t) -> None:
        for size in SIZES:
            with t.subTest(size=size):
                source = source_dir(t)
                long_source(source)
                app = todo_app(t, source)

                async with app.run_test(size=size) as pilot:
                    await pilot.press('j', 'enter', 'j', 'j')
                    app.screen.query_one('#task').scroll_end(animate=False)
                    await pilot.pause()
                    await pilot.pause()
                    away = under_cursor(app)
                    await pilot.press('E')
                    await fill(pilot, 'A new step')
                    await send(pilot)
                    ret = under_cursor(app)

                t.assertEqual(away, ('[ ] Step 2', 'cut'))
                t.assertEqual(ret, ('[ ] A new step', 'painted'))

    async def test_during_tick(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            with SourceLock(t.source):
                await pilot.press('j', 'enter', 'j', 'space', 'E')
                banner = shown(app, '#banner')
            await unchanged(pilot)
            ret = forms(app)

        t.assertEqual(ret, 0)
        t.assertIn("closing 'A [b]step': ", banner)


class EditSubtaskGuardTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the guard of the edit of a subtask."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        t.start = after_real_keys()

    async def test_moved_cursor(t) -> None:
        steps = [f'  - [ ] Step {n} [ID:st{n:02}ab]' for n in range(20)]
        for label, scrolls, place in (
            ('a cursor on the screen', False, 'painted'),
            ('a cursor that the user scrolled away from', True, 'cut'),
        ):
            with t.subTest(label):
                write(t.source, 'a-list', TASK, *steps)
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 14)) as pilot:
                    await pilot.press('j', 'enter', 'j')
                    write(t.source, 'a-list', TASK, steps[0], *steps[2:])
                    await press_at(pilot, t.start, 'r')
                    if scrolls:
                        app.screen.query_one('#task').scroll_end(animate=False)
                        await pilot.pause()
                        await pilot.pause()
                    before = under_cursor(app)
                    await press_at(pilot, t.start + 2, 'E')
                    await unchanged(pilot)
                    hint = ' '.join(shown(app, '#banner').split())
                    first = (forms(app), hint)
                    after = under_cursor(app)
                    await press_at(pilot, t.start + 4, 'E')
                    second = shown(app, '#target') if forms(app) else 'no form'

                t.assertEqual(before, ('[ ] Step 2', place))
                t.assertEqual(first, (0, MOVED))
                t.assertEqual(after, ('[ ] Step 2', 'painted'))
                t.assertEqual(
                    second,
                    'Edit subtask\nSubtask      Step 2\nList         a-list',
                )

    async def test_paste(t) -> None:
        app = todo_app(t, t.source)
        paste = Paste('a text')
        paste.time = t.start

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter')
            app.post_message(paste)
            await press_at(pilot, t.start + 1, 'E')
            await unchanged(pilot)
            early = (forms(app), shown(app, '#message'))
            await press_at(pilot, t.start + 3, 'E')
            late = forms(app)

        t.assertEqual((early, late), ((0, WAIT), 1))


def command(source: Path, *args: str) -> int:
    """Run `btodo task` on a source, and give its exit code."""
    *_, code = run_cli(['task', *args], {SOURCE_VAR: str(source)})
    return code


def journal(source: Path) -> bytes:
    """The bytes of the journal of a source."""
    return (source / '.journal' / 'log.jsonl').read_bytes()
