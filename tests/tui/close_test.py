"""End-to-end tests of a close from the task screen."""

from asyncio import sleep, timeout
from collections.abc import Callable
from functools import partial
from json import loads
from os import environ
from pathlib import Path
from threading import Event
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock, patch

from textual.events import Key, Paste
from textual.pilot import Pilot

from battodo.lib import RefusalError, complete_item
from battodo.lock import SourceLock
from battodo.receipt import TaskReceipt
from battodo.tui.app import TodoApp
from battodo.tui.forms import QuestionScreen
from tests.environment import ACTOR_VAR
from tests.sources import fault_after_write, file_texts, source_dir, write

from .apps import cursor, footer, shown, styles, todo_app

SESSION = 'battodo.tui.session'
FIELDS = """\
List         a-list
ID           ab12cd
Recorded as  agent
             The name is a label that the writing program supplied.
             It does not prove who wrote the record.
Title        A [b]task[/b]"""
NO_ID = (
    "'Another task' is not closed: it has no id. On the command line, a note "
    "gives it one: btodo task '<a part of its title>' note '<a note>'"
)
NO_NAME = (
    "'A [b]task[/b]' is not closed: actor: actor must hold 1 to 64 ASCII "
    'letters, digits or ._@+-, and not start with one of .@+-: '
    "'a\\tname'"
)


class QuestionScreenTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.forms.QuestionScreen."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = close_source(t)

    async def test_question(t) -> None:
        before = file_texts(t.source)
        for key, leave, heading in (
            ('d', 'n', 'Complete this task?'),
            (
                'x',
                'escape',
                'Scratch this task? It then closes without a completion.',
            ),
        ):
            with t.subTest(key):
                app = todo_app(t, t.source)

                async with app.run_test(size=(120, 24)) as pilot:
                    await pilot.press('j', 'enter', key)
                    ret = shown(app, '#question')
                    keys = shown(app, '#keys')
                    in_footer = await footer(pilot)
                    marks = styles(app.screen.query_one('#question'), 2)
                    await pilot.press(leave)
                    depth = len(app.screen_stack)
                    page = shown(app, '#task').splitlines()[0]

                t.assertEqual(ret, f'{heading}\n{FIELDS}')
                t.assertEqual(keys, 'Press y to confirm, or n to go back.')
                t.assertEqual(
                    in_footer,
                    [
                        'j Down',
                        'k Up',
                        'g First',
                        'G Last',
                        'n No',
                        'q Quit',
                    ],
                )
                t.assertEqual(marks, ['dim', ''])
                t.assertEqual((depth, page), (2, 'A [b]task[/b]'))
        t.assertEqual(file_texts(t.source), before)

    async def test_long_title(t) -> None:
        title = 'word ' * 100 + 'end'
        write(t.source, 'a-list', f'- [ ] {title} [ID:ab12cd]')
        app = todo_app(t, t.source)

        async with app.run_test(size=(60, 16)) as pilot:
            await pilot.press('j', 'enter', 'd')
            first = app.screen.query_one('#question').region.y
            keys = shown(app, '#keys')
            text = shown(app, '#question')
            await pilot.press('G')
            last = app.screen.query_one('#question').region.y

        t.assertEqual(' '.join(text.split('Title')[1].split()), title)
        t.assertLess(last, first)
        t.assertEqual(keys, 'Press y to confirm, or n to go back.')

    async def test_copy(t) -> None:
        hidden = '\u200b\u2060\U000e0041\U00013430🏽'
        title = f'a\x1b[2Jb \u202e[@click=quit]c[/]{hidden}'
        write(t.source, 'a-list', f'- [ ] {title} [ID:ab12cd]')
        app = todo_app(t, t.source)

        async with app.run_test(size=(120, 24)) as pilot:
            await pilot.press('j', 'enter', 'd')
            app.screen.query_one('#question').text_select_all()
            await pilot.press('ctrl+c')
            ret = app.clipboard.splitlines()
            code = app.return_code

        shown_title = 'a\ufffd[2Jb \ufffd[@click=quit]c[/]' + '\ufffd' * 5
        t.assertIn(f'Title        {shown_title}', ret)
        t.assertIsNone(code)

    async def test_refused(t) -> None:
        for label, keys, actor, message in (
            (
                'a task without an id',
                ['G', 'enter', 'd'],
                'agent',
                NO_ID,
            ),
            (
                'a name that no record can hold',
                ['j', 'enter', 'x'],
                'a\tname',
                NO_NAME,
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)
                environ[ACTOR_VAR] = actor

                async with app.run_test(size=(200, 24)) as pilot:
                    await pilot.press(*keys)
                    depth = len(app.screen_stack)
                    banner = shown(app, '#banner')
                    await pilot.press('r')
                    after = app.screen.query_one('#banner').display

                t.assertEqual((depth, banner), (2, message))
                t.assertFalse(after)

    async def test_closed_task(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('j', 'enter')
            write(t.source, 'a-list')
            await pilot.press('r', 'd', 'x')
            depth = len(app.screen_stack)

        t.assertEqual((depth, app.return_code), (2, None))

    async def test_two_keys(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('j', 'enter')
            for key in ('d', 'x', 'd'):
                app.simulate_key(key)
            await pilot.pause()
            ret = questions(app)

        t.assertEqual(ret, 1)


class WriteTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the write of a close."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = close_source(t)

    async def test_record(t) -> None:
        for key, kind in (('d', 'TaskCompleted'), ('x', 'TaskScratched')):
            for opener, depth in (
                (['j', 'enter'], 1),
                (['enter', 'enter'], 2),
            ):
                with t.subTest(key, opener=opener):
                    source = close_source(t)
                    app = todo_app(t, source)

                    async with app.run_test() as pilot:
                        await pilot.press(*opener, key, 'y')
                        await settled(pilot)
                        ret = (len(app.screen_stack), cursor(app))
                        banner = app.screen.query_one('#banner').display

                    t.assertEqual(ret[0], depth)
                    t.assertIn('A third task', ret[1])
                    t.assertFalse(banner)
                    t.assertEqual(
                        written(source),
                        [(kind, 'task/ab12cd', 'agent', 'tui')],
                    )

    async def test_same_title(t) -> None:
        write(
            t.source,
            'a-list',
            *(f'- [ ] [x] "it\'s" [ID:{name}]' for name in ('aa', 'bb', 'cc')),
        )
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('j', 'j', 'enter', 'd', 'y')
            await settled(pilot)

        ((_, stream, *_),) = written(t.source)
        t.assertEqual(stream, 'task/bb')

    async def test_running(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            with SourceLock(t.source):
                await pilot.press('enter', 'enter', 'd', 'y')
                banner = shown(app, '#banner')
                await pilot.press('r', 'd', 'x', 'escape')
                await pilot.press('j', 'enter', 'd')
                ret = (questions(app), shown(app, '#banner'))
                title = shown(app, '#task').splitlines()[0]
                held = written(t.source)
            await settled(pilot)
            after = (len(app.screen_stack), shown(app, '#task'))
            display = app.screen.query_one('#banner').display

        progress = (
            "closing 'A [b]task[/b]': a quit waits for the end of this "
            'write, and no other write starts before it'
        )
        t.assertEqual(banner, progress)
        t.assertEqual(ret, (0, progress))
        t.assertEqual(title, 'A third task')
        t.assertEqual(held, [])
        t.assertEqual(len(written(t.source)), 1)
        # The screen that the user opened meanwhile stays.
        t.assertEqual((after[0], after[1][:12]), (3, 'A third task'))
        t.assertFalse(display)

    async def test_locked(t) -> None:
        app = todo_app(t, t.source)
        t.enterContext(patch('battodo.lock.WAIT', 0.05))

        async with app.run_test(size=(200, 24)) as pilot:
            with SourceLock(t.source):
                await pilot.press('j', 'enter', 'd', 'y')
                await settled(pilot)
            ret = (len(app.screen_stack), shown(app, '#task')[:13])
            banner = shown(app, '#banner')

        t.assertEqual(ret, (2, 'A [b]task[/b]'))
        t.assertIn("'A [b]task[/b]' is not closed: ", banner)
        t.assertIn('is in use by another btodo: try again', banner)
        t.assertEqual(written(t.source), [])

    async def test_changed(t) -> None:
        changed = (
            "'A [b]task[/b]' is not closed: its title or its list is not the "
            'one that the question showed'
        )
        for label, name, line, title, message in (
            (
                'renamed',
                'a-list',
                '- [ ] A new title [ID:ab12cd]',
                'A new title',
                changed,
            ),
            (
                'moved',
                'b-list',
                '- [ ] A [b]task[/b] [ID:ab12cd]',
                'A [b]task[/b]',
                changed,
            ),
            (
                'closed',
                'a-list',
                '- [ ] Another task [ID:ef56ab]',
                '',
                (
                    "'A [b]task[/b]' is not closed: id: no open task has the "
                    "id 'ab12cd'\nthis task is not open in the list any more"
                ),
            ),
        ):
            with t.subTest(label):
                source = close_source(t)
                app = todo_app(t, source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await pilot.press('j', 'enter', 'd')
                    write(source, 'a-list')
                    write(source, name, line)
                    await pilot.press('y')
                    await settled(pilot)
                    depth = len(app.screen_stack)
                    page = shown(app, '#task').split('\n')
                    banner = shown(app, '#banner')

                t.assertEqual((depth, page[0]), (2, title))
                t.assertEqual(banner, message)
                t.assertEqual(written(source), [])

    async def test_errors(t) -> None:
        call = t.enterContext(patch(f'{SESSION}.complete_item', autospec=True))
        name = "'A [b]task[/b]'"
        unknown = 'look at the task before you repeat the change'
        for error, message in (
            (
                RefusalError('[b]why[/b]\x1b', field='due'),
                f'{name} is not closed: due: [b]why[/b]\ufffd',
            ),
            (
                KeyError(),
                f'{name} can be closed or not: KeyError; {unknown}',
            ),
        ):
            with t.subTest(error=error):
                call.reset_mock()
                call.side_effect = error
                app = todo_app(t, t.source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await pilot.press('j', 'enter', 'd', 'y')
                    await settled(pilot)
                    depth = len(app.screen_stack)
                    banner = shown(app, '#banner')

                t.assertEqual((depth, banner), (2, message))
                call.assert_called_once()

    async def test_warning(t) -> None:
        app = todo_app(t, t.source)
        fault = Mock(spec=['__call__'], side_effect=OSError('why'))

        async with app.run_test(size=(200, 24)) as pilot:
            with fault_after_write(fault):
                await pilot.press('j', 'enter', 'd', 'y')
                await settled(pilot)
            depth = len(app.screen_stack)
            banner = shown(app, '#banner')

        t.assertEqual(depth, 1)
        t.assertEqual(
            banner,
            'warning: why; the change is written: do not repeat the change',
        )
        t.assertEqual(len(written(t.source)), 1)

    async def test_repeating(t) -> None:
        write(
            t.source,
            'a-list',
            '- [ ] A task [DUE:2026-08-05] [REPEAT:7d] [ID:ab12cd]',
        )
        app = todo_app(t, t.source)
        banners = []

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('j')
            for _ in range(2):
                await pilot.press('enter', 'd', 'y')
                await settled(pilot)
                banners.append(shown(app, '#banner'))
            line = cursor(app)

        # The next date counts from the day of the close.
        again = "'A task' repeats: it is open again, and due 2026-08-12"
        t.assertEqual(banners, [again, again])
        t.assertIn('A task', line)
        t.assertEqual(len(written(t.source)), 2)


class ConfirmTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the keys that a question does not take."""

    def setUp(t) -> None:
        t.source = close_source(t)

    async def test_early_key(t) -> None:
        for key in ('y', 'n'):
            with t.subTest(key):
                app = todo_app(t, t.source)

                async with app.run_test() as pilot:
                    await pilot.press('j', 'enter')
                    early = Key(key, key)
                    await pilot.press('d')
                    app.post_message(early)
                    await settled(pilot)
                    ret = questions(app)

                t.assertEqual(ret, 1)
                t.assertEqual(written(t.source), [])

    async def test_unpainted(t) -> None:
        t.enterContext(
            patch.object(QuestionScreen, 'call_after_refresh', autospec=True)
        )
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('j', 'enter', 'd', 'y')
            await settled(pilot)
            ret = questions(app)

        t.assertEqual(ret, 1)
        t.assertEqual(written(t.source), [])

    def test_ended(t) -> None:
        # A key can arrive after the program has closed its last screen.
        app = todo_app(t, t.source)
        key = Key('y', 'y')

        app.on_key(key)

        t.assertTrue(key._no_default_action)

    async def test_burst(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('j', 'enter')
            app.post_message(Key('d', 'd'))
            await until(lambda: questions(app) == 1)
            # The question is on the stack, and it is not painted yet.
            for key in 'yxynxyd':
                app.post_message(Key(key, key))
            await settled(pilot)
            ret = questions(app)

        t.assertEqual(ret, 1)
        t.assertEqual(written(t.source), [])

    async def test_held_key(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('j', 'enter', 'd')
            await pilot.pause()
            question = app.screen
            assert isinstance(question, QuestionScreen)
            question._shown_at = 100.0
            ret = []
            # The first press is early, and each repeat counts from the one
            # before it.
            for time in (100.0, 100.5, 101.25, 102.25):
                key = Key('y', 'y')
                key.time = time
                app.post_message(key)
                await settled(pilot)
                ret.append(questions(app))

        t.assertEqual(ret, [1, 1, 1, 0])
        t.assertEqual(len(written(t.source)), 1)

    async def test_paste(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('j', 'enter')
            app.post_message(Paste('dy\nxy'))
            await settled(pilot)
            asked = questions(app)
            await pilot.press('d')
            app.post_message(Paste('y\ny'))
            await settled(pilot)
            ret = questions(app)

        t.assertEqual((asked, ret), (0, 1))
        t.assertEqual(written(t.source), [])


class QuitTests(IsolatedAsyncioTestCase):
    """End-to-end tests for a quit while a write runs."""

    def setUp(t) -> None:
        t.source = close_source(t)

    async def test_queued(t) -> None:
        for name in ('q', 'ctrl+c', 'ctrl+q'):
            with t.subTest(name):
                source = close_source(t)
                app = todo_app(t, source)

                async with app.run_test() as pilot:
                    await pilot.press('j', 'enter', 'd')
                    for key in ('y', name):
                        app.post_message(Key(key, None))
                    await until(partial(ended, app))

                t.assertEqual(app.return_code, 0)
                t.assertEqual(len(written(source)), 1)

    async def test_written(t) -> None:
        for key in ('q', 'ctrl+c', 'ctrl+q'):
            with t.subTest(key):
                source = close_source(t)
                app = todo_app(t, source)

                async with app.run_test() as pilot:
                    with SourceLock(source):
                        await pilot.press('j', 'enter', 'd', 'y', key, key)
                        during = app.return_code
                    await app.workers.wait_for_complete()
                    await pilot.pause()

                t.assertEqual((during, app.return_code), (None, 0))
                t.assertEqual(len(written(source)), 1)

    async def test_refused(t) -> None:
        app = todo_app(t, t.source)
        quit_pressed = Event()

        def after_quit(*args: Any, **kwargs: Any) -> TaskReceipt:
            quit_pressed.wait(10)
            return complete_item(*args, **kwargs)

        call = t.enterContext(patch(f'{SESSION}.complete_item', autospec=True))
        call.side_effect = after_quit
        t.enterContext(patch('battodo.lock.WAIT', 0.05))

        async with app.run_test(size=(200, 24)) as pilot:
            with SourceLock(t.source):
                await pilot.press('j', 'enter', 'd', 'y', 'q')
                quit_pressed.set()
                await settled(pilot)
            ret = app.return_code
            banner = shown(app, '#banner')
            # The quit is over: the next write does not end the program.
            await pilot.press('d', 'y')
            await settled(pilot)
            after = app.return_code
            await pilot.press('q')

        t.assertIn("'A [b]task[/b]' is not closed: ", banner)
        t.assertEqual((ret, after, app.return_code), (None, None, 0))
        t.assertEqual(len(written(t.source)), 1)


async def settled(pilot: Pilot[None]) -> None:
    """Wait for the end of a write, and for the screen after it."""
    await pilot.app.workers.wait_for_complete()
    await pilot.pause()
    await pilot.pause()


async def until(holds: Callable[[], bool]) -> None:
    """Wait until `holds`, for a time that only a failure takes."""
    async with timeout(10):
        while not holds():
            await sleep(0)


def written(source: Path) -> list[tuple[str, str, str, str]]:
    """The type, the task, and the writer of each record of a journal."""
    text = (source / '.journal' / 'log.jsonl').read_text(encoding='utf-8')
    records = [loads(line) for line in text.splitlines()]
    return [
        (
            record['type'],
            record['stream_id'],
            record['metadata']['actor'],
            record['metadata']['front_end'],
        )
        for record in records
    ]


def close_source(t: IsolatedAsyncioTestCase) -> Path:
    """A source with a task that has an id, and one that has none."""
    source = source_dir(t)
    write(
        source,
        'a-list',
        '- [ ] A [b]task[/b] [P:3] [ID:ab12cd]',
        '- [ ] A third task [P:2] [ID:ef56ab]',
        '- [ ] Another task',
    )
    return source


def questions(app: TodoApp) -> int:
    """The count of the questions that stand on the stack of screens."""
    return sum(isinstance(each, QuestionScreen) for each in app.screen_stack)


def ended(app: TodoApp) -> bool:
    """Whether the program is over."""
    return app.return_code is not None
