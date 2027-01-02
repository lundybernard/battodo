"""End-to-end tests of the command line of a form: `:` on a line of it.

A test of a time gives each key a time of its own, so it does not wait.
"""

from time import monotonic
from unittest import IsolatedAsyncioTestCase

from textual.events import MouseDown, MouseUp, Paste
from textual.pilot import Pilot

from battodo.lock import SourceLock
from tests.pinned_keys import quick_tick, show_entries
from tests.sources import source_dir, write

from .apps import shown, todo_app
from .closes import (
    after_real_keys,
    close_source,
    key_at,
    keys_of,
    no_quiet_time,
    unchanged,
    written,
)
from .command_guard_test import AGAIN, FORM, PASTED, footer_key
from .command_line_test import HOME, SEE, TASK_PAGE, State, command, state
from .form_fields import fill, focused, in_field, no_burst, typed
from .form_modes_test import DESCRIPTIONS, FIELDS
from .go_up_test import pages
from .last_subtask_form_test import CLOSED, QUESTION, TWO
from .outline_test import TASK, THREE
from .stray_save_test import ASKS, NO_CHANGE
from .tick_test import press_at

HINT = ':  Type :w :x :q :q! :h (! drops a change). escape closes the line.'
TEXT, CHOICE = ('i', 'x', 'escape'), ('l',)
# The keys that go to a line of each form, those that change it, and the pages
# below it.
LINES = {
    'a new task': (('o', 'escape'), TEXT, HOME),
    'a new subtask': (('j', 'enter', 'o', 'escape'), TEXT, TASK_PAGE),
    'an edit of a task': (('j', 'enter', 'e'), TEXT, TASK_PAGE),
    'an edit of a subtask': (('j', 'enter', 'E'), TEXT, TASK_PAGE),
    'a note': (('j', 'enter', 'n', 'escape'), TEXT, TASK_PAGE),
    'the close of a task': (('j', 'enter', 'd'), CHOICE, TASK_PAGE),
    'the close of a subtask': (('j', 'enter', 'D'), CHOICE, TASK_PAGE),
}
# The name of an action is no command.
NO_COMMANDS = ('foo', 'qfoo', 'Q', ' q', 'dismiss', 'leave_unchanged')
# These commands do not exist.
LATER = ('w!', 'wq!', 'x!')
QUIT_REFUSED = 'A change is not saved. :q! quits without it.'
ASKS_TO_QUIT = (
    None,
    '',
    'a change is not saved: press ctrl+q again to quit without it',
)
EDIT, CLOSE = ('j', 'enter', 'e'), ('j', 'enter', 'd')
# The keys that take the change away which a form shows at first: the outcome
# of a close. After them, the task stays open.
STAYS_OPEN = {
    'the close of a task': ('right', 'right'),
    'the close of a subtask': ('right', 'right'),
}


class FormCommandTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the command line of a FormScreen."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE, '- [ ] Another task')
        t.start = after_real_keys()

    async def after(t, *keys: str) -> State:
        """What stands after `keys`."""
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*keys)
            await unchanged(pilot)
            return state(app)

    async def press(
        t, pilot: Pilot[None], *keys: tuple[float, str]
    ) -> list[tuple[int, str, str]]:
        """Press each key, at its time after the start of the test.

        The answer holds, after each key, the count of the records, the message
        row and the top of the form.
        """
        ret = []
        for time, name in keys:
            await press_at(pilot, t.start + time, name)
            await unchanged(pilot)
            texts = [
                shown(pilot.app, each) if pilot.app.screen.query(each) else ''
                for each in ('#message', '#banner')
            ]
            ret.append((len(written(t.source)), texts[0].strip(), texts[1]))
        return ret

    async def test_type(t) -> None:
        no_burst(t)
        for form, (steps, _, _) in LINES.items():
            with t.subTest(form):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*steps)
                    await unchanged(pilot)
                    before = (app.focused, typed(app))
                    ret = []
                    for key in (':', 'a', ' ', 'backspace', 'b', 'escape'):
                        await pilot.press(key)
                        ret.append(command(app))
                    after = (app.focused, typed(app))

                t.assertEqual(ret, [HINT, ':a', ':a', ':a', ':ab', ''])
                t.assertEqual(after, before)

    async def test_other_texts(t) -> None:
        no_burst(t)
        for text in (*NO_COMMANDS, *LATER):
            line = f"Unknown command ':{text}'. {SEE}"
            for steps in (EDIT, (*CLOSE, 'right', 'right')):
                with t.subTest(text, steps=steps):
                    app = todo_app(t, t.source)

                    async with app.run_test(size=(80, 24)) as pilot:
                        await pilot.press(*steps, *keys_of(f':{text}\n'))
                        await unchanged(pilot)
                        ret = state(app)
                        # The form has no change, so this key leaves it.
                        await pilot.press('q')
                        after = state(app)

                    t.assertEqual(ret, State(None, FORM, '', line))
                    t.assertEqual(after, State(None, TASK_PAGE, '', ''))
                    t.assertEqual(written(t.source), [])

    async def test_no_key_acts(t) -> None:
        no_burst(t)
        letters = 'lhujkeidxgGDy?'
        moves = ('left', 'right', 'up', 'down', 'tab', 'shift+tab')
        others = ('ctrl+r', *moves, 'pagedown', 'home', 'end', 'space')
        for form, (steps, change, _) in LINES.items():
            with t.subTest(form):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*steps)
                    first = typed(app)
                    await pilot.press(*change)
                    await unchanged(pilot)
                    before = (pages(app), focused(app), typed(app))
                    await pilot.press(':', *letters, *others, 'x')
                    await unchanged(pilot)
                    line = command(app)
                    during = (pages(app), focused(app), typed(app))
                    await pilot.press('enter')
                    await unchanged(pilot)
                    after = (pages(app), focused(app), typed(app))
                    is_edited = in_field(app)
                    # A command is no edit, so this takes the change back.
                    await pilot.press('u')
                    last = typed(app)

                t.assertEqual(line, f':{letters} x')
                t.assertEqual((during, after), (before, before))
                t.assertIs(is_edited, False)
                t.assertEqual(last, first)
                t.assertEqual(written(t.source), [])

    async def test_queue(t) -> None:
        # Each key arrives before the program handles the first one.
        asks = f':q  {AGAIN}'
        for label, focus, text, expected in (
            ('a text', True, ':qe x', (FORM, ':qe x')),
            ('a text, no focus', False, ':qe x', (FORM, ':qe x')),
            ('a move before it, no focus', False, 'j:qe x', (FORM, ':qe x')),
            ('a command', True, ':q\n', (FORM, asks)),
            ('a command, no focus', False, ':q\n', (FORM, asks)),
        ):
            for steps in (EDIT, CLOSE):
                with t.subTest(label, steps=steps):
                    app = todo_app(t, t.source)

                    async with app.run_test(size=(80, 24)) as pilot:
                        await pilot.press(*steps)
                        await unchanged(pilot)
                        if not focus:
                            app.screen.set_focus(None)
                        for n, key in enumerate(keys_of(text)):
                            app.post_message(key_at(t.start + n / 1024, key))
                        await unchanged(pilot)
                        ret = (pages(app), command(app))

                    t.assertEqual(ret, expected)
                    t.assertEqual(written(t.source), [])

    async def test_field(t) -> None:
        no_burst(t)
        for label, steps, place, expected in (
            ('a new title', FIELDS['a new task'], 0, ':q'),
            ('a title', (*EDIT, 'i'), 0, 'A task:q'),
            ('a description', DESCRIPTIONS['a new description'], -1, ':q'),
            ('a note', FIELDS['a note'], 0, ':q'),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*steps, *':q')
                    ret = (typed(app)[place], command(app))

                t.assertEqual(ret, (expected, ''))

    async def test_save_after_text(t) -> None:
        # The letters of a command that does not run do nothing.
        erased = (*':z', 'backspace', 'backspace')
        for label, keys, pause, expected in (
            ('an enter', (*':z', 'enter'), 0.15625, 0),
            ('an enter without a text', (':', 'enter'), 0.15625, 0),
            ('an enter, and a pause', (*':z', 'enter'), 2.125, 1),
            ('an escape', (*':z', 'escape'), 0.15625, 0),
            ('an escape without a text', (':', 'escape'), 0.15625, 1),
            ('an escape, and a pause', (*':z', 'escape'), 2.125, 1),
            ('a click', (*':z', 'click'), 0.15625, 0),
            ('a click without a text', (':', 'click'), 0.15625, 1),
            ('a backspace on the emptied line', erased, 0.15625, 0),
            ('an open line', (*':z',), 0.15625, 0),
            ('an open line without a text', (':',), 0.15625, 0),
            ('an open line, and a pause', (*':z',), 2.125, 1),
        ):
            with t.subTest(label):
                t.source = close_source(t)
                app = todo_app(t, t.source)
                names = [each.replace(':', 'colon') for each in keys]
                times = [1 + n / 8 for n in range(len(names))]
                end = times[-1] + pause

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j')
                    await t.press(pilot, (0, 'd'), *zip(times, names))
                    ((count, line, _),) = await t.press(pilot, (end, 'ctrl+s'))
                    ret = (count, line, command(app))
                    if not expected:
                        await t.press(pilot, (end + 0.25, 'ctrl+s'))
                    last = len(written(t.source))

                message = '' if expected else ASKS
                t.assertEqual(ret, (expected, message, ''))
                t.assertEqual(last, 1)

    async def test_save(t) -> None:
        # A save of these forms closes no task, so it does not ask.
        for label, change, expected in (
            ('a changed form', TEXT, (TASK_PAGE, 1)),
            ('an unchanged form', (), (FORM, 0)),
        ):
            with t.subTest(label):
                t.source = source_dir(t)
                write(t.source, 'a-list', TASK, *THREE)
                app = todo_app(t, t.source)
                keys = (*change, ':', 'h', 'i')

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*EDIT)
                    await t.press(
                        pilot, *((n / 8, key) for n, key in enumerate(keys))
                    )
                    await t.press(pilot, (len(keys) / 8, 'ctrl+s'))
                    ret = state(app)
                    count = len(written(t.source))

                message = NO_CHANGE if label == 'an unchanged form' else ''
                t.assertEqual((ret.pages, count), expected)
                t.assertEqual((ret.command, ret.message), ('', message))

    async def test_last_subtask(t) -> None:
        # Only a held-back save takes the question off the form.
        asked, held = (0, '', QUESTION), (0, ASKS, '')
        done = (2, '', "'Two' is completed, and with it 'A task'")
        opened = ((1, 'colon'), (1.125, 'h'))
        for label, keys, expected in (
            (
                'an escape, then a save',
                (*opened, (1.25, 'escape'), (1.5, 'ctrl+s')),
                [asked, asked, asked, held],
            ),
            (
                'an unknown command, then a save after a pause',
                (
                    *opened,
                    (1.25, 'h'),
                    (1.375, 'backspace'),
                    (1.5, 'z'),
                    (1.625, 'enter'),
                    (3.75, 'ctrl+s'),
                ),
                [
                    *[asked] * 5,
                    (0, f"Unknown command ':hz'. {SEE}", QUESTION),
                    done,
                ],
            ),
            (
                'an unknown command, then saves',
                (
                    (1, 'colon'),
                    (1.125, 'z'),
                    (1.25, 'enter'),
                    (1.5, 'ctrl+s'),
                    (1.75, 'ctrl+s'),
                    (3, 'ctrl+s'),
                ),
                [
                    asked,
                    asked,
                    (0, f"Unknown command ':z'. {SEE}", QUESTION),
                    held,
                    asked,
                    done,
                ],
            ),
            (
                'an open line, then saves',
                (*opened, (1.25, 'ctrl+s'), (1.5, 'ctrl+s'), (3, 'ctrl+s')),
                [asked, asked, held, asked, done],
            ),
            (
                'an open line, then a save after a pause',
                (*opened, (3.25, 'ctrl+s')),
                [asked, asked, done],
            ),
        ):
            with t.subTest(label):
                t.source = source_dir(t)
                write(t.source, 'a-list', TASK, CLOSED, TWO)
                app = todo_app(t, t.source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await pilot.press('j', 'enter')
                    first = await t.press(pilot, (0, 'D'), (0.25, 'ctrl+s'))
                    ret = await t.press(pilot, *keys)

                t.assertEqual(first[-1], asked)
                t.assertEqual(ret, expected)

    async def test_question(t) -> None:
        # No key of a command answers the question of the second escape.
        no_burst(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*EDIT, 'i', 'x')
            keys = ((0, 'escape'), (1.25, 'escape'), (2.5, 'colon'))
            await t.press(pilot, *keys, (3.75, 'escape'), (5, 'escape'))
            ret = pages(app)

        t.assertEqual(ret, FORM)

    async def test_held_key(t) -> None:
        for label, steps, keys, message in (
            ('enter', EDIT, ':foo\n', f"Unknown command ':foo'. {SEE}"),
            ('enter', CLOSE, ':foo\n', f"Unknown command ':foo'. {SEE}"),
            ('enter', EDIT, ':\n', ''),
            ('escape', EDIT, ':foo\x1b', None),
        ):
            with t.subTest(label, keys=keys, steps=steps):
                app = todo_app(t, t.source)
                names = [
                    'escape' if each == '\x1b' else each
                    for each in keys_of(keys)
                ]
                times = [n / 8 for n in range(len(names))]
                repeats = [times[-1] + 0.5 + n / 32 for n in range(8)]

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*steps)
                    await t.press(pilot, *zip(times, names))
                    await t.press(pilot, *((each, label) for each in repeats))
                    ret, is_edited = state(app), in_field(app)

                t.assertEqual((ret.pages, is_edited), (FORM, False))
                t.assertEqual(ret.command, '')
                if message is not None:
                    t.assertEqual(ret.message, message)
                t.assertEqual(written(t.source), [])

    async def test_space_after_command(t) -> None:
        quick_tick(t)
        for pause in (1, 3):
            with t.subTest(pause=pause):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*EDIT)
                    keys = ((0, 'colon'), (0.125, 'x'), (0.25, 'enter'))
                    await t.press(pilot, *keys)
                    stands = pages(app)
                    await t.press(pilot, (0.25 + pause, 'space'))

                t.assertEqual(stands, TASK_PAGE)
                t.assertEqual(written(t.source), [])

    async def test_save_after_leave(t) -> None:
        # The next form asks too, as after a command on a page.
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*EDIT)
            keys = ((0, 'colon'), (0.125, 'x'), (0.25, 'enter'), (0.375, 'd'))
            await t.press(pilot, *keys)
            ret = await t.press(pilot, (0.625, 'ctrl+s'))

        t.assertEqual(ret, [(0, ASKS, '')])

    async def test_paste(t) -> None:
        no_burst(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*CLOSE, *':q')
            before = typed(app)
            app.post_message(Paste('\n:q\nd'))
            now = monotonic()
            await unchanged(pilot)
            ret, after = state(app), typed(app)
            await press_at(pilot, now + 0.5, 'ctrl+s')
            await unchanged(pilot)
            save = state(app)

        t.assertEqual(ret, State(None, FORM, '', PASTED))
        t.assertEqual(after, before)
        t.assertEqual(save, State(None, FORM, '', ASKS))
        t.assertEqual(written(t.source), [])

        with t.subTest('no focus'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*CLOSE, *':q')
                app.screen.set_focus(None)
                app.post_message(Paste('\n:q\nd'))
                await unchanged(pilot)
                ret, after = state(app), typed(app)

            t.assertEqual(ret, State(None, FORM, '', PASTED))
            t.assertEqual(after, before)

    async def test_click(t) -> None:
        show_entries(t, 'save')
        # The first click closes the command line, and the second one acts.
        no_burst(t)
        no_quiet_time(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*EDIT, *':x')
            opened = command(app)
            field = app.screen.query('FormField')[1]
            places = []
            for _ in range(2):
                await pilot.click(field)
                await unchanged(pilot)
                places.append((focused(app), in_field(app), command(app)))
        t.assertEqual(opened, ':x')
        t.assertEqual(places, [(0, False, ''), (1, True, '')])

        with t.subTest('the save key of the footer'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*CLOSE, *':q')
                before = typed(app)
                x, y = footer_key(app, 'ctrl+s').region.offset
                # The program handles the letter after the click arrives.
                app.post_message(key_at(monotonic(), 'l'))
                for event in (MouseDown, MouseUp):
                    app.post_message(
                        event(None, x, y, 0, 0, 1, False, False, False)
                    )
                await unchanged(pilot)
                ret, after = state(app), typed(app)

            t.assertEqual(ret, State(None, FORM, '', ''))
            t.assertEqual(after, before)
            t.assertEqual(written(t.source), [])

    async def test_write(t) -> None:
        # A form takes no key in its write, so no command goes on below it.
        no_burst(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*EDIT, *TEXT)
            with SourceLock(t.source):
                await pilot.press('ctrl+s', *':h')
                during = (pages(app), command(app))
            await unchanged(pilot)
            ret = (pages(app), command(app), len(written(t.source)))

        t.assertEqual(during, (FORM, ''))
        t.assertEqual(ret, (TASK_PAGE, '', 1))

    async def test_quit_key(t) -> None:
        no_burst(t)
        for label, change, expected in (
            # The quit is a command that did not run, so this key only asks.
            ('changed, after a quit', (*TEXT, *':qa', 'enter'), ASKS_TO_QUIT),
            ('unchanged', (), (0, '', '')),
            ('changed', TEXT, ASKS_TO_QUIT),
        ):
            with t.subTest(label):
                ret = await t.after(*EDIT, *change, *':q', 'ctrl+q')
                t.assertEqual((ret.code, ret.command, ret.message), expected)

    async def test_quit_all(t) -> None:
        no_burst(t)
        for form, (steps, change, below) in LINES.items():
            unchanged_form = (*steps, *STAYS_OPEN.get(form, ()))
            for text in (':q', ':qa'):
                with t.subTest(form, label='unchanged', text=text):
                    ret = await t.after(*unchanged_form, *text, 'enter')
                    key = await t.after(*unchanged_form, 'ctrl+q')

                    t.assertEqual(ret.code, 0)
                    t.assertEqual(ret, key)

                # A second command is no answer.
                for count in (1, 2):
                    with t.subTest(form, text=text, count=count):
                        commands = [*text, 'enter'] * count
                        ret = await t.after(*steps, *change, *commands)

                        stays = State(None, [*below, 'form'], '', '')
                        expected = stays._replace(message=QUIT_REFUSED)
                        t.assertEqual(ret, expected)
        t.assertEqual(written(t.source), [])

    async def test_quit_all_twice(t) -> None:
        # Each key of a text for another window arrives before the program
        # handles the first one.
        unknown = f"Unknown command ':q:q'. {SEE}"
        for gap, line in (
            (1 / 1024, unknown),
            (0.0625, QUIT_REFUSED),
            (0.125, QUIT_REFUSED),
            (1.0, QUIT_REFUSED),
        ):
            for steps in (EDIT, CLOSE):
                with t.subTest(gap=gap, steps=steps):
                    app = todo_app(t, t.source)

                    async with app.run_test(size=(80, 24)) as pilot:
                        await pilot.press(*steps)
                        await fill(pilot, 'Another title', '2026-09-01')
                        before = typed(app)
                        for n, key in enumerate(keys_of(':q\n:q\n')):
                            app.post_message(key_at(t.start + n * gap, key))
                        await unchanged(pilot)
                        ret, after = state(app), typed(app)

                    t.assertEqual(ret, State(None, FORM, '', line))
                    t.assertEqual(after, before)
        t.assertEqual(written(t.source), [])

    async def test_key_after_quit(t) -> None:
        # Each key arrives before the program handles the first one.
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            # The task stays open, so the form has no change yet.
            await pilot.press(*CLOSE, 'right', 'right')
            # The second save ends the wait of the first one.
            saves = ['ctrl+s'] * 2
            for n, key in enumerate([*keys_of(':qa\nh'), *saves]):
                app.post_message(key_at(t.start + 2 * n, key))
            await unchanged(pilot)

        t.assertEqual(app.return_code, 0)
        t.assertEqual(written(t.source), [])

    async def test_key_after_quit_key(t) -> None:
        # Each key arrives before the program handles the first one.
        for label, keys in (
            ('a save', ('ctrl+q', 'ctrl+q', 'l', 'ctrl+s', 'ctrl+s')),
            ('a key that goes back', ('ctrl+q', 'ctrl+q', 'escape')),
        ):
            with t.subTest(label):
                t.source = source_dir(t)
                write(t.source, 'a-list', TASK, *THREE)
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*CLOSE)
                    for n, key in enumerate(keys):
                        app.post_message(key_at(t.start + 2 * n, key))
                    await unchanged(pilot)

                t.assertEqual(app.return_code, 0)
                t.assertEqual(written(t.source), [])

    async def test_quit_all_time(t) -> None:
        # The gap before each key, the `:` included.
        asks, short = f':qa  {AGAIN}', f':q  {AGAIN}'
        for label, text, gaps, code, line in (
            ('one letter apart', ':qa', (0, 0.0625, 0.01, 0.0625), 0, ''),
            ('no letter apart', ':qa', (0, 0.001, 0.001, 0.08), None, asks),
            ('an enter at once', ':qa', (0, 1, 1, 0.01), None, asks),
            ('a second enter', ':qa', (0, 0.001, 0.001, 0.08, 0.2), 0, ''),
            ('two enters at once', ':qa', (0, 1, 1, 0.01, 0.01), None, asks),
            ('the short name, apart', ':q', (0, 0.0625, 0.0625), 0, ''),
            ('the short name at once', ':q', (0, 0.001, 0.08), None, short),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)
                time = after_real_keys()

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*EDIT)
                    for gap, key in zip(gaps, keys_of(f'{text}\n\n')):
                        time += gap
                        await press_at(pilot, time, key)
                    await unchanged(pilot)
                    ret = state(app)

                t.assertEqual((ret.code, ret.command), (code, line))

        with t.subTest('no letter apart, after another command'):
            app = todo_app(t, t.source)
            time = after_real_keys()
            pauses = (0, 1, 1, 1, 0.001, 0.001, 0.08)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*EDIT)
                for pause, key in zip(pauses, keys_of(':z\n:qa\n')):
                    time += pause
                    await press_at(pilot, time, key)
                await unchanged(pilot)
                ret = state(app)

            t.assertEqual((ret.code, ret.command), (None, asks))

    async def test_paste_without_marks(t) -> None:
        # The rest of the text goes on in the command line.
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*CLOSE)
            before = typed(app)
            for n, key in enumerate(keys_of(':qa\nl x')):
                app.post_message(key_at(t.start + n / 1024, key))
            await unchanged(pilot)
            ret, after = state(app), typed(app)

        t.assertEqual((ret.pages, ret.command), (FORM, ':qal x'))
        t.assertEqual(after, before)
        t.assertEqual(written(t.source), [])
