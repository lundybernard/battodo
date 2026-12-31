"""A path of a key with a mock for each part of the form.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from typing import Any
from unittest import TestCase
from unittest.mock import Mock, patch

from .. import key_path as module

_ROWS = (
    'command_paste',
    'key_in_write',
    'key_too_soon',
    'save_after_text',
)


def pin_tables(t: TestCase) -> None:
    """Give each row of the tables its own name as its key, or as its text."""
    for name in ('key_path', 'form_event'):
        names = f'battodo.tui.{name}.names'
        t.enterContext(patch(names, lambda *rows: rows))
    t.enterContext(patch.object(module, 'said', 'said:{}'.format))
    t.enterContext(patch.object(module, 'shown_key', '<{}>'.format))
    headings = {row: row for row in _ROWS}
    t.enterContext(patch.object(module, 'HEADINGS', headings))


def a_row() -> Mock:
    """A row that a key comes to."""
    return Mock(spec=['has_lines'], has_lines=False)


def key_path() -> Any:
    """A path on a line of a form that shows, with no key before the next."""
    view = Mock(
        spec=[
            'is_active',
            'is_fresh',
            'page',
            'copies',
            'drop_question',
            'quit',
            'refuse_key',
            'run',
            'show_rows',
        ],
        page=Mock(spec=['closes'], closes=True),
        is_active=True,
    )
    view.is_fresh.return_value = True
    view.copies.return_value = False
    keys = Mock(spec=module.FormKeys)
    keys.follows_missed.return_value = False
    rows = Mock(spec=['step_line', 'is_left'], step_line='')
    rows.is_left.return_value = False
    prompt = Mock(
        spec=module.CommandPrompt, typed='', is_open=False, has_action=True
    )
    prompt.take.return_value = ''
    key_wait = Mock(spec=module.KeyWait, is_cut=False, is_command=False)
    key_wait.settle.return_value = False
    question = Mock(spec=module.LeaveQuestion, is_open=False)
    question.asks.return_value = False
    with (
        patch.object(module, 'LineBreak', autospec=True),
        patch.object(module, 'FormMode', autospec=True),
    ):
        path: Any = module.KeyPath(
            view=view,
            keys=keys,
            rows=rows,
            line=Mock(spec=['line', 'say'], line=''),
            help=Mock(spec=['is_open', 'line', 'take'], is_open=False),
            prompt=prompt,
            session=Mock(spec=module.Session, writes=False),
            key_wait=key_wait,
            lost=Mock(spec=module.LostKeys, is_in_write=False),
            question=question,
            note=Mock(spec=['__call__']),
            drop=Mock(spec=['__call__']),
        )
    path._mode.is_edit = False
    return path
