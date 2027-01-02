"""What the tests of the form for a new task do with the program.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from json import loads
from pathlib import Path
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.app import App
from textual.css.query import DOMQuery
from textual.pilot import Pilot
from textual.screen import Screen
from textual.widgets import Input, TextArea

from battodo.tui.app import TodoApp
from battodo.tui.form_field import FormRow
from battodo.tui.forms import FormScreen
from battodo.tui.held_key import KeyWait

from .apps import rendered
from .closes import settled, until


def forms(app: TodoApp) -> int:
    """The count of the forms that stand on the stack of screens."""
    return sum(isinstance(each, FormScreen) for each in app.screen_stack)


def form_rows(app: App[None]) -> DOMQuery[FormRow]:
    """Each row of the form, from the top down."""
    return app.screen.query(FormRow)


def typed(app: TodoApp) -> list[str]:
    """The text of each field of the form, from the top down."""
    return [row.text for row in form_rows(app)]


def focused(app: TodoApp) -> int:
    """The position of the row that has the focus, or -1."""
    rows = [row.has_focus_within for row in form_rows(app)]
    return rows.index(True) if any(rows) else -1


def labels(app: TodoApp) -> list[str]:
    """The label of each field of the form, with the mark on a refused one."""
    return [
        rendered(label)[0].strip() for label in app.screen.query('LineLabel')
    ]


async def manage(
    t: IsolatedAsyncioTestCase, pilot: Pilot[None], *keys: str
) -> None:
    """Press `keys`, the last of which opens the form that closes a task."""
    await pilot.press(*keys)
    await pilot.pause()
    t.assertIsInstance(pilot.app.screen, FormScreen)


def not_saved(label: str) -> str:
    """What the form says of a changed field with this label."""
    return f'{label} is changed, but not saved. ctrl+s saves.'


def no_burst(t: IsolatedAsyncioTestCase) -> None:
    """Let a key that waits act at once, for the rest of a test."""
    t.enterContext(patch('battodo.tui.keys._BURST', 0.0))


async def fill(pilot: Pilot[None], *texts: str) -> None:
    """Put each of `texts` in a field of the form, from the top down."""
    for row, text in zip(form_rows(pilot.app), texts):
        row.fill(text)
    await pilot.pause()


def in_field(app: App[None]) -> bool:
    """Whether the focus is in a field, and not on the line of one."""
    return isinstance(app.focused, (Input, TextArea))


async def edit(pilot: Pilot[None]) -> None:
    """Start the edit of the line with the focus, at any speed of the test."""
    with patch('battodo.tui.keys._BURST', 0.0):
        await pilot.press('enter')
        await until(lambda: in_field(pilot.app))


async def rest(pilot: Pilot[None]) -> None:
    """End the edit without a key, so that a test can time its own keys."""
    for row in form_rows(pilot.app):
        if row.is_edited:
            row.rest()
    await pilot.pause()


async def send(pilot: Pilot[None], key: str = 'ctrl+s') -> None:
    """Press a key that saves, and wait for the end of the write."""
    form = pilot.app.screen
    await pilot.press(key)
    await sent(pilot, form)


async def sent(pilot: Pilot[None], form: Screen[Any]) -> None:
    """Wait until no key waits in `form`, and for the write after it."""
    if isinstance(form, FormScreen):
        wait = key_wait(form)
        await until(lambda: wait._held is None)
    await pilot.pause()
    await settled(pilot)


def key_wait(form: FormScreen) -> KeyWait:
    """The key of `form` that waits for the text of a paste.

    A form without this name raises an error, so no test stops waiting for it.
    """
    return form._key_wait


def added(source: Path) -> list[dict[str, Any]]:
    """What the journal of a source holds of each new task, but its id."""
    text = (source / '.journal' / 'log.jsonl').read_text(encoding='utf-8')
    records = [loads(line) for line in text.splitlines()]
    return [
        {
            'type': record['type'],
            'actor': record['metadata']['actor'],
            'front_end': record['metadata']['front_end'],
            'list': record['payload']['snapshot']['list'],
            'title': record['payload']['snapshot']['title'],
            'fields': {
                name: value
                for name, value in record['payload']['snapshot'][
                    'fields'
                ].items()
                    if name not in ('ID', 'ADDED')
            },
        }
        for record in records
    ]  # fmt: skip
