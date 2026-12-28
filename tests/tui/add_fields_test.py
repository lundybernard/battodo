"""End-to-end tests of the effort and the repeat in the forms of an add."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from tests.sources import file_texts

from .apps import painted, shown, todo_app
from .closes import close_source, no_quiet_time, unchanged
from .form_fields import fill, no_burst, rest, send, typed
from .tick_test import SIZES

# The keys that open the form of a new task, and that of a new subtask.
TASK = ('o',)
SUBTASK = ('j', 'enter', 'o')


class AddFieldsTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the fields `Effort` and `Repeat` of an add."""

    def setUp(t) -> None:
        t.source = close_source(t)
        no_burst(t)
        no_quiet_time(t)

    async def test_alone(t) -> None:
        # The id of a new task is random.
        new_task_id = t.enterContext(
            patch('battodo.lists.new_task_id', autospec=True)
        )
        new_task_id.return_value = 'nw01ab'
        end = '[ADDED:2026-08-05] [ID:nw01ab]'
        for keys, texts, line in (
            (TASK, ['A new', *[''] * 3, '5'], f'- [ ] A new [LOE:5] {end}'),
            (
                TASK,
                ['A new', *[''] * 4, '1w'],
                f'- [ ] A new [REPEAT:1w] {end}',
            ),
            (TASK, ['A new'], f'- [ ] A new {end}'),
            (
                SUBTASK,
                ['A new', '', '', '5'],
                '  - [ ] A new [LOE:5] [ID:nw01ab]',
            ),
            (
                SUBTASK,
                ['A new', '', '', '', '1w'],
                '  - [ ] A new [REPEAT:1w] [ID:nw01ab]',
            ),
            (SUBTASK, ['A new'], '  - [ ] A new [ID:nw01ab]'),
        ):
            with t.subTest(texts, keys=keys):
                source = close_source(t)
                app = todo_app(t, source)

                async with app.run_test() as pilot:
                    await pilot.press(*keys)
                    await fill(pilot, *texts)
                    await send(pilot)
                lines = file_texts(source)['a-list.md'].splitlines()

                ret = [each for each in lines if 'A new' in each]
                t.assertEqual(ret, [line])

    async def test_order(t) -> None:
        last = ['Tags         d', 'Effort       e', 'Repeat       f']
        for keys, rows in (
            (TASK, ['Title        a', 'Due          b', 'Priority     c']),
            (SUBTASK, ['Title        a', 'Due          b']),
        ):
            for size in SIZES:
                with t.subTest(keys, size=size):
                    app = todo_app(t, t.source)
                    expected = [*rows, *last, 'Description  g']
                    ret = []

                    async with app.run_test(size=size) as pilot:
                        await pilot.press(*keys)
                        for row in expected:
                            # The field with the cursor stays on the screen.
                            await pilot.press(row[-1])
                            screen = painted(app, 'FormScroll').splitlines()
                            # A scroll bar can stand behind the field.
                            line = screen[app.cursor_position.y][1:34]
                            ret.append(line.rstrip())
                            await pilot.press('tab')

                    t.assertEqual(ret, expected)

    async def test_leave(t) -> None:
        for keys, texts in (
            (TASK, ['', '', '', '', '5', '', '']),
            (TASK, ['', '', '', '', '', '1w', '']),
            (SUBTASK, ['', '', '', '5', '', '']),
            (SUBTASK, ['', '', '', '', '1w', '']),
        ):
            with t.subTest(texts, keys=keys):
                app = todo_app(t, t.source)

                async with app.run_test() as pilot:
                    await pilot.press(*keys)
                    await fill(pilot, *texts)
                    await rest(pilot)
                    await pilot.press('escape')
                    await unchanged(pilot)
                    ret = typed(app)
                    banner = shown(app, '#message')

                t.assertEqual(ret, texts)
                t.assertEqual(
                    banner, 'press escape again to drop what you typed'
                )
