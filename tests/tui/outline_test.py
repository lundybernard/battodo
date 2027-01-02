"""End-to-end tests of the cursor on the subtasks of the task screen."""

from asyncio import sleep
from contextlib import AbstractContextManager
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.widget import Widget

from battodo.tui.app import TodoApp
from battodo.tui.line_list import LineList
from battodo.tui.page_screen import Banner
from tests.sources import source_dir, write

from .apps import painted, rendered, shown, styles, todo_app
from .closes import after_real_keys, key_at, unchanged
from .form_fields import manage
from .task_test import scroll, write_notes

TASK = '- [ ] A task [ID:ab12cd]'
THREE = (
    '  - [ ] One [ID:st01ab]',
    '  - [ ] Two [ID:st02ab]',
    '  - [ ] Three [ID:st03ab]',
)


class TaskTextTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.task_text.TaskText."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)

    async def test_start(t) -> None:
        closed = [f'  - [x] Closed {n}' for n in range(40)]
        for label, lines, expected in (
            ('the first open line', closed[:1] + [*THREE], '[ ] One'),
            (
                'an open line below a closed one',
                ['  - [x] Closed', '    - [ ] Below'],
                '[ ] Below',
            ),
            ('no open line', closed[:2], '[x] Closed 0'),
            ('an open line below the screen', closed + [*THREE], '[ ] One'),
        ):
            with t.subTest(label):
                write(t.source, 'a-list', TASK, *lines)
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter')
                    ret = under_cursor(app)

                t.assertEqual(ret, (expected, 'painted'))

    async def test_every_line(t) -> None:
        texts = long_source(t.source)
        for size, keys in (((80, 24), ('j', 'k')), ((40, 10), ('down', 'up'))):
            with t.subTest(keys, size=size):
                app = todo_app(t, t.source)
                ret = []

                async with app.run_test(size=size) as pilot:
                    await pilot.press('j', 'enter')
                    for key in keys:
                        ret.append(under_cursor(app))
                        for _ in texts[1:]:
                            await pilot.press(key)
                            ret.append(under_cursor(app))

                down = [(text, 'painted') for text in texts]
                t.assertEqual(ret, down + down[::-1])

    async def test_keys_together(t) -> None:
        texts = long_source(t.source)
        # `press` waits for the screen after each key, and a user does not.
        for turns in range(6):
            with t.subTest('turns of the event loop per key', turns=turns):
                app = todo_app(t, t.source)

                async with app.run_test(size=(40, 10)) as pilot:
                    await pilot.press('j', 'enter')
                    for key in 'j' * 20 + 'k' * 12:
                        app.simulate_key(key)
                        for _ in range(turns):
                            await sleep(0)
                    # The first pause can end before the last scroll.
                    await pilot.pause()
                    await pilot.pause()
                    ret = under_cursor(app)

                t.assertEqual(ret, (texts[8], 'painted'))

    async def test_late_scroll(t) -> None:
        texts = long_source(t.source)
        for keys, expected in (
            (('G', 'g'), (texts[0], 'painted')),
            (('pagedown', 'j'), (texts[1], 'painted')),
            # A read keeps the text where the user scrolls to.
            (('pagedown', 'r'), (texts[0], 'cut')),
        ):
            with t.subTest(keys):
                app = todo_app(t, t.source)

                async with app.run_test(size=(40, 10)) as pilot:
                    # More lines then stand on the screen below the cursor.
                    await pilot.press('j', 'enter', *'jjkk')
                    with late_scroll(app):
                        for key in keys:
                            app.simulate_key(key)
                            # A pause without a time waits for the scroll.
                            await pilot.pause(0.1)
                    await pilot.wait_for_animation()
                    await pilot.pause()
                    ret = under_cursor(app)

                t.assertEqual(ret, expected)

    async def test_ends(t) -> None:
        first, *_, last = long_source(t.source)
        for to_last, to_first in (('G', 'g'), ('end', 'home')):
            with t.subTest(to_last):
                app = todo_app(t, t.source)

                async with app.run_test(size=(40, 10)) as pilot:
                    await pilot.press('j', 'enter')
                    lines = []
                    places = []
                    for key in (to_last, to_last, to_first, to_first):
                        await pilot.press(key)
                        lines.append(under_cursor(app)[0])
                        places.append(scroll(app))
                    bottom = app.screen.query_one('#task').max_scroll_y

                t.assertEqual(lines, [last, last, first, first])
                t.assertLess(places[0], bottom)
                t.assertEqual(places[1], bottom)
                t.assertGreater(places[2], 0)
                t.assertEqual(places[3], 0)

    async def test_text_around(t) -> None:
        first, *_, last = long_source(t.source)
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 10)) as pilot:
            await pilot.press('j', 'enter')
            top = scroll(app)
            await pilot.press('k')
            above = (scroll(app), under_cursor(app)[0])
            await pilot.press('G')
            end = scroll(app)
            await pilot.press('k')
            same = scroll(app)
            await pilot.press('j', 'j', 'down')
            below = (scroll(app), under_cursor(app)[0])

        t.assertEqual(above, (top - 1, first))
        # The line before the last one stands on the screen already.
        t.assertEqual(same, end)
        t.assertEqual(below, (end + 2, last))

    async def test_way_back(t) -> None:
        description = [f'      Text {n}' for n in range(40)]
        write(t.source, 'a-list', TASK, *description, *THREE)
        write_notes(t.source, '\n'.join(f'Note {n}' for n in range(40)))
        for size, start, away, back, line in (
            ((80, 24), 'G', 'j', 'k', '[ ] Three'),
            ((80, 24), 'j', 'k', 'j', '[ ] One'),
            ((40, 10), 'G', 'down', 'up', '[ ] Three'),
            ((40, 10), 'j', 'up', 'down', '[ ] One'),
        ):
            with t.subTest(back, size=size):
                app = todo_app(t, t.source)
                there = []
                again = []

                async with app.run_test(size=size) as pilot:
                    # The first `away` can move the cursor to the end line.
                    await pilot.press('j', 'enter', start, away)
                    while under_cursor(app)[1] == 'painted':
                        await pilot.press(away)
                    for _ in range(10):
                        there.append(painted(app, '#task'))
                        await pilot.press(away)
                    for _ in range(10):
                        await pilot.press(back)
                        again.append(painted(app, '#task'))
                    cut = under_cursor(app)
                    await pilot.press(back)
                    whole = under_cursor(app)
                    await pilot.press(back)
                    moved = under_cursor(app)

                t.assertEqual(again, there[::-1])
                t.assertEqual(cut, (line, 'cut'))
                t.assertEqual(whole, (line, 'painted'))
                t.assertEqual(moved, ('[ ] Two', 'painted'))

    async def test_way_back_together(t) -> None:
        texts = long_source(t.source)
        # The first `k` scrolls, and each key after it moves the cursor.
        for turns in range(6):
            with t.subTest('turns of the event loop per key', turns=turns):
                app = todo_app(t, t.source)

                async with app.run_test(size=(40, 10)) as pilot:
                    await pilot.press('j', 'enter', *'jjjjj', 'pagedown')
                    before = under_cursor(app)
                    for key in 'kjkk':
                        app.simulate_key(key)
                        for _ in range(turns):
                            await sleep(0)
                    # The first pause can end before the last scroll.
                    await pilot.pause()
                    await pilot.pause()
                    ret = under_cursor(app)

                t.assertEqual(before, (texts[5], 'cut'))
                t.assertEqual(ret, (texts[4], 'painted'))

    async def test_way_back_after_read(t) -> None:
        texts = long_source(t.source)
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 10)) as pilot:
            await pilot.press('j', 'enter', *'jjjjj', 'pagedown', 'r')
            before = under_cursor(app)
            place = scroll(app)
            await pilot.press('k')
            ret = (under_cursor(app)[0], scroll(app))

        t.assertEqual(before, (texts[5], 'cut'))
        # The key scrolls one line, and does not move the cursor.
        t.assertEqual(ret, (texts[5], place - 1))

    async def test_jump(t) -> None:
        *_, last = long_source(t.source)
        app = todo_app(t, t.source)
        app.animation_level = 'full'

        async with app.run_test(size=(40, 10)) as pilot:
            await pilot.press('j', 'enter')
            places: list[float] = []
            text = app.screen.query_one('#task')
            # Textual takes no builtin as a watcher.
            app.screen.watch(
                text, 'scroll_y', lambda y: places.append(y), init=False
            )
            await pilot.press('G')
            ret = under_cursor(app)
            end = scroll(app)

        t.assertEqual(ret, (last, 'painted'))
        # A slow scroll passes other places on its way.
        t.assertEqual(places, [end])

    async def test_resize(t) -> None:
        *_, last = long_source(t.source)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter', 'G')
            await pilot.resize_terminal(40, 10)
            await pilot.pause()
            ret = under_cursor(app)

        t.assertEqual(ret, (last, 'painted'))

    async def test_read_again(t) -> None:
        one, two, three = THREE
        closed = two.replace('[ ]', '[x]')
        plain = [line.partition(' [ID')[0] for line in THREE]
        for label, before, after, expected in (
            ('the line moved', THREE, (three, one, two), '[ ] Two'),
            ('the line is closed', THREE, (one, closed), '[x] Two'),
            ('the line is gone', THREE, (one, three), '[ ] Three'),
            ('the last line is gone', (one, two), (one,), '[ ] One'),
            ('more lines', (one, two), (three, one, two), '[ ] Two'),
            ('lines without an id', plain, (one, three, two), '[ ] Three'),
        ):
            with t.subTest(label):
                write(t.source, 'a-list', TASK, *before)
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter', 'j')
                    start = under_cursor(app)
                    write(t.source, 'a-list', TASK, *after)
                    await pilot.press('r')
                    ret = under_cursor(app)

                t.assertEqual(start, ('[ ] Two', 'painted'))
                t.assertEqual(ret, (expected, 'painted'))

    async def test_early_read(t) -> None:
        write(t.source, 'a-list', TASK, *THREE)
        start, hints = after_real_keys(), []
        # One of these counts reads again before the page has its widgets.
        for turns in range(8):
            with t.subTest('the page shows the task', turns=turns):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j')
                    app.post_message(key_at(start, 'enter'))
                    for _ in range(turns):
                        await sleep(0)
                    app.post_message(key_at(start + 1, 'r'))
                    await unchanged(pilot)
                    title, *_ = shown(app, '#task').splitlines()
                    ret = (app.return_code, title, under_cursor(app))
                    hints.append(shown(app, '#message').strip())

                t.assertEqual(ret, (None, 'A task', ('[ ] One', 'painted')))

        # The counts span the moment that the page opens: the page that takes
        # the key says so.
        read = 'The source is read again.'
        t.assertEqual((hints[0], hints[-1]), ('', read))

    async def test_same_outline(t) -> None:
        long_source(t.source)
        app = todo_app(t, t.source)

        async with app.run_test(size=(40, 10)) as pilot:
            await pilot.press('j', 'enter', 'G', 'G')
            end = scroll(app)
            await pilot.press('d', 'right', 'right', 'escape')
            form = scroll(app)
            await pilot.press('r')
            read = scroll(app)

        # The user reads the notes, below the cursor.
        t.assertEqual((form, read), (end, end))

    async def test_banner(t) -> None:
        task, _, _ = TASK.partition(' [ID')
        description = ['      A line'] * 30
        write(t.source, 'a-list', task, *description, *THREE)
        app = todo_app(t, t.source)
        lines = []
        places = []

        async with app.run_test(size=(60, 14)) as pilot:
            await pilot.press('j', 'enter')
            # A close of a task without an id shows a banner, and a read
            # removes it.
            for key in ('d', 'r'):
                await pilot.press(key)
                shows = app.screen.query_one('#banner').display
                lines.append((shows, under_cursor(app)))
            await pilot.press('g', 'g')
            for key in ('d', 'r'):
                await pilot.press(key)
                shows = app.screen.query_one('#banner').display
                places.append((shows, scroll(app)))

        one = ('[ ] One', 'painted')
        t.assertEqual(lines, [(True, one), (False, one)])
        # The user reads the head of the task, above the cursor.
        t.assertEqual(places, [(True, 0), (False, 0)])

    async def test_late_banner(t) -> None:
        *_, last = long_source(t.source)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 14)) as pilot:
            await pilot.press('j', 'enter', 'G')
            before = under_cursor(app)
            # The banner takes its room after the last scroll of the text.
            app.screen.query_one(Banner).show('A warning')
            await pilot.pause()
            ret = under_cursor(app)

        t.assertEqual(before, (last, 'painted'))
        t.assertEqual(ret, (last, 'painted'))

    async def test_longer_description(t) -> None:
        write(t.source, 'a-list', TASK, *THREE)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 14)) as pilot:
            await pilot.press('j', 'enter', 'j')
            description = ['      A line'] * 9
            write(t.source, 'a-list', TASK, *description, *THREE)
            await pilot.press('r')
            ret = under_cursor(app)

        t.assertEqual(ret, ('[ ] Two', 'painted'))

    async def test_no_line_left(t) -> None:
        write(t.source, 'a-list', TASK, *THREE)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 8)) as pilot:
            await pilot.press('j', 'enter', 'G')
            before = under_cursor(app)
            write(t.source, 'a-list', TASK)
            await pilot.press('r', 'g')
            top = scroll(app)
            await pilot.press('j')
            moved = scroll(app)
            write(t.source, 'a-list', TASK, *THREE)
            await pilot.press('r')
            # The key press can end before the last scroll.
            await pilot.pause()
            again = under_cursor(app)

        t.assertEqual(before, ('[ ] Three', 'painted'))
        t.assertEqual((top, moved), (0, 1))
        t.assertEqual(again, ('[ ] One', 'painted'))

    async def test_other_keys(t) -> None:
        write(t.source, 'a-list', TASK, *THREE)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter', 'j')
            page = shown(app, '#task')
            await pilot.press('enter', 'l', 'b', 'a')
            await unchanged(pilot)
            same = (len(app.screen_stack), shown(app, '#task') == page)
            line = under_cursor(app)
            await manage(t, pilot, 'd')
            target = shown(app, '#target')
            await pilot.press('right', 'right', 'escape')
            back = under_cursor(app)

        t.assertEqual(same, (2, True))
        t.assertEqual(line, ('[ ] Two', 'painted'))
        t.assertIn('Task         A task\n', target)
        t.assertEqual(back, line)

    async def test_mark(t) -> None:
        write(t.source, 'a-list', TASK, *THREE)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j')
            home = colors(app.screen.query_one(LineList), 1)
            await pilot.press('enter')
            rows = app.screen.query('SubtaskRow')
            ret = [styles(row, 0) for row in rows]
            task = [colors(row, 0) for row in rows]

        plain = ['dim', '']
        t.assertEqual(ret, [['bold dim', 'bold'], plain, plain])
        # The colour fills the line, as it does on the home screen.
        t.assertEqual(task[0], home)
        t.assertEqual(task[1], task[2])
        t.assertNotEqual(task[0], task[1])

    async def test_click(t) -> None:
        write(t.source, 'a-list', TASK, *THREE)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter')
            heading = app.screen.query('#task > Static').first()
            three = app.screen.query('SubtaskRow').last()
            await pilot.click(three)
            line = under_cursor(app)
            await pilot.click(heading)
            await unchanged(pilot)
            same = under_cursor(app)
            depth = len(app.screen_stack)
            await pilot.press('k')
            above = under_cursor(app)

        t.assertEqual(line, ('[ ] Three', 'painted'))
        t.assertEqual((same, depth), (line, 2))
        t.assertEqual(above, ('[ ] Two', 'painted'))

    async def test_copy(t) -> None:
        write(t.source, 'a-list', TASK, *THREE)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter')
            one, two, _ = app.screen.query('SubtaskRow')
            await pilot.mouse_down(one, offset=(4, 0))
            await pilot.hover(two, offset=(7, 0))
            await pilot.mouse_up(two, offset=(7, 0))
            await pilot.press('ctrl+c')
            await unchanged(pilot)
            ret = app.clipboard
            line = under_cursor(app)
            code = app.return_code

        t.assertEqual(ret, 'One\n[ ] Two')
        t.assertEqual(line, ('[ ] One', 'painted'))
        t.assertIsNone(code)


def long_source(source: Path) -> list[str]:
    """A task with 48 subtasks and a long note, and the text of each line.

    Some subtasks stand below another one, are closed, or take two lines.
    """
    lines = [TASK]
    texts = []
    for n in range(48):
        title = f'Step {n}' + ' and more of it' * (n % 7 == 3) * 3
        indent = '  ' * (n % 5 in (3, 4))
        box = 'x' if n % 6 == 5 else ' '
        lines.append(f'  {indent}- [{box}] {title} [ID:st{n:02}ab]')
        texts.append(f'[{box}] {title}')
    write(source, 'a-list', *lines)
    write_notes(source, 'A line\n' * 20)
    return texts


def late_scroll(app: TodoApp) -> AbstractContextManager[object]:
    """Hold each scroll back until the block ends, as a busy machine can."""
    # A timer calls the animator, and each call moves the text.
    return patch.object(
        type(app.animator), '__call__', autospec=True, return_value=None
    )


def colors(widget: Widget, y: int) -> set[object]:
    """The background of each part of the line `y` of `widget`."""
    parts = widget.render_line(y)
    return {part.style and part.style.bgcolor for part in parts}


def under_cursor(app: TodoApp) -> tuple[str, str]:
    """The text of the line under the cursor, and whether all of it shows."""
    text = app.screen.query_one('#task')
    lines = []
    places = set()
    for row in app.screen.query('#task > .cursor'):
        lines += [line.strip() for line in rendered(row)]
        painted = text.region.contains_region(row.region)
        places.add('painted' if painted else 'cut')
    return ' '.join(lines), ''.join(places)
