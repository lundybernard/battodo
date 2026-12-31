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
    'edit_first',
    'end_again',
    'paste_refused',
)


def pin_tables(t: TestCase) -> None:
    """Give each row of the tables its own name as its key, or as its text."""
    for name in ('key_path', 'form_event', 'line_key'):
        names = f'battodo.tui.{name}.names'
        t.enterContext(patch(names, lambda *rows: rows))
    t.enterContext(patch.object(module, 'said', 'said:{}'.format))
    headings = {row: row for row in _ROWS}
    t.enterContext(patch.object(module, 'HEADINGS', headings))


def a_row() -> Mock:
    """The row whose field has the focus."""
    return Mock(
        spec=[
            'has_lines',
            'takes_letters',
            'refuse_letters',
            'put',
        ],
        has_lines=False,
    )


def key_path() -> Any:
    """A path on a line of a form that shows, with no key before the next."""
    page = Mock(spec=['closes', 'save_again'], closes=True)
    page.save_again.side_effect = 'again:{}'.format
    view = Mock(
        spec=[
            'page',
            'drop_question',
            'run',
        ],
        page=page,
    )
    keys = Mock(spec=module.FormKeys)
    rows = Mock(
        spec=['edited', 'has_choice', 'step_line'],
        edited=None,
        has_choice=False,
        step_line='',
    )
    key_wait = Mock(spec=module.KeyWait, is_cut=False)
    key_wait.settle.return_value = False
    with patch.object(module, 'LineBreak', autospec=True):
        return module.KeyPath(
            view=view,
            keys=keys,
            rows=rows,
            line=Mock(spec=['line', 'say'], line=''),
            key_wait=key_wait,
        )
