"""End-to-end tests of an edit whose task another writer changes."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from tests.cli.cli_runner import run_cli
from tests.environment import SOURCE_VAR
from tests.sources import file_texts, source_dir, write

from .apps import shown, todo_app
from .closes import (
    after_real_keys,
    key_at,
    no_quiet_time,
    unchanged,
    until,
    written,
)
from .edit_form_test import LABELS, LINE, NO_CHANGE, OPEN, STORED, TASK
from .form_fields import fill, forms, labels, no_burst, send, sent, typed
from .outline_test import THREE
from .tick_test import events, press_at


class EditChangeTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the comparison before the write of an edit."""

    maxDiff = None

    async def test_changed(t) -> None:
        no_burst(t)
        no_quiet_time(t)
        # A second Enter counts at once.
        t.enterContext(patch('battodo.tui.keys.REPEAT', 0.0))
        title, due, priority, *rest = STORED
        for label, texts, task, name, filled, held in (
            (
                'other fields',
                ['A title'],
                TASK.replace(due, '2026-10-01')
                .replace('[TAGS:home,,yard]', '')
                .replace('[LOE:2] ', '')
                .replace('7d', '1w')
                .replace(LINE, 'A text'),
                'a-list',
                ['A title', '2026-10-01', priority, '', '', '1w', 'A text'],
                '',
            ),
            (
                'the same field',
                ['A title'],
                TASK.replace(title, 'A chore'),
                'a-list',
                ['A title', due, priority, *rest],
                " Where you typed, it holds title 'A chore'.",
            ),
            (
                'an emptied field',
                [title, ''],
                TASK.replace(due, '2026-10-01').replace(title, 'A chore'),
                'a-list',
                ['A chore', '', priority, *rest],
                " Where you typed, it holds due '2026-10-01'.",
            ),
            (
                'another list',
                ['A title'],
                TASK,
                'b-list',
                ['A title', *STORED[1:]],
                '',
            ),
        ):
            with t.subTest(label):
                source, twin = source_dir(t), source_dir(t)
                write(source, 'a-list', TASK, *THREE)
                write(twin, 'a-list')
                write(twin, name, task, *THREE)
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*OPEN)
                    await fill(pilot, *texts)
                    write(source, 'a-list')
                    write(source, name, task, *THREE)
                    before = file_texts(source)
                    await send(pilot)
                    await unchanged(pilot)
                    banner = ' '.join(shown(app, '#banner').split())
                    target = shown(app, '#target')
                    ret = (typed(app), labels(app))
                    refused = file_texts(source)
                    await send(pilot)
                    depth = len(app.screen_stack)
                options = (
                    ['--due', 'None']
                    if texts[0] == title
                    else ['--title', 'A title']
                )
                *_, code = run_cli(
                    ['task', 'ab12cd', 'update', *options],
                    {SOURCE_VAR: str(twin)},
                )

                stored = 'A chore' if 'chore' in task else title
                t.assertEqual(
                    banner,
                    f"'{stored}' is not changed: another writer changed it."
                    f'{held} The fields that you did not change show the new '
                    'values. Press enter again to save',
                )
                t.assertEqual(
                    target,
                    f'Edit task\nTask         {stored}\nList         {name}',
                )
                t.assertEqual(ret, (filled, LABELS))
                t.assertEqual(refused, before)
                t.assertEqual((depth, code), (2, 0))
                t.assertEqual(events(source), events(twin))
                t.assertEqual(
                    file_texts(source)[f'{name}.md'],
                    file_texts(twin)[f'{name}.md'],
                )

    async def test_changed_by_command(t) -> None:
        no_burst(t)
        no_quiet_time(t)
        source = source_dir(t)
        write(source, 'a-list', TASK.replace('[b]', '\u202e'), *THREE)
        app = todo_app(t, source)
        options = ['--due', '2026-10-01', '--tags', 'None', '-p', '5']

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN)
            await fill(pilot, STORED[0], '2026-09-12', STORED[2], 'a')
            *_, code = run_cli(
                ['task', 'ab12cd', 'update', *options],
                {SOURCE_VAR: str(source)},
            )
            await send(pilot)
            await unchanged(pilot)
            banner = ' '.join(shown(app, '#banner').split())
            texts = typed(app)

        t.assertEqual(code, 0)
        t.assertEqual(
            banner,
            "'A \ufffdtask' is not changed: another writer changed it. Where "
            "you typed, it holds due '2026-10-01', no tags. The fields that "
            'you did not change show the new values. Press enter again to '
            'save',
        )
        line = LINE.replace('[b]', '\u202e')
        expected = [STORED[0], '2026-09-12', '5', 'a', *STORED[4:6], line]
        t.assertEqual(texts, expected)
        t.assertEqual(len(written(source)), 1)

    async def test_same_value(t) -> None:
        no_burst(t)
        no_quiet_time(t)
        # A second Enter counts at once.
        t.enterContext(patch('battodo.tui.keys.REPEAT', 0.0))
        source = source_dir(t)
        write(source, 'a-list', TASK, *THREE)
        app = todo_app(t, source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*OPEN)
            await fill(pilot, STORED[0], '2026-10-01')
            write(
                source, 'a-list', TASK.replace(STORED[1], '2026-10-01'), *THREE
            )
            for _ in range(2):
                await send(pilot)
            hint = shown(app, '#banner').splitlines()[-1]
            await pilot.press('escape')
            await unchanged(pilot)
            count = forms(app)

        t.assertEqual((hint, count), (NO_CHANGE, 0))
        t.assertEqual(written(source), [])

    async def test_time_to_read(t) -> None:
        source = source_dir(t)
        write(source, 'a-list', TASK, *THREE)
        clock = t.enterContext(
            patch('battodo.tui.page_screen.monotonic', autospec=True)
        )
        clock.return_value = 0.0
        start = after_real_keys()
        app = todo_app(t, source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter')
            await press_at(pilot, start, 'e')
            await press_at(pilot, start + 1, 'a')
            write(source, 'a-list', TASK.replace('[P:3]', '[P:4]'), *THREE)
            form = app.screen
            app.post_message(key_at(start + 2, 'enter'))
            await until(lambda: app._session.writes)
            await until(lambda: not app._session.writes)
            # The form shows the new priority, and is not painted yet.
            clock.return_value = start + 8
            for time in (7.0, 8.875):
                app.post_message(key_at(start + time, 'enter'))
                await pilot.pause()
                await sent(pilot, form)
            await unchanged(pilot)
            early = (len(written(source)), typed(app))
            app.post_message(key_at(start + 10.25, 'enter'))
            await pilot.pause()
            await sent(pilot, form)
            banner = shown(app, '#banner')

        texts = ['A [b]taska', STORED[1], '4', *STORED[3:]]
        t.assertEqual(early, (0, texts))
        t.assertEqual(banner, "'A [b]task' is changed: title 'A [b]taska'")
        t.assertEqual(len(written(source)), 1)
