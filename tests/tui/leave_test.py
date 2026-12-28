"""End-to-end tests of the Escape that leaves a form, and of its quit.

Each key has a time of its own, so no test waits for one.
"""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.events import Paste

from battodo.tui.app import TodoApp
from tests.sources import file_texts, source_dir, write

from .add_test import LOOP
from .apps import shown, todo_app
from .closes import (
    after_real_keys,
    close_source,
    ended,
    key_at,
    no_quiet_time,
    paint_after_write,
    unchanged,
    until,
)
from .form_fields import (
    added,
    fill,
    forms,
    labels,
    no_burst,
    rest,
    send,
    typed,
)
from .outline_test import TASK, THREE
from .tick_test import press_at

AGAIN = 'press escape again to drop what you typed'
WAIT = 'Wait 1 second without a key, then press escape again.'
NO_TITLE = 'a title is needed: type one, then press ctrl+s'
QUIT = 'a change is not saved: press ctrl+q again to quit without it'
QUIT_C = 'a change is not saved: press ctrl+c again to quit without it'
QUIT_WAIT = 'Wait 1 second without a key, then press ctrl+q again.'
ENDED = 'the program is over'


class LeaveTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the Escape in battodo.tui.forms.FormScreen."""

    def setUp(t) -> None:
        t.source = close_source(t)
        no_burst(t)

    async def test_keys(t) -> None:
        start = after_real_keys()
        for label, text, keys, expected in (
            ('an empty form', '', [(0, 'escape')], (0, '')),
            ('a first Escape', 'A', [(0, 'escape')], (1, AGAIN)),
            (
                'a second Escape',
                'A',
                [(0, 'escape'), (1, 'escape')],
                (0, ''),
            ),
            (
                'a held Escape',
                'A',
                [(0, 'escape'), (0.75, 'escape'), (1.5, 'escape')],
                (1, f'{WAIT} 2 keys refused.'),
            ),
            (
                'an Escape after a held one',
                'A',
                [(0, 'escape'), (0.75, 'escape'), (1.75, 'escape')],
                (0, ''),
            ),
            (
                'a letter in between',
                'A',
                [(0, 'escape'), (1, 'b'), (2, 'escape')],
                (1, AGAIN),
            ),
            (
                'a letter between two held ones',
                'A',
                [
                    (0, 'escape'),
                    (0.75, 'escape'),
                    (1, 'b'),
                    (2, 'escape'),
                    (2.75, 'escape'),
                ],
                (1, WAIT),
            ),
            (
                'a letter after an Escape',
                'A',
                [(0, 'escape'), (1, 'b')],
                (1, 'Press enter to edit this line.'),
            ),
            (
                'two Escapes in an empty form',
                '',
                [(0, 'escape'), (2, 'escape')],
                (0, ''),
            ),
            (
                'a held key of a save without a title',
                '',
                [(0, 'ctrl+s'), (0.5, 'ctrl+s')],
                (1, NO_TITLE),
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(100, 24)) as pilot:
                    await pilot.press('o')
                    await fill(pilot, '', '', text)
                    if keys[0][1] == 'escape':
                        await rest(pilot)
                    for time, name in keys:
                        app.post_message(key_at(start + time, name))
                    await unchanged(pilot)
                    ret = (forms(app), shown(app, '#message'))

                t.assertEqual(ret, expected)
                t.assertEqual(added(t.source), [])
                t.assertIsNone(app.return_code)

    async def test_paste_between(t) -> None:
        start = after_real_keys()
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('o', 'A')
            await rest(pilot)
            app.post_message(key_at(start, 'escape'))
            paste = Paste('b')
            paste.time = start + 1
            app.post_message(paste)
            app.post_message(key_at(start + 2, 'escape'))
            await unchanged(pilot)
            ret = (forms(app), typed(app)[0], shown(app, '#message'))

        t.assertEqual(ret, (1, 'A', AGAIN))

    async def test_no_focus(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('o')
            await fill(pilot, 'A')
            app.screen.set_focus(None)
            await pilot.press('escape', 'escape')
            await unchanged(pilot)
            ret = [said_by(app)]
            app.screen.set_focus(None)
            await pilot.press('ctrl+q')
            await unchanged(pilot)
            ret.append(said_by(app))

        t.assertEqual(ret, [(1, AGAIN), (1, QUIT)])

    async def test_lost_focus(t) -> None:
        start = after_real_keys()
        for name in ('b', 'escape'):
            with t.subTest('a key gives the focus back', key=name):
                app = todo_app(t, t.source)

                async with app.run_test() as pilot:
                    await pilot.press('o')
                    await fill(pilot, 'A')
                    await rest(pilot)
                    await press_at(pilot, start, 'escape')
                    app.screen.set_focus(None)
                    await press_at(pilot, start + 1, name)
                    await unchanged(pilot)
                    during = (forms(app), shown(app, '#message'))
                    await press_at(pilot, start + 2, 'escape')
                    await unchanged(pilot)
                    after = (forms(app), shown(app, '#message'))

                t.assertEqual((during, after), ((1, ''), (1, AGAIN)))

    async def test_send_after_escape(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(100, 24)) as pilot:
            await pilot.press('o')
            await fill(pilot, 'A', '', 'x')
            await rest(pilot)
            await pilot.press('escape')
            await send(pilot)
            ret = shown(app, '#banner')

        t.assertEqual(
            ret,
            "'A' is not added: priority: P must be a whole number, not 'x'",
        )

    async def test_wait_below_refusal(t) -> None:
        start = after_real_keys()
        app = todo_app(t, t.source)

        async with app.run_test(size=(100, 24)) as pilot:
            await pilot.press('o')
            await fill(pilot, 'A', '', 'x')
            await send(pilot)
            await press_at(pilot, start, 'escape')
            await press_at(pilot, start + 0.25, 'escape')
            ret = shown(app, '#banner')
            line = shown(app, '#message')

        t.assertEqual(
            ret,
            "'A' is not added: priority: P must be a whole number, not 'x'",
        )
        t.assertEqual(
            line, 'Wait 1 second without a key, then press escape again.'
        )

    async def test_long_refusal(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 10)) as pilot:
            await pilot.press('o')
            await fill(pilot, 'A [DUE:x] task ' * 30)
            await send(pilot)
            banner = app.screen.query_one('Banner')
            ret = [banner.scroll_y]
            for key in ('ctrl+down', 'ctrl+down', 'ctrl+up'):
                await pilot.press(key)
                ret.append(banner.scroll_y)
            marks = labels(app)

        t.assertEqual(ret, [0, 1, 2, 1])
        t.assertEqual(marks[0], 'Title !')


class QuitTests(IsolatedAsyncioTestCase):
    """End-to-end tests for a quit in battodo.tui.forms.FormScreen."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        t.start = after_real_keys()
        no_burst(t)
        no_quiet_time(t)

    async def test_forms(t) -> None:
        before = file_texts(t.source)
        for label, keys in (
            ('a new task', ['o']),
            ('a new subtask', ['j', 'enter', 'o']),
            ('an edit of a task', ['j', 'enter', 'e']),
            ('an edit of a subtask', ['j', 'enter', 'j', 'E']),
            ('a note', ['j', 'enter', 'n']),
            ('a note on a subtask', ['j', 'enter', 'j', 'N']),
        ):
            for key, hint in (('ctrl+q', QUIT), ('ctrl+c', QUIT_C)):
                with t.subTest(label, key=key):
                    app = todo_app(t, t.source)
                    # On a slow machine, all cases take longer than the time
                    # that one start leaves for the real keys.
                    start = after_real_keys()

                    async with app.run_test() as pilot:
                        await pilot.press(*keys)
                        await fill(pilot, 'A change')
                        app.post_message(key_at(start, key))
                        await unchanged(pilot)
                        first = (said_by(app), typed(app)[0])
                        app.post_message(key_at(start + 1, key))
                        await unchanged(pilot)

                    t.assertEqual(first, ((1, hint), 'A change'))
                    t.assertEqual(app.return_code, 0)
                    t.assertEqual(file_texts(t.source), before)

            with t.subTest(label, key='ctrl+q, without a change'):
                app = todo_app(t, t.source)

                async with app.run_test() as pilot:
                    await pilot.press(*keys, 'ctrl+q')
                    await unchanged(pilot)

                t.assertEqual(app.return_code, 0)

    async def test_keys(t) -> None:
        for label, text, keys, expected in (
            ('ctrl+c in an empty form', '', [(0, 'ctrl+c')], ENDED),
            (
                'a held key',
                'A',
                [(0, 'ctrl+q'), (0.75, 'ctrl+q'), (1.5, 'ctrl+q')],
                (1, f'{QUIT_WAIT} 2 keys refused.'),
            ),
            (
                'a press after a held key',
                'A',
                [(0, 'ctrl+q'), (0.75, 'ctrl+q'), (1.75, 'ctrl+q')],
                ENDED,
            ),
            (
                'the other key that quits',
                'A',
                [(0, 'ctrl+q'), (0.25, 'ctrl+c')],
                ENDED,
            ),
            (
                'a quit after a held Escape',
                'A',
                [
                    (0, 'escape'),
                    (0.5, 'escape'),
                    (0.75, 'ctrl+q'),
                    (1.25, 'ctrl+q'),
                ],
                (1, QUIT_WAIT),
            ),
            (
                'a letter in between',
                'A',
                [(0, 'ctrl+q'), (1, 'b'), (2, 'ctrl+q')],
                (1, QUIT),
            ),
            (
                'a letter after a quit',
                'A',
                [(0, 'ctrl+q'), (1, 'b')],
                (1, ''),
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test() as pilot:
                    await pilot.press('o')
                    await fill(pilot, text)
                    if keys[0][1] == 'escape':
                        await rest(pilot)
                    for time, name in keys:
                        app.post_message(key_at(t.start + time, name))
                    await unchanged(pilot)
                    ret = said_by(app)

                t.assertEqual(ret, expected)

        before = file_texts(t.source)
        for label, text, expected in (
            ('a changed form', 'A title', (1, QUIT)),
            ('an empty form', '', ENDED),
        ):
            with t.subTest('a quit in the wait of a save', form=label):
                app = todo_app(t, t.source)

                # The timer of the wait never ends here.
                with patch(LOOP, autospec=True):
                    async with app.run_test() as pilot:
                        await pilot.press('o')
                        await fill(pilot, text)
                        with patch('battodo.tui.keys._BURST', 0.25):
                            app.post_message(key_at(t.start, 'ctrl+s'))
                            app.post_message(key_at(t.start + 0.125, 'ctrl+q'))
                            await unchanged(pilot)
                        ret = said_by(app)

                t.assertEqual(ret, expected)
                t.assertEqual(file_texts(t.source), before)

    async def test_dropped_enter(t) -> None:
        paint_after_write(t, t.start + 8)
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('j', 'enter')
            await press_at(pilot, t.start, 'o')
            await press_at(pilot, t.start + 1, 'a')
            write(t.source, 'a-list', TASK.replace('task', 'chore'), *THREE)
            app.post_message(key_at(t.start + 2, 'ctrl+s'))
            await until(lambda: app._session.writes)
            # The form names the new parent, and drops an early save.
            await unchanged(pilot)
            for time, name in (
                (8.25, 'ctrl+q'),
                (8.5, 'ctrl+s'),
                (9.5, 'ctrl+q'),
            ):
                await press_at(pilot, t.start + time, name)
            await unchanged(pilot)
            code = app.return_code
            hint = '' if ended(app) else shown(app, '#message')

        t.assertEqual((code, hint), (None, QUIT))

    async def test_selection(t) -> None:
        for label, place, keys, copied, expected in (
            ('a copy', 0, ['ctrl+c'], 'A title', (1, '')),
            ('a copy of several lines', -1, ['ctrl+c'], 'A\ntext', (1, '')),
            ('two copies', 0, ['ctrl+c'] * 2, 'A title', (1, '')),
            ('a key that copies nothing', 0, ['ctrl+q'], '', (1, QUIT)),
            ('a letter ends it', 0, ['ctrl+c', 'b'], 'A title', (1, '')),
            (
                'a copy after a quit',
                0,
                ['ctrl+q', 'ctrl+c'],
                'A title',
                (1, ''),
            ),
            (
                'a quit after a copy',
                0,
                ['ctrl+q', 'ctrl+c', 'ctrl+q'],
                'A title',
                (1, QUIT),
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test() as pilot:
                    await pilot.press('o')
                    await fill(pilot, 'A title', *[''] * 5, 'A\ntext')
                    field = app.screen.query('FormField, FormBox')[place]
                    field.focus()
                    await app.run_action('select_all', field)
                    # The keys come at once: the form can get each of them
                    # before the program sees the first one.
                    for wait, name in enumerate(keys):
                        app.post_message(key_at(t.start + wait / 4, name))
                    await unchanged(pilot)
                    ret = (app.clipboard, said_by(app))

                t.assertEqual(ret, (copied, expected))

        with t.subTest('a quit soon after a copy, without a selection'):
            app = todo_app(t, t.source)

            async with app.run_test() as pilot:
                await pilot.press('o')
                await fill(pilot, 'A title')
                await app.run_action('select_all', app.focused)
                app.post_message(key_at(t.start, 'ctrl+c'))
                await pilot.pause()
                await app.run_action('end', app.focused)
                app.post_message(key_at(t.start + 0.25, 'ctrl+c'))
                await unchanged(pilot)
                state = said_by(app)

            t.assertEqual(state, (1, QUIT_C))

    async def test_no_focus(t) -> None:
        for label, keys, expected in (
            ('one press', [(0, 'ctrl+q')], (1, QUIT)),
            ('a held key', [(0, 'ctrl+q'), (0.75, 'ctrl+q')], (1, QUIT_WAIT)),
            ('two presses', [(0, 'ctrl+q'), (1, 'ctrl+q')], ENDED),
            # The form gets the second key before the field has it.
            (
                'after a key that gives the focus back',
                [(0, 'tab'), (1, 'ctrl+q')],
                (1, QUIT),
            ),
            # The letter gives the focus back, and the field does not get it.
            (
                'a letter after a quit',
                [(0, 'ctrl+q'), (1, 'b')],
                (1, ''),
            ),
            (
                'a letter in between',
                [(0, 'ctrl+q'), (1, 'b'), (2, 'ctrl+q')],
                (1, QUIT),
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test() as pilot:
                    await pilot.press('o')
                    await fill(pilot, 'A title')
                    app.screen.set_focus(None)
                    for time, name in keys:
                        app.post_message(key_at(t.start + time, name))
                    await unchanged(pilot)
                    ret = said_by(app)

                t.assertEqual(ret, expected)

        with t.subTest('a copy of a text outside the fields'):
            app = todo_app(t, t.source)

            async with app.run_test() as pilot:
                await pilot.press('o')
                await fill(pilot, 'A title')
                await app.run_action('select_all', app.focused)
                app.screen.set_focus(None)
                app.screen.query_one('#writer').text_select_all()
                await pilot.press('ctrl+c')
                await unchanged(pilot)
                copied = app.clipboard.splitlines()[0]
                ret = said_by(app)

            t.assertEqual((copied, ret), ('Writer', (1, '')))

        # The key gives the focus to a line, so the field copies nothing.
        with t.subTest('no copy after a key that gives the focus back'):
            app = todo_app(t, t.source)

            async with app.run_test() as pilot:
                await pilot.press('o')
                await fill(pilot, 'A title')
                await app.run_action('select_all', app.focused)
                app.screen.set_focus(None)
                for time, name in ((0, 'tab'), (1, 'ctrl+c')):
                    app.post_message(key_at(t.start + time, name))
                await unchanged(pilot)
                copied = app.clipboard
                ret = said_by(app)

            hint = (
                'a change is not saved: press ctrl+c again to quit without it'
            )
            t.assertEqual((copied, ret), ('', (1, hint)))


def said_by(app: TodoApp) -> object:
    """The count of the forms and the text of the message row, or the end."""
    return ENDED if ended(app) else (forms(app), shown(app, '#message'))
