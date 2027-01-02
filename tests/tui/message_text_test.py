"""Tests of the texts that can stand in the message row.

A `:` at the start of the row stands for a command line, so no message and no
stored text can start the row with one.
"""

from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import Mock

from battodo.tui import form_page, key_path, question_screen, task_pane
from battodo.tui.key_table import COMMANDS, TABLE
from battodo.tui.labels import HEADINGS
from tests.pinned_keys import quick_tick
from tests.sources import source_dir, write

from .apps import painted, shown, todo_app
from .closes import after_real_keys
from .outline_test import TASK
from .tick_test import press_at

CHANGE = Mock(spec=['kind'], kind='task')
PAGES = (
    form_page.AdditionPage(CHANGE, 'agent', Mock(spec=[])),
    form_page.EditPage(CHANGE, 'agent', Mock(spec=[])),
    form_page.AnnotationPage(CHANGE, 'agent', Mock(spec=[])),
)
TEXTS = (
    *HEADINGS.values(),
    form_page._LEAVE_AGAIN,
    key_path._QUIT_AGAIN,
    *(page.save_again(':') for page in PAGES),
    form_page._NO_TITLE,
    form_page._NO_NOTE,
    form_page.NO_CHANGE,
    question_screen._PROMPT,
    question_screen.wait_hint('{yes}'),
    task_pane._WAIT,
    task_pane._SECOND,
    *task_pane._NO_SUBTASK.values(),
    task_pane._MOVED,
    task_pane._TALL,
    task_pane._NO_HISTORY,
)


class MessageTextTests(TestCase):
    """Unit tests for the first character of each message."""

    def test_start(t) -> None:
        # A key can be a `:`, so no message starts with the name of a key.
        # The name of a command starts with one.
        starts = (':', *(f'{{{row}}}' for row in (*TABLE, *COMMANDS)))
        ret = [text for text in TEXTS if text.startswith(starts)]
        t.assertEqual(ret, [])


class StoredTextTests(IsolatedAsyncioTestCase):
    """End-to-end tests for a message that names a stored title."""

    async def test_title(t) -> None:
        quick_tick(t)
        source = source_dir(t)
        title = f':wq [b]\u202e{"x" * 100}'
        write(
            source,
            'a-list',
            TASK,
            f'  - [ ] {title} [ID:st01ab]',
            '    - [ ] Below [ID:st02ab]',
        )
        app = todo_app(t, source)
        start = after_real_keys()

        async with app.run_test(size=(120, 24)) as pilot:
            for time, key in enumerate(('j', 'enter', 'j', 'k', 'space')):
                await press_at(pilot, start + time * 3, key)
            top = shown(app, '#banner')
            row = painted(app, '#message').strip()

        cut = f':wq [b]\N{REPLACEMENT CHARACTER}{"x" * 22}…{"x" * 30}'
        t.assertEqual(top, f"'{cut}' has 1 open subtask: tick it first")
        t.assertEqual(row, '')
