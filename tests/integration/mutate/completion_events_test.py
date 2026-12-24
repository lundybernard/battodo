"""Contract tests for the events of Completion, against real files."""

from unittest import TestCase

from tests.events import as_journaled
from tests.samples import (
    TWO_ID_TASKS,
    a_no_id_parent_source,
    a_source,
    a_stepped_source,
    an_id_choice,
    completion_of,
    next_id,
    scratch_of,
)
from tests.sources import write as write_list

# Two nested subtasks with no id, where the close of the inner one closes
# the outer one.
UNSTAMPED_TASKS = (
    '- [ ] A chore [P:1] [ID:oc02ab]',
    '  - [ ] An outer step',
    '    - [ ] An inner step',
    '  - [ ] A step that stays open [ID:so02ab]',
)


class CompletionEventsTests(TestCase):
    """Contract tests for battodo.mutate.Completion.events."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_source(t)
        t.id_choice = an_id_choice(t)

    def test_events(t) -> None:
        with t.subTest('one TaskCompleted a completion, deepest first'):
            next_id(t.id_choice, 'st01ab')
            completed = completion_of(t.source, 'A subtask that does not')

            events = completed.events

            t.assertEqual(
                as_journaled(events),
                [
                    ('TaskCompleted', 'task/st01ab'),
                    ('TaskCompleted', 'task/rr01ab'),
                ],
            )

        with t.subTest('a recurrence records its next due date and ADDED'):
            completed = completion_of(t.source, 'A subtask that does not')

            _, ret = completed.events

            t.assertEqual(
                ret.payload['delta'],
                {
                    'done': [False, True],
                    'DUE': ['2026-08-05', '2026-08-15'],
                    'ADDED': [None, '2026-08-08'],
                },
            )

        with t.subTest('a repeating subtask records its next due date alone'):
            completed = completion_of(a_stepped_source(t), 'rs01ab')

            (ret,) = completed.events

            t.assertEqual(
                ret.payload['delta'],
                {'done': [False, True], 'DUE': ['2026-08-05', '2026-08-15']},
            )

        with t.subTest('a fieldless subtask is stamped, then closed'):
            next_id(t.id_choice, 'fs01ab')
            completed = completion_of(t.source, 'A fieldless subtask')

            events = completed.events

            snapshot = {
                'title': 'A fieldless subtask',
                'done': False,
                'fields': {},
                'list': 'a-list',
            }
            t.assertEqual(
                events,
                [
                    (
                        'TaskUpdated',
                        'task/fs01ab',
                        {
                            'delta': {'ID': [None, 'fs01ab']},
                            'snapshot': snapshot,
                        },
                        None,
                    ),
                    (
                        'TaskCompleted',
                        'task/fs01ab',
                        {
                            'delta': {'done': [False, True]},
                            'snapshot': snapshot,
                            'ancestry': 'A task > A fieldless subtask',
                            'completed_on': '2026-08-08',
                        },
                        None,
                    ),
                ],
            )

        with t.subTest('the attributes go on the named task alone'):
            completed = completion_of(
                t.source,
                'A subtask that does not',
                attrs={'a_number': '4.50'},
            )

            child, parent = completed.events

            t.assertEqual(child.payload['attrs'], {'a_number': '4.50'})
            t.assertNotIn('attrs', parent.payload)

        with t.subTest('a fieldless subtask carries its attributes'):
            completed = completion_of(
                t.source,
                'A fieldless subtask',
                attrs={'note': 'a note'},
            )

            _, ret = completed.events

            t.assertEqual(ret.payload['attrs'], {'note': 'a note'})

        with t.subTest('a scratch: one TaskScratched, on its stream'):
            scratched = scratch_of(t.source, 'ta01ab', attrs={'a_number': '0'})

            (ret,) = scratched.events

            t.assertEqual(
                (ret.type, ret.stream), ('TaskScratched', 'task/ta01ab')
            )
            t.assertEqual(ret.payload['delta'], {'removed': [False, True]})
            t.assertEqual(ret.payload['attrs'], {'a_number': '0'})

        with t.subTest('a scratched task with no id takes no stamp'):
            # Its line goes, so no line keeps the new id.
            next_id(t.id_choice, 'sc01ab')
            scratched = scratch_of(t.source, 'A task with no id')

            (ret,) = scratched.events

            t.assertEqual(ret.stream, 'task/sc01ab')

        with t.subTest('a scratched fieldless subtask: a stream of its own'):
            next_id(t.id_choice, 'fs01ab')
            scratched = scratch_of(
                a_no_id_parent_source(t), 'A fieldless subtask to write'
            )

            (ret,) = scratched.events

            t.assertEqual(
                (ret.type, ret.stream), ('TaskScratched', 'task/fs01ab')
            )

        with t.subTest('a task with no title records its empty path'):
            held = t.source / 'a-list.md'
            held.write_text('## Open\n- [ ] [ID:un01aa]\n', encoding='utf-8')
            completed = completion_of(t.source, 'un01aa')

            (ret,) = completed.events

            t.assertEqual(
                ret.payload,
                {
                    'delta': {'done': [False, True]},
                    'snapshot': {
                        'title': '',
                        'done': False,
                        'fields': {'ID': 'un01aa'},
                        'list': 'a-list',
                    },
                    'ancestry': '',
                    'completed_on': '2026-08-08',
                },
            )

        with t.subTest('each stamp before each close, deepest first'):
            t.id_choice.reset_mock()
            t.id_choice.side_effect = 'in01abou01ab'
            write_list(t.source, 'an-unstamped-list', *UNSTAMPED_TASKS)
            completed = completion_of(t.source, 'An inner step')

            events = completed.events

            recorded = [
                (event.type, event.stream, event.payload['snapshot']['title'])
                for event in events
            ]
            t.assertEqual(
                recorded,
                [
                    ('TaskUpdated', 'task/in01ab', 'An inner step'),
                    ('TaskUpdated', 'task/ou01ab', 'An outer step'),
                    ('TaskCompleted', 'task/in01ab', 'An inner step'),
                    ('TaskCompleted', 'task/ou01ab', 'An outer step'),
                ],
            )

        with t.subTest('a line with two ids: the stream of the second'):
            write_list(t.source, 'a-two-id-list', *TWO_ID_TASKS)
            completed = completion_of(t.source, 'A step with two ids')

            events = completed.events

            t.assertEqual(
                as_journaled(events),
                [('TaskCompleted', 'task/id02ab')],
            )
