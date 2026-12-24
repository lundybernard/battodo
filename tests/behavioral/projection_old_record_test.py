"""Behavioral tests for the replay of the records that an older btodo wrote."""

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

# The state of `A task` in an old snapshot: no description, no children.
TASK_SNAPSHOT = {
    'title': 'A task',
    'done': False,
    'fields': {'P': '3', 'ID': 'atask1'},
    'list': 'a-list',
}
CLOSED_SNAPSHOT = {**TASK_SNAPSHOT, 'done': True}


class OldRecordTests(TestCase):
    """Behavioral tests for battodo.projection.Projection.lists.

    Each case replays one shape of record that an older btodo wrote.
    """

    def setUp(t) -> None:
        t.imported = an_import('a-list', a_list(PARENT, CHILD, TASK))

    def test_close_or_scratch_takes_the_task_out_of_its_list(t) -> None:
        close = a_record(
            'TaskCompleted',
            'atask1',
            delta={'done': [False, True]},
            snapshot=TASK_SNAPSHOT,
        )
        scratch = a_record(
            'TaskScratched', 'atask1', delta={'removed': [False, True]}
        )
        cases = {
            'a close without its day and its ancestry': close,
            'a scratch': scratch,
        }
        for name, record in cases.items():
            with t.subTest(
                f'the replay gives the expected list after: {name}'
            ):
                ret = replayed([t.imported, record])
                t.assertEqual(ret, {'a-list': a_list(PARENT, CHILD)})

    def test_place_and_hash_keys_have_no_effect(t) -> None:
        """A record with a place and with empty hash keys changes its field."""
        update = a_record(
            'TaskUpdated',
            'atask1',
            delta={'P': ['3', '1']},
            snapshot=TASK_SNAPSHOT,
        )
        record = {
            **update,
            'seq': 1,
            'stream_seq': 9,
            'prev_hash': None,
            'hash': None,
        }

        ret = replayed([t.imported, record])

        expected = a_list(PARENT, CHILD, '- [ ] A task [P:1] [ID:atask1]')
        t.assertEqual(ret, {'a-list': expected})

    def test_completion_with_a_new_due_date_keeps_the_task_open(t) -> None:
        record = a_record(
            'TaskCompleted',
            'parent',
            delta={
                'done': [False, True],
                'DUE': ['2026-10-02', '2026-10-09'],
                'ADDED': [None, '2026-10-02'],
            },
        )

        ret = replayed([t.imported, record])

        expected = a_list(
            '- [ ] A parent [DUE:2026-10-09] [REPEAT:7d] [ID:parent] '
            '[ADDED:2026-10-02]',
            TASK,
        )
        t.assertEqual(ret, {'a-list': expected})

    def test_close_of_a_child_on_its_parents_stream_has_no_effect(t) -> None:
        record = a_record(
            'TaskCompleted',
            'parent',
            delta={'done': [False, True]},
            checklist_item=True,
        )

        ret = replayed([t.imported, record])

        t.assertEqual(ret, {'a-list': a_list(PARENT, CHILD, TASK)})

    def test_note_and_bump_change_no_list(t) -> None:
        note = a_record('TaskAnnotated', 'atask1', snapshot=TASK_SNAPSHOT)
        bump = a_record(
            'TaskBumped',
            'atask1',
            delta={'BUMPED': [None, '2026-10-02']},
            snapshot=TASK_SNAPSHOT,
        )
        for name, record in {'a note': note, 'a bump': bump}.items():
            with t.subTest(
                f'the replay gives the expected list after: {name}'
            ):
                ret = replayed([t.imported, record])
                t.assertEqual(ret, {'a-list': a_list(PARENT, CHILD, TASK)})

    def test_backfill_adds_a_field_to_a_task_of_the_import(t) -> None:
        record = a_record(
            'TaskAdded',
            'atask1',
            delta={'ADDED': [None, '2026-10-02']},
            snapshot=TASK_SNAPSHOT,
            backfilled=True,
        )

        ret = replayed([t.imported, record])

        expected = a_list(PARENT, CHILD, f'{TASK} [ADDED:2026-10-02]')
        t.assertEqual(ret, {'a-list': expected})

    def test_record_gives_an_id_to_a_task_that_had_none(t) -> None:
        backfill = a_record(
            'TaskAdded',
            'newid1',
            delta={'ADDED': [None, '2026-10-02']},
            snapshot={
                'title': 'A late task',
                'done': False,
                'fields': {'P': '1'},
                'list': 'a-list',
            },
            backfilled=True,
        )
        identified = a_record(
            'TaskUpdated',
            'newid1',
            delta={'ID': ['', 'newid1']},
            snapshot={
                'title': 'A late task',
                'done': False,
                'fields': {'ID': '', 'P': '1'},
                'list': 'a-list',
            },
        )
        cases = {
            'a backfill of a task that had no id': (
                backfill,
                '- [ ] A late task [P:1] [ADDED:2026-10-02] [ID:newid1]',
            ),
            'an id for a task that had an empty one': (
                identified,
                '- [ ] A late task [ID:newid1] [P:1]',
            ),
        }
        for name, (record, line) in cases.items():
            with t.subTest(
                f'the replay gives the expected list after: {name}'
            ):
                expected = a_list(PARENT, CHILD, TASK, line)

                ret = replayed([t.imported, record])

                t.assertEqual(ret, {'a-list': expected})

    def test_reopen_of_a_task_closed_before_import_lists_it(t) -> None:
        snapshot = {
            **CLOSED_SNAPSHOT,
            'title': 'An old task',
            'fields': {'BUMPED': '2026-08-13', 'ID': 'oldid1'},
        }
        record = a_record(
            'TaskUpdated',
            'oldid1',
            delta={'done': [True, False]},
            snapshot=snapshot,
        )

        ret = replayed([t.imported, record])

        expected = a_list(
            PARENT,
            CHILD,
            TASK,
            '- [ ] An old task [BUMPED:2026-08-13] [ID:oldid1]',
        )
        t.assertEqual(ret, {'a-list': expected})

    def test_change_of_a_task_closed_before_import_has_no_effect(t) -> None:
        record = a_record(
            'TaskUpdated',
            'oldid1',
            delta={'P': ['3', '1']},
            snapshot=CLOSED_SNAPSHOT,
        )

        ret = replayed([t.imported, record])

        t.assertEqual(ret, {'a-list': a_list(PARENT, CHILD, TASK)})

    def test_snapshot_without_a_list_changes_no_list(t) -> None:
        record = a_record(
            'TaskUpdated',
            'oldid1',
            delta={'done': [True, False]},
            snapshot={'title': 'Old', 'done': True, 'fields': {}},
        )

        ret = replayed([t.imported, record])

        t.assertEqual(ret, {'a-list': a_list(PARENT, CHILD, TASK)})

    def test_new_due_date_lists_a_task_that_no_add_holds(t) -> None:
        record = a_record(
            'TaskCompleted',
            'lostid',
            delta={
                'done': [False, True],
                'DUE': ['2026-10-02', '2026-10-09'],
            },
            snapshot={
                'title': 'A lost task',
                'done': False,
                'fields': {'DUE': '2026-10-02', 'ID': 'lostid'},
                'list': 'a-list',
            },
        )

        ret = replayed([t.imported, record])

        expected = a_list(
            PARENT,
            CHILD,
            TASK,
            '- [ ] A lost task [DUE:2026-10-09] [ID:lostid]',
        )
        t.assertEqual(ret, {'a-list': expected})

    def test_event_from_before_the_import_has_no_effect(t) -> None:
        record = a_record(
            'TaskCompleted',
            'atask1',
            delta={'done': [False, True]},
            snapshot=TASK_SNAPSHOT,
        )
        record['occurred_at'] = '2026-09-30T23:59:59.999999+00:00'

        ret = replayed([t.imported, record])

        t.assertEqual(ret, {'a-list': a_list(PARENT, CHILD, TASK)})

    def test_second_import_replaces_the_list(t) -> None:
        record = an_import(
            'a-list',
            a_list(TASK),
            occurred_at='2026-10-02T00:00:00+00:00',
        )

        ret = replayed([t.imported, record])

        t.assertEqual(ret, {'a-list': a_list(TASK)})


class UnidentifiedSubtaskTests(TestCase):
    """Behavioral tests for battodo.projection.Projection.lists.

    A reopen shows a subtask twice where its parent closed while the
    subtask had no id. The snapshot of the parent then holds no id for it,
    so the record of the subtask does not find it.
    """

    def test_reopen_shows_a_subtask_that_had_no_id_twice(t) -> None:
        child = {'title': 'A step', 'done': True, 'fields': {}}
        parent = {
            'title': 'An old task',
            'done': True,
            'fields': {'ID': 'oldid1'},
            'children': [child],
            'list': 'a-list',
        }
        events = [
            an_import('a-list', a_list(TASK)),
            a_record(
                'TaskUpdated',
                'oldid1',
                delta={'done': [True, False]},
                snapshot=parent,
            ),
            a_record(
                'TaskUpdated',
                'stepid',
                delta={'ID': [None, 'stepid'], 'done': [True, False]},
                snapshot={**child, 'list': 'a-list'},
                ancestry='An old task > A step',
            ),
        ]

        ret = replayed(events)

        t.assertEqual(
            ret,
            {
                'a-list': a_list(
                    TASK,
                    '- [ ] An old task [ID:oldid1]',
                    '  - [x] A step',
                    '- [ ] A step [ID:stepid]',
                )
            },
        )
