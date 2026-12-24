"""The shared journal events, and the sources that hold them.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from pathlib import Path
from typing import Any
from unittest import TestCase

from battodo.journal import Event, Journal
from tests.samples import a_source
from tests.sources import source_dir, write

# A list whose top-level task keeps a closed subtask, and a closed
# subtask below that. The titles name the role each line plays.
HELD_LIST = (
    '## Open\n\n'
    '- [ ] A task with a closed step [P:2] [ID:hp01ab]\n'
    '  - [x] A closed step [LOE:1] [ID:ds02cd]\n'
    '    - [x] A closed step below it [LOE:1] [ID:db03ef]\n'
)
# The last snapshot of a finished top-level task with a description, a
# subtask and a subtask with no field.
FINISHED_SNAPSHOT = {
    'title': 'A finished task',
    'done': False,
    'fields': {'P': '2', 'ADDED': '2026-07-01', 'ID': 'ft01ab'},
    'description': 'Its note.',
    'children': [
        {
            'title': 'Its subtask',
            'done': True,
            'fields': {'LOE': '1', 'ID': 'fs02cd'},
        },
        {'title': 'Its fieldless subtask', 'done': True, 'fields': {}},
    ],
    'list': 'a-list',
}
# The finished task as a reopen restores it: closed, each child closed.
FINISHED_BLOCK = [
    '- [x] A finished task [P:2] [ADDED:2026-07-01] [ID:ft01ab]',
    '      Its note.',
    '  - [x] Its subtask [LOE:1] [ID:fs02cd]',
    '  - [x] Its fieldless subtask',
]
# Where a block restored to `a-list` goes: after its last open entry.
RESTORED_INDEX = 13
# Each event of the closed-task journal: type, stream and payload.
_CLOSED_EVENTS = (
    (
        'TaskCompleted',
        'task/fs02cd',
        {
            'delta': {'done': [False, True]},
            'snapshot': {
                'title': 'Its subtask',
                'done': False,
                'fields': {'LOE': '1', 'ID': 'fs02cd'},
                'list': 'a-list',
            },
            'ancestry': 'A finished task > Its subtask',
        },
    ),
    (
        'TaskCompleted',
        'task/ft01ab',
        {
            'delta': {'done': [False, True]},
            'snapshot': {
                'title': 'Its fieldless subtask',
                'done': False,
                'fields': {},
                'list': 'a-list',
            },
            'ancestry': 'A finished task > Its fieldless subtask',
            'checklist_item': True,
        },
    ),
    (
        'TaskCompleted',
        'task/ft01ab',
        {
            'delta': {'done': [False, True]},
            'snapshot': FINISHED_SNAPSHOT,
            'ancestry': 'A finished task',
        },
    ),
    (
        'TaskScratched',
        'task/sc01ab',
        {
            'delta': {'removed': [False, True]},
            'snapshot': {
                'title': 'A scratched task',
                'done': False,
                'fields': {'P': '1', 'ID': 'sc01ab'},
                'list': 'a-list',
            },
            'ancestry': 'A scratched task',
        },
    ),
    (
        'TaskScratched',
        'task/ce01ab',
        {
            'delta': {'removed': [False, True]},
            'snapshot': {
                'title': 'A closed task with every field',
                'done': False,
                'fields': {
                    'P': '2',
                    'DUE': '2026-09-01',
                    'REPEAT': '7d',
                    'TAGS': 'a-tag',
                    'ID': 'ce01ab',
                },
                'description': 'Its description.',
                'list': 'a-list',
            },
            'ancestry': 'A closed task with every field',
        },
    ),
    (
        'TaskCompleted',
        'task/db03ef',
        {
            'delta': {'done': [False, True]},
            'snapshot': {
                'title': 'A closed step below it',
                'done': False,
                'fields': {'LOE': '1', 'ID': 'db03ef'},
                'list': 'a-held-list',
            },
            'ancestry': (
                'A task with a closed step > A closed step > '
                'A closed step below it'
            ),
        },
    ),
    (
        'TaskCompleted',
        'task/ds02cd',
        {
            'delta': {'done': [False, True]},
            'snapshot': {
                'title': 'A closed step',
                'done': False,
                'fields': {'LOE': '1', 'ID': 'ds02cd'},
                'list': 'a-held-list',
            },
            'ancestry': 'A task with a closed step > A closed step',
        },
    ),
    (
        'TaskAdded',
        'task/ls01ab',
        {
            'delta': {},
            'snapshot': {'title': 'A lost subtask', 'fields': {'LOE': '1'}},
            'parent': 'lp00ab',
        },
    ),
    (
        'TaskCompleted',
        'task/ls01ab',
        {
            'delta': {'done': [False, True]},
            'snapshot': {
                'title': 'A lost subtask',
                'fields': {'LOE': '1', 'ID': 'ls01ab'},
                'list': 'a-list',
            },
            'ancestry': 'A lost parent > A lost subtask',
        },
    ),
    (
        'TaskCompleted',
        'task/tw01ab',
        {
            'delta': {'done': [False, True]},
            'snapshot': {
                'title': 'A twin task',
                'fields': {},
                'list': 'a-list',
            },
            'ancestry': 'A twin task',
            'completed_on': '2026-08-01',
        },
    ),
    (
        'TaskCompleted',
        'task/tw02cd',
        {
            'delta': {'done': [False, True]},
            'snapshot': {
                'title': 'A twin task',
                'fields': {},
                'list': 'a-list',
            },
            'ancestry': 'A twin task',
            'completed_on': '2026-08-03',
        },
    ),
)


def a_closed_source(t: TestCase) -> Path:
    """A source whose journal holds _CLOSED_EVENTS, beside HELD_LIST."""
    source = a_source(t)
    held = source / 'a-held-list.md'
    held.write_text(HELD_LIST, encoding='utf-8')
    journal_events(source, *_CLOSED_EVENTS)
    return source


def a_task_close_source(
    t: TestCase, title: str, fields: dict[str, str]
) -> Path:
    """A source whose journal closes the task cl01ab of `a-list`."""
    source = source_dir(t)
    write(source, 'a-list', '- [ ] A task that stays [P:1] [ID:ts01ab]')
    journal_events(source, a_task_close('cl01ab', title, fields))
    return source


def journal_events(source: Path, *events: tuple[str, str, Any]) -> None:
    """Append each of `events`, a type, a stream and a payload, in order."""
    journal = Journal(source)
    for event_type, stream_id, payload in events:
        journal.append(
            event_type,
            stream_id,
            payload,
            actor='agent',
            source_file='a-list.md',
        )


def a_step_close(step_id: str) -> tuple[str, str, Any]:
    """The close of 'A closed step', a subtask whose id is `step_id`."""
    snapshot = {
        'title': 'A closed step',
        'done': False,
        'fields': {'ID': step_id},
        'list': 'a-list',
    }
    payload = {
        'delta': {'done': [False, True]},
        'snapshot': snapshot,
        'ancestry': 'A chore > A closed step',
    }
    return 'TaskCompleted', f'task/{step_id}', payload


def a_task_close(
    task_id: str, title: str, fields: dict[str, str]
) -> tuple[str, str, Any]:
    """The close of a top-level task of `a-list`, on the stream `task_id`."""
    snapshot = {
        'title': title,
        'done': False,
        'fields': fields,
        'list': 'a-list',
    }
    payload = {
        'delta': {'done': [False, True]},
        'snapshot': snapshot,
        'ancestry': title,
    }
    return 'TaskCompleted', f'task/{task_id}', payload


def a_parent_close(
    task_id: str, title: str, step: dict[str, Any], list_name: str = 'a-list'
) -> tuple[str, str, Any]:
    """The close of a task of `list_name` whose record holds `step`."""
    event_type, stream_id, payload = a_task_close(
        task_id, title, {'P': '1', 'ID': task_id}
    )
    snapshot = {**payload['snapshot'], 'children': [step], 'list': list_name}
    return event_type, stream_id, {**payload, 'snapshot': snapshot}


def journaled(source: Path) -> list[tuple[str, str]]:
    """The type and stream of each event the journal of `source` holds."""
    return [
        (event['type'], event['stream_id']) for event in Journal(source).events
    ]


def as_journaled(events: list[Event]) -> list[tuple[str, str]]:
    """The type and stream of each of `events`."""
    return [(event.type, event.stream) for event in events]
