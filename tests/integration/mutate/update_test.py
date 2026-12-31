"""Contract tests for Update, against real files."""

from unittest import TestCase

from battodo.mutate.changeset import Changeset
from battodo.refusal import RefusalError
from battodo.selector import SelectionError
from tests.events import as_journaled, journaled
from tests.samples import (
    A_LIST,
    A_TASK,
    A_TASK_CHILDREN,
    AUTHOR,
    TODAY,
    TWO_ID_TASKS,
    a_source,
    a_task,
    an_id_choice,
    update_of,
    without,
)
from tests.sources import source_dir
from tests.sources import write as write_list

RENAMED_TASK = (
    '- [ ] A renamed task [P:5] [LOE:8] [ADDED:2026-07-06] [ID:ta01ab] '
    '[DUE:2026-09-01]'
)


class UpdateTests(TestCase):
    """Contract tests for battodo.mutate.Update."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_source(t)
        t.id_choice = an_id_choice(t)
        t.up = update_of(
            a_task(t.source, 'ta01ab', TODAY),
            {'P': '5', 'DUE': '2026-09-01'},
            title='A renamed task',
        )

    def test_write(t) -> None:
        t.up.write(AUTHOR)

        written = (t.source / 'a-list.md').read_text(encoding='utf-8')

        # The list holds the text the update derives, the journal its
        # event.
        t.assertEqual(written, A_LIST.replace(A_TASK, RENAMED_TASK))
        t.assertEqual(journaled(t.source), as_journaled(t.up.events))

    def test_lists(t) -> None:
        with t.subTest('the fields and title written, every other line kept'):
            ret = t.up.lists
            text = A_LIST.replace(A_TASK, RENAMED_TASK)
            t.assertEqual(ret, {t.source / 'a-list.md': text})

    def test_node(t) -> None:
        with t.subTest('the task the selector names'):
            ret = t.up.node
            t.assertEqual(ret.raw, A_TASK)

        with t.subTest('a subtask with no field'):
            dated = update_of(
                a_task(t.source, 'A fieldless subtask', TODAY),
                {'DUE': '2026-09-01'},
                title='A renamed task',
            )

            ret = dated.node

            t.assertEqual(ret.raw, '  - [ ] A fieldless subtask')

        # `update_item` gives the same refusal, but from a `Reopen`.
        with t.subTest('a selector that names no task'):
            missing = update_of(a_task(t.source, 'nothing', TODAY), {'P': '5'})

            with t.assertRaises(SelectionError) as caught:
                _ = missing.node

            t.assertEqual(
                str(caught.exception), "no open task matches 'nothing'"
            )

    def test_path(t) -> None:
        with t.subTest('the list of the task, where no list is named'):
            ret = t.up.path
            t.assertEqual(ret, t.source / 'a-list.md')

    def test_entry(t) -> None:
        ret = t.up.entry
        t.assertEqual(ret, RENAMED_TASK)

    def test_move(t) -> None:
        """A move writes the list the task joins, then the list it leaves.

        The task moves with its subtasks and with its new description, which
        is longer than the one it replaces.
        """
        moved = update_of(
            a_task(t.source, 'ta01ab', TODAY),
            {},
            description='A first line.\nA second line.\nA third line.',
            list_name='another-list',
        )

        ret = Changeset.from_mutation(moved)._ordered

        joined = (
            '# Another list\n\n## Open\n'
            '- [ ] A task [P:4] [LOE:8] [ADDED:2026-07-06] [ID:ta01ab]\n'
            '      A first line.\n'
            '      A second line.\n'
            '      A third line.\n'
            '  - [ ] A subtask of it [LOE:2]\n'
            '  - [ ] A fieldless subtask\n'
        )
        in_order = [
            (t.source / 'another-list.md', joined),
            (t.source / 'a-list.md', without(A_LIST, 4, 5, 6, 7)),
        ]
        t.assertEqual(ret, in_order)

    def test_nothing_named(t) -> None:
        """An update that names nothing is refused before its selector."""
        unnamed = update_of(a_task(t.source, 'no such task', TODAY), {})

        # A read of the selector raises SelectionError, which the comparison
        # below then reports.
        with t.assertRaises(RefusalError) as caught:
            _ = unnamed.lists

        message = (
            'nothing to update: name a field, a title, a description, '
            'a list or an attribute'
        )
        refusal = (type(caught.exception), str(caught.exception))
        t.assertEqual(refusal, (RefusalError, message))

    def test_events(t) -> None:
        with t.subTest('attributes alone: an empty delta'):
            task = a_task(t.source, 'ta01ab', TODAY)
            unchanged = update_of(task, {}, {'status': 'processing'})

            (event,) = unchanged.events

            t.assertEqual(event.payload['delta'], {})
            t.assertEqual(event.payload['attrs'], {'status': 'processing'})

        with t.subTest('one TaskUpdated: what changed, and from what'):
            ret = t.up.events
            t.assertEqual(
                ret,
                [
                    (
                        'TaskUpdated',
                        'task/ta01ab',
                        {
                            'delta': {
                                'P': ['4', '5'],
                                'DUE': [None, '2026-09-01'],
                                'title': ['A task', 'A renamed task'],
                            },
                            'snapshot': {
                                'list': 'a-list',
                                'title': 'A task',
                                'done': False,
                                'fields': {
                                    'P': '4',
                                    'LOE': '8',
                                    'ADDED': '2026-07-06',
                                    'ID': 'ta01ab',
                                },
                                'description': 'A note that stays put.',
                                'children': A_TASK_CHILDREN,
                            },
                        },
                        None,
                    )
                ],
            )

        # The step has two ids.
        with t.subTest('an update keeps both, on the stream of the second'):
            source = source_dir(t)
            write_list(source, 'a-list', *TWO_ID_TASKS)
            updated = update_of(
                a_task(source, 'A step with two ids', TODAY), {'LOE': '2'}
            )

            (text,) = updated.lists.values()
            (event,) = updated.events

            line = (
                '  - [ ] A step with two ids [ID:id01ab] [ID:id02ab] [LOE:2]'
            )
            t.assertIn(line, text.split('\n'))
            t.assertEqual(event.stream, 'task/id02ab')

        # `update_item` names the fields in an order of its own.
        with t.subTest('the fields as named, the id, the texts, the list'):
            # A second id follows, so a new draw fails on the assertion.
            t.id_choice.side_effect = 'nw01abnw02ab'
            changed = update_of(
                a_task(t.source, 'A task with no id', TODAY),
                {'DUE': '2026-09-01', 'P': '5'},
                title='A renamed task',
                description='A new note.',
                list_name='another-list',
            )

            (event,) = changed.events

            # The journal line keeps the order of the delta.
            delta = list(event.payload['delta'].items())
            in_order = [
                ('DUE', [None, '2026-09-01']),
                ('P', ['2', '5']),
                ('ID', [None, 'nw01ab']),
                ('title', ['A task with no id', 'A renamed task']),
                ('description', [None, 'A new note.']),
                ('list', ['a-list', 'another-list']),
            ]
            t.assertEqual(delta, in_order)
