"""End-to-end tests of the key that adds a task, and of its write."""

from asyncio import get_running_loop
from functools import partial
from threading import Event
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock, patch

from textual.widgets import Input

from battodo.lib import RefusalError, add_item
from battodo.lock import SourceLock
from battodo.tui.app import TodoApp
from battodo.tui.line_list import LineList
from tests.sources import fault_after_write, write

from .apps import cursor, shown, todo_app
from .closes import (
    after_real_keys,
    close_source,
    ended,
    key_at,
    no_quiet_time,
    settled,
    unchanged,
    until,
)
from .form_fields import (
    added,
    fill,
    focused,
    forms,
    labels,
    no_burst,
    send,
    sent,
    typed,
)
from .managing_test import lines
from .tick_test import press_at

SESSION = 'battodo.tui.session'
LOOP = 'battodo.tui.held_key.get_running_loop'
# `add_description_test.py` fills the last field.
FULL = ('A new [b]task', '2026-08-31', '2', 'home,garden', '5', '1w', '')
LABELS = [
    'Title',
    'Due',
    'Priority',
    'Tags',
    'Effort',
    'Repeat',
    'Description',
]
NO_TITLE = 'a title is needed: type one, then press ctrl+s'
ENTER_AGAIN = 'Press enter again to end the edit.'


def record(title: str, name: str = 'a-list', **fields: str) -> dict[str, Any]:
    """What the journal holds of a new task."""
    return {
        'type': 'TaskAdded',
        'actor': 'agent',
        'front_end': 'tui',
        'list': name,
        'title': title,
        'fields': fields,
    }


class AddTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the write of a new task."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = close_source(t)
        no_burst(t)
        no_quiet_time(t)

    async def test_record(t) -> None:
        app = todo_app(t, t.source)
        # The debug mode refuses a call from the thread of a write.
        get_running_loop().set_debug(True)

        async with app.run_test(size=(120, 24)) as pilot:
            await pilot.press('o')
            for text in FULL:
                await pilot.press(*text.replace(' ', '_'), 'tab')
            await send(pilot)
            depth = len(app.screen_stack)
            line = cursor(app)
            banner = shown(app, '#banner')

        t.assertEqual(
            added(t.source),
            [
                record(
                    'A_new_[b]task',
                    P='2',
                    DUE='2026-08-31',
                    TAGS='home,garden',
                    LOE='5',
                    REPEAT='1w',
                )
            ],
        )
        t.assertEqual(depth, 1)
        t.assertIn('A_new_[b]task', line)
        t.assertRegex(
            banner,
            r"^'A_new_\[b\]task' is added to the list 'a-list' with the id "
            r'\w{6}$',
        )

    async def test_title_alone(t) -> None:
        write(t.source, 'b-list', '- [ ] One')
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('G', 'k', 'enter', 'o')
            await fill(pilot, 'A new task')
            await pilot.press('down', 'down')
            await send(pilot)
            ret = (len(app.screen_stack), cursor(app))

        t.assertEqual(added(t.source), [record('A new task', 'b-list')])
        t.assertEqual(ret[0], 2)
        t.assertIn('A new task', ret[1])

    async def test_cursor(t) -> None:
        for label, top, line in (
            ('a task that the screen shows', '4', 'A new task'),
            ('a task that it holds back', '2', 'A third task'),
        ):
            with t.subTest(label):
                source = close_source(t)
                app = todo_app(t, source, top=top)

                async with app.run_test(size=(100, 24)) as pilot:
                    await pilot.press('j', 'j', 'o')
                    await fill(pilot, 'A new task', '', '1')
                    await send(pilot)
                    ret = cursor(app)

                t.assertIn(line, ret)
                t.assertEqual(len(added(source)), 1)

    async def test_no_title(t) -> None:
        for title in ('', '   '):
            with t.subTest(title=title):
                app = todo_app(t, t.source)

                async with app.run_test(size=(100, 24)) as pilot:
                    await pilot.press('o')
                    await fill(pilot, title, '2026-08-31')
                    await pilot.press('down')
                    await send(pilot)
                    await unchanged(pilot)
                    ret = (typed(app), focused(app), labels(app))
                    banner = shown(app, '#message')
                    await pilot.press('j')
                    after = shown(app, '#message')

                t.assertEqual(
                    ret,
                    (
                        [title, '2026-08-31', *[''] * 5],
                        0,
                        ['Title !', *LABELS[1:]],
                    ),
                )
                t.assertEqual(banner, NO_TITLE)
                t.assertEqual(after, '')
                t.assertEqual(added(t.source), [])

    async def test_refused_fields(t) -> None:
        for position, name, text, reason in (
            (
                0,
                'title',
                'A [DUE:x] task',
                "title must hold no field marker '[DUE:', not 'A [DUE:x] task'",
            ),
            (1, 'due', 'soon', "DUE must be an ISO date, not 'soon'"),
            (2, 'priority', 'x', "P must be a whole number, not 'x'"),
            (3, 'tags', 'a]', "TAGS must hold no ']', not 'a]'"),
            (
                4,
                'effort',
                'x',
                "LOE must be a whole number of 1 or more, not 'x'",
            ),
            (5, 'repeat', 'x', "unrecognised REPEAT value: 'x'"),
        ):
            with t.subTest(name):
                source = close_source(t)
                app = todo_app(t, source)
                texts = list(FULL)
                texts[position] = text
                marked = list(LABELS)
                marked[position] += ' !'

                async with app.run_test(size=(120, 24)) as pilot:
                    await pilot.press('o')
                    await fill(pilot, *texts)
                    await send(pilot)
                    await unchanged(pilot)
                    ret = (typed(app), focused(app), labels(app))
                    banner = shown(app, '#banner')
                    refused = added(source)
                    # The next save counts after another key.
                    await fill(pilot, *FULL)
                    await pilot.press('end')
                    await send(pilot)
                    depth = len(app.screen_stack)

                t.assertEqual(ret, (texts, position, marked))
                t.assertEqual(
                    banner, f"'{texts[0]}' is not added: {name}: {reason}"
                )
                t.assertEqual((refused, depth), ([], 1))
                t.assertEqual(len(added(source)), 1)

    async def test_list_gone(t) -> None:
        write(t.source, 'b-list')
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('o')
            await fill(pilot, *FULL)
            (t.source / 'a-list.md').unlink()
            await send(pilot)
            await unchanged(pilot)
            ret = (typed(app), labels(app))
            banner = shown(app, '#banner')

        t.assertEqual(ret, (list(FULL), LABELS))
        t.assertIn(
            "'A new [b]task' is not added: list: no list named 'a-list' in ",
            banner,
        )
        t.assertEqual(added(t.source), [])

    async def test_locked(t) -> None:
        app = todo_app(t, t.source)
        t.enterContext(patch('battodo.lock.WAIT', 0.05))

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('o')
            await fill(pilot, *FULL)
            with SourceLock(t.source):
                await send(pilot)
            await unchanged(pilot)
            ret = (typed(app), labels(app))
            banner = shown(app, '#banner')

        t.assertEqual(ret, (list(FULL), LABELS))
        t.assertIn("'A new [b]task' is not added: ", banner)
        t.assertIn('is in use by another btodo: try again', banner)
        t.assertEqual(added(t.source), [])

    async def test_unknown(t) -> None:
        def written_and_lost(*args: Any, **kwargs: Any) -> None:
            add_item(*args, **kwargs)
            raise OSError('[b]why[/b]\x1b')

        call = t.enterContext(patch(f'{SESSION}.add_item', autospec=True))
        call.side_effect = written_and_lost
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('o')
            await fill(pilot, *FULL)
            await send(pilot)
            await unchanged(pilot)
            ret = (typed(app), labels(app))
            banner = ' '.join(shown(app, '#banner').split())
            hints = await lines(pilot, 'ctrl+q', 'escape')
            await press_at(pilot, after_real_keys(), 'escape')
            left = (forms(app), app.return_code)
            tasks = shown(app, 'LineList')

        known = 'A save has no known result. Look at the list.'
        quits = (1, f'{known} :q! quits.')
        leaves = (1, f'{known} escape again drops the form.')
        t.assertEqual(ret, (list(FULL), LABELS))
        t.assertEqual(
            banner,
            "'A new [b]task' can be in the list 'a-list' or not: "
            '[b]why[/b]\ufffd; look at the list before you send the form '
            'again',
        )
        t.assertEqual(hints, [quits, leaves])
        t.assertEqual(left, (0, None))
        t.assertIn('A new [b]task', tasks)
        call.assert_called_once()

    async def test_running(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('o')
            await fill(pilot, *FULL)
            with SourceLock(t.source):
                await pilot.press('ctrl+s')
                await until(partial(writes, app))
                await pilot.press('x', 'escape', 'tab', 'enter', 'q')
                ret = (typed(app), focused(app), app.return_code)
                banner = shown(app, '#banner')
                held = added(t.source)
            await unchanged(pilot)
            depth = len(app.screen_stack)

        t.assertEqual(ret, (list(FULL), 0, None))
        t.assertEqual(
            banner,
            "adding 'A new [b]task': a quit waits for the end of this write, "
            'and no other write starts before it',
        )
        t.assertEqual((held, depth), ([], 1))
        t.assertEqual(len(added(t.source)), 1)

    async def test_quit(t) -> None:
        for key in ('ctrl+c', 'ctrl+q'):
            with t.subTest(key):
                source = close_source(t)
                app = todo_app(t, source)

                async with app.run_test() as pilot:
                    await pilot.press('o')
                    await fill(pilot, *FULL)
                    with SourceLock(source):
                        await pilot.press('ctrl+s')
                        await until(partial(writes, app))
                        await pilot.press(key)
                        during = app.return_code
                    await until(partial(ended, app))

                t.assertEqual((during, app.return_code), (None, 0))
                t.assertEqual(len(added(source)), 1)

    async def test_quit_refused(t) -> None:
        quit_pressed = Event()

        def after_quit(*args: Any, **kwargs: Any) -> None:
            quit_pressed.wait(10)
            raise RefusalError('why')

        call = t.enterContext(patch(f'{SESSION}.add_item', autospec=True))
        call.side_effect = after_quit
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('o')
            await fill(pilot, *FULL)
            await pilot.press('ctrl+s')
            await until(partial(writes, app))
            await pilot.press('ctrl+q')
            quit_pressed.set()
            await unchanged(pilot)
            ret = (typed(app), app.return_code)

        t.assertEqual(ret, (list(FULL), None))

    async def test_warning(t) -> None:
        app = todo_app(t, t.source)
        fault = Mock(spec=['__call__'], side_effect=OSError('why'))

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('o')
            await fill(pilot, 'A new task')
            with fault_after_write(fault):
                await send(pilot)
            depth = len(app.screen_stack)
            banner = shown(app, '#banner').splitlines()

        t.assertEqual(depth, 1)
        t.assertIn("'A new task' is added to the list 'a-list'", banner[0])
        t.assertEqual(
            banner[1],
            'warning: why; the change is written: do not repeat the change',
        )


class EnterTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the time around an Enter.

    Each key has a time of its own, so no test waits for one.
    """

    def setUp(t) -> None:
        t.source = close_source(t)
        t.start = after_real_keys()

    async def test_paste_as_keys(t) -> None:
        # The wait is longer than any test, so only a key can end it.
        t.enterContext(patch('battodo.tui.keys._BURST', 60.0))
        for keys, text in (
            ('a|b|c', 'A task' + 'a b c'),
            ('|a', 'A task a'),
            ('||a', 'A task a'),
            ('a||b', 'A task' + 'a b'),
            ('a|', 'A task' + 'a'),
            ('|\t', 'A task'),
            ('|\ta', 'A task a'),
            ('|\t\ta', 'A task a'),
            # Textual gives a line feed this name.
            ('|\na', 'A task a'),
            ('a\nb\n', 'A task' + 'a b'),
        ):
            with t.subTest(keys):
                app = todo_app(t, t.source)

                async with app.run_test() as pilot:
                    await pilot.press('o')
                    await fill(pilot, 'A task')
                    for place, key in enumerate(keys):
                        names = {'|': 'enter', '\t': 'tab', '\n': 'ctrl+j'}
                        name = names.get(key, key)
                        time = t.start + place / 8
                        app.post_message(key_at(time, name))
                    await settled(pilot)
                    # No Enter waits any more.
                    await sent(pilot, app.screen)
                    await unchanged(pilot)
                    ret = (forms(app), typed(app)[0])

                t.assertEqual(ret, (1, text))
                t.assertEqual(added(t.source), [])

    async def test_end_of_burst(t) -> None:
        for label, burst in (
            ('an Enter after a letter', [(0.03125, 'enter')]),
            ('a line feed after a letter', [(0.03125, 'ctrl+j')]),
            ('two Enters', [(2 + n / 32, 'enter') for n in range(2)]),
            ('four Enters', [(2 + n / 32, 'enter') for n in range(4)]),
        ):
            with t.subTest(label):
                source = close_source(t)
                app = todo_app(t, source)
                end = t.start + burst[-1][0]

                async with app.run_test() as pilot:
                    await pilot.press('o')
                    # Only a key ends the wait of an Enter here.
                    with patch(LOOP, autospec=True):
                        for time, name in ((0.0, 'a'), *burst):
                            app.post_message(key_at(t.start + time, name))
                        await unchanged(pilot)
                    form = app.screen
                    ret = (typed(app)[0], shown(app, '#message'))
                    held = added(source)
                    app.post_message(key_at(end + 0.25, 'ctrl+s'))
                    await settled(pilot)
                    await sent(pilot, form)

                t.assertEqual(ret, ('a', ENTER_AGAIN))
                t.assertEqual((held, added(source)), ([], [record('a')]))

    async def test_after_burst(t) -> None:
        for label, first, keys, text in (
            ('more text', 'a', [(2.0, 'b')], 'a b'),
            ('a move, then text', 'a', [(2.0, 'home'), (3.0, 'b')], 'ba'),
            (
                'an Escape and a new edit, then text',
                'a',
                [(2.0, 'escape'), (3.0, 'enter'), (4.0, 'b')],
                'ab',
            ),
            # The title of one space is refused.
            (
                'a refused save and a new edit, then text',
                ' ',
                [(0.25, 'ctrl+s'), (2.0, 'enter'), (3.0, 'b')],
                ' b',
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test() as pilot:
                    await pilot.press('o')
                    form = app.screen
                    burst = ((0.0, first), (0.03125, 'enter'))
                    for time, name in (*burst, *keys):
                        app.post_message(key_at(t.start + time, name))
                        await settled(pilot)
                        await sent(pilot, form)
                    await unchanged(pilot)
                    ret = (typed(app)[0], shown(app, '#message'))

                t.assertEqual(ret, (text, ''))
                t.assertEqual(added(t.source), [])

    async def test_other_field(t) -> None:
        for label, tabs, clicked, width, expected in (
            ('a click', False, 1, 0, ['a', 'b']),
            ('a tab', True, None, 0, ['a', 'b']),
            ('a click in the same field', False, 0, 0, ['ba', '']),
            ('a tab and a click back', True, 0, 0, ['ba', '']),
            ('a drag over the text', False, 0, 1, ['b', '']),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test() as pilot:
                    await pilot.press('o')
                    for time, name in ((0.0, 'a'), (0.03125, 'enter')):
                        app.post_message(key_at(t.start + time, name))
                    await settled(pilot)
                    if tabs:
                        app.post_message(key_at(t.start + 1, 'tab'))
                        await settled(pilot)
                    if clicked is not None:
                        field = app.screen.query(Input)[clicked]
                        await pilot.mouse_down(field)
                        await pilot.hover(field, (width, 0))
                        await pilot.mouse_up(field, (width, 0))
                    app.post_message(key_at(t.start + 2, 'b'))
                    await settled(pilot)
                    ret = typed(app)

                t.assertEqual(ret, [*expected, *[''] * 5])

    async def test_quit(t) -> None:
        for label, time, expected in (
            ('a quit in the wait', 0.125, (None, 0)),
            # The program was busy for longer than the wait.
            ('a quit after it', 0.25, (0, 1)),
        ):
            with t.subTest(label):
                source = close_source(t)
                app = todo_app(t, source)

                # The timer of the wait never ends here.
                with patch(LOOP, autospec=True):
                    async with app.run_test() as pilot:
                        await pilot.press('o')
                        await fill(pilot, 'A new task')
                        with patch('battodo.tui.keys._BURST', 0.25):
                            app.post_message(key_at(t.start, 'ctrl+s'))
                            app.post_message(key_at(t.start + time, 'ctrl+q'))
                            await unchanged(pilot)
                        ret = app.return_code

                t.assertEqual((ret, len(added(source))), expected)

    async def test_held(t) -> None:
        no_burst(t)
        call = t.enterContext(patch(f'{SESSION}.add_item', autospec=True))
        call.side_effect = OSError('why')
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test() as pilot:
            await pilot.press('o')
            await fill(pilot, 'A new task')
            form = app.screen
            for time in (0.0, 0.5, 1.25, 2.25):
                app.post_message(key_at(t.start + time, 'ctrl+s'))
                await pilot.pause()
                await sent(pilot, form)
                await unchanged(pilot)
                ret.append((call.call_count, typed(app)[0]))

        t.assertEqual(ret, [(n, 'A new task') for n in (1, 1, 1, 2)])

    async def test_held_without_title(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('o')
            app.post_message(key_at(t.start, 'ctrl+s'))
            await pilot.pause()
            await sent(pilot, app.screen)
            # The later repeats come as fast as the keys of a paste.
            for time in (0.5, 0.53125, 0.5625):
                app.post_message(key_at(t.start + time, 'ctrl+s'))
            await settled(pilot)
            banner = shown(app, '#message')
            # The refusal went to the line of the title.
            for time, name in ((2.0, 'enter'), (3.0, 'b')):
                app.post_message(key_at(t.start + time, name))
                await pilot.pause()
                await sent(pilot, app.screen)
            ret = typed(app)[0]

        t.assertEqual((banner, ret), (NO_TITLE, 'b'))

    async def test_held_written(t) -> None:
        no_burst(t)
        for label, keys, expected in (
            (
                'a held key of a save, then an Enter',
                [(0.5, 'ctrl+s'), (1.25, 'ctrl+s'), (2.25, 'enter')],
                [1, 1, 2],
            ),
            ('another key', [(0.25, 'j'), (0.5, 'enter')], [1, 2]),
            (
                'a second Enter on the list',
                [(1.0, 'enter'), (1.5, 'enter')],
                [2, 3],
            ),
            (
                'an Enter soon after the save',
                [(0.25, 'enter'), (1.5, 'enter')],
                [1, 2],
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, close_source(t))
                ret = []

                async with app.run_test() as pilot:
                    await pilot.press('o')
                    await fill(pilot, 'A new task', '', '9')
                    form = app.screen
                    app.post_message(key_at(t.start, 'ctrl+s'))
                    await pilot.pause()
                    await sent(pilot, form)
                    # The first line is the title of the list.
                    app.screen.query_one(LineList).highlighted = 0
                    for time, name in keys:
                        app.post_message(key_at(t.start + time, name))
                        await unchanged(pilot)
                        ret.append(len(app.screen_stack))

                t.assertEqual(ret, expected)


def writes(app: TodoApp) -> bool:
    """Whether a write of the program runs."""
    return app._session.writes
