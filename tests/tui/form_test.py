"""End-to-end tests of the form for a new task, before its Enter."""

from os import environ
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.events import Key

from battodo.lock import SourceLock
from battodo.tui.forms import FormScreen
from tests.environment import ACTOR_VAR
from tests.sources import file_texts, source_dir, write

from .apps import copied, cursor, footer, rendered, shown, todo_app
from .closes import (
    after_real_keys,
    close_source,
    key_at,
    no_quiet_time,
    settled,
    unchanged,
    until,
)
from .form_fields import added, edit, focused, forms, in_field, rest, typed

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
        no_quiet_time(t)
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
            await unchanged(pilot)
            ret = (forms(app), app.return_code)

        t.assertEqual(ret, (0, None))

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
        t.assertEqual(heights, [1] * 6)
        t.assertEqual(
            rows,
            [
                ['Title', 'needed'],
                ['Due', 'such as 2026-08-31'],
                ['Priority', 'a whole number'],
                ['Tags', 'such as home,garden'],
                ['Effort', 'a whole number of 1 or more'],
                ['Repeat', 'such as 7d or weekly:mon'],
                ['Description', 'enter starts a line, ctrl+s saves'],
            ],
        )
        t.assertEqual(keys, ['⏎ Done', '^s Save', 'esc Done'])

    async def test_move(t) -> None:
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test() as pilot:
            await pilot.press('o')
            for key in ('tab', 'down', 'up', 'shift+tab', 'up', 'down', 'tab'):
                await pilot.press(key)
                ret.append(focused(app))

        # A `down` in the box of the description moves between its lines.
        t.assertEqual(ret, [1, 2, 1, 0, 6, 6, 0])

    async def test_text(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('o', *'hjklgGqodxr', 'space', 'J', '[')
            await pilot.press('tab', 'tab', 'a', 'up', 'up', 'down', 'down')
            await pilot.press('b')
            await unchanged(pilot)
            ret = typed(app)
            code = app.return_code

        t.assertEqual(ret, ['hjklgGqodxr J[', '', 'ab', *[''] * 4])
        t.assertIsNone(code)

    async def test_copy(t) -> None:
        # A text starts at x=13.
        for label, drag, widths, expected in (
            (
                'a whole line that wraps',
                ((13, 2), (37, 4)),
                [40],
                'The name is a label that the writing program supplied.',
            ),
            ('a part of one row', ((17, 3), (23, 3)), [40], 'writing'),
            (
                'across a wrap',
                ((25, 2), (15, 3)),
                [40],
                'a label that the',
            ),
            (
                'across two lines of the text',
                ((13, 4), (14, 5)),
                [40],
                'supplied.\n             It',
            ),
            ('the last row', ((0, 6), (37, 6)), [40], 'wrote the record.'),
            (
                'to a place behind the end of a row',
                ((16, 5), (37, 6)),
                [40],
                'does not prove who wrote the record.',
            ),
            (
                'rows that are gone from a wider screen',
                ((13, 4), (20, 5)),
                [40, 80],
                '',
            ),
            (
                'from a place behind the end of a narrower row',
                ((70, 2), (15, 3)),
                [80, 40],
                ' the',
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                ret = await copied(app, 'o', '#writer', drag, widths)

                t.assertEqual(ret, (expected, None))

    async def test_cut_title(t) -> None:
        words = ' '.join(f'word{letter}' for letter in 'abcdefghijkl')
        write(t.source, 'a-list', f'- [ ] {words} [ID:ab12cd]')
        for label, drag, widths, expected in (
            (
                'a title that the form cuts, then the next line',
                ((13, 1), (37, 2)),
                [40],
                'worda wordb wordc wordd \u2026\nList         a-list',
            ),
            (
                'a cut title on a wider screen',
                ((13, 1), (37, 1)),
                [40, 80],
                'worda wordb wordc wordd w',
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                ret = await copied(
                    app, ('j', 'enter', 'n'), '#target', drag, widths
                )

                t.assertEqual(ret, (expected, None))

    async def test_narrow_title(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(12, 24)) as pilot:
            await pilot.press('o')
            target = app.screen.query_one('#target')
            ret = (target.size.width, rendered(target)[0])

        # The title does not need room for an indent.
        t.assertEqual(ret, (8, 'New task'))

    async def test_indent_style(t) -> None:
        # The dim style of a mark does not show on a space.
        tones = 'battodo.tui.page_screen.TONES'
        t.enterContext(patch.dict(tones, mark='underline'))
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 24)) as pilot:
            await pilot.press('o')
            writer = app.screen.query_one('#writer')
            ret = [
                part.text
                for y in (1, 2, 3)
                for part in writer.render_line(y)
                    if part.style and part.style.underline
            ]  # fmt: skip

        # The last row goes on with the line of the row above it.
        t.assertEqual(ret, ['Recorded as  ', ' ' * 13, ' ' * 13])

    async def test_leave(t) -> None:
        before = file_texts(t.source)
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('j', 'j', 'o')
            during = forms(app)
            await rest(pilot)
            await pilot.press('escape')
            await unchanged(pilot)
            ret = (len(app.screen_stack), cursor(app))

        t.assertEqual((during, ret[0]), (1, 1))
        t.assertIn('A third task', ret[1])
        t.assertEqual(file_texts(t.source), before)

    async def test_refused(t) -> None:
        app = todo_app(t, t.source)
        environ[ACTOR_VAR] = 'a writer'

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('o')
            await unchanged(pilot)
            ret = (forms(app), shown(app, '#banner'))

        t.assertEqual(ret, (0, NO_NAME))

    async def test_running(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            with SourceLock(t.source):
                await pilot.press('enter', 'enter', 'd', 'y', 'escape', 'o')
                banner = shown(app, '#banner')
            await unchanged(pilot)
            ret = forms(app)

        t.assertEqual(ret, 0)
        t.assertIn("closing 'A [b]task[/b]': ", banner)


class QuietTimeTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the time without a key before an `o`.

    Each key has a time of its own, so no test waits for one.
    """

    def setUp(t) -> None:
        t.source = close_source(t)
        t.start = after_real_keys()

    async def test_text(t) -> None:
        for pause in (0.125, 0.25):
            with t.subTest(pause=pause):
                app = todo_app(t, t.source)
                ret = []

                async with app.run_test() as pilot:
                    for place, name in enumerate((*'to go home', 'enter')):
                        time = t.start + place * pause
                        app.post_message(key_at(time, name))
                        await unchanged(pilot)
                        ret.append(forms(app))

                t.assertEqual(ret, [0] * 11)
                t.assertEqual(added(t.source), [])

    async def test_open(t) -> None:
        for label, keys, expected in (
            ('an o too soon', [(0, 'j'), (0.4375, 'o')], 0),
            ('an o after the time', [(0, 'j'), (0.5, 'o')], 1),
            (
                'a second o too soon',
                [(0, 'j'), (0.25, 'o'), (1.125, 'o')],
                0,
            ),
            ('a second o', [(0, 'j'), (0.25, 'o'), (1.25, 'o')], 1),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test() as pilot:
                    for time, name in keys:
                        app.post_message(key_at(t.start + time, name))
                    await unchanged(pilot)
                    ret = forms(app)

                t.assertEqual(ret, expected)

    async def test_after_form(t) -> None:
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test() as pilot:
            await pilot.press('o')
            await rest(pilot)
            for time, name in ((0, 'escape'), (0.25, 'o'), (1.25, 'o')):
                app.post_message(key_at(t.start + time, name))
                await unchanged(pilot)
                ret.append(forms(app))

        t.assertEqual(ret, [0, 0, 1])

    async def test_hint(t) -> None:
        for label, keys in (('the home screen', []), ('a list', ['enter'])):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(40, 10)) as pilot:
                    await pilot.press(*keys)
                    before = shown(app, '#message')
                    for time, name in ((0, 'j'), (0.125, 'o')):
                        app.post_message(key_at(t.start + time, name))
                    await settled(pilot)
                    ret = shown(app, '#message')
                    app.post_message(key_at(t.start + 2, 'o'))
                    await settled(pilot)
                    await rest(pilot)
                    await pilot.press('escape')
                    after = shown(app, '#message')

                hint = 'Wait 1 second without a key, then pre…'
                t.assertEqual(ret, hint)
                t.assertEqual((before, after), ('', ''))


class EarlyKeyTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the keys from before a form showed."""

    def setUp(t) -> None:
        t.source = close_source(t)

    async def test_early_key(t) -> None:
        for key in ('a', 'q', 'escape', 'tab', 'ctrl+q'):
            with t.subTest(key):
                app = todo_app(t, t.source)

                async with app.run_test() as pilot:
                    early = Key(key, key if len(key) == 1 else None)
                    await pilot.press('o')
                    app.post_message(early)
                    await unchanged(pilot)
                    place = (focused(app), in_field(app))
                    ret = (forms(app), typed(app))

                t.assertEqual(place, (0, True))
                t.assertEqual(ret, (1, [''] * 7))
                t.assertIsNone(app.return_code)

    async def test_key_below(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            early = Key('escape', None)
            await pilot.press('o')
            # The program gave the key to the list before the form was there.
            app.screen_stack[0].query_one('LineList')._forward_event(early)
            await until(lambda: app._last_key is early)
            await unchanged(pilot)
            ret = (forms(app), in_field(app), app.return_code)

        t.assertEqual(ret, (1, True, None))

    async def test_unpainted(t) -> None:
        t.enterContext(
            patch.object(FormScreen, 'call_after_refresh', autospec=True)
        )
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('o', 'a', 'q', 'escape')
            await unchanged(pilot)
            ret = (forms(app), in_field(app), typed(app), app.return_code)

        t.assertEqual(ret, (1, True, [''] * 7, None))

    async def test_burst(t) -> None:
        start = after_real_keys()
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            # The program was busy between the two.
            app.post_message(key_at(start, 'o'))
            app.post_message(key_at(start + 2, 'o'))
            await until(lambda: forms(app) == 1)
            # The form is on the stack, and it is not painted yet.
            for key in 'quit':
                app.post_message(Key(key, key))
            await unchanged(pilot)
            ret = (forms(app), in_field(app), typed(app), app.return_code)

        t.assertEqual(ret, (1, True, [''] * 7, None))

    async def test_no_focus(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('o')
            app.screen.set_focus(None)
            await pilot.press('q')
            await edit(pilot)
            await pilot.press('a')
            await unchanged(pilot)
            ret = (typed(app), app.return_code)

        t.assertEqual(ret, (['a', *[''] * 6], None))
