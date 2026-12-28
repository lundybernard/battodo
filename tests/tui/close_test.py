"""End-to-end tests of a close from the task screen."""

from asyncio import get_running_loop
from os import environ
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock, patch

from textual._wait import wait_for_idle

from battodo.conf import get_config
from battodo.lib import RefusalError, complete_item
from battodo.lock import SourceLock
from tests.environment import ACTOR_VAR, NOW
from tests.sources import fault_after_write, file_texts, write

from .apps import cursor, footer, shown, styles, todo_app, use_wait
from .closes import (
    close_source,
    no_quiet_time,
    questions,
    settled,
    unchanged,
    written,
)

SESSION = 'battodo.tui.session'
FIELDS = """\
List         a-list
ID           ab12cd
Title        A [b]task[/b]
Due          -
Subtasks     0 open
Recorded as  agent
             The name is a label that the writing program supplied.
             It does not prove who wrote the record."""
CHANGED = (
    'its title, its list, a date or the count of open subtasks changed after '
    'the UI last read the task'
)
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
    """End-to-end tests for battodo.tui.question_screen.QuestionScreen."""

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
                    title = styles(app.screen.query_one('#question'), 0)
                    marks = styles(app.screen.query_one('#question'), 2)
                    await pilot.press(leave)
                    await unchanged(pilot)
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
                t.assertEqual(title, ['bold underline'])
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
            await pilot.press('G')
            last = app.screen.query_one('#question').region.y

        t.assertLess(last, first)
        t.assertEqual(keys, 'Press y to confirm, or n to go back.')

    async def test_wrapped_lines(t) -> None:
        # A line that starts with these words reads as another list and id.
        title = 'Move the boxes List other-list ID ef56ab ' * 5 + 'end'
        write(t.source, 'a-list', f'- [ ] {title} [ID:ab12cd]')
        for size in ((80, 24), (40, 10)):
            with t.subTest(size=size):
                app = todo_app(t, t.source)

                async with app.run_test(size=size) as pilot:
                    await pilot.press('j', 'enter', 'd')
                    _, *lines = shown(app, '#question').splitlines()

                marks = [line[:13].strip() for line in lines]
                text = ' '.join(line[13:] for line in lines)
                t.assertEqual(
                    [mark for mark in marks if mark],
                    ['List', 'ID', 'Title', 'Due', 'Subtasks', 'Recorded as'],
                )
                t.assertGreater(marks.index('Due'), 4)
                t.assertIn(f'ab12cd {title} - 0 open agent The name', text)

    async def test_narrow_screen(t) -> None:
        with t.subTest('a screen as wide as a label'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(12, 8)) as pilot:
                await pilot.press('j', 'enter', 'd')
                words = shown(app, '#question').split()
                ret = words[words.index('Title') :][:8]

            # Two cells stay for the text, beside the label.
            t.assertEqual(
                ret, ['Title', 'A', '[b', ']t', 'as', 'k[', '/b', ']']
            )

        with t.subTest('one cell for the text'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(5, 8)) as pilot:
                await pilot.press('j', 'enter', 'd')
                text = app.screen.query_one('#question')
                width, height = text.size
                end = text.render_line(height - 1).text

            # The last line holds the end of the last sentence.
            t.assertEqual((width, end), (1, '.'))

        for label, start, width in (
            ('a resize', 120, 1),
            ('a resize', 120, 4),
            ('a start', 1, 1),
            ('a start', 4, 4),
        ):
            with t.subTest(label, width=width):
                app = todo_app(t, t.source)
                if width == 4:
                    # The page of the task repeats its layout without an end.
                    use_wait(t, wait_for_idle)

                async with app.run_test(size=(start, 8)) as pilot:
                    await pilot.press('j', 'enter', 'd')
                    await pilot.resize_terminal(width, 8)
                    await pilot.resize_terminal(120, 24)
                    question = shown(app, '#question')

                t.assertEqual(question, f'Complete this task?\n{FIELDS}')

    async def test_copy(t) -> None:
        hidden = '\u200b\u2060\U000e0041\U00013430🏽'
        title = f'a\x1b[2Jb \u202e[@click=quit]c[/]{hidden}'
        write(t.source, 'a-list', f'- [ ] {title} [ID:ab12cd]')
        app = todo_app(t, t.source)

        async with app.run_test(size=(120, 24)) as pilot:
            await pilot.press('j', 'enter', 'd')
            app.screen.query_one('#question').text_select_all()
            await pilot.press('ctrl+c')
            await unchanged(pilot)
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
                    await unchanged(pilot)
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
            await unchanged(pilot)
            depth = len(app.screen_stack)

        t.assertEqual((depth, app.return_code), (2, None))

    async def test_two_keys(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('j', 'enter')
            for key in ('d', 'x', 'd'):
                app.simulate_key(key)
            await unchanged(pilot)
            ret = questions(app)

        t.assertEqual(ret, 1)


class WriteTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the write of a close."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = close_source(t)
        no_quiet_time(t)

    async def test_record(t) -> None:
        for key, kind, message in (
            ('d', 'TaskCompleted', "'A [b]task[/b]' is completed"),
            ('x', 'TaskScratched', "'A [b]task[/b]' is scratched"),
        ):
            for opener, depth in (
                (['j', 'enter'], 1),
                (['enter', 'enter'], 2),
            ):
                with t.subTest(key, opener=opener):
                    source = close_source(t)
                    app = todo_app(t, source)
                    # The debug mode refuses a call from the thread of a write.
                    get_running_loop().set_debug(True)

                    async with app.run_test() as pilot:
                        await pilot.press(*opener, key, 'y')
                        await settled(pilot)
                        ret = (len(app.screen_stack), cursor(app))
                        banner = shown(app, '#banner')

                    t.assertEqual(ret[0], depth)
                    t.assertIn('A third task', ret[1])
                    t.assertEqual(banner, message)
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
            await unchanged(pilot)
            after = (len(app.screen_stack), shown(app, '#task'))
            last = shown(app, '#banner')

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
        t.assertEqual(last, "'A [b]task[/b]' is completed")

    async def test_locked(t) -> None:
        app = todo_app(t, t.source)
        t.enterContext(patch('battodo.lock.WAIT', 0.05))

        async with app.run_test(size=(200, 24)) as pilot:
            with SourceLock(t.source):
                await pilot.press('j', 'enter', 'd', 'y')
                await settled(pilot)
            await unchanged(pilot)
            ret = (len(app.screen_stack), shown(app, '#task')[:13])
            banner = shown(app, '#banner')

        t.assertEqual(ret, (2, 'A [b]task[/b]'))
        t.assertIn("'A [b]task[/b]' is not closed: ", banner)
        t.assertIn('is in use by another btodo: try again', banner)
        t.assertEqual(written(t.source), [])

    async def test_changed(t) -> None:
        changed = f"'A [b]task[/b]' is not closed: {CHANGED}"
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
                'due on another day',
                'a-list',
                '- [ ] A [b]task[/b] [P:3] [DUE:2026-08-05] [ID:ab12cd]',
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
                    await unchanged(pilot)
                    depth = len(app.screen_stack)
                    page = shown(app, '#task').split('\n')
                    banner = shown(app, '#banner')

                t.assertEqual((depth, page[0]), (2, title))
                t.assertEqual(banner, message)
                t.assertEqual(written(source), [])

    async def test_closed_meanwhile(t) -> None:
        for label, fields in (
            ('another due date', '[DUE:2026-08-05] [REPEAT:7d]'),
            (
                'the same due date, after an early close',
                '[DUE:2026-08-10] [REPEAT:weekly:mon] [ADDED:2026-08-03]',
            ),
        ):
            with t.subTest(label):
                source = close_source(t)
                write(source, 'a-list', f'- [ ] A task {fields} [ID:ab12cd]')
                app = todo_app(t, source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await pilot.press('j', 'enter', 'd')
                    complete_item(
                        get_config(),
                        NOW,
                        front_end='cli',
                        selector='ab12cd',
                        scratch=False,
                        exact_id=True,
                    )
                    await pilot.press('y')
                    await unchanged(pilot)
                    banner = shown(app, '#banner')

                writers = [front_end for *_, front_end in written(source)]
                t.assertEqual(writers, ['cli'])
                t.assertEqual(banner, f"'A task' is not closed: {CHANGED}")

    async def test_new_subtask(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('j', 'enter', 'd')
            write(
                t.source,
                'a-list',
                '- [ ] A [b]task[/b] [P:3] [ID:ab12cd]',
                '  - [ ] A new step',
            )
            await pilot.press('y')
            await unchanged(pilot)
            page = shown(app, '#task')
            banner = shown(app, '#banner')

        t.assertEqual(banner, f"'A [b]task[/b]' is not closed: {CHANGED}")
        t.assertIn('[ ] A new step', page)
        t.assertEqual(written(t.source), [])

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
                    await unchanged(pilot)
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
            "'A [b]task[/b]' is completed\n"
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
        again = (
            "'A task' is completed\n"
            "'A task' repeats: it is open again, and due 2026-08-12"
        )
        t.assertEqual(banners, [again, again])
        t.assertIn('A task', line)
        t.assertEqual(len(written(t.source)), 2)
