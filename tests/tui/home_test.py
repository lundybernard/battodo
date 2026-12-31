"""End-to-end tests of the home screen, with no terminal behind it."""

from asyncio import sleep
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.events import Key

from battodo.tui.app import TodoApp
from battodo.tui.forms import FormScreen
from battodo.tui.fresh_screen import MessageRow
from battodo.tui.line_list import LineList
from tests.journals import ENVELOPE, a_list, an_import, write_journal
from tests.sources import empty_dir, source_dir, write

from .apps import cursor, painted, shown, style, todo_app
from .closes import no_burst_time, no_quiet_time, unchanged
from .go_up_test import pages
from .lines import cursor_title

COLUMNS = '  RANK     P   LOE  TASK{gap}DUE'
WORK = """\
Side work
   4.0   4.0        A task with a step (+1)
   3.0   3.0     8  An estimated task
… and 1 more"""
GARDEN = """\
Garden
   7.7   3.0        An overdue task                   OVERDUE
   1.0   1.0        A task of [b]brackets[/b]"""
PARKED = """\
Attic (parked)
   2.0   2.0        A parked task"""


class HomeScreenTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.line_pane.HomePane."""

    def setUp(t) -> None:
        t.source = home_source(t)

    async def test_sections(t) -> None:
        app = todo_app(t, t.source, top='2')

        async with app.run_test(size=(70, 24)):
            heading = shown(app, '#heading')
            columns = shown(app, '#columns')
            lines = shown(app, 'LineList')
            banner = app.screen.query_one('#banner').display

        t.assertEqual(heading, 'Wednesday 2026-08-05 10:30')
        t.assertEqual(columns, COLUMNS.format(gap=' ' * 30))
        t.assertEqual(lines, f'{GARDEN}\n{WORK}')
        t.assertFalse(banner)

    async def test_styles(t) -> None:
        app = todo_app(t, t.source, top='2')

        async with app.run_test(size=(70, 24)):
            lines = app.screen.query_one(LineList)
            # The titles of the lists stand on the lines 0 and 3. The cursor
            # stands on the line 0, and its style replaces that of the line.
            ret = [style(lines, y) for y in (3, 4, 6)]

        t.assertEqual(ret, ['bold', '', 'dim'])

    async def test_every_list(t) -> None:
        app = todo_app(t, t.source, top='2')

        async with app.run_test(size=(70, 24)) as pilot:
            await pilot.press('a')
            every = shown(app, 'LineList')
            await pilot.press('a')
            view = shown(app, 'LineList')

        t.assertEqual(every, f'{PARKED}\nEmpty\n{GARDEN}\n{WORK}')
        t.assertEqual(view, f'{GARDEN}\n{WORK}')

    async def test_quit_command(t) -> None:
        no_burst_time(t)
        for command in (':x', ':wq'):
            with t.subTest(command):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*command, 'enter')
                    await unchanged(pilot)
                    ret = (pages(app), shown(app, '#message'))

                line = 'Press ctrl+q to quit, or type :q.'
                t.assertEqual(ret, (['home'], line))

    async def test_keys(t) -> None:
        app = todo_app(t, t.source, top='2')

        async with app.run_test(size=(70, 24)) as pilot:
            t.assertEqual(cursor_title(app), 'Garden')
            for key, line in (
                ('j', 'An overdue task'),
                ('down', 'A task of [b]brackets[/b]'),
                ('k', 'An overdue task'),
                ('up', 'Garden'),
                ('G', '… and 1 more'),
                ('g', 'Garden'),
                ('end', '… and 1 more'),
                ('home', 'Garden'),
            ):
                with t.subTest(key):
                    await pilot.press(key)
                    ret = cursor_title(app)
                    t.assertEqual(ret, line)

    async def test_read_again(t) -> None:
        app = todo_app(t, t.source, top='2')

        async with app.run_test(size=(70, 24)) as pilot:
            await pilot.press('G', 'k')
            before = cursor_title(app)
            write(t.source, 'side-work', '- [ ] An estimated task [P:3]')
            unread = shown(app, 'LineList')
            await pilot.press('r')
            lines = shown(app, 'LineList')
            after = cursor_title(app)

        t.assertEqual(before, 'An estimated task')
        t.assertEqual(unread, f'{GARDEN}\n{WORK}')
        t.assertEqual(
            lines,
            f'{GARDEN}\nSide work\n   3.0   3.0        An estimated task',
        )
        t.assertEqual(after, 'An estimated task')

    async def test_line_gone(t) -> None:
        for label, keys, expected in (
            ('the first line', [], 'Side work'),
            ('a later line', ['j'], 'A task with a step (+1)'),
        ):
            with t.subTest(label):
                source = home_source(t)
                app = todo_app(t, source)

                async with app.run_test(size=(70, 24)) as pilot:
                    await pilot.press(*keys)
                    (source / 'garden.md').unlink()
                    await pilot.press('r')
                    ret = cursor_title(app)

                t.assertEqual(ret, expected)

    async def test_widths(t) -> None:
        source = source_dir(t)
        titles = ('', 'Ａ' * 60, 'e\u0301' * 60, 'x' * 9000, '\u200d')
        write(
            source,
            'a-list',
            *(f'- [ ] {title} [P:3] [DUE:2026-08-06]' for title in titles),
        )

        for width in (40, 80, 120):
            with t.subTest(width):
                app = todo_app(t, source, top='9')

                async with app.run_test(size=(width, 24)):
                    lines = app.screen.query_one(LineList)
                    ret = [
                        lines.render_line(y).cell_length
                        for y in range(lines.option_count)
                    ]
                    count = lines.virtual_size.height

                t.assertEqual(ret, [width - 2] * 6)
                t.assertEqual(count, 6)

    async def test_resize(t) -> None:
        source = source_dir(t)
        write(source, 'a-list', f'- [ ] {"x" * 90} [DUE:2026-08-05]')
        app = todo_app(t, source)

        async with app.run_test(size=(120, 24)) as pilot:
            await pilot.resize_terminal(60, 24)
            await pilot.pause()
            ret = shown(app, 'LineList').splitlines()[1]

        t.assertEqual(ret, f'   2.0   1.0        {"x" * 21}…  TODAY')

    async def test_long_list_name(t) -> None:
        source = source_dir(t)
        name = 'a-long-name-' * 9
        write(source, name)
        app = todo_app(t, source, always_active=name)

        async with app.run_test(size=(40, 24)) as pilot:
            await pilot.press('a')
            heading = shown(app, '#heading')
            lines = shown(app, 'LineList')

        t.assertEqual(heading, 'Wednesday 2026-08-05 10:30 — active: …')
        t.assertEqual(lines, 'A long name a long name a long name a…')


class EmptyPageTests(IsolatedAsyncioTestCase):
    """End-to-end tests for a source that shows no task."""

    async def test_no_list(t) -> None:
        for size in ((80, 24), (40, 10)):
            with t.subTest(size):
                app = todo_app(t, source_dir(t))

                async with app.run_test(size=size):
                    ret = painted_lines(app, '#note')

                t.assertEqual(
                    ret,
                    [
                        'This source has no list. To make one:',
                        'btodo list <list> create',
                        'Then press r to read the source again.',
                    ],
                )

    async def test_no_open_task(t) -> None:
        for size, expected in (
            (
                (80, 24),
                [
                    (
                        'No task is open. Press a to show every list, then o'
                        ' to add a task.'
                    )
                ],
            ),
            (
                (40, 10),
                [
                    'No task is open. Press a to show every',
                    'list, then o to add a task.',
                ],
            ),
        ):
            with t.subTest(size):
                app = todo_app(t, empty_list(t))

                async with app.run_test(size=size):
                    ret = painted_lines(app, '#note')

                t.assertEqual(ret, expected)

    async def test_every_list(t) -> None:
        no_quiet_time(t)
        app = todo_app(t, empty_list(t))

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('a')
            note = painted_lines(app, '#note')
            line = cursor(app)
            home = app.screen
            await pilot.press('o')
            opened = isinstance(app.screen, FormScreen)
            hint = home.query_one(MessageRow).line

        t.assertEqual(
            note,
            [
                (
                    'No task is open. Press o to add a task to the list under'
                    ' the cursor.'
                )
            ],
        )
        t.assertEqual(line, 'Chores')
        t.assertEqual((opened, hint), (True, ''))

    async def test_no_source(t) -> None:
        bare = empty_dir(t)
        app = todo_app(t, bare)

        async with app.run_test(size=(80, 24)):
            lines = painted_lines(app, '#banner')

        # A long path breaks at any character, so no space counts.
        text = (
            f"'{bare.resolve()}' is not a btodo source: run btodo init, or"
            ' correct source_dir'
        )
        t.assertEqual(''.join(lines).replace(' ', ''), text.replace(' ', ''))

    async def test_no_line(t) -> None:
        opens = (['enter'], ['l'], ['right'])
        for label, source, first, keys in (
            ('no list', source_dir(t), [], [['o'], ['enter', 'o'], *opens]),
            ('no open task', empty_list(t), [], [['o'], *opens]),
            ('no source', empty_dir(t), [], [['o'], *opens]),
            ('an empty list', empty_list(t), ['a', 'enter'], opens),
        ):
            for pressed in keys:
                with t.subTest(label, keys=pressed):
                    app = todo_app(t, source)

                    async with app.run_test(size=(40, 10)) as pilot:
                        await pilot.press(*first)
                        before = shown(app, '#message')
                        await pilot.press(*pressed)
                        ret = painted_lines(app, '#message')
                        await pilot.press('r')
                        after = shown(app, '#message')

                    t.assertEqual(
                        ret, ['No list or task is under the cursor.']
                    )
                    t.assertEqual(
                        (before, after), ('', 'The source is read again.')
                    )

    async def test_late_lines(t) -> None:
        for page, opens in (('home', ()), ('list', ('enter',))):
            with t.subTest(page):
                app = todo_app(t, home_source(t))

                async with app.run_test() as pilot:
                    await pilot.press(*opens)
                    lines = app.screen.query_one(LineList)
                    # As after an `enter`, then a key that fills the page.
                    lines.post_message(LineList.Opened(None))
                    await pilot.pause()
                    ret = (pages(app)[-1], shown(app, '#message'))

                t.assertEqual(ret, (page, ''))

    async def test_moves(t) -> None:
        app = todo_app(t, empty_list(t))

        async with app.run_test() as pilot:
            await pilot.press('j', 'k', 'g', 'G')
            ret = cursor(app)

        t.assertEqual(ret, '')


class RefusalTests(IsolatedAsyncioTestCase):
    """End-to-end tests for a read that battodo.lib refuses or warns on."""

    async def test_warnings(t) -> None:
        source = source_dir(t)
        text = a_list('- [ ] A task [P:3] [ID:ab12cd]')
        write_journal(source, [ENVELOPE | an_import('a-list', text)])
        with (source / '.journal' / 'log.jsonl').open('a') as journal:
            journal.write('no record\n')
        (source / 'a-list.md').write_text(text + 'An edit by hand')
        app = todo_app(t, source)

        async with app.run_test(size=(300, 24)):
            of_journal, of_list = shown(app, '#banner').splitlines()
            lines = shown(app, 'LineList')

        t.assertIn('log.jsonl: skipped each unreadable line: 2', of_journal)
        t.assertIn('a-list.md', of_list)
        t.assertIn('A task', lines)

    async def test_refusals(t) -> None:
        source = home_source(t)
        bare = empty_dir(t)
        damaged = source_dir(t)
        (damaged / 'a-list.md').write_bytes(b'\xff')
        for label, path, settings, text in (
            ('no source', bare, {}, 'is not a btodo source: run btodo init'),
            ('a bad count', source, {'top': '\x1b0'}, '\ufffd0'),
            ('a bad time zone', source, {'time_zone': 'no/zone'}, 'no/zone'),
            ('a bad encoding', damaged, {}, "'utf-8' codec can't decode"),
        ):
            with t.subTest(label):
                app = todo_app(t, path, **settings)

                async with app.run_test(size=(200, 24)) as pilot:
                    banner = shown(app, '#banner')
                    lines = shown(app, 'LineList')
                    await pilot.press(
                        'j', 'enter', 'escape', 'a', 'r', 'ctrl+q'
                    )

                t.assertIn(text, banner)
                t.assertEqual(lines, '')
                t.assertEqual(app.return_code, 0)

    async def test_long_refusal(t) -> None:
        app = todo_app(t, home_source(t), top='x' * 2000)

        async with app.run_test(size=(30, 25)):
            banner = app.screen.query_one('Banner').size.height
            lines = app.screen.query_one('LineList').size.height

        # The title, the heading, the columns, the footer and the message row
        # take a line each.
        t.assertEqual((banner, lines), (11, 9))

    async def test_banner_keys(t) -> None:
        source = source_dir(t)
        description = ['  a line'] * 40
        write(source, 'a-list', '- [ ] A task [ID:ab12cd]', *description)
        with (source / '.journal' / 'log.jsonl').open('a') as journal:
            journal.write('no record\n' * 200)

        for label, keys, top in (
            ('a refusal on the home screen', [], 'x' * 2000),
            ('a warning on the task screen', ['j', 'enter'], '5'),
        ):
            with t.subTest(label):
                app = todo_app(t, source, top=top)

                async with app.run_test(size=(30, 24)) as pilot:
                    await pilot.press(*keys)
                    await pilot.pause()
                    banner = app.screen.query_one('Banner')
                    page = app.screen.focused
                    assert page
                    ret, others = [], []
                    for key in ('J', 'J', 'K', 'K', 'K'):
                        await pilot.press(key)
                        ret.append(round(banner.scroll_offset.y))
                        others.append(round(page.scroll_offset.y))

                t.assertEqual(ret, [1, 2, 1, 0, 0])
                t.assertEqual(others, [0, 0, 0, 0, 0])

    async def test_early_banner_key(t) -> None:
        app = todo_app(t, home_source(t))
        # At the period of `todo_app`, the next screen can have its banner
        # before the key comes.
        t.enterContext(patch('textual.screen.UPDATE_PERIOD', 1 / 60))

        async with app.run_test() as pilot:
            app.post_message(Key('enter', None))
            # The next screen takes a key before it has its widgets.
            for _ in range(3):
                await sleep(0)
            app.post_message(Key('J', 'J'))
            await pilot.pause()
            ret = len(app.screen_stack)

        t.assertEqual(ret, 2)

    async def test_recovery(t) -> None:
        source = empty_dir(t) / 'later'
        app = todo_app(t, source)

        async with app.run_test(size=(70, 24)) as pilot:
            refused = app.screen.query_one('#banner').display
            made = home_source(t)
            source.symlink_to(made)
            await pilot.press('r')
            banner = app.screen.query_one('#banner').display
            ret = cursor(app)

        t.assertEqual((refused, banner, ret), (True, False, 'Garden'))


def painted_lines(app: TodoApp, selector: str) -> list[str]:
    """Each line that the screen shows of a widget, without its padding."""
    return [line.strip() for line in painted(app, selector).splitlines()]


def empty_list(t: IsolatedAsyncioTestCase) -> Path:
    """A source with one list, which has no task."""
    source = source_dir(t)
    write(source, 'chores')
    return source


def home_source(t: IsolatedAsyncioTestCase) -> Path:
    """A source with two lists, a parked one, and an empty one."""
    source = source_dir(t)
    write(
        source,
        'side-work',
        '- [ ] A task with a step [P:4]',
        '  - [ ] A step',
        '  - [x] A closed step',
        '- [ ] An estimated task [P:3] [LOE:8]',
        '- [ ] A task that the view holds back [P:1]',
        '- [x] A closed task [P:5]',
    )
    write(
        source,
        'garden',
        '- [ ] A task of [b]brackets[/b] [P:1]',
        '- [ ] An overdue task [P:3] [DUE:2026-08-01]',
    )
    write(source, 'attic', '- [ ] A parked task [P:2]', parked=True)
    write(source, 'empty')
    return source
