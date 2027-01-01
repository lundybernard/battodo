"""A gate of a key with a mock for each part of the form.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from typing import Any
from unittest import TestCase
from unittest.mock import AsyncMock, MagicMock, Mock, create_autospec, patch

from .. import key_gate as module

_ROWS = ('early_click', 'key_in_write', 'keys_wait', 'save_after_text')


def pin_tables(t: TestCase) -> None:
    """Give each row of the tables its own name as its key, or as its text."""
    for name in ('key_gate', 'form_event'):
        names = f'battodo.tui.{name}.names'
        t.enterContext(patch(names, lambda *rows: rows))
    t.enterContext(patch.object(module, 'said', 'said:{}'.format))
    headings = {row: row for row in _ROWS}
    t.enterContext(patch.object(module, 'HEADINGS', headings))


def a_row() -> Mock:
    """A row that a key comes to."""
    return Mock(spec=['takes', 'put'])


def key_gate() -> Any:
    """The gate of a form that shows, with no write and no key before."""
    view = Mock(
        spec=['is_active', 'focused', 'is_fresh', 'run', 'call_next'],
        is_active=True,
        focused='a line',
    )
    view.is_fresh.return_value = True
    view.run_key = AsyncMock(spec=['__call__'])
    path = Mock(spec=module.KeyPath, takes_all=False)
    path.takes_command.return_value = False
    rows = MagicMock(spec=['focused', '__getitem__'], focused=None)
    rows.__getitem__.side_effect = [a_row()].__getitem__
    keys = Mock(spec=module.FormKeys, wait=0.05, last_time=7.0)
    keys.ends_wait.return_value = False
    return module.KeyGate(
        view=view,
        path=path,
        keys=keys,
        rows=rows,
        line=Mock(spec=['line', 'say'], line=''),
        prompt=Mock(spec=module.CommandPrompt, is_open=False),
        session=Mock(spec=module.Session, writes=False),
        key_wait=Mock(spec=module.KeyWait),
        lost=Mock(spec=module.LostKeys, is_in_write=False, is_any=False),
        question=Mock(spec=module.LeaveQuestion, is_open=False),
        note=Mock(spec=['__call__']),
    )


def gate_with(*steps: str) -> Any:
    """A gate with a mock for the kept keys, and for each of its `steps`."""
    gate = key_gate()
    gate._kept = Mock(
        spec=module.KeptKeys, is_open=False, is_cut=False, waits=False
    )
    gate._kept.cut.side_effect = lambda: cut(gate)
    for name in steps:
        setattr(gate, name, create_autospec(getattr(gate, name)))
    return gate


def cut(gate: Any, *args: object) -> None:
    """Cut the kept keys of `gate`: only an open list has a cut."""
    gate._kept.is_cut = gate._kept.is_open
