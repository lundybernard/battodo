"""End-to-end tests of a close from the task screen."""

from os import environ
from pathlib import Path
from unittest import IsolatedAsyncioTestCase

from battodo.tui.app import TodoApp
from battodo.tui.forms import QuestionScreen
from tests.environment import ACTOR_VAR
from tests.sources import file_texts, source_dir, write

from .apps import footer, shown, styles, todo_app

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
