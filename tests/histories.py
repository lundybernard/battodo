"""A journal of several task streams, and the read of one history.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from pathlib import Path
from unittest import TestCase

from battodo.history import TaskHistory
from battodo.journal import Journal
from tests.environment import TZ
from tests.journals import ENVELOPE, write_journal
from tests.sources import source_dir

# Each event of the history fixture: type, stream, payload, occurred_at.
# Every stream but task/no01ab holds an event of the task's own.
_HISTORY = (
    (
        'TaskAdded',
        'task/tr01ab',
        {'delta': {}, 'snapshot': {'title': 'A task of three'}},
        '2026-09-01T16:00:00+00:00',
    ),
    (
        'TaskUpdated',
        'task/tr01ab',
        {
            'delta': {
                'title': ['A task of three', 'A task renamed, one of three']
            },
            'snapshot': {'title': 'A task of three'},
            'attrs': {'note': 'Renamed'},
        },
        '2026-09-02T16:00:00+00:00',
    ),
    (
        'TaskCompleted',
        'task/tr01ab',
        {
            'delta': {'done': [False, True]},
            'snapshot': {'title': 'A task renamed, one of three'},
            'completed_on': '2026-09-30',
            'attrs': {'a_number': '4.50', 'note': 'A close note'},
        },
        '2026-10-01T16:00:00+00:00',
    ),
    (
        'TaskCompleted',
        'task/do01ab',
        {
            'delta': {'done': [False, True]},
            'snapshot': {'title': 'A bygone title'},
        },
        '2026-08-01T03:00:00+00:00',
    ),
    (
        'TaskCompleted',
        'task/tr01ab',
        {
            'delta': {'done': [False, True]},
            'snapshot': {'title': 'A completed item'},
            'checklist_item': True,
            'completed_on': '2026-10-01',
        },
        '2026-10-01T17:00:00+00:00',
    ),
    (
        'TaskAnnotated',
        'task/tr01ab',
        {
            'snapshot': {'title': 'A task renamed, one of three'},
            'attrs': {'note': 'A later note'},
        },
        '2026-10-02T05:30:00+00:00',
    ),
    (
        'TaskUpdated',
        'task/do01ab',
        {
            'delta': {'title': ['A bygone title', 'A delta one of three']},
            'snapshot': {'title': 'A bygone title'},
        },
        '2026-08-02T16:00:00+00:00',
    ),
    (
        'TaskAdded',
        'task/ao01ab',
        {'delta': {}, 'snapshot': {'title': 'An added one of three'}},
        '2026-08-03T16:00:00+00:00',
    ),
    (
        'TaskAdded',
        'task/qu01ab',
        {'delta': {}, 'snapshot': {'title': 'A quote of tr01ab'}},
        '2026-08-03T16:00:00+00:00',
    ),
    (
        'TaskScratched',
        'task/no01ab',
        {
            'delta': {'removed': [False, True]},
            'snapshot': {'title': 'A scratched item'},
            'checklist_item': True,
        },
        '2026-08-04T16:00:00+00:00',
    ),
    (
        'TaskAdded',
        'task/pt01ab',
        {'delta': {}, 'snapshot': {'title': 'A scratched parent task'}},
        '2026-08-05T16:00:00+00:00',
    ),
    (
        'TaskAdded',
        'task/su01ab',
        {
            'delta': {},
            'snapshot': {'title': 'Its subtask'},
            'parent': 'pt01ab',
        },
        '2026-08-05T16:00:00+00:00',
    ),
    (
        'TaskCompleted',
        'task/su01ab',
        {
            'delta': {'done': [False, True]},
            'snapshot': {'title': 'Its subtask', 'list': 'chores'},
            'ancestry': 'A scratched parent task > Its subtask',
            'completed_on': '2026-08-06',
        },
        '2026-08-06T16:00:00+00:00',
    ),
    (
        'TaskScratched',
        'task/pt01ab',
        {
            'delta': {'removed': [False, True]},
            'snapshot': {'title': 'A scratched parent task', 'list': 'chores'},
            'ancestry': 'A scratched parent task',
        },
        '2026-08-07T16:00:00+00:00',
    ),
    (
        'TaskCompleted',
        'task/rt01ab',
        {
            'delta': {'done': [False, True]},
            'snapshot': {'title': 'A reopened task', 'list': 'chores'},
            'completed_on': '2026-08-08',
        },
        '2026-08-08T16:00:00+00:00',
    ),
    (
        'TaskUpdated',
        'task/rt01ab',
        {
            'delta': {'DUE': [None, '2026-09-08'], 'done': [True, False]},
            'snapshot': {'title': 'A reopened task', 'list': 'chores'},
        },
        '2026-08-09T16:00:00+00:00',
    ),
    (
        'TaskUpdated',
        'task/rt01ab',
        {
            'delta': {'DUE': ['2026-09-08', '2026-09-09']},
            'snapshot': {'title': 'A reopened task', 'list': 'chores'},
        },
        '2026-08-10T16:00:00+00:00',
    ),
    (
        'TaskCompleted',
        'task/rr01ab',
        {
            'delta': {'DUE': ['2026-08-11', '2026-08-18']},
            'snapshot': {'title': 'A recurring task', 'list': 'chores'},
            'ancestry': 'A recurring task',
            'completed_on': '2026-08-11',
        },
        '2026-08-11T16:00:00+00:00',
    ),
    (
        'TaskUpdated',
        'task/ct01ab',
        {
            'delta': {'title': ['A title to change', 'A changed title']},
            'snapshot': {'title': 'A title to change', 'list': 'chores'},
            'ancestry': 'A title to change',
        },
        '2026-08-12T16:00:00+00:00',
    ),
    (
        'TaskCompleted',
        'task/cd01ab',
        {'snapshot': {'title': 'A close with no delta', 'list': 'chores'}},
        '2026-08-13T16:00:00+00:00',
    ),
    (
        'TaskAdded',
        'task/as01ab',
        {
            'delta': {},
            'snapshot': {'title': 'An added subtask', 'list': 'chores'},
            'parent': 'pt01ab',
        },
        '2026-08-14T16:00:00+00:00',
    ),
    (
        'TaskUpdated',
        'task/lc01ab',
        {
            'delta': {},
            'snapshot': {'title': 'A late change', 'list': 'chores'},
            'attrs': {'recorded': 'on its day'},
        },
        '2026-08-15T16:00:00+00:00',
    ),
    (
        'TaskUpdated',
        'task/lc01ab',
        {
            'delta': {},
            'snapshot': {'title': 'A late change', 'list': 'chores'},
            'attrs': {'recorded': 'late'},
            'date': '2026-08-13',
        },
        '2026-08-16T16:00:00+00:00',
    ),
    (
        'TaskCompleted',
        'task/ob01ab',
        {
            'delta': {'done': [False, True]},
            'snapshot': {'title': 'An old close', 'list': 'chores'},
            'completed_on': '2026-08-16',
        },
        '2026-08-17T16:00:00+00:00',
    ),
)


def history_source(t: TestCase) -> Path:
    """A source whose journal holds _HISTORY, removed when the test ends.

    The records are written as they are, because `Journal.append` raises
    a time that is not later than the time before it.
    """
    source = source_dir(t)
    records = [
        ENVELOPE
        | {
            'seq': seq,
            'type': event_type,
            'stream_id': stream_id,
            'payload': payload,
            'occurred_at': occurred_at,
        }
        for seq, (event_type, stream_id, payload, occurred_at) in enumerate(
            _HISTORY, start=1
        )
    ]
    write_journal(source, records)
    return source


def history_of(source: Path, selector: str) -> TaskHistory:
    """The history `selector` names in `source`, read in TZ."""
    return TaskHistory(Journal(source), selector, TZ)
