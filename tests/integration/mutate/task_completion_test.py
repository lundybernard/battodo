"""Contract tests for TaskCompletion, against real files."""

from pathlib import Path
from unittest import TestCase

from battodo.mutate.completion import TaskCompletion
from battodo.parser import Ancestry

from .samples import TODAY, a_source, a_stepped_source, a_task

# The fields the recurring task rr01ab gains at its completion on TODAY.
RR01AB_GAINED = {'DUE': '2026-08-15', 'ADDED': '2026-08-08'}


class TaskCompletionTests(TestCase):
    """Contract tests for battodo.mutate.completion.TaskCompletion."""

    def setUp(t) -> None:
        t.source = a_source(t)

    def test_recorded_changes(t) -> None:
        cases = {
            'a completion: the done': (
                record_of(t.source, '9o71lx'),
                {'done': [False, True]},
            ),
            'a recurrence: each field it gains, against its own': (
                record_of(t.source, 'rr01ab', RR01AB_GAINED),
                {
                    'done': [False, True],
                    'DUE': ['2026-08-05', '2026-08-15'],
                    'ADDED': [None, '2026-08-08'],
                },
            ),
            'a rescheduled subtask: the one field it gains': (
                record_of(
                    a_stepped_source(t), 'os01ab', {'DUE': '2026-09-05'}
                ),
                {
                    'done': [False, True],
                    'DUE': ['2026-08-05', '2026-09-05'],
                },
            ),
            'a scratch: the removal': (
                record_of(t.source, '9o71lx', scratched=True),
                {'removed': [False, True]},
            ),
        }
        for name, (record, expected) in cases.items():
            with t.subTest(name):
                ret = record.event
                t.assertEqual(ret.payload['delta'], expected)

    def test_event(t) -> None:
        with t.subTest('the delta, the task as it was, its path, its day'):
            record = record_of(t.source, 'rr01ab', RR01AB_GAINED)

            ret = record.event

            t.assertEqual(
                (ret.type, ret.stream), ('TaskCompleted', 'task/rr01ab')
            )
            t.assertEqual(
                ret.payload,
                {
                    'delta': {
                        'done': [False, True],
                        'DUE': ['2026-08-05', '2026-08-15'],
                        'ADDED': [None, '2026-08-08'],
                    },
                    'snapshot': {
                        'list': 'a-list',
                        'title': 'A recurring task',
                        'done': False,
                        'fields': {
                            'P': '3',
                            'DUE': '2026-08-05',
                            'REPEAT': '7d',
                            'ID': 'rr01ab',
                        },
                        'children': [
                            {
                                'title': 'A subtask that does not recur',
                                'done': False,
                                'fields': {'LOE': '1'},
                            },
                        ],
                    },
                    'ancestry': 'A recurring task',
                    'completed_on': '2026-08-08',
                },
            )

        with t.subTest('the attributes it is given'):
            record = record_of(t.source, '9o71lx', attrs={'cost': '45.00'})
            ret = record.event
            t.assertEqual(ret.payload['attrs'], {'cost': '45.00'})


def record_of(
    source: Path,
    task_id: str,
    recurrence_fields: dict[str, str] | None = None,
    attrs: dict[str, str] | None = None,
    scratched: bool = False,
) -> TaskCompletion:
    """The record of a close of the task `task_id` names, on TODAY."""
    ancestry = Ancestry(a_task(source, task_id, TODAY).ancestry)
    ids = {ancestry.node.raw_index: task_id}
    gained = recurrence_fields or {}
    return TaskCompletion(
        ancestry, ids, gained, TODAY, 'a-list', attrs, scratched
    )
