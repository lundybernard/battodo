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
# Every stream but task/dd44ee holds an event of the task's own.
_HISTORY = (
    (
        'TaskAdded',
        'task/ab12cd',
        {'delta': {}, 'snapshot': {'title': 'Renew the permit'}},
        '2026-09-01T16:00:00+00:00',
    ),
    (
        'TaskUpdated',
        'task/ab12cd',
        {
            'delta': {
                'title': ['Renew the permit', 'Renew the parking permit']
            },
            'snapshot': {'title': 'Renew the permit'},
            'attrs': {'note': 'Renamed'},
        },
        '2026-09-02T16:00:00+00:00',
    ),
    (
        'TaskCompleted',
        'task/ab12cd',
        {
            'delta': {'done': [False, True]},
            'snapshot': {'title': 'Renew the parking permit'},
            'completed_on': '2026-09-30',
            'attrs': {'cost': '45.00', 'note': 'Renewed online'},
        },
        '2026-10-01T16:00:00+00:00',
    ),
    (
        'TaskCompleted',
        'task/zz99yy',
        {'delta': {'done': [False, True]}, 'snapshot': {'title': 'Water'}},
        '2026-08-01T03:00:00+00:00',
    ),
    (
        'TaskCompleted',
        'task/ab12cd',
        {
            'delta': {'done': [False, True]},
            'snapshot': {'title': 'Print the receipt'},
            'checklist_item': True,
            'completed_on': '2026-10-01',
        },
        '2026-10-01T17:00:00+00:00',
    ),
    (
        'TaskAnnotated',
        'task/ab12cd',
        {
            'snapshot': {'title': 'Renew the parking permit'},
            'attrs': {'note': 'Sticker on the car'},
        },
        '2026-10-02T05:30:00+00:00',
    ),
    (
        'TaskUpdated',
        'task/zz99yy',
        {
            'delta': {'title': ['Water', 'Water the plants']},
            'snapshot': {'title': 'Water'},
        },
        '2026-08-02T16:00:00+00:00',
    ),
    (
        'TaskAdded',
        'task/qq11rr',
        {'delta': {}, 'snapshot': {'title': 'Sweep the deck'}},
        '2026-08-03T16:00:00+00:00',
    ),
    (
        'TaskAdded',
        'task/ee55ff',
        {'delta': {}, 'snapshot': {'title': 'Follow up on ab12cd'}},
        '2026-08-03T16:00:00+00:00',
    ),
    (
        'TaskScratched',
        'task/dd44ee',
        {
            'delta': {'removed': [False, True]},
            'snapshot': {'title': 'Buy nails'},
            'checklist_item': True,
        },
        '2026-08-04T16:00:00+00:00',
    ),
    (
        'TaskAdded',
        'task/pf11pf',
        {'delta': {}, 'snapshot': {'title': 'Paint a fence'}},
        '2026-08-05T16:00:00+00:00',
    ),
    (
        'TaskAdded',
        'task/bp22bp',
        {
            'delta': {},
            'snapshot': {'title': 'Buy paint'},
            'parent': 'pf11pf',
        },
        '2026-08-05T16:00:00+00:00',
    ),
    (
        'TaskCompleted',
        'task/bp22bp',
        {
            'delta': {'done': [False, True]},
            'snapshot': {'title': 'Buy paint', 'list': 'chores'},
            'ancestry': 'Paint a fence > Buy paint',
            'completed_on': '2026-08-06',
        },
        '2026-08-06T16:00:00+00:00',
    ),
    (
        'TaskScratched',
        'task/pf11pf',
        {
            'delta': {'removed': [False, True]},
            'snapshot': {'title': 'Paint a fence', 'list': 'chores'},
            'ancestry': 'Paint a fence',
        },
        '2026-08-07T16:00:00+00:00',
    ),
    (
        'TaskCompleted',
        'task/rx33rx',
        {
            'delta': {'done': [False, True]},
            'snapshot': {'title': 'Rx refill', 'list': 'chores'},
            'completed_on': '2026-08-08',
        },
        '2026-08-08T16:00:00+00:00',
    ),
    (
        'TaskUpdated',
        'task/rx33rx',
        {
            'delta': {'DUE': [None, '2026-09-08'], 'done': [True, False]},
            'snapshot': {'title': 'Rx refill', 'list': 'chores'},
        },
        '2026-08-09T16:00:00+00:00',
    ),
    (
        'TaskUpdated',
        'task/rx33rx',
        {
            'delta': {'DUE': ['2026-09-08', '2026-09-09']},
            'snapshot': {'title': 'Rx refill', 'list': 'chores'},
        },
        '2026-08-10T16:00:00+00:00',
    ),
    (
        'TaskCompleted',
        'task/mf44mf',
        {
            'delta': {'DUE': ['2026-08-11', '2026-08-18']},
            'snapshot': {'title': 'Mop a floor', 'list': 'chores'},
            'ancestry': 'Mop a floor',
            'completed_on': '2026-08-11',
        },
        '2026-08-11T16:00:00+00:00',
    ),
    (
        'TaskUpdated',
        'task/mg55mg',
        {
            'delta': {'title': ['Fix a gate', 'Mend a gate']},
            'snapshot': {'title': 'Fix a gate', 'list': 'chores'},
            'ancestry': 'Fix a gate',
        },
        '2026-08-12T16:00:00+00:00',
    ),
    (
        'TaskCompleted',
        'task/dc66dc',
        {'snapshot': {'title': 'Dust a chair', 'list': 'chores'}},
        '2026-08-13T16:00:00+00:00',
    ),
    (
        'TaskAdded',
        'task/sb77sb',
        {
            'delta': {},
            'snapshot': {'title': 'Sand a board', 'list': 'chores'},
            'parent': 'pf11pf',
        },
        '2026-08-14T16:00:00+00:00',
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
