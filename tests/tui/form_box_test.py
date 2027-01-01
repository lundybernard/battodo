"""Tests of the lines and the cursor of a description box."""

from base64 import b64decode
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import Mock, PropertyMock, call, patch, sentinel

from textual.drivers.headless_driver import HeadlessDriver
from textual.events import Paste
from textual.geometry import Offset, Region
from textual.pilot import Pilot

from battodo.tui.form_box import FormBox
from tests.sources import file_texts, source_dir, write

from .apps import rendered, todo_app
from .closes import no_quiet_time, unchanged
from .description_test import OPEN, TASK, shows_cursor
from .form_fields import edit, fill, focused, no_burst, send, typed
from .tick_test import SIZES

WIDE = 'word ' * 40


class FormBoxTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.form_box.FormBox."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', *TASK)
        no_quiet_time(t)
        no_burst(t)

    async def test_first_text(t) -> None:
        step = '  - [ ] A step [ID:st01ab]'
        for label, above, key, indent in (
            ('a task', TASK[:1], 'e', ' ' * 6),
            ('a subtask', (TASK[0], step), 'E', ' ' * 8),
        ):
            for lines, expected in (
                ([], 'x'),
                (['One'], 'Onex'),
                (['One', 'Two', 'Three'], 'One\nTwo\nThreex'),
            ):
                with t.subTest(label, lines=lines):
                    source = source_dir(t)
                    text = [indent + line for line in lines]
                    write(source, 'a-list', *above, *text)
                    app = todo_app(t, source)

                    async with app.run_test(size=(80, 24)) as pilot:
                        await pilot.press('j', 'enter', key, 'shift+tab')
                        await edit(pilot)
                        await pilot.press('x')
                        ret = typed(app)[-1]
                        await send(pilot, 'ctrl+s')

                    t.assertEqual(ret, expected)
                    *_, stored = file_texts(source)['a-list.md'].splitlines()
                    t.assertEqual(stored, indent + expected.split('\n')[-1])

    async def test_first_view(t) -> None:
        for label, lines, last in (
            ('a line that wraps', [f'{WIDE * 2}end'], 'end'),
            ('a text that scrolls', [f'Line {n}' for n in range(30)], '29'),
        ):
            for size in SIZES:
                with t.subTest(label, size=size):
                    source = source_dir(t)
                    text = [f'      {line}' for line in lines]
                    write(source, 'a-list', TASK[0], *text)
                    app = todo_app(t, source)

                    async with app.run_test(size=size) as pilot:
                        await pilot.press(*OPEN, 'shift+tab')
                        await edit(pilot)
                        box = app.screen.query_one(FormBox)
                        ret, sees = rendered(box)[-1], shows_cursor(app)
                        place = box.cursor_screen_offset
                        await pilot.press('up')
                        moved = box.cursor_screen_offset - place

                    t.assertEqual(ret.split()[-1], last)
                    t.assertEqual((sees, moved), (True, (0, -1)))

    async def test_terminal_cursor(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN)
            await unchanged(pilot)
            box = app.screen.query_one(FormBox)
            # An input method shows its text at the terminal cursor, so it
            # stays out of a box without the focus.
            ret = box.region.contains(*app.cursor_position)

        t.assertFalse(ret)

    async def test_second_focus(t) -> None:
        write(t.source, 'a-list', *TASK, '      Three')
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN, 'shift+tab')
            await edit(pilot)
            await pilot.press('up', 'left')
            await pilot.press('tab', 'shift+tab')
            await unchanged(pilot)
            ret = (focused(app), app.screen.query_one(FormBox).cursor_location)

        t.assertEqual(ret, (6, (1, 2)))

    async def test_up(t) -> None:
        for label, text, keys, place, selected, field in (
            ('a typed line', '', 'x enter y enter up', (1, 0), '', 6),
            ('a wrapped line', WIDE, 'down up', (0, 0), '', 6),
            ('the first row', WIDE, 'down up up', (0, 0), '', 5),
            ('with shift', 'One', 'right right shift+up', (0, 0), 'On', 6),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    box = await opened(pilot, text)
                    await pilot.press(*keys.split())
                    await unchanged(pilot)
                    ret = (box.cursor_location, box.selected_text)
                    ret_field = focused(app)

                t.assertEqual((ret, ret_field), ((place, selected), field))

    async def test_hint(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            box = await opened(pilot, '')
            hint, *_ = rendered(box)

        t.assertEqual(hint.rstrip(), 'enter starts a line, ctrl+s saves')

    async def test_copy(t) -> None:
        written = t.enterContext(
            patch.object(HeadlessDriver, 'write', autospec=True)
        )
        for label, text, expected in (
            ('a hidden character', 'a\tb\x1b\n\nc', 'a\tb\ufffd\n\nc'),
            (
                'a joined emoji',
                'a\n\N{WOMAN}\u200d\N{GIRL}',
                'a\n\N{WOMAN}\ufffd\N{GIRL}',
            ),
            ('a character without an encoding', 'a\nb\ud800', 'a\nb\ufffd'),
        ):
            for key, left in (('ctrl+c', text), ('ctrl+x', '')):
                with t.subTest(label, key=key):
                    written.reset_mock()
                    app = todo_app(t, t.source)

                    async with app.run_test(size=(80, 24)) as pilot:
                        box = await opened(pilot, text)
                        box.select_all()
                        await pilot.press(key)
                        ret = (terminal_copies(written), box.raw_text)

                    t.assertEqual(ret, ([expected], left))

    async def test_cut_and_paste(t) -> None:
        for label, text in (
            ('a hidden character', 'a\tb\x1b\n\nc'),
            ('a joined emoji', 'a\n\N{WOMAN}\u200d\N{GIRL}'),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    box = await opened(pilot, text)
                    box.select_all()
                    await pilot.press('ctrl+x')
                    left = box.raw_text
                    await pilot.press('ctrl+v')
                    ret = (left, box.raw_text)

                t.assertEqual(ret, ('', text))

    async def test_paste_over_selection(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            box = await opened(pilot, 'selected, kept')
            await pilot.press(*['shift+right'] * len('selected'))
            app.post_message(Paste('pasted'))
            # The cursor stands behind the pasted text, and selects none of it.
            await pilot.press('!')
            ret = box.raw_text

        t.assertEqual(ret, 'pasted!, kept')

    async def test_second_text(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            # Both texts fill the box, so its size stays.
            box = await opened(pilot, '\n'.join(['a'] * 12))
            sizes = [box.size]
            box.fill('\n'.join([WIDE] * 12))
            await unchanged(pilot)
            sizes.append(box.size)
            rows = [row for line in box.wrapped_document.lines for row in line]

        t.assertEqual(*sizes)
        t.assertLessEqual(max(map(len, rows)), sizes[0].width)

    async def test_fill(t) -> None:
        # The stored character starts a line in the box, as the line break of
        # the saved text does.
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            box = await opened(pilot, 'a\x0cb')
            box.restore('a\nb\n')
            box.fill('a\nb')
            box.restore('a\nb')
            ret = box.raw_text

        t.assertEqual(ret, 'a\nb')

    async def test_click_after_joiner(t) -> None:
        text = 'a\N{WOMAN}\u200d\N{GIRL}b'
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            box = await opened(pilot, text)
            await pilot.click(box, offset=(30, 0))
            await pilot.press('X')
            ret = (box.raw_text, box.document.lines)

        t.assertEqual(ret, (f'{text}X', ['a\N{WOMAN}\ufffd\N{GIRL}bX']))

    async def test_text_after_refusal(t) -> None:
        for label, stored, text, place in (
            ('a typed blank line', 'One', 'a\n\nb', (2, 1)),
            ('a stored tab', 'a\tb', 'a\tb', (0, 2)),
        ):
            with t.subTest(label):
                source = source_dir(t)
                task = f'{TASK[0]}\n      {stored}'
                write(source, 'a-list', task)
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    box = await opened(pilot, text, title='A title')
                    box.move_cursor(place)
                    write(source, 'a-list', task.replace('[ID', '[P:4] [ID'))
                    await send(pilot, 'ctrl+s')
                    await unchanged(pilot)
                    ret = (typed(app)[2], box.raw_text, box.cursor_location)

                t.assertEqual(ret, ('4', text, place))

    async def test_stored_tab(t) -> None:
        # A second save counts at once.
        t.enterContext(patch('battodo.tui.keys.REPEAT', 0.0))
        write(t.source, 'a-list', TASK[0], '      a\tb')
        app = todo_app(t, t.source)
        notes = []

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN)
            await edit(pilot)
            await pilot.press('z')
            await unchanged(pilot)
            notes.append(app.screen.query_one('#reduced').display)
            write(t.source, 'a-list', TASK[0], '      a\tc')
            await send(pilot)
            await unchanged(pilot)
            notes.append(app.screen.query_one('#reduced').display)
            await send(pilot)

        text = file_texts(t.source)['a-list.md']
        # The save writes no new description, so no note says so.
        t.assertEqual(notes, [False, False])
        t.assertIn('- [ ] A taskz [ID:ab12cd]\n      a\tc\n', text)

    async def test_put(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            box = await opened(pilot, '')
            for text, expected in (
                ('', 'abcd'),
                ('pq', 'abpqcd'),
                ('pq\n', 'abpq\ncd'),
                ('pq\r\n', 'abpq\ncd'),
                # The other characters that Python splits a text at.
                ('pq\x0b', 'abpq\ncd'),
                ('pq\x0c', 'abpq\ncd'),
                ('pq\x1c', 'abpq\ncd'),
                ('pq\x1d', 'abpq\ncd'),
                ('pq\x1e', 'abpq\ncd'),
                ('pq\x85', 'abpq\ncd'),
                ('pq\u2028', 'abpq\ncd'),
                ('pq\u2029', 'abpq\ncd'),
                ('\x0cp\x0cq\x0c\x0c', 'ab\np\nq\n\ncd'),
            ):
                with t.subTest(text=text):
                    box.fill('abcd')
                    box.move_cursor((0, 2))

                    box.put(text)
                    ret = box.raw_text

                    t.assertEqual(ret, expected)

    async def test___getitem__(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            document = (await opened(pilot, 'a\nb\nc')).document
            with patch(
                'battodo.tui.form_box.in_place_lines',
                autospec=True,
                return_value='shown',
            ) as shown:
                ret = document[1]
                calls = shown.mock_calls
            some = document[1:]

        t.assertEqual((ret, calls), ('shown', [call('b')]))
        t.assertEqual(some, ['b', 'c'])


class CursorTests(TestCase):
    """Contract tests for the cursor of battodo.tui.form_box.FormBox."""

    def setUp(t) -> None:
        field = Mock(spec=['text', 'hint'], text='', hint='')
        t.box = FormBox(field, sentinel.receive)
        t.app = Mock(spec=['focused', 'animator', 'cursor_position'])
        t.app.animator = Mock(spec=['force_stop_animation'])
        t.form = Mock(
            spec=['scroll_to_region', 'scroll_offset', 'content_region']
        )
        t.set('app', t.app)
        t.set('_form', t.form)

    def set(t, name: str, value: object) -> None:
        """Give the box a value that it reads from its place in a program."""
        t.enterContext(patch.object(FormBox, name, value))

    def test__show_cursor(t) -> None:
        steps = Mock(spec=['show', 'stop', 'scroll', 'place'])
        steps.place = PropertyMock(return_value=sentinel.place)
        show = patch.object(FormBox, 'scroll_cursor_visible', autospec=True)
        # The function of `autospec` has no `reset_mock` that `steps` can call.
        steps.attach_mock(t.enterContext(show).mock, 'show')
        t.app.animator.force_stop_animation = steps.stop
        t.form.scroll_to_region = steps.scroll
        t.set('_cursor_line', sentinel.line)
        t.set('_cursor_place', steps.place)

        with t.subTest('the box has the focus'):
            t.app.focused = t.box

            t.box._show_cursor()

            # The place counts the scroll of the form, so the box reads it last.
            t.assertEqual(
                steps.mock_calls,
                [
                    call.show(t.box),
                    call.stop(t.form, 'scroll_y'),
                    call.scroll(sentinel.line, animate=False, immediate=True),
                    call.place(),
                ],
            )
            t.assertEqual(t.app.cursor_position, sentinel.place)

        for label, focused_field in (
            ('another field has the focus', sentinel.other_field),
            ('no field has the focus', None),
        ):
            with t.subTest(label):
                steps.reset_mock()
                t.app.focused = focused_field
                t.app.cursor_position = sentinel.kept_place

                t.box._show_cursor()

                t.assertEqual(steps.mock_calls, [])
                t.assertEqual(t.app.cursor_position, sentinel.kept_place)

    def test__cursor_place(t) -> None:
        t.form.scroll_offset = Offset(0, 3)
        t.form.content_region = Region(1, 2, 38, 7)
        t.set('_cursor_line', Region(1, 9, 38, 1))
        # The row is that of the last layout, before the scroll.
        t.set('cursor_screen_offset', Offset(14, 11))

        ret = t.box._cursor_place

        t.assertEqual(ret, (14, 8))


async def opened(
    pilot: Pilot[None], text: str, title: str = 'A task'
) -> FormBox:
    """The box of an open form, with `text` in it and with the focus."""
    await pilot.press(*OPEN)
    await fill(pilot, title, *[''] * 5, text)
    await pilot.press('shift+tab')
    await edit(pilot)
    return pilot.app.screen.query_one(FormBox)


def terminal_copies(written: Mock) -> list[str]:
    """Each text that the program put in the clipboard of the terminal."""
    start = '\x1b]52;c;'
    return [
        b64decode(data.removeprefix(start).removesuffix('\a')).decode()
        for _, data in (each.args for each in written.mock_calls)
            if data.startswith(start)
    ]  # fmt: skip
