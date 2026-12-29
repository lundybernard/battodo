"""End-to-end tests of the task screen, with no terminal behind it."""

from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.pilot import Pilot

from battodo.tui.app import TodoApp
from battodo.tui.closing import Closing
from battodo.tui.task_screen import TaskScreen
from tests.journals import ENVELOPE, a_record, write_journal
from tests.pinned_keys import quick_tick
from tests.sources import source_dir, write

from .apps import footer, rendered, shown, styles, todo_app
from .closes import (
    no_burst_time,
    no_quiet_time,
    no_text_pause,
    settled,
    unchanged,
    written,
)
from .form_fields import fill, manage, send
from .lines import cursor_title

STEP = '- [ ] A step [ID:st01ab]'
TASK = """\
A task
Fields
List      a-list
ID        ab12cd
Rank      8.7
Priority  3.0
Effort    8
Due       2026-08-01
Repeat    7d
Tags      yard, tools
Added     2026-08-01
Description
  A line of the description
  Another line
Subtasks
[x] A closed step
[ ] An open step [LOE:2]
  [ ] A part of it
Notes
2026-10-02  A later note
            on two lines
2026-10-02  A note"""


class TaskScreenTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.task_screen.TaskScreen."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = task_source(t)

    async def test_open(t) -> None:
        for label, keys in (
            ('Enter on the home screen', ['j', 'enter']),
            ('l on the home screen', ['j', 'l']),
            ('Enter on the list screen', ['enter', 'enter']),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 40)) as pilot:
                    await pilot.press(*keys)
                    ret = shown(app, '#task')
                    banner = app.screen.query_one('#banner').display

                t.assertEqual(ret, TASK)
                t.assertFalse(banner)

    async def test_styles(t) -> None:
        source = source_dir(t)
        write(
            source,
            'a-list',
            '- [ ] Notes [ID:ab12cd]',
            '      2026-10-02  Notes',
            '  - [ ] 2026-10-02  Notes',
        )
        write_notes(source, 'Notes\n2026-10-02  Notes')
        app = todo_app(t, source)

        async with app.run_test(size=(80, 40)) as pilot:
            await pilot.press('j', 'enter')
            ret = [
                (line.strip(), *styles(part, y))
                for part in app.screen.query('#task > Static')
                for y, line in enumerate(rendered(part))
                    if '-02' in line or line.strip().endswith(('Notes', 'cd'))
            ]  # fmt: skip

        t.assertEqual(
            ret,
            [
                ('Notes', 'bold'),
                ('ID        ab12cd', 'dim', ''),
                ('2026-10-02  Notes', ''),
                ('[ ] 2026-10-02  Notes', 'bold dim', 'bold'),
                ('Notes', 'bold underline'),
                ('2026-10-02  Notes', 'dim', ''),
                ('2026-10-02  Notes', ''),
            ],
        )

    async def test_no_id(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 40)) as pilot:
            await pilot.press('G', 'enter')
            ret = shown(app, '#task')

        t.assertEqual(
            ret,
            'A task\n'
            'Fields\n'
            'List      a-list\n'
            'ID        -\n'
            'Rank      1.0\n'
            'Priority  1.0',
        )

    async def test_back(t) -> None:
        for key in ('escape', 'h'):
            with t.subTest(key):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('enter', 'j', 'enter')
                    depths = [len(app.screen_stack)]
                    line = ''
                    for _ in range(3):
                        await pilot.press(key)
                        depths.append(len(app.screen_stack))
                        line = line or cursor_title(app)

                t.assertEqual(depths, [3, 2, 1, 1])
                t.assertEqual(line, '[link=x]Second[/link]')

    async def test_keys(t) -> None:
        description = ['      A line'] * 20
        write(t.source, 'a-list', '- [ ] A task [ID:ab12cd]', *description)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 12)) as pilot:
            await pilot.press('j', 'enter')
            keys = await footer(pilot)
            ret = {}
            for key in ('j', 'down', 'k', 'up', 'G', 'g', 'end', 'home'):
                await pilot.press(key)
                await pilot.pause()
                ret[key] = scroll(app)
            await pilot.press('enter', 'l', 'ctrl+q')

        end = ret['end']
        t.assertGreater(end, 2)
        t.assertEqual(
            ret,
            {
                'j': 1,
                'down': 2,
                'k': 1,
                'up': 0,
                'G': end,
                'g': 0,
                'end': end,
                'home': 0,
            },
        )
        t.assertEqual(
            keys,
            [
                'space Tick',
                'e/E Edit',
                'o New',
                'd Done',
                'x Scratch',
                'i Info',
                'h Back',
                '? Help',
            ],
        )
        t.assertEqual(app.return_code, 0)

    async def test_read_again(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter')
            write(t.source, 'a-list', '- [ ] A new title [ID:ab12cd]')
            await pilot.press('r')
            changed = shown(app, '#task').splitlines()[0]
            write(t.source, 'a-list', '- [x] A new title [ID:ab12cd]')
            await pilot.press('r')
            closed = (shown(app, '#task'), shown(app, '#banner'))
            await pilot.press('escape')
            home = shown(app, 'LineList')

        gone = 'this task is not open in the list any more'
        t.assertEqual(changed, 'A new title')
        t.assertEqual(closed, ('', gone))
        t.assertEqual(home, '')

    async def test_comes_back(t) -> None:
        quick_tick(t)
        no_burst_time(t)
        no_text_pause(t)
        with_id, without_id = '- [ ] A task [ID:ab12cd]', '- [ ] A task'
        # Each move names the list where a tick finds its step, and then the
        # list where the task comes back.
        for label, task, moves in (
            ('its own list', with_id, [('b', 'a')]),
            ('its own list, a task without an id', without_id, [('b', 'a')]),
            ('the list of the write', with_id, [('b', 'b')]),
            ('the list that it moved to', with_id, [('b', 'b'), ('c', 'b')]),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a', task, f'  {STEP}')
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter')
                    gone = [
                        await tick_in(pilot, source, written_in, back, task)
                        for written_in, back in moves
                    ]
                    ret = page_head(app)

                t.assertEqual(gone, [''] * len(moves))
                t.assertEqual(
                    ret, (f'A task\nFields\nList      {moves[-1][1]}', '')
                )

    async def test_another_list(t) -> None:
        source = source_dir(t)
        write(source, 'a', '- [ ] A task [ID:ab12cd]', f'  {STEP}')
        app = todo_app(t, source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter')
            ret = []
            for name in ('b', 'a', 'c'):
                move(source, name, '- [ ] A task [ID:ab12cd]', f'  {STEP}')
                await pilot.press('r')
                ret.append(page_head(app))

        t.assertEqual(
            ret,
            [
                ('A task\nFields\nList      b', ''),
                ('A task\nFields\nList      a', ''),
                ('A task\nFields\nList      c', ''),
            ],
        )

    async def test_own_list_first(t) -> None:
        for label, name, title in (
            ('the page never left it', 'b', 'A task'),
            ('the page comes back to it', 'a', 'A copy'),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, name, '- [ ] A task [ID:ab12cd]')
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter')
                    move(source, 'b', '- [ ] A task [ID:ab12cd]')
                    await pilot.press('r')
                    write(source, 'a', '- [ ] A copy [ID:ab12cd]')
                    await pilot.press('r')
                    ret = page_head(app)

                t.assertEqual(ret, (f'{title}\nFields\nList      {name}', ''))

    async def test_writes_in_another_list(t) -> None:
        quick_tick(t)
        no_burst_time(t)
        no_text_pause(t)
        no_quiet_time(t)
        # The id of a new task is random.
        new_task_id = t.enterContext(
            patch('battodo.lists.new_task_id', autospec=True)
        )
        new_task_id.return_value = 'nw01ab'
        source = source_dir(t)
        another = '  - [ ] Another [ID:st02ab]'
        task = ('- [ ] A task [ID:ab12cd]', f'  {STEP}', another)
        write(source, 'a', *task)
        app = todo_app(t, source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter')
            move(source, 'b', *task)
            await pilot.press('r', 'j', 'k', 'space')
            await settled(pilot)
            lists = []
            for keys, text in (
                ('e', 'A new title'),
                ('n', 'A note'),
                ('jE', 'A new step'),
                ('o', 'Last'),
            ):
                await pilot.press(*keys)
                lists.append(shown(app, '#target').splitlines()[-1])
                await fill(pilot, text)
                await send(pilot)
            ret = page_head(app)
            await manage(t, pilot, 'd')
            lists.append(shown(app, '#target').splitlines()[2])
            await send(pilot)

        t.assertEqual(
            ret,
            (
                'A new title\nFields\nList      b',
                "'Last' is added to the task 'A new title' with the id nw01ab",
            ),
        )
        t.assertEqual(lists, ['List         b'] * 5)
        t.assertEqual(
            written(source),
            [
                ('TaskCompleted', 'task/st01ab', 'agent', 'tui'),
                ('TaskUpdated', 'task/ab12cd', 'agent', 'tui'),
                ('TaskAnnotated', 'task/ab12cd', 'agent', 'tui'),
                ('TaskUpdated', 'task/st02ab', 'agent', 'tui'),
                ('TaskAdded', 'task/nw01ab', 'agent', 'tui'),
                ('TaskCompleted', 'task/ab12cd', 'agent', 'tui'),
            ],
        )

    async def test_same_title(t) -> None:
        quick_tick(t)
        no_burst_time(t)
        no_text_pause(t)
        no_quiet_time(t)
        for label, task, other in (
            ('no id', '- [ ] A task', '- [ ] A task'),
            ('its own id', '- [ ] A task [ID:ab12cd]', '- [ ] A task'),
            ('another id', '- [ ] A task', '- [ ] A task [ID:cd34ef]'),
        ):
            with t.subTest(label):
                source = source_dir(t)
                own = (task, f'  {STEP}')
                others = (other, '  - [ ] Another step [ID:st02ab]')
                write(source, 'a', *own)
                write(source, 'b', *others)
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter')
                    ret = []
                    for in_a, in_b, keys in (
                        ((), others, ()),
                        (own, others, ()),
                        # This tick finds its step in `b`, and is refused.
                        ((), (*others, STEP), ('j', 'space')),
                        (own, others, ()),
                        ((), others, ()),
                    ):
                        write(source, 'a', *in_a)
                        write(source, 'b', *in_b)
                        await pilot.press(*keys)
                        await settled(pilot)
                        await pilot.press('r')
                        ret.append(page_head(app))
                    await pilot.press('j', 'space', 'E')
                    await unchanged(pilot)
                    depth = len(app.screen_stack)

                gone = ('', 'this task is not open in the list any more')
                back = ('A task\nFields\nList      a', '')
                t.assertEqual(ret, [gone, back, gone, back, gone])
                t.assertEqual((depth, written(source)), (2, []))

    async def test_late_tick(t) -> None:
        # A tick can arrive after the key that leaves the page.
        source = source_dir(t)
        steps = ('  - [ ] A step [ID:st01ab]', '  - [ ] Another step')
        write(source, 'a-list', '- [ ] A task [ID:ab12cd]', *steps)
        app = todo_app(t, source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter')
            page = app.screen
            assert isinstance(page, TaskScreen)
            await pilot.press('escape')
            closing = Closing('a-list', 'st01ab', 'A step', scratch=False)
            app.post_message(TaskScreen.Ticked(page, closing))
            await unchanged(pilot)

        t.assertEqual(written(source), [])

    async def test_long_text(t) -> None:
        source = source_dir(t)
        title = 'word ' * 100 + 'end'
        write(source, 'a-list', f'- [ ] {title}', '      a [b]\ttab')
        app = todo_app(t, source)

        async with app.run_test(size=(60, 24)) as pilot:
            await pilot.press('j', 'enter')
            ret = shown(app, '#task')

        t.assertEqual(' '.join(ret.split())[:503], title)
        t.assertIn('\n  a [b] tab', ret)

    async def test_joined_title(t) -> None:
        for label, letter, expected in (
            ('a joiner is replaced', 'x', 'x\ufffd' * 154 + 'x'),
            ('a joiner is left out', 'क', 'क' * 155),
        ):
            with t.subTest(label):
                source = source_dir(t)
                title = '\u200d'.join(letter * 155)
                write(source, 'a-list', f'- [ ] {title}')
                app = todo_app(t, source)

                async with app.run_test(size=(60, 24)) as pilot:
                    await pilot.press('j', 'enter')
                    ret, _ = shown(app, '#task').split('Fields')

                t.assertEqual(''.join(ret.split()), expected)

    async def test_copy(t) -> None:
        source = source_dir(t)
        hidden = '\u200b\u2060\U000e0041\U00013430🏽'
        title = f'a\x1b[2Jb \u202e[@click=quit]c[/]{hidden}'
        write(source, 'a-list', f'- [ ] {title} [ID:ab12cd]')
        write_notes(source, 'a \ud800note')
        app = todo_app(t, source)

        async with app.run_test(size=(60, 24)) as pilot:
            await pilot.press('j', 'enter')
            app.screen.query_one('#task').text_select_all()
            await pilot.press('ctrl+c')
            await unchanged(pilot)
            first, *_, last = app.clipboard.splitlines()
            code = app.return_code

        t.assertEqual(
            first, 'a\ufffd[2Jb \ufffd[@click=quit]c[/]' + '\ufffd' * 5
        )
        t.assertEqual(last, '2026-10-02  a \ufffdnote')
        t.assertIsNone(code)


def task_source(t: IsolatedAsyncioTestCase) -> Path:
    """A list with a full task, whose notes the journal holds."""
    source = source_dir(t)
    write(
        source,
        'a-list',
        '- [ ] A task [P:3] [LOE:8] [DUE:2026-08-01] [REPEAT:7d]'
        ' [TAGS:yard,tools] [ADDED:2026-08-01] [ID:ab12cd]',
        '      A line of the description',
        '      Another line',
        '  - [x] A closed step',
        '  - [ ] An open step [LOE:2] [ID:st01ab]',
        '    - [ ] A part of it',
        '- [ ] [link=x]Second[/link] [P:2] [ID:cd34ef]',
        '- [ ] A task [P:1]',
    )
    write_notes(source, 'A note', 'A later note\non two lines')
    return source


def write_notes(source: Path, *notes: str) -> None:
    """The journal of a source: `notes` on the task `ab12cd`."""
    snapshot = {'title': 'A task', 'done': False, 'fields': {}}
    records = [
        ENVELOPE
        | a_record(
            'TaskAnnotated', 'ab12cd', snapshot=snapshot, attrs={'note': note}
        )
        | {'seq': seq, 'stream_seq': seq, 'event_id': f'note-{seq}'}
        for seq, note in enumerate(notes, 1)
    ]
    write_journal(source, records)


def scroll(app: TodoApp) -> int:
    """The first line of the task that stands on the screen."""
    return round(app.screen.query_one('#task').scroll_offset.y)


async def tick_in(
    pilot: Pilot[None], source: Path, found_in: str, back: str, task: str
) -> str:
    """Tick `STEP` after it moved alone, and then bring its task back.

    The tick finds the step in the list `found_in`, and is refused. The task
    comes back in the list `back`. The result is the text of the page while
    no list holds the task.
    """
    move(source, found_in, STEP)
    # A tick counts only after a key that moves the cursor.
    await pilot.press('j', 'space')
    await settled(pilot)
    gone = shown(pilot.app, '#task')
    move(source, back, task, f'  {STEP}')
    await pilot.press('r')
    return gone


def page_head(app: TodoApp) -> tuple[str, str]:
    """The first lines of the page, down to its list, and its banner."""
    lines = shown(app, '#task').splitlines()
    return '\n'.join(lines[:3]), shown(app, '#banner')


def move(source: Path, name: str, *items: str) -> None:
    """Write `items` in the list `name`, and leave every other list empty."""
    for path in source.glob('*.md'):
        write(source, path.stem)
    write(source, name, *items)
