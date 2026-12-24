"""Behavioral tests for the replay of late, lost, and repeated records."""

from typing import Any
from unittest import TestCase

from tests.journals import (
    CHILD,
    PARENT,
    TASK,
    a_list,
    a_record,
    an_import,
    replayed,
)

# The change of a close, and the change of a reopen.
DONE = {'done': [False, True]}
OPENED = {'done': [True, False]}
# A subtask, its parent, and a second subtask of that parent.
STEP = {'title': 'A step', 'done': False, 'fields': {'ID': 'step11'}}
LOST = {
    'title': 'Lost',
    'done': False,
    'fields': {'ID': 'lostid'},
    'list': 'a-list',
}
OTHER = {'title': 'Other', 'done': False, 'fields': {'ID': 'other1'}}
# A change of the parent, which holds the subtask in its snapshot.
RETITLED = a_record(
    'TaskUpdated',
    'lostid',
    delta={'title': ['Lost', 'Found']},
    snapshot={**LOST, 'children': [STEP, OTHER]},
)


class LateRecordTests(TestCase):
    """Behavioral tests for battodo.projection.Projection.lists.

    In each case a record is late, lost, or made twice by two hosts.
    """

    def setUp(t) -> None:
        t.imported = an_import('a-list', a_list(PARENT, CHILD, TASK))

    def test_second_close_has_no_effect(t) -> None:
        completion = a_record('TaskCompleted', 'atask1', delta=DONE)
        child_completion = a_record('TaskCompleted', 'child1', delta=DONE)
        child_scratch = a_record('TaskScratched', 'child1', delta=DONE)
        cases = {
            'the second completion has no effect': (
                in_order(completion, completion),
                a_list(PARENT, CHILD),
            ),
            'a scratch after a completion has no effect': (
                in_order(child_completion, child_scratch),
                a_list(PARENT, '  - [x] A child [ID:child1]', TASK),
            ),
        }
        for name, (events, expected) in cases.items():
            with t.subTest(name):
                ret = replayed([t.imported, *events])
                t.assertEqual(ret, {'a-list': expected})

    def test_first_new_due_date_counts(t) -> None:
        first = {**DONE, 'DUE': ['2026-10-02', '2026-10-09']}
        second = {**DONE, 'DUE': ['2026-10-02', '2026-10-12']}
        events = in_order(
            a_record('TaskCompleted', 'parent', delta=first),
            a_record('TaskCompleted', 'parent', delta=second),
        )

        ret = replayed([t.imported, *events])

        expected = a_list(
            '- [ ] A parent [DUE:2026-10-09] [REPEAT:7d] [ID:parent]', TASK
        )
        t.assertEqual(ret, {'a-list': expected})

    def test_later_microsecond_counts_not_the_greater_id(t) -> None:
        later = a_record('TaskUpdated', 'atask1', delta={'P': ['3', '1']})
        later['occurred_at'] = '2026-10-02T08:30:00.000002+00:00'
        earlier = a_record('TaskUpdated', 'atask1', delta={'P': ['3', '2']})

        ret = replayed([t.imported, *in_order(later, earlier)])

        expected = a_list(PARENT, CHILD, '- [ ] A task [P:1] [ID:atask1]')
        t.assertEqual(ret, {'a-list': expected})

    def test_greater_id_counts_in_one_instant(t) -> None:
        """The journal holds the record with the greater id first."""
        lesser, greater = in_order(
            a_record('TaskUpdated', 'atask1', delta={'P': ['3', '2']}),
            a_record('TaskUpdated', 'atask1', delta={'P': ['3', '1']}),
        )

        ret = replayed([t.imported, greater, lesser])

        expected = a_list(PARENT, CHILD, '- [ ] A task [P:1] [ID:atask1]')
        t.assertEqual(ret, {'a-list': expected})

    def test_change_of_a_closed_task_changes_no_list(t) -> None:
        scratch = a_record('TaskScratched', 'atask1', delta=DONE)
        change = a_record('TaskUpdated', 'atask1', delta={'P': ['3', '1']})

        ret = replayed([t.imported, *in_order(scratch, change)])

        t.assertEqual(ret, {'a-list': a_list(PARENT, CHILD)})

    def test_subtask_of_a_closed_parent_comes_back_with_the_parent(t) -> None:
        events = in_order(
            a_record('TaskCompleted', 'atask1', delta=DONE),
            step_added('atask1'),
            a_record('TaskUpdated', 'atask1', delta=OPENED),
        )

        ret = replayed([t.imported, *events])

        expected = a_list(PARENT, CHILD, TASK, '  - [ ] A step [ID:step11]')
        t.assertEqual(ret, {'a-list': expected})

    def test_subtask_of_an_unknown_parent_goes_to_the_top_level(t) -> None:
        events = in_order(step_added('gone11'))

        ret = replayed([t.imported, *events])

        expected = a_list(PARENT, CHILD, TASK, '- [ ] A step [ID:step11]')
        t.assertEqual(ret, {'a-list': expected})

    def test_subtask_goes_below_a_parent_that_comes_later(t) -> None:
        late_add = a_record(
            'TaskAdded',
            'lostid',
            delta={'ID': [None, 'lostid']},
            snapshot=LOST,
        )
        late_add['occurred_at'] = '2026-10-02T08:30:00.000002+00:00'
        closed_step = {**STEP, 'done': True}
        step_reopen = a_record(
            'TaskUpdated',
            'step11',
            delta=OPENED,
            snapshot={**closed_step, 'list': 'a-list'},
        )
        parent_reopen = a_record(
            'TaskUpdated',
            'lostid',
            delta=OPENED,
            snapshot={**LOST, 'done': True, 'children': [closed_step]},
        )
        found = [
            '- [ ] Found [ID:lostid]',
            '  - [ ] A step [ID:step11]',
            '  - [ ] Other [ID:other1]',
        ]
        reopened = ['- [ ] Lost [ID:lostid]', '  - [ ] A step [ID:step11]']
        cases = {
            'a subtask goes below its parent, whose add is lost': (
                in_order(step_added('lostid'), RETITLED),
                found,
            ),
            'a subtask goes below its parent, whose add is late': (
                in_order(late_add, step_added('lostid'), RETITLED),
                found,
            ),
            'a subtask that reopens before its parent goes below it': (
                in_order(step_reopen, parent_reopen),
                reopened,
            ),
        }
        for name, (events, lines) in cases.items():
            with t.subTest(name):
                expected = a_list(PARENT, CHILD, TASK, *lines)

                ret = replayed([t.imported, *events])

                t.assertEqual(ret, {'a-list': expected})

    def test_closed_subtask_leaves_the_list_with_its_parent(t) -> None:
        """A subtask closes, and then its parent, whose add is lost."""
        events = in_order(
            step_added('lostid'),
            RETITLED,
            a_record('TaskCompleted', 'step11', delta=DONE),
            a_record('TaskCompleted', 'lostid', delta=DONE),
        )

        ret = replayed([t.imported, *events])

        t.assertEqual(ret, {'a-list': a_list(PARENT, CHILD, TASK)})


def in_order(*records: dict[str, Any]) -> list[dict[str, Any]]:
    """The records, with event ids that sort in the order given."""
    return [
        {**record, 'event_id': f'event-{place}'}
        for place, record in enumerate(records)
    ]


def step_added(parent: str) -> dict[str, Any]:
    """The add of the subtask below the task `parent`."""
    return a_record(
        'TaskAdded',
        'step11',
        delta={'ID': [None, 'step11']},
        snapshot={**STEP, 'list': 'a-list'},
        parent=parent,
    )
