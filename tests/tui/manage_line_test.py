"""End-to-end tests of the form that opens from a line, or by a `space`."""

from asyncio import get_running_loop
from time import monotonic
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.events import Key

from tests.pinned_keys import quick_tick
from tests.sources import source_dir, write

from .apps import painted, shown, todo_app
from .closes import (
    after_real_keys,
    close_source,
    exact_paint_time,
    key_at,
    keys_of,
    unchanged,
    written,
)
from .form_fields import forms, manage, no_burst, send, typed
from .go_up_test import pages
from .lines import cursor_title
from .manage_test import HOME, LIST, NO_ID, REPEATS, TASK
from .managing_test import put
from .outline_test import THREE
from .tick_test import WAIT, press_at

# The keys that put the cursor on the first task of each page of lines, and
# the pages that then stand.
PAGES = {
    'the home page': (('j',), [HOME]),
    'a list': (('enter',), [HOME, LIST]),
}
# The keys that open the form, and the outcome that it shows first.
OUTCOMES = {'space': 'done', 'd': 'done', 'x': 'scratched'}
TASK_FIRST = 'Put the cursor on a task first.'


class ManageLineTests(IsolatedAsyncioTestCase):
    """End-to-end tests for a `space`, a `d` and an `x` on a line."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = close_source(t)
        no_burst(t)

    async def test_form(t) -> None:
        for page, (opens, below) in PAGES.items():
            for key, outcome in OUTCOMES.items():
                with t.subTest(page, key=key):
                    app = todo_app(t, t.source)

                    async with app.run_test(size=(80, 24)) as pilot:
                        await manage(t, pilot, *opens, key)
                        ret = (typed(app), pages(app))
                        target = shown(app, '#target').splitlines()

                    texts = [outcome, '2026-08-05', '', '', '', '']
                    t.assertEqual(ret, (texts, [*below, 'form']))
                    t.assertEqual(
                        target,
                        [
                            'Update task',
                            'Task         A [b]task[/b]',
                            'List         a-list',
                            'Subtasks     0 open',
                        ],
                    )

    async def test_enter(t) -> None:
        for page, (opens, below) in PAGES.items():
            with t.subTest(page):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await manage(t, pilot, *opens, 'enter')
                    form = (pages(app), typed(app)[0])
                    title = shown(app, '#target').splitlines()[0]
                    state = painted(app, 'FormChoice').strip()
                    await pilot.press('escape')
                    ret = (pages(app), shown(app, '#message'))

                t.assertEqual(form, ([*below, 'form'], 'open'))
                t.assertEqual(title, 'Update task')
                t.assertEqual(state, '(x) Open  ( ) Complete  ( ) scratched')
                t.assertEqual(ret, (below, ''))
                t.assertEqual(written(t.source), [])

    async def test_page_of_a_task(t) -> None:
        for page, (opens, below) in PAGES.items():
            for key in ('l', 'right'):
                with t.subTest(page, key=key):
                    app = todo_app(t, t.source)

                    async with app.run_test(size=(80, 24)) as pilot:
                        await pilot.press(*opens, key)
                        ret = pages(app)

                    t.assertEqual(ret, [*below, 'task'])

    async def test_record(t) -> None:
        for page, (opens, below) in PAGES.items():
            for key, kind, message in (
                ('space', 'TaskCompleted', "'A [b]task[/b]' is completed"),
                ('x', 'TaskScratched', "'A [b]task[/b]' is scratched"),
            ):
                with t.subTest(page, key=key):
                    source = close_source(t)
                    app = todo_app(t, source)
                    # The debug mode refuses a call from the thread of a write.
                    get_running_loop().set_debug(True)

                    async with app.run_test() as pilot:
                        await manage(t, pilot, *opens, key)
                        await send(pilot)
                        ret = (pages(app), cursor_title(app))
                        banner = shown(app, '#banner')

                    t.assertEqual(ret, (below, 'A third task'))
                    t.assertEqual(banner, message)
                    t.assertEqual(
                        written(source),
                        [(kind, 'task/ab12cd', 'agent', 'tui')],
                    )

    async def test_cursor(t) -> None:
        # The task goes to another place in the list, or stays in it.
        other = '- [ ] Another task [DUE:2026-08-07] [ID:cd34ef]'
        for page, (opens, below) in PAGES.items():
            for label, line, texts in (
                ('a repeating task', REPEATS, {}),
                (
                    'a task that stays open',
                    '- [ ] A task [DUE:2026-08-05] [ID:ab12cd]',
                    {'outcome': 'open', 'due': '2026-08-20'},
                ),
            ):
                with t.subTest(page, label=label):
                    source = source_dir(t)
                    write(source, 'a-list', line, other)
                    app = todo_app(t, source)

                    async with app.run_test(size=(200, 24)) as pilot:
                        await manage(t, pilot, *opens, 'd')
                        await put(pilot, **texts)
                        await send(pilot)
                        ret = (pages(app), cursor_title(app))
                        await pilot.press('k')
                        above = cursor_title(app)

                    t.assertEqual(ret, (below, 'A task'))
                    t.assertEqual(above, 'Another task')
                    t.assertEqual(len(written(source)), 1)

    async def test_last_task(t) -> None:
        for page, (opens, below) in PAGES.items():
            with t.subTest(page):
                source = source_dir(t)
                write(source, 'a-list', '- [ ] A task [ID:ab12cd]')
                app = todo_app(t, source)

                async with app.run_test() as pilot:
                    await manage(t, pilot, *opens, 'space')
                    await send(pilot)
                    await pilot.press('space')
                    await unchanged(pilot)
                    ret = (pages(app), shown(app, '#message'))

                t.assertEqual(ret, (below, TASK_FIRST))

    async def test_no_id(t) -> None:
        for page, (opens, below) in PAGES.items():
            with t.subTest(page):
                app = todo_app(t, t.source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await pilot.press(*opens, 'G', 'space')
                    await unchanged(pilot)
                    ret = (pages(app), shown(app, '#banner'))
                    await pilot.press('k')
                    after = app.screen.query_one('#banner').display

                t.assertEqual(ret, (below, NO_ID))
                t.assertFalse(after)

    async def test_click_after_refusal(t) -> None:
        # The first line of the home page is the title of the list.
        for (page, (opens, below)), y in zip(PAGES.items(), (1, 0)):
            with t.subTest(page):
                app = todo_app(t, t.source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await pilot.press(*opens, 'G', 'space')
                    await unchanged(pilot)
                    before = shown(app, '#banner')
                    await pilot.click('LineList', offset=(5, y))
                    await unchanged(pilot)
                    opened = pages(app)
                    await pilot.press('escape')
                    after = app.screen.query_one('#banner').display

                t.assertEqual((before, opened), (NO_ID, [*below, TASK]))
                t.assertFalse(after)

    async def test_no_task(t) -> None:
        write(t.source, 'empty-list')
        for label, opens, below in (
            ('the title of a list', ('g',), [HOME]),
            ('a list without a task', ('a', 'G', 'enter'), [HOME, LIST]),
        ):
            for key in OUTCOMES:
                with t.subTest(label, key=key):
                    app = todo_app(t, t.source)

                    async with app.run_test(size=(80, 24)) as pilot:
                        await pilot.press(*opens, key)
                        await unchanged(pilot)
                        ret = (pages(app), shown(app, '#message'))
                        await pilot.press('k')
                        after = shown(app, '#message')

                    t.assertEqual(ret, (below, TASK_FIRST))
                    t.assertEqual(after, '')

    async def test_unpainted_page(t) -> None:
        start = after_real_keys()
        exact_paint_time(t, start)
        for key in OUTCOMES:
            with t.subTest(key):
                app = todo_app(t, t.source)
                ret = []

                async with app.run_test(size=(80, 24)) as pilot:
                    app.post_message(key_at(monotonic() - 1, 'enter'))
                    await pilot.pause()
                    for wait in (0, 0.0625):
                        await press_at(pilot, start + wait, key)
                        await unchanged(pilot)
                        ret.append(forms(app))

                t.assertEqual(ret, [0, 1])


class ManageLineGuardTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the keys that write nothing, by their real times."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = close_source(t)
        t.start = after_real_keys()

    async def test_no_save(t) -> None:
        # The line opens the form, and goes on with keys of its lines.
        line = keys_of('send the lamp back and do the last of the taxes\n')
        for page, (opens, _) in PAGES.items():
            for label, keys, gap in (
                ('a typed line', line, 0.125),
                ('a paste without a mark', line, 0.001),
                ('a held space', ['space'] * 40, 0.03125),
                ('a held d', ['d'] * 40, 0.03125),
                ('a held x', ['x'] * 40, 0.03125),
            ):
                with t.subTest(page, label=label):
                    app = todo_app(t, t.source)

                    async with app.run_test() as pilot:
                        await pilot.press(*opens)
                        for n, key in enumerate(keys):
                            app.post_message(key_at(t.start + n * gap, key))
                        await unchanged(pilot)
                        ret = (written(t.source), app.return_code)
                        stands = forms(app)

                    t.assertEqual(ret, ([], None))
                    t.assertEqual(stands, 1)

    async def test_early_save(t) -> None:
        for page, (opens, _) in PAGES.items():
            with t.subTest(page):
                app = todo_app(t, t.source)

                async with app.run_test() as pilot:
                    await pilot.press(*opens)
                    # Both keys arrive in one turn of the event loop.
                    for name, character in (('space', ' '), ('ctrl+s', None)):
                        app.post_message(Key(name, character))
                    await unchanged(pilot)
                    ret = (forms(app), written(t.source))

                t.assertEqual(ret, (1, []))

    async def test_tick_after_space(t) -> None:
        quick_tick(t)
        # The form goes back at once where the task stays open.
        stays = ('h', 'escape')
        # The first line of the home page is the title of the list.
        for (page, ((opens,), below)), y in zip(PAGES.items(), (1, 0)):
            for label, task, between in (
                ('a form opens', '- [ ] A task [ID:ab12cd]', stays),
                ('no form opens', '- [ ] A task', ()),
            ):
                with t.subTest(page, label=label):
                    source = source_dir(t)
                    write(source, 'a-list', task, *THREE)
                    app = todo_app(t, source)

                    async with app.run_test(size=(80, 24)) as pilot:
                        await press_at(pilot, t.start - 3, opens)
                        for n, key in enumerate(('space', *between)):
                            await press_at(pilot, t.start + n * 0.25, key)
                        # A click is no key, so the page opens without a text.
                        await pilot.click('LineList', offset=(5, y))
                        await unchanged(pilot)
                        for time, key in ((1, 'j'), (1.25, 'space')):
                            await press_at(pilot, t.start + time, key)
                        await unchanged(pilot)
                        ret = (pages(app), shown(app, '#message'))

                    t.assertEqual(ret, ([*below, TASK], WAIT))
                    t.assertEqual(written(source), [])

    async def test_unpainted(t) -> None:
        t.enterContext(
            patch('battodo.tui.fresh_screen.PaintTime.start', autospec=True)
        )
        for page, (opens, below) in PAGES.items():
            with t.subTest(page):
                app = todo_app(t, t.source)
                ret = []

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*opens)
                    for time, key in enumerate(OUTCOMES):
                        await press_at(pilot, t.start + time * 3, key)
                        await unchanged(pilot)
                        ret.append(pages(app))

                t.assertEqual(ret, [below] * len(OUTCOMES))

    async def test_pause_after_lost_keys(t) -> None:
        # A repeat of a lost key shows no line, but its pause is the same.
        lost = 'The form is closed. The last keys did nothing.'
        for page, (opens, below) in PAGES.items():
            for says, line in ((True, lost), (False, '')):
                with t.subTest(page, says=says):
                    app = todo_app(t, t.source)

                    async with app.run_test(size=(80, 24)) as pilot:
                        await pilot.press(*opens)
                        with patch(
                            'battodo.tui.app.monotonic', return_value=t.start
                        ):
                            app._refuse_keys(says=says)
                        await unchanged(pilot)
                        shows = shown(app, '#banner')
                        await press_at(pilot, t.start + 0.25, 'd')
                        await unchanged(pilot)
                        soon = pages(app)
                        await press_at(pilot, t.start + 2, 'd')
                        ret = pages(app)

                    t.assertEqual((shows, soon), (line, below))
                    t.assertEqual(ret, [*below, 'form'])


class NoSubtaskTests(IsolatedAsyncioTestCase):
    """End-to-end tests for a `space` on the page of a task without a subtask."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = close_source(t)
        t.start = after_real_keys()

    async def test_record(t) -> None:
        no_burst(t)
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await manage(t, pilot, 'j', 'l', 'space')
            outcome = typed(app)[0]
            await send(pilot)
            ret = pages(app)

        t.assertEqual((outcome, ret), ('done', [HOME]))
        t.assertEqual(
            written(t.source),
            [('TaskCompleted', 'task/ab12cd', 'agent', 'tui')],
        )

    async def test_first_press(t) -> None:
        # The guard of a tick asks for a wait after each of these keys.
        for before in ('r', 'a'):
            with t.subTest('right after another key', before=before):
                app = todo_app(t, t.source)

                async with app.run_test() as pilot:
                    await pilot.press('j', 'l')
                    for n, key in enumerate((before, 'space')):
                        await press_at(pilot, t.start + n / 1000, key)
                    await unchanged(pilot)
                    ret = (forms(app), written(t.source))

                t.assertEqual(ret, (1, []))

    async def test_click(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test() as pilot:
            await pilot.press('j', 'l')
            app.simulate_key('space')
            await unchanged(pilot)
            ret = forms(app)

        t.assertEqual(ret, 1)

    async def test_no_id(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await pilot.press('G', 'l', 'space')
            await unchanged(pilot)
            ret = (pages(app), shown(app, '#banner'))

        t.assertEqual(ret, ([HOME, TASK], NO_ID))

    async def test_unpainted_page(t) -> None:
        exact_paint_time(t, t.start)
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j')
            app.post_message(key_at(monotonic() - 1, 'l'))
            await pilot.pause()
            for wait in (0, 0.0625):
                await press_at(pilot, t.start + wait, 'space')
                await unchanged(pilot)
                ret.append((forms(app), shown(app, '#message')))

        t.assertEqual(ret, [(0, ''), (1, '')])

    async def test_no_save(t) -> None:
        for label, keys, gap in (
            ('a held space', ['space'] * 40, 0.03125),
            ('a paste without a mark', keys_of(' a lamp\nand a \n'), 0.001),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test() as pilot:
                    await pilot.press('j', 'l')
                    for n, key in enumerate(keys):
                        app.post_message(key_at(t.start + n * gap, key))
                    await unchanged(pilot)
                    ret = (forms(app), written(t.source))

                t.assertEqual(ret, (1, []))
