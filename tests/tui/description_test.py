"""End-to-end tests of the description in the form of an edit."""

from json import dumps
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.events import Paste

from battodo.tui.app import TodoApp
from battodo.tui.form_box import FormBox
from tests.cli.cli_runner import run_cli
from tests.environment import SOURCE_VAR
from tests.sources import file_texts, source_dir, write

from .apps import footer, rendered, shown, todo_app
from .closes import after_real_keys, key_at, no_quiet_time, unchanged, written
from .form_fields import (
    edit,
    fill,
    focused,
    forms,
    labels,
    no_burst,
    send,
    typed,
)
from .tick_test import SIZES, events

TASK = ('- [ ] A task [ID:ab12cd]', '      One [b]line', '      Two')
OPEN = ('j', 'enter', 'e')
# The keys to the start of a text that the box holds without a scroll.
START = ('pageup', 'home')
# What Textual makes of each character that is no text.
NAMES = {'\r': 'enter', '\t': 'tab', '\x13': 'ctrl+s'}
AGAIN = 'Press enter again to end the edit.'
REDUCED = (
    'The list keeps no blank line, no indent and no tab of a description.'
)


class DescriptionTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the last field of the form of an edit."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', *TASK)
        no_quiet_time(t)

    async def test_save_key(t) -> None:
        no_burst(t)
        moves = [[*OPEN, *['tab'] * n] for n in range(7)]
        for label, keys, edits in (
            ('a new task', ['o'], False),
            *(
                (f'edit, line {n}', keys, False)
                for n, keys in enumerate(moves)
            ),
            *(
                (f'edit, field {n}', keys, True)
                for n, keys in enumerate(moves)
            ),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', *TASK)
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*keys)
                    if edits:
                        await edit(pilot)
                    await fill(pilot, 'A title')
                    await send(pilot, 'ctrl+s')

                t.assertEqual(len(written(source)), 1)

    async def test_lines(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN, 'shift+tab')
            await edit(pilot)
            box = app.screen.query_one(FormBox)
            lines = [line.rstrip() for line in rendered(box)]
            place, keys = box.cursor_location, await footer(pilot)
            note = shown(app, '#replaced')
            # The keys come as fast as those of a text.
            await pilot.press('x', 'enter', 'y', 'ctrl+j', 'z')
            await unchanged(pilot)
            ret = (typed(app)[-1], forms(app))
            messages = (shown(app, '#banner'), shown(app, '#message'))

        t.assertEqual(lines, ['One [b]line', 'Two', ''])
        t.assertEqual((place, keys), ((1, 3), ['^s Save', 'esc Done']))
        # The box shows each line break as one.
        t.assertEqual(note, '')
        t.assertEqual(ret, ('One [b]line\nTwox\ny\nz', 1))
        t.assertEqual(messages, ('', ''))
        t.assertEqual(written(t.source), [])

    async def test_record(t) -> None:
        no_burst(t)
        words = 'A long line. ' * 20
        text = f'- One [DUE:x]\n{words}# * `two`\nOne [b]line\nTwo'
        twin = source_dir(t)
        write(twin, 'a-list', *TASK)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN, 'shift+tab')
            await edit(pilot)
            await pilot.press(*START)
            app.post_message(Paste(f'- One [DUE:x]\r\n{words}# * `two`\n'))
            await unchanged(pilot)
            pasted = (typed(app)[-1], len(written(t.source)))
            await send(pilot, 'ctrl+s')
            banner = shown(app, '#banner')
            page = ' '.join(shown(app, '#task').split())
        *_, code = run_cli(
            ['task', 'ab12cd', 'update', '--description', text],
            {SOURCE_VAR: str(twin)},
        )

        t.assertEqual(pasted, (text, 0))
        said = "'A task' is changed: description '- One [DUE:x]…'"
        t.assertEqual(banner, said)
        # The page wraps the long line.
        t.assertIn(f'Description {" ".join(text.split())}', page)
        writer = ('TaskUpdated', 'task/ab12cd', 'agent', 'tui')
        t.assertEqual((written(t.source), code), ([writer], 0))
        t.assertEqual(events(t.source), events(twin))
        files, expected = file_texts(t.source), file_texts(twin)
        t.assertIn(dumps(text), files['.journal/log.jsonl'])
        t.assertEqual(files['a-list.md'], expected['a-list.md'])

    async def test_no_chord(t) -> None:
        no_burst(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN, 'shift+tab')
            await edit(pilot)
            await pilot.press('x', 'tab')
            await send(pilot)

        t.assertEqual(len(written(t.source)), 1)
        text = file_texts(t.source)['a-list.md']
        t.assertIn('\n      One [b]line\n      Twox\n', text)

    async def test_refused(t) -> None:
        no_burst(t)
        text = 'One\n- [ ] Two'
        message = (
            "'A task' is not changed: description: description line "
            "'- [ ] Two' reads as a task line"
        )
        for size in SIZES:
            for leave in ([], ['tab']):
                with t.subTest(size=size, leave=leave):
                    app = todo_app(t, t.source)

                    async with app.run_test(size=size) as pilot:
                        await pilot.press(*OPEN)
                        await fill(pilot, 'A task', *[''] * 5, text)
                        await pilot.press('shift+tab')
                        await edit(pilot)
                        await pilot.press('down', 'right', *leave)
                        await send(pilot, 'ctrl+s')
                        await unchanged(pilot)
                        ret = (typed(app)[-1], focused(app), labels(app)[-1])
                        place = app.screen.query_one(FormBox).cursor_location
                        sees = shows_cursor(app)
                        banner = ' '.join(shown(app, '#banner').split())

                    t.assertEqual(ret, (text, 6, 'Description !'))
                    t.assertEqual((place, sees), ((1, 1), True))
                    t.assertEqual(banner, message)
                    t.assertEqual(written(t.source), [])

    async def test_paste_as_keys(t) -> None:
        start = after_real_keys()
        hint = 'press ctrl+s again to save the task'
        box, title = ('shift+tab',), ()
        for label, keys, sent, texts, banner in (
            ('some lines', box, 'a\rb\rc', ('A task', 'a\nb\nc'), ''),
            ('a tab', box, 'a\tb\r', ('A taskb', 'a'), AGAIN),
            ('a ctrl+s', box, 'a\x13b', ('A task', 'ab'), ''),
            ('a ctrl+s first', box, '\x13b', ('A task', 'b'), ''),
            ('a ctrl+s, then a line', box, '\x13\r', ('A task', '\n'), ''),
            ('a ctrl+s last', box, 'a\x13', ('A task', 'a'), hint),
            ('a ctrl+s in a title', title, 'a\x13b', ('A taskab', ''), ''),
            ('the same, first', title, '\x13b', ('A taskb', ''), ''),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*OPEN)
                    await fill(pilot, 'A task', *[''] * 6)
                    await pilot.press(*keys)
                    await edit(pilot)
                    for place, each in enumerate(sent):
                        name = NAMES.get(each, each)
                        app.post_message(key_at(start + place / 32, name))
                        if name == 'tab':
                            # The focus moves after the tab.
                            await pilot.pause()
                    await unchanged(pilot)
                    ret = (typed(app)[0], typed(app)[-1])
                    said = shown(app, '#message')

                t.assertEqual((ret, said), (texts, banner))
                t.assertEqual(written(t.source), [])

    async def test_move(t) -> None:
        for size in SIZES:
            with t.subTest(size=size):
                app = todo_app(t, t.source)
                ret = []

                async with app.run_test(size=size) as pilot:
                    await pilot.press(*OPEN, 'shift+tab')
                    await edit(pilot)
                    await pilot.press(*START)
                    for key in ('down', 'up', 'up', 'down', 'tab'):
                        await pilot.press(key)
                        await unchanged(pilot)
                        ret.append(focused(app))
                    await pilot.press('shift+tab', *['enter'] * 12)
                    sees = shows_cursor(app)

                t.assertEqual(ret, [6, 6, 5, 6, 0])
                t.assertTrue(sees)

    async def test_changed(t) -> None:
        no_burst(t)
        # A second save counts at once.
        t.enterContext(patch('battodo.tui.keys.REPEAT', 0.0))
        due, first = '2026-09-12', f'{TASK[0]} [DUE:2026-09-12]'
        text = ('      Three', '      Four\x1bx', '      Five')
        theirs, mine = 'Three\nFour\x1bx\nFive', 'xOne [b]line\nTwo'
        held = (
            " Where you typed, it holds description 'Three / Four\ufffdx / "
            "Five'."
        )
        # What the other writer changes, after a text in the title.
        for label, key, task, fields, said in (
            ('an untouched box', 'down', (TASK[0], *text), ('', theirs), ''),
            ('the typed box', 'x', (TASK[0], *text), ('', mine), held),
            ('another field', 'x', (first, *TASK[1:]), (due, mine), ''),
            (
                'the typed box, another field',
                'x',
                (first, *text),
                (due, mine),
                held,
            ),
        ):
            for size in SIZES:
                with t.subTest(label, size=size):
                    source = source_dir(t)
                    write(source, 'a-list', *TASK)
                    app = todo_app(t, source)

                    async with app.run_test(size=size) as pilot:
                        await pilot.press(*OPEN)
                        await edit(pilot)
                        await pilot.press('z', 'shift+tab', *START, key)
                        box = app.screen.query_one(FormBox)
                        place = box.cursor_location
                        write(source, 'a-list', *task)
                        await send(pilot, 'ctrl+s')
                        await unchanged(pilot)
                        banner = ' '.join(shown(app, '#banner').split())
                        after = (typed(app)[1], typed(app)[-1])
                        count = len(written(source))
                        kept = place == box.cursor_location
                        sees = shows_cursor(app)
                        await send(pilot, 'ctrl+s')

                    t.assertEqual(
                        banner,
                        "'A task' is not changed: another writer changed it."
                        f'{said} The fields that you did not change show the '
                        'new values. Save again to write yours',
                    )
                    t.assertEqual((after, count), (fields, 0))
                    t.assertEqual((kept, sees), (key == 'x', True))
                    t.assertEqual(len(written(source)), 1)
                    title = task[0].replace('A task', 'A taskz')
                    lines = fields[1].replace('\n', '\n      ')
                    stored = file_texts(source)['a-list.md']
                    t.assertIn(f'{title}\n      {lines}\n', stored)

    async def test_hidden_characters(t) -> None:
        no_burst(t)
        stored = 'a\x0cb\u2028c\n\x1b[2Jd\u202e'
        first, second = stored.split('\n')
        write(t.source, 'a-list', TASK[0], f'      {first}', f'      {second}')
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN, 'shift+tab')
            await edit(pilot)
            box = app.screen.query_one(FormBox)
            lines = [line.rstrip() for line in rendered(box)]
            note = app.screen.query_one('#replaced').display
            before = typed(app)[-1]
            await pilot.press('x')
            after = typed(app)[-1]
            # A terminal gives no cell to any of these characters.
            text = '\u200b\u200bab\n' + '\x1b' * 90 + 'END'
            await fill(pilot, 'A task', *[''] * 5, text)
            wide, width = rendered(box), box.size.width
            await pilot.click(box, offset=(3, 0))
            await pilot.press('X')
            clicked = typed(app)[-1]
            await fill(pilot, 'A title', *[''] * 5, stored)
            await send(pilot, 'ctrl+s')
            banner = shown(app, '#banner')

        # The box starts a line at each character that Python splits at.
        t.assertEqual(lines, ['a', 'b', 'c', '\ufffd[2Jd\ufffd'])
        t.assertEqual((note, before), (True, stored))
        t.assertEqual(after, 'a\nb\nc\n\x1b[2Jd\u202ex')
        t.assertTrue(all(len(line) <= width for line in wide))
        rows = [line.rstrip() for line in wide]
        t.assertEqual(rows[0], '\ufffd\ufffdab')
        t.assertEqual(''.join(rows[1:]), '\ufffd' * 90 + 'END')
        t.assertEqual(clicked, text.replace('ab', 'aXb'))
        t.assertEqual(banner, "'A task' is changed: title 'A title'")
        text = file_texts(t.source)['a-list.md']
        t.assertIn(f'\n      {first}\n      {second}\n', text)

        for character in '\x0c\x85\u2028':
            with t.subTest('no other character', character=character):
                source = source_dir(t)
                write(source, 'a-list', TASK[0], f'      a{character}b')
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*OPEN, 'shift+tab')
                    await edit(pilot)
                    note = app.screen.query_one('#replaced').display
                    await pilot.press('x')
                    after = typed(app)[-1]

                t.assertEqual((note, after), (True, 'a\nbx'))

    async def test_reduced(t) -> None:
        no_burst(t)

        with t.subTest('the form for a new task'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press('o')
                await unchanged(pilot)
                note = shown(app, '#reduced')

            t.assertEqual(note, '')

        for text, note, lines in (
            ('  One\n\n\tTwo', REDUCED, ['One', 'Two']),
            ('One\n', '', ['One']),
            ('\n \n', REDUCED, []),
        ):
            for size in SIZES:
                with t.subTest(text=text, size=size):
                    write(t.source, 'a-list', *TASK)
                    app = todo_app(t, t.source)

                    async with app.run_test(size=size) as pilot:
                        await pilot.press(*OPEN)
                        await fill(pilot, 'A task', *[''] * 5, text)
                        await unchanged(pilot)
                        ret = ' '.join(shown(app, '#reduced').split())
                        place = app.screen.query_one('#reduced').region
                        sees = app.screen.region.contains_region(place)
                        await send(pilot, 'ctrl+s')

                    t.assertEqual((ret, sees), (note, True))
                    stored = file_texts(t.source)['a-list.md'].splitlines()
                    kept = [line.strip() for line in stored[5:]]
                    t.assertEqual(kept, lines)

    async def test_tab(t) -> None:
        no_burst(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN)
            await fill(pilot, 'A task', *[''] * 6)
            await pilot.press('shift+tab')
            await edit(pilot)
            app.post_message(Paste('One\r\n\tb\tc\r\nab\t\td'))
            await pilot.pause()
            box = app.screen.query_one(FormBox)
            drawn = [line.rstrip() for line in rendered(box)]
            note = ' '.join(shown(app, '#reduced').split())
            await send(pilot, 'ctrl+s')

        t.assertEqual(drawn, ['One', '    b   c', 'ab      d'])
        t.assertEqual(note, REDUCED)
        # The list writes each line behind an indent of its own.
        stored = file_texts(t.source)['a-list.md'].splitlines()
        kept = [f'      {line.strip()}' for line in drawn]
        t.assertEqual(stored[5:], kept)

    async def test_last_line_break(t) -> None:
        no_burst(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN)
            await fill(pilot, 'A task', *[''] * 5, 'abcd')
            await pilot.press('shift+tab')
            await edit(pilot)
            await pilot.press('right', 'right')
            app.post_message(Paste('pq\x0c'))
            await unchanged(pilot)
            await send(pilot, 'ctrl+s')

        stored = file_texts(t.source)['a-list.md'].splitlines()
        t.assertEqual(stored[5:], ['      abpq', '      cd'])


def shows_cursor(app: TodoApp) -> bool:
    """Whether the cursor of the box stands on the screen."""
    box = app.screen.query_one(FormBox)
    region = app.screen.query_one('FormScroll').region
    return region.contains(*box.cursor_screen_offset)
