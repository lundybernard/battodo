"""End-to-end tests of the form for a new task, before its Enter."""

from os import environ
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.events import Key

from battodo.lock import SourceLock
from battodo.tui.forms import FormScreen
from tests.environment import ACTOR_VAR
from tests.sources import file_texts, source_dir, write

from .apps import cursor, footer, rendered, shown, todo_app
from .closes import close_source, no_quiet_time, settled, until
from .form_fields import focused, forms, typed

WRITER = """\
Writer
Recorded as  agent
             The name is a label that the writing program supplied.
             It does not prove who wrote the record."""
NO_NAME = (
    "a new task of the list 'a-list' is not added: actor: actor must hold 1 "
    'to 64 ASCII letters, digits or ._@+-, and not start with one of .@+-: '
    "'a writer'"
)


class FormScreenTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.forms.FormScreen."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = close_source(t)
        write(t.source, 'b [b]list', '- [ ] One')
        write(t.source, 'c-list')

    async def test_list(t) -> None:
        for label, keys, name in (
            ('the title of a list', [], 'a-list'),
            ('a task', ['j'], 'a-list'),
            ('the count of the rest', ['j', 'j', 'j'], 'a-list'),
            ('another list', ['G'], 'b [b]list'),
            ('a list without a task', ['a', 'G'], 'c-list'),
            ('a list screen', ['G', 'k', 'enter'], 'b [b]list'),
            ('an empty list screen', ['a', 'G', 'enter'], 'c-list'),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source, top='2')

                async with app.run_test(size=(100, 24)) as pilot:
                    await pilot.press(*keys, 'o')
                    target = shown(app, '#target')
                    writer = shown(app, '#writer')

                t.assertEqual(target, f'New task\nList         {name}')
                t.assertEqual(writer, WRITER)

    async def test_no_list(t) -> None:
        app = todo_app(t, source_dir(t))

        async with app.run_test() as pilot:
            await pilot.press('o')
            ret = (forms(app), app.return_code)

        t.assertEqual(ret, (0, None))

    async def test_task_screen(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('j', 'enter', 'o')
            ret = forms(app)

        t.assertEqual(ret, 0)

    async def test_fields(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(60, 24)) as pilot:
            await pilot.press('o')
            rows = [
                [rendered(part)[0].strip() for part in row.children]
                for row in app.screen.query('FormRow')
            ]
            fields = app.screen.query('FormField')
            heights = [field.outer_size.height for field in fields]
            keys = await footer(pilot)

        # A field has no border, so its text stands on the line of the label.
        t.assertEqual(heights, [1, 1, 1, 1])
        t.assertEqual(
            rows,
            [
                ['Title', 'needed'],
                ['Due', 'such as 2026-08-31'],
                ['Priority', 'a whole number'],
                ['Tags', 'such as home,garden'],
            ],
        )
        t.assertEqual(keys, ['⏎ Add', 'esc Back'])

    async def test_move(t) -> None:
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test() as pilot:
            await pilot.press('o')
            for key in ('tab', 'down', 'up', 'shift+tab', 'up', 'down'):
                await pilot.press(key)
                ret.append(focused(app))

        t.assertEqual(ret, [1, 2, 1, 0, 3, 0])

    async def test_text(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('o', *'hjklgGqodxr', 'space', 'J', '[')
            await pilot.press('tab', 'tab', 'a', 'up', 'up', 'down', 'down')
            await pilot.press('b')
            ret = typed(app)
            code = app.return_code

        t.assertEqual(ret, ['hjklgGqodxr J[', '', 'ab', ''])
        t.assertIsNone(code)

    async def test_leave(t) -> None:
        before = file_texts(t.source)
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('j', 'j', 'o')
            during = forms(app)
            await pilot.press('escape')
            ret = (len(app.screen_stack), cursor(app))

        t.assertEqual((during, ret[0]), (1, 1))
        t.assertIn('A third task', ret[1])
        t.assertEqual(file_texts(t.source), before)

    async def test_refused(t) -> None:
        app = todo_app(t, t.source)
        environ[ACTOR_VAR] = 'a writer'

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('o')
            ret = (forms(app), shown(app, '#banner'))

        t.assertEqual(ret, (0, NO_NAME))

    async def test_running(t) -> None:
        no_quiet_time(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            with SourceLock(t.source):
                await pilot.press('enter', 'enter', 'd', 'y', 'escape', 'o')
                ret = (forms(app), shown(app, '#banner'))
            await settled(pilot)

        t.assertEqual(ret[0], 0)
        t.assertIn("closing 'A [b]task[/b]': ", ret[1])


class EarlyKeyTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the keys from before a form showed."""

    def setUp(t) -> None:
        t.source = close_source(t)

    async def test_early_key(t) -> None:
        for key in ('a', 'q', 'escape', 'tab'):
            with t.subTest(key):
                app = todo_app(t, t.source)

                async with app.run_test() as pilot:
                    early = Key(key, key if len(key) == 1 else None)
                    await pilot.press('o')
                    app.post_message(early)
                    await settled(pilot)
                    ret = (forms(app), focused(app), typed(app))

                t.assertEqual(ret, (1, 0, ['', '', '', '']))
                t.assertIsNone(app.return_code)

    async def test_key_below(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            early = Key('escape', None)
            await pilot.press('o')
            # The program gave the key to the list before the form was there.
            app.screen_stack[0].query_one('LineList')._forward_event(early)
            await until(lambda: app._last_key is early)
            await settled(pilot)
            ret = (forms(app), app.return_code)

        t.assertEqual(ret, (1, None))

    async def test_unpainted(t) -> None:
        t.enterContext(
            patch.object(FormScreen, 'call_after_refresh', autospec=True)
        )
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('o', 'a', 'q', 'escape')
            ret = (forms(app), typed(app), app.return_code)

        t.assertEqual(ret, (1, ['', '', '', ''], None))

    async def test_burst(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            app.post_message(Key('o', 'o'))
            app.post_message(Key('o', 'o'))
            await until(lambda: forms(app) == 1)
            # The form is on the stack, and it is not painted yet.
            for key in 'quit':
                app.post_message(Key(key, key))
            await settled(pilot)
            ret = (forms(app), typed(app), app.return_code)

        t.assertEqual(ret, (1, ['', '', '', ''], None))

    async def test_no_focus(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('o')
            app.screen.set_focus(None)
            await pilot.press('q', 'a')
            ret = (typed(app), app.return_code)

        t.assertEqual(ret, (['a', '', '', ''], None))
