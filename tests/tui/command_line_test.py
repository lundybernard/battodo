"""End-to-end tests of the command line of a page: `:`, then a command.

A test of a time gives each key a time of its own, so it does not wait.
"""

from typing import NamedTuple
from unittest import IsolatedAsyncioTestCase

from textual.pilot import Pilot

from battodo.tui.app import TodoApp
from tests.pinned_keys import PINNED, pin_keys, quick_tick
from tests.sources import source_dir, write

from .apps import painted, table_app, todo_app
from .closes import (
    after_real_keys,
    close_source,
    key_at,
    keys_of,
    unchanged,
    written,
)
from .form_fields import no_burst, typed
from .go_up_test import pages
from .message_line_test import content, cut
from .outline_test import TASK, THREE
from .stray_save_test import ASKS
from .tick_test import press_at

HOME, TASK_PAGE = ['HomeScreen'], ['HomeScreen', 'TaskScreen']
# The keys that open each page.
STEPS = {
    'home': (),
    'list': ('enter',),
    'task': ('j', 'enter'),
    'history': ('j', 'enter', 'i'),
    'help': ('j', 'enter', '?'),
}
HINT = (
    ':  Commands: :q goes up, :qa quits, :h shows the help. escape closes the'
    ' line.'
)
QUIT = 'Press ctrl+q to quit, or type :qa.'


class State(NamedTuple):
    """What stands after some keys: the exit code, the pages, the last row.

    `command` is empty while the command line is closed.
    """

    code: int | None
    pages: list[str]
    command: str
    message: str


class CommandLineTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.command_line.CommandLine."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE, '- [ ] Another task')
        t.start = after_real_keys()

    async def test_type(t) -> None:
        for page, steps in STEPS.items():
            with t.subTest(page):
                app = todo_app(t, t.source)
                keys = (':', 'a', ' ', 'b', *['backspace'] * 4)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*steps)
                    await unchanged(pilot)
                    before = (app.focused, content(app)[0])
                    ret = []
                    for key in keys:
                        await pilot.press(key)
                        ret.append(command(app))
                    after = (app.focused, content(app)[0])

                t.assertEqual(
                    ret, [HINT, ':a', ':a', ':a b', ':a', ':a', HINT, '']
                )
                t.assertEqual(after, before)

    async def test_close(t) -> None:
        for label, keys in (
            ('escape', [':', 'escape']),
            ('escape after a command', [*':q', 'escape']),
            ('enter without a command', [':', 'enter']),
        ):
            with t.subTest(label):
                ret = await t.after(*STEPS['task'], *keys)
                t.assertEqual(ret, State(None, TASK_PAGE, '', ''))

    async def after(t, *keys: str) -> State:
        """What stands after `keys`."""
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*keys)
            await unchanged(pilot)
            return state(app)

    async def test_go_up(t) -> None:
        for page, below, message in (
            ('home', HOME, QUIT),
            ('list', HOME, ''),
            ('task', HOME, ''),
            ('history', TASK_PAGE, ''),
            ('help', TASK_PAGE, ''),
        ):
            with t.subTest(page):
                steps = STEPS[page]
                ret = await t.after(*steps, *':q', 'enter')
                key = await t.after(*steps, 'q')

                t.assertEqual(ret, State(None, below, '', message))
                t.assertEqual(ret, key)

    async def test_help(t) -> None:
        line = 'This page is the help. :q goes back.'
        for name in ('h', 'help'):
            for page, steps in STEPS.items():
                with t.subTest(page, name=name):
                    below = steps[:-1] if page == 'help' else steps
                    message = line if page == 'help' else ''
                    ret = await t.after(*steps, ':', *name, 'enter')
                    key = await t.after(*below, '?')

                    t.assertEqual(ret, key._replace(message=message))
                    t.assertEqual(ret.pages[-1], 'HelpScreen')

    async def test_unknown(t) -> None:
        # The name of an action or of a row is no command.
        texts = 'foo|qfoo|Q| q|3|[b]{x}|{quit}|app.quit|dismiss|go_up|help_x'
        # These commands do not exist yet.
        later = 'w|x|wq|wq!|x!'
        for text in f'{texts}|{later}'.split('|'):
            with t.subTest(text):
                keys = keys_of(f':{text}\n')
                ret = await t.after(*STEPS['task'], *keys)

                line = f"Unknown command ':{text}'. {SEE}"
                t.assertEqual(ret, State(None, TASK_PAGE, '', line))

        with t.subTest('a long text loses its middle'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(120, 24)) as pilot:
                await pilot.press(':', *'x' * 70, 'enter')
                message = painted(app, '#message').strip()

            name = f'{":" + "x" * 29}…{"x" * 30}'
            t.assertEqual(message, f"Unknown command '{name}'. {SEE}")

        for page in ('home', 'task'):
            with t.subTest('the next key takes the line away', page=page):
                ret = await t.after(*STEPS[page], *':foo', 'enter', 'j')
                t.assertEqual(ret.message, '')

    async def test_no_key_acts(t) -> None:
        letters = 'dxDeanioErNIJjGK?hly'
        others = ('down', 'left', 'tab', 'pagedown', 'end', 'ctrl+s', 'f5')
        for page in ('home', 'list', 'task', 'help'):
            with t.subTest(page):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*STEPS[page])
                    await unchanged(pilot)
                    before = (pages(app), content(app)[0])
                    await pilot.press(':', *letters, *others, 'space', 'x')
                    await unchanged(pilot)
                    line = command(app)
                    during = (pages(app), content(app)[0])
                    # On a line, this key opens a page.
                    await pilot.press('enter')
                    await unchanged(pilot)
                    after = (pages(app), content(app)[0])

                t.assertEqual(line, f':{letters} x')
                t.assertEqual((during, after), (before, before))
                t.assertEqual(written(t.source), [])

    async def test_queue(t) -> None:
        # Each key arrives before the program handles the first one.
        form = [*TASK_PAGE, 'FormScreen']
        for label, page, focus, text, expected in (
            ('a text', 'task', True, ':qd x', (TASK_PAGE, ':qd x')),
            ('a text, no focus', 'task', False, ':qd x', (TASK_PAGE, ':qd x')),
            ('the next key', 'help', True, ':q\nd', (form, '')),
            ('the next key, no focus', 'help', False, ':q\nd', (form, '')),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*STEPS[page])
                    if not focus:
                        app.screen.set_focus(None)
                    t.post(app, text)
                    await unchanged(pilot)
                    ret = (pages(app), command(app))

                t.assertEqual(ret, expected)

    def post(t, app: TodoApp, text: str) -> None:
        """Put the key of each character in the queue, at one go."""
        for n, key in enumerate(keys_of(text)):
            app.post_message(key_at(t.start + n / 1024, key))

    async def test_page_opens(t) -> None:
        # The `:` arrives before the form of the first key stands.
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*STEPS['task'])
            t.post(app, 'd:')
            await unchanged(pilot)
            opened = pages(app)
            await pilot.press('q')
            await unchanged(pilot)
            ret = state(app)

        t.assertEqual(opened, [*TASK_PAGE, 'FormScreen'])
        t.assertEqual(ret, State(None, TASK_PAGE, '', ''))

    async def test_space_after_command(t) -> None:
        quick_tick(t)
        for label, page, text, pause in (
            ('up from a history, 1 second', 'history', ':q\n', 1),
            ('up from a history, 3 seconds', 'history', ':q\n', 3),
            ('an unknown command, 1 second', 'task', ':jk\n', 1),
            ('an unknown command, 3 seconds', 'task', ':jk\n', 3),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', TASK, *THREE)
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*STEPS[page])
                    end = await t.press(pilot, 0, *keys_of(text))
                    stands = pages(app)
                    await t.press(pilot, end + pause, 'space')
                    ret = len(written(source))

                t.assertEqual((stands, ret), (TASK_PAGE, 0))

    async def test_held_enter(t) -> None:
        quick_tick(t)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*STEPS['history'])
            await t.press(pilot, 0, *':q', *['enter'] * 8)
            ret = state(app)

        t.assertEqual(ret, State(None, TASK_PAGE, '', ''))
        t.assertEqual(written(t.source), [])

    async def press(t, pilot: Pilot[None], first: float, *keys: str) -> float:
        """Press `keys` from the time `first` on, and return the last time."""
        times = [first + n / 8 for n in range(len(keys))]
        for time, key in zip(times, keys):
            await press_at(pilot, t.start + time, key.replace(':', 'colon'))
            await unchanged(pilot)
        return times[-1]

    async def test_save_after_command(t) -> None:
        # A text for another window can start with a `:` and hold an Enter. So
        # an Enter that ends a command counts as a letter that did nothing.
        for label, keys, pause, expected in (
            ('escape closes the line', (*':hi', 'escape', 'd'), 0.125, 1),
            ('enter closes the line', (*':hi', 'enter', 'd'), 0.125, 0),
            ('the form of a space', (*':hi', 'enter', 'space'), 0.125, 0),
            ('enter without a text', (':', 'enter', 'd'), 0.125, 0),
            ('enter, and a pause', (*':hi', 'enter', 'd'), 2.125, 1),
        ):
            with t.subTest(label):
                source = close_source(t)
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j')
                    *text, opens = keys
                    end = await t.press(pilot, 0, *text)
                    end = await t.press(pilot, end + pause, opens)
                    await t.press(pilot, end + 0.15625, 'ctrl+s')
                    ret = (len(written(source)), painted(app, '#message'))
                    if not expected:
                        await t.press(pilot, end + 0.5, 'ctrl+s')
                    count = len(written(source))

                message = '' if expected else ASKS
                t.assertEqual((ret[0], ret[1].strip()), (expected, message))
                t.assertEqual(count, 1)

    async def test_quit(t) -> None:
        ret = await t.after(*STEPS['task'], *':q', 'ctrl+q')
        t.assertEqual(ret.code, 0)

    async def test_quit_letter(t) -> None:
        pin_keys(t, {**PINNED, 'quit': ('f10', 'q')})
        app = table_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*':q')
            ret = (app.return_code, command(app))

        t.assertEqual(ret, (None, ':q'))

    async def test_narrow_screen(t) -> None:
        for label, text, expected in (
            ('the hint', '', cut(HINT, 20)),
            ('the end of a text', 'abcdefghijklmnopqrstuvwxyz', END),
            ('a text in brackets', '[b]x', ':[b]x'),
            ('characters of two cells', 'a' + '漢' * 9, f':{"漢" * 8}'),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(20, 10)) as pilot:
                    await pilot.press(':', *text)
                    ret = command(app)

                t.assertEqual(ret, expected)

    async def test_no_command_line(t) -> None:
        with t.subTest('a field takes the text'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press('o', *':q')
                ret = (typed(app)[0], command(app))

            t.assertEqual(ret, (':q', ''))

        with t.subTest('a question takes the next key'):
            no_burst(t)
            ticked = THREE[0].replace('[ ]', '[x]')
            write(t.source, 'a-list', TASK, ticked)
            steps = (*STEPS['task'], 'space')
            opened = await t.after(*steps, ':')
            closed = await t.after(*steps, *':q')

            pages = [*TASK_PAGE, 'QuestionScreen']
            t.assertEqual(opened, State(None, pages, '', ''))
            t.assertEqual(closed.pages, TASK_PAGE)


SEE = 'Press : to see the commands.'
# The end of the alphabet that a row of 20 columns has room for.
END = ':klmnopqrstuvwxyz'


def state(app: TodoApp) -> State:
    """What stands on the screen."""
    message = painted(app, '#message') if app.is_running else ''
    line = command(app) if app.is_running else ''
    return State(app.return_code, pages(app), line, message.strip())


def command(app: TodoApp) -> str:
    """The open command line as the screen shows it, or an empty text."""
    is_open = any(each.display for each in app.screen.query('#command'))
    return painted(app, '#command').strip() if is_open else ''
