"""End-to-end tests of the scroll of a form to the cursor of its box."""

from functools import partial
from unittest import IsolatedAsyncioTestCase

from textual.app import App, ComposeResult
from textual.containers import VerticalScroll
from textual.events import Paste
from textual.pilot import Pilot
from textual.widgets import Static, TextArea

from battodo.tui.form_box import FormBox
from tests.sources import source_dir, write

from .apps import footer, painted, todo_app, use_wait
from .closes import no_quiet_time, unchanged
from .form_box_test import opened
from .form_fields import edit, fill, focused, forms, no_burst, rest, send
from .quiet import quiet

TASK = '- [ ] A task [ID:ab12cd]'
LONG = '\n'.join(f'Line {n}' for n in range(30))
# The keys to each form, and a size at which its box grows below the view.
FORMS = (
    ('a new task', 'o', (40, 12)),
    ('a new subtask', 'j enter o', (40, 12)),
    ('an edit of a task', 'j enter e', (80, 15)),
    ('an edit of a subtask', 'j enter E', (40, 10)),
)


class BoxViewTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.form_box.FormScroll and FormBox."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, '  - [ ] A step [ID:st01ab]')
        no_quiet_time(t)
        no_burst(t)

    async def test_typed_lines(t) -> None:
        for label, keys, size in FORMS:
            with t.subTest(label):
                app = todo_app(t, t.source)
                ret = []

                async with app.run_test(size=size) as pilot:
                    await pilot.press(*keys.split(), 'shift+tab')
                    if label.startswith('an edit'):
                        await edit(pilot)
                    for letter in 'abcdefgh':
                        await pilot.press(letter)
                        typed_line = line_at_cursor(app)
                        await pilot.press('enter')
                        ret.append((typed_line, line_at_cursor(app)))

                t.assertEqual(ret, [(letter, '') for letter in 'abcdefgh'])

    async def test_moves(t) -> None:
        for label, keys, size in FORMS:
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=size) as pilot:
                    await pilot.press(*keys.split(), 'shift+tab')
                    if label.startswith('an edit'):
                        await edit(pilot)
                    ret = [await pasted(pilot, LONG)]
                    for moves in (
                        ['pageup'] * 10,
                        ['pagedown'] * 10,
                        ['up'] * 5,
                        ['down'] * 4,
                        ['home'],
                        ['end'],
                        ['tab', 'shift+tab'],
                    ):
                        await pilot.press(*moves)
                        ret.append(line_at_cursor(app))
                    ret.append(await pasted(pilot, '\nx\ny'))
                    await pilot.press('ctrl+z')
                    ret.append(line_at_cursor(app))

                ends = ['Line 29', 'Line 0', 'Line 29']
                near = ['Line 24', 'Line 28', 'Line 28', 'Line 28']
                t.assertEqual(ret, [*ends, *near, 'Line 28', 'y', 'Line 28'])

    async def test_scroll_stays(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 16)) as pilot:
            await opened(pilot, '')
            await pasted(pilot, LONG)
            ret = [form_scroll(app)]
            for key in ('x', *['left'] * 2, 'up', 'enter', 'down', 'delete'):
                await pilot.press(key)
                ret.append(form_scroll(app))
            await pilot.press(*['pageup'] * 10)
            ret.append(form_scroll(app))
            await pilot.click(FormBox, offset=(2, 1))
            ret.append(form_scroll(app))
            line = line_at_cursor(app)

        # The paste scrolls the form by one line, and no key moves it again.
        t.assertEqual(ret, [1] * 10)
        t.assertEqual(line, 'Line 1')

    async def test_scroll_by_the_user(t) -> None:
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=(40, 10)) as pilot:
            await opened(pilot, 'ab')
            # None of these keys moves the cursor.
            for key in ('left', 'home', 'delete'):
                app.screen.query_one('FormScroll').scroll_end(animate=False)
                await unchanged(pilot)
                before = line_at_cursor(app)
                await pilot.press(key)
                ret.append((before, line_at_cursor(app)))

        t.assertEqual(ret, [(None, 'ab'), (None, 'ab'), (None, 'b')])

    async def test_box_higher_than_form(t) -> None:
        for level in ('none', 'full'):
            with t.subTest(animation=level):
                source = source_dir(t)
                write(source, 'a-list', TASK)
                app = todo_app(t, source)
                app.animation_level = level

                async with app.run_test(size=(40, 11)) as pilot:
                    box = await opened(pilot, 'a\n\nb\nc\nd\ne', 'A title')
                    # The notes on this change leave little room to the form.
                    write(source, 'a-list', TASK.replace('[ID', '[P:4] [ID'))
                    await send(pilot, 'ctrl+s')
                    # The refusal went to the line of the box.
                    box.focus()
                    await pilot.press(*['down'] * 5)
                    view = app.screen.query_one('FormScroll')
                    heights = (view.size.height, box.size.height)
                    ret = [line_at_cursor(app)]
                    await pilot.press('tab', 'shift+tab')
                    ret.append(line_at_cursor(app))
                    await pilot.press('tab')
                    # A click in the description does this.
                    box.focus()
                    await unchanged(pilot)
                    ret.append(line_at_cursor(app))
                    await pilot.press('pageup', 'pageup')
                    ret.append(line_at_cursor(app))

                t.assertEqual(heights, (3, 4))
                t.assertEqual(ret, ['e', 'e', 'e', 'a'])

    async def test_smaller_form(t) -> None:
        app = todo_app(t, t.source)
        app.animation_level = 'full'
        places: list[float] = []

        async with app.run_test(size=(40, 13)) as pilot:
            await pilot.press('o', 'shift+tab')
            await pasted(pilot, 'a\nb\nc')
            box = app.screen.query_one(FormBox)
            heights = [box.size.height]
            # Textual takes no builtin as a watcher.
            app.screen.watch(
                app.screen.query_one('FormScroll'),
                'scroll_y',
                lambda y: places.append(y),
                init=False,
            )
            await pilot.resize_terminal(40, 12)
            await unchanged(pilot)
            heights.append(box.size.height)
            ret = line_at_cursor(app)

        t.assertEqual((heights, ret), ([3, 3], 'c'))
        # A slow scroll passes other places on its way.
        t.assertEqual(places, [1])

    async def test_smaller_form_on_line(t) -> None:
        # The focus stands on the line of the box, so the box does not scroll
        # the form.
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 25)) as pilot:
            await opened(pilot, 'One\nTwo\nThree')
            await pilot.press('down', 'down')
            await rest(pilot)
            await pilot.resize_terminal(40, 8)
            await unchanged(pilot)
            ret = line_at_cursor(app)

        t.assertEqual(ret, 'Three')

    async def test__show_cursor(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 16)) as pilot:
            box = await opened(pilot, '')
            await pasted(pilot, 'a\nb\nc\nd\ne\nf')
            app.screen.query_one('FormScroll').scroll_home(animate=False)
            await unchanged(pilot)
            ret = [form_scroll(app)]
            # A scroll that waits could move the field of the next focus.
            box._show_cursor()
            ret.append(form_scroll(app))
            await app.pop_screen()
            # A call that waits for a layout can come after the form is gone.
            box._show_cursor()
            count = forms(app)

        t.assertEqual((ret, count), ([0, 1], 0))

    async def test_other_parts(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 15)) as pilot:
            await opened(pilot, '')
            await pasted(pilot, LONG)
            await rest(pilot)
            await pilot.press('escape')
            line = line_at_cursor(app)
            screen = painted(app, 'FormScroll')
            banner = painted(app, '#message').strip()
            keys = await footer(pilot)

        t.assertEqual(line, 'Line 29')
        # The writer stands below the box, and leaves the view.
        t.assertNotIn('Writer', screen)
        hint = 'press escape again to drop what you typed'
        t.assertEqual(
            (banner, keys), (hint, ['⏎ Edit', '^s Save', 'esc Back'])
        )

    async def test_other_fields(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 11)) as pilot:
            await pilot.press('j', 'enter', 'e')
            await fill(pilot, 'A task', *[''] * 5, LONG)
            await edit(pilot)
            # The cursor of the box moves while another field has the focus.
            app.screen.query_one(FormBox).move_cursor((29, 0))
            await unchanged(pilot)
            ret = [(focused(app), form_scroll(app))]
            for key in (*['tab'] * 7, 'shift+tab', 'shift+tab'):
                await pilot.press(key)
                ret.append((focused(app), form_scroll(app)))

        t.assertEqual(ret[:6], [(field, 0) for field in range(6)])
        t.assertEqual(ret[6:], [(6, 7), (0, 0), (6, 7), (5, 7)])


class TerminalCursorTests(IsolatedAsyncioTestCase):
    """End-to-end tests of the terminal cursor after the form scrolls."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK)
        no_quiet_time(t)
        no_burst(t)

    async def test_typed_lines(t) -> None:
        for label, keys, size, count, place in (
            ('a new task', 'o', (40, 13), 3, (14, 10)),
            ('an edit of a task', 'j enter e', (80, 16), 5, (14, 13)),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=size) as pilot:
                    await pilot.press(*keys.split(), 'shift+tab')
                    if label.startswith('an edit'):
                        await edit(pilot)
                    await pilot.press(*['x', 'enter'] * count)
                    ret = cursors(app)

                t.assertEqual(ret, (place, place))

    async def test_paste(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 13)) as pilot:
            await pilot.press('o', 'shift+tab')
            await pasted(pilot, 'a\nb\nc\nd')
            ret = cursors(app)

        t.assertEqual(ret, ((15, 10), (15, 10)))

    async def test_fewer_rows(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 25)) as pilot:
            await opened(pilot, '')
            await pilot.resize_terminal(80, 8)
            await unchanged(pilot)
            ret = cursors(app)

        t.assertEqual(ret, ((14, 5), (14, 5)))


# Workaround for a fault of Textual, in `_cursor_place` of `form_box.py`.
class PlainBoxTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the box of textual, without a form."""

    async def test_scroll_around_box(t) -> None:
        app = PlainBoxApp()
        app.animation_level = 'none'
        use_wait(t, partial(quiet, app))

        async with app.run_test(size=(80, 10)) as pilot:
            box = app.query_one(TextArea)
            box.focus()
            await pilot.pause()
            app.query_one(VerticalScroll).scroll_to(y=1, animate=False)
            await pilot.pause()
            ret = (app.cursor_position, box.cursor_screen_offset)

        t.assertEqual(
            ret,
            ((1, 2), (1, 1)),
            'Textual moves the terminal cursor with the box: remove '
            '`_cursor_place` of `FormBox`, its undriven tests, its use, and '
            'this test',
        )


class PlainBoxApp(App[None]):
    """A program with a box in a scroll area, and no form."""

    def compose(self) -> ComposeResult:
        """Give a text above the box, and one below it."""
        with VerticalScroll():
            yield Static('A line\nA line')
            yield TextArea(compact=True)
            yield Static('A line\n' * 10)


def cursors(app: App[None]) -> tuple[tuple[int, int], tuple[int, int]]:
    """The place of the terminal cursor, and that of the painted one."""
    box = app.screen.query_one(FormBox)
    return app.cursor_position, box.cursor_screen_offset


async def pasted(pilot: Pilot[None], text: str) -> str | None:
    """What `line_at_cursor` gives after a paste of `text`."""
    pilot.app.post_message(Paste(text))
    await unchanged(pilot)
    return line_at_cursor(pilot.app)


def line_at_cursor(app: App[None]) -> str | None:
    """The line that the screen shows at the cursor of the box, if any."""
    box = app.screen.query_one(FormBox)
    view = app.screen.query_one('FormScroll')
    place = box.cursor_screen_offset
    if not box.region.intersection(view.region).contains(*place):
        return None
    line = painted(app, 'FormScroll').split('\n')[place.y - view.region.y]
    start = box.region.x - view.region.x
    # The scroll bar of the box stands outside this width.
    return line[start : start + box.scrollable_content_region.width].rstrip()


def form_scroll(app: App[None]) -> int:
    """The count of the lines of the form above the view."""
    return round(app.screen.query_one('FormScroll').scroll_offset.y)
