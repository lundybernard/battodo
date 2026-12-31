"""A path of a key with a mock for each part of the form.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from typing import Any
from unittest import TestCase
from unittest.mock import Mock, patch

from .. import key_path as module

_ROWS = (
    'choose',
    'command_cut',
    'command_paste',
    'edit_first',
    'end_again',
    'key_in_write',
    'key_too_soon',
    'paste_refused',
    'save_after_text',
)


def pin_tables(t: TestCase) -> None:
    """Give each row of the tables its own name as its key, or as its text."""
    for name in ('key_path', 'form_event', 'line_key'):
        names = f'battodo.tui.{name}.names'
        t.enterContext(patch(names, lambda *rows: rows))
    t.enterContext(patch.object(module, 'said', 'said:{}'.format))
    t.enterContext(patch.object(module, 'shown_key', '<{}>'.format))
    headings = {row: row for row in _ROWS}
    t.enterContext(patch.object(module, 'HEADINGS', headings))


def a_row() -> Mock:
    """The row whose field has the focus."""
    return Mock(
        spec=[
            'is_edited',
            'has_lines',
            'takes_letters',
            'refuse_letters',
            'put',
        ],
        is_edited=True,
        has_lines=False,
    )


def key_path() -> Any:
    """A path on a line of a form that shows, with no key before the next."""
    page = Mock(spec=['closes', 'save_again'], closes=True)
    page.save_again.side_effect = 'again:{}'.format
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
        page=page,
        is_active=True,
    )
    view.is_fresh.return_value = True
    view.copies.return_value = False
    keys = Mock(spec=module.FormKeys)
    keys.follows_missed.return_value = False
    rows = Mock(
        spec=['edited', 'has_choice', 'step_line', 'is_left'],
        edited=None,
        has_choice=False,
        step_line='',
    )
    rows.is_left.return_value = False
    prompt = Mock(
        spec=module.CommandPrompt, typed='', is_open=False, has_action=True
    )
    prompt.take.return_value = ''
    key_wait = Mock(spec=module.KeyWait, is_cut=False, is_command=False)
    key_wait.settle.return_value = False
    question = Mock(spec=module.LeaveQuestion, is_open=False)
    question.asks.return_value = False
    with patch.object(module, 'LineBreak', autospec=True):
        return module.KeyPath(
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
