"""End-to-end tests of the description in the form that adds a task."""

from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.events import Paste

from battodo.tui.form_box import FormBox
from tests.sources import file_texts, source_dir, write

from .apps import footer, painted, rendered, shown, todo_app
from .closes import no_quiet_time, unchanged
from .description_test import shows_cursor
from .form_fields import (
    fill,
    focused,
    forms,
    labels,
    no_burst,
    rest,
    send,
    typed,
)
from .tick_test import events

TASK = '- [ ] A task [ID:ab12cd]'
# The keys to the form, and the empty fields between the title and the box.
HOME = (('o',), [''] * 5)
LIST = (('enter', 'o'), [''] * 5)
SUBTASK = (('j', 'enter', 'o'), [''] * 4)
# What the journal holds of a new task without a description.
NEW_TASK: dict[str, Any] = {
    'delta': {'ADDED': [None, '2026-08-05'], 'ID': [None, 'nw01ab']},
    'snapshot': {
        'title': 'New',
        'done': False,
        'fields': {'ADDED': '2026-08-05', 'ID': 'nw01ab'},
        'list': 'a-list',
    },
}
NEW_SUBTASK: dict[str, Any] = {
    'delta': {'ID': [None, 'nw01ab']},
    'snapshot': {
        'title': 'New',
        'done': False,
        'fields': {'ID': 'nw01ab'},
        'list': 'a-list',
    },
    'parent': 'ab12cd',
}
REDUCED = (
    'The list keeps no blank line, no indent and no tab of a description.'
)


class AddDescriptionTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the last field of the form for a new task."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK)
        no_quiet_time(t)
        no_burst(t)
        # The id of a new task is random.
        new_task_id = t.enterContext(
            patch('battodo.lists.new_task_id', autospec=True)
        )
        new_task_id.return_value = 'nw01ab'

    async def test_record(t) -> None:
        words = ('O', 'n', 'e', 'enter', 'T', 'w', 'o')
        lines = {'description': 'One\nTwo'}
        for label, form, pressed, payload, description in (
            ('a task, on the home page', HOME, words, NEW_TASK, lines),
            ('a task, on a list', LIST, words, NEW_TASK, lines),
            ('a subtask', SUBTASK, words, NEW_SUBTASK, lines),
            ('a task with an empty box', HOME, (), NEW_TASK, {}),
            ('a subtask with an empty box', SUBTASK, (), NEW_SUBTASK, {}),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', TASK)
                app = todo_app(t, source)
                keys, blank = form

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*keys, *'New', 'shift+tab', *pressed)
                    ret = typed(app)
                    await send(pilot, 'ctrl+s')
                    count = forms(app)

                text = description.get('description', '')
                t.assertEqual((ret, count), (['New', *blank, text], 0))
                snapshot = payload['snapshot'] | description
                t.assertEqual(
                    [event['payload'] for event in events(source)],
                    [payload | {'snapshot': snapshot}],
                )

    async def test_page(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('o')
            await fill(pilot, 'New', *[''] * 5, 'One [b]line\nTwo')
            await send(pilot, 'ctrl+s')
            # The cursor stands on the new task.
            await pilot.press('enter')
            ret = shown(app, '#task')

        t.assertIn('\nDescription\n  One [b]line\n  Two', ret)

    async def test_keys(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('o', 'shift+tab')
            box = app.screen.query_one(FormBox)
            hint, place = rendered(box)[0].rstrip(), box.cursor_location
            keys = await footer(pilot)
            await pilot.press('x', 'enter', 'y')
            text = box.raw_text
            await rest(pilot)
            await pilot.press('escape')
            await unchanged(pilot)
            left = (forms(app), shown(app, '#message'))
            await pilot.press('tab')
            field = focused(app)

        t.assertEqual(hint, 'enter starts a line, ctrl+s saves')
        t.assertEqual((place, keys), ((0, 0), ['^s Save', 'esc Done']))
        t.assertEqual((text, field), ('x\ny', 0))
        # A description alone is a text that the user would lose.
        t.assertEqual(left, (1, 'press escape again to drop what you typed'))

    async def test_second_add(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('o')
            await fill(pilot, 'New', *[''] * 5, 'One')
            await send(pilot, 'ctrl+s')
            await pilot.press('o')
            ret = (forms(app), typed(app))

        t.assertEqual(ret, (1, [''] * 7))

    async def test_refused(t) -> None:
        task_line = "description line '- [ ] Two' reads as a task line"
        control = (
            "description line 'A\\x1b line' holds a control character U+001B"
        )
        box, title = ('ctrl+s',), ('tab', 'ctrl+s')
        for label, form, text, sending, reason in (
            ('a task line', HOME, 'One\n- [ ] Two', box, task_line),
            ('the same, from the title', HOME, '- [ ] Two', title, task_line),
            ('the same, a subtask', SUBTASK, '- [ ] Two', box, task_line),
            ('a control character', HOME, 'A\x1b line', box, control),
            ('the same, a subtask', SUBTASK, 'A\x1b line', title, control),
        ):
            with t.subTest(label, text=text):
                source = source_dir(t)
                write(source, 'a-list', TASK)
                before = file_texts(source)
                app = todo_app(t, source)
                keys, blank = form

                async with app.run_test(size=(120, 24)) as pilot:
                    await pilot.press(*keys)
                    await fill(pilot, 'New', *blank, text)
                    await pilot.press('shift+tab', *sending[:-1])
                    await send(pilot, sending[-1])
                    await unchanged(pilot)
                    # An accepted text closes the form, with its fields.
                    ret = (typed(app)[-1:], labels(app)[-1:])
                    has_focus = focused(app) == len(blank) + 1
                    banner = shown(app, '#banner')
                    refused = file_texts(source)
                    await fill(pilot, 'New', *blank, 'One')
                    # The next save counts after another key.
                    await pilot.press('end')
                    await send(pilot, 'ctrl+s')

                t.assertEqual(ret, ([text], ['Description !']))
                t.assertTrue(has_focus)
                message = f"'New' is not added: description: {reason}"
                t.assertEqual(banner, message)
                t.assertEqual(refused, before)
                t.assertEqual(len(events(source)), 1)

    async def test_written_lines(t) -> None:
        for text, note, expected in (
            ('  One\n\n\tTwo', REDUCED, 'One\nTwo'),
            # A paste makes a line feed of each other line break.
            ('One\x0cTwo\u2028Three', '', 'One\nTwo\nThree'),
            ('\n \n', REDUCED, None),
        ):
            with t.subTest(text=text):
                source = source_dir(t)
                write(source, 'a-list', TASK)
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('o', *'New', 'shift+tab')
                    app.post_message(Paste(text))
                    await unchanged(pilot)
                    ret = shown(app, '#reduced')
                    await send(pilot, 'ctrl+s')

                t.assertEqual(ret, note)
                payload: Any = events(source)[0]['payload']
                description = payload['snapshot'].get('description')
                t.assertEqual(description, expected)

    async def test_small_screen(t) -> None:
        for size in ((80, 16), (40, 11)):
            for label, (keys, _) in (('a task', HOME), ('a subtask', SUBTASK)):
                with t.subTest(label, size=size):
                    app = todo_app(t, t.source)

                    async with app.run_test(size=size) as pilot:
                        await pilot.press(*keys, 'shift+tab')
                        await pilot.press('x', 'enter', 'y', 'enter', 'z')
                        screen = painted(app, 'FormScroll')
                        sees = shows_cursor(app)

                    t.assertRegex(screen, r'Description  x *\n +y *\n +z')
                    t.assertTrue(sees)
