from io import TextIOWrapper
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, PropertyMock, call, patch, sentinel

from ...tests.samples import (
    GIVEN_DAY,
    LIST_PATH,
    SOURCE,
    TODAY,
    TaskNode,
    ancestry_of,
    child_node,
    parent_node,
)
from ..changeset import (
    Changeset,
    CompletedLog,
    Event,
    LogEntry,
    TaskCompletion,
)

SRC = 'battodo.mutate.changeset'


class CompletedLogTests(TestCase):
    """Unit tests for battodo.mutate.CompletedLog."""

    def setUp(t) -> None:
        t.cl = CompletedLog(SOURCE)

    def test_path(t) -> None:
        ret = t.cl.path
        t.assertEqual(ret, SOURCE / 'completed.md')

    @patch.object(CompletedLog, 'path', new_callable=PropertyMock)
    def test_lead(t, path: PropertyMock) -> None:
        log = MagicMock(spec=Path)
        log.exists.return_value = True
        path.return_value = log

        cases = {
            'a log that ends on a newline': ('# A log\n', ''),
            'an empty log': ('', ''),
            'a log that ends mid-line gains a newline': ('# A log', '\n'),
        }
        for name, (text, expected) in cases.items():
            with t.subTest(name):
                log.read_text.return_value = text
                ret = t.cl.lead
                t.assertEqual(ret, expected)

        with t.subTest('a log that is not there yet'):
            log.exists.return_value = False
            log.read_text.reset_mock()

            ret = t.cl.lead

            t.assertEqual(ret, '')
            log.read_text.assert_not_called()

    @patch.object(CompletedLog, 'lead', new_callable=PropertyMock)
    @patch.object(CompletedLog, 'path', new_callable=PropertyMock)
    def test_append(t, path: PropertyMock, lead: PropertyMock) -> None:
        log = MagicMock(spec=Path)
        handle = MagicMock(spec=TextIOWrapper)
        log.open.return_value.__enter__.return_value = handle
        path.return_value = log
        lead.return_value = '\n'

        with t.subTest('the entries, after the lead, one per line'):
            t.cl.append(['a record', 'another record'])

            log.open.assert_called_once_with('a', encoding='utf-8')
            handle.write.assert_called_once_with(
                '\na record\nanother record\n'
            )

        with t.subTest('no entry: the log is not opened'):
            log.open.reset_mock()
            t.cl.append([])
            log.open.assert_not_called()


class ChangesetTests(TestCase):
    """Unit tests for battodo.mutate.Changeset."""

    def setUp(t) -> None:
        t.path = MagicMock(spec=Path)
        t.path.name = 'a-list.md'
        t.path.read_text.return_value = 'the list as read'
        t.other = MagicMock(spec=Path)
        t.other.read_text.return_value = 'the other list as read'
        t.events = [
            Event('TaskUpdated', 'task/pp02cd', sentinel.stamp),
            Event('TaskAdded', 'task/cc03ef', sentinel.added),
        ]
        t.cs = Changeset(
            {
                t.path: 'the list as written',
                t.other: 'the other list as written',
            },
            ['a record'],
            t.events,
            t.path,
            SOURCE,
        )

    def test_from_mutation(t) -> None:
        members = ['lists', 'entries', 'events', 'path', 'source']
        values = [{LIST_PATH: 'the list'}, ['a record'], t.events, LIST_PATH]
        mutation = MagicMock(spec=members)
        # Each read of the write object goes on one record, in order.
        reads = MagicMock(spec=members)
        for name, value in zip(members, [*values, SOURCE]):
            read = PropertyMock(return_value=value)
            setattr(type(mutation), name, read)
            reads.attach_mock(read, name)
        every_read = [getattr(call, name)() for name in members]

        with t.subTest('each value, the lists first, the source last'):
            ret = Changeset.from_mutation(mutation)

            t.assertEqual(reads.mock_calls, every_read)
            t.assertEqual(
                [ret.lists, ret.entries, ret.events, ret.path, ret.source],
                [*values, SOURCE],
            )

        refused = {
            'a refused list: nothing else is read': 1,
            'a refused record: no event is read': 2,
            'a refused event: nothing after it is read': 3,
        }
        for name, count in refused.items():
            with t.subTest(name):
                reads.reset_mock()
                refusal = getattr(reads, members[count - 1])
                refusal.side_effect = ValueError('refused')

                with t.assertRaises(ValueError):
                    Changeset.from_mutation(mutation)

                t.assertEqual(reads.mock_calls, every_read[:count])
                refusal.side_effect = None

    @patch(f'{SRC}.Journal', autospec=True)
    @patch(f'{SRC}.CompletedLog', autospec=True)
    def test_write(t, completed_log: MagicMock, journal: MagicMock) -> None:
        steps: list[str] = []
        t.path.write_text.side_effect = lambda text: steps.append('list')
        t.other.write_text.side_effect = lambda text: steps.append('other')
        log = completed_log.return_value
        log.append.side_effect = lambda entries: steps.append('log')
        appended = journal.return_value.append
        appended.side_effect = lambda *args, **kwargs: steps.append('event')

        t.cs.write()

        with t.subTest('each list, then the log, then each event'):
            t.assertEqual(steps, ['list', 'other', 'log', 'event', 'event'])

        with t.subTest('each text goes to its list file'):
            t.path.read_text.assert_called_once_with()
            t.path.write_text.assert_called_once_with('the list as written')
            t.other.write_text.assert_called_once_with(
                'the other list as written'
            )

        with t.subTest('the log of the source takes the records'):
            completed_log.assert_called_once_with(SOURCE)
            log.append.assert_called_once_with(['a record'])

        with t.subTest('one append an event, naming the agent and the list'):
            journal.assert_called_once_with(SOURCE)
            t.assertEqual(
                appended.call_args_list,
                [
                    call(
                        'TaskUpdated',
                        'task/pp02cd',
                        sentinel.stamp,
                        actor='agent',
                        source_file='a-list.md',
                    ),
                    call(
                        'TaskAdded',
                        'task/cc03ef',
                        sentinel.added,
                        actor='agent',
                        source_file='a-list.md',
                    ),
                ],
            )

        with t.subTest('the text as read: the list file is left alone'):
            # A second write, to a file that holds the text already.
            steps.clear()
            t.path.read_text.return_value = 'the list as written'

            t.cs.write()

            t.assertEqual(steps, ['other', 'log', 'event', 'event'])


class TaskCompletionTests(TestCase):
    """Unit tests for battodo.mutate.TaskCompletion."""

    def setUp(t) -> None:
        t.node = parent_node()
        t.tc = TaskCompletion(
            ancestry_of(t.node, path='a path'),
            {},
            GIVEN_DAY,
            'a-list',
        )

    @patch.object(TaskNode, 'listed_snapshot', autospec=True)
    @patch.object(TaskCompletion, 'delta', new_callable=PropertyMock)
    def test_payload(t, delta: PropertyMock, snapshot: MagicMock) -> None:
        delta.return_value = sentinel.delta
        snapshot.return_value = sentinel.snapshot

        with t.subTest('the delta, the task as it was, its path, its day'):
            ret = t.tc.payload

            snapshot.assert_called_once_with(t.node, 'a-list')
            t.assertEqual(
                ret,
                {
                    'delta': sentinel.delta,
                    'snapshot': sentinel.snapshot,
                    'ancestry': 'a path',
                    'completed_on': '2026-08-01',
                },
            )

        with t.subTest('the attributes of the named task'):
            t.tc.attrs = {'cost': '45.00'}

            ret = t.tc.payload

            t.assertEqual(
                ret,
                {
                    'delta': sentinel.delta,
                    'snapshot': sentinel.snapshot,
                    'ancestry': 'a path',
                    'attrs': {'cost': '45.00'},
                    'completed_on': '2026-08-01',
                },
            )

    def test_delta(t) -> None:
        with t.subTest('the done'):
            ret = t.tc.delta
            t.assertEqual(ret, {'done': [False, True]})

        with t.subTest('each field the task gains, against its own'):
            t.node.fields['DUE'] = '2026-08-05'
            t.node.fields['ADDED'] = '2026-07-06'
            t.tc.recurrence_fields = {
                'DUE': '2026-08-15',
                'ADDED': '2026-08-01',
            }

            ret = t.tc.delta

            t.assertEqual(
                ret,
                {
                    'done': [False, True],
                    'DUE': ['2026-08-05', '2026-08-15'],
                    'ADDED': ['2026-07-06', '2026-08-01'],
                },
            )

        with t.subTest('a field the task does not carry stands against None'):
            t.tc.ancestry = ancestry_of(t.node, child_node())
            t.tc.recurrence_fields = {'DUE': '2026-08-15'}

            ret = t.tc.delta

            t.assertEqual(
                ret,
                {
                    'done': [False, True],
                    'DUE': [None, '2026-08-15'],
                },
            )

        with t.subTest('a scratch records the removal instead'):
            t.tc.recurrence_fields = {}
            t.tc.scratched = True
            ret = t.tc.delta
            t.assertEqual(ret, {'removed': [False, True]})

    def test_status(t) -> None:
        with t.subTest('a completion: DONE'):
            ret = t.tc.status
            t.assertEqual(ret, 'DONE')

        with t.subTest('a scratch: SCRATCHED'):
            t.tc.scratched = True
            ret = t.tc.status
            t.assertEqual(ret, 'SCRATCHED')


class LogEntryTests(TestCase):
    """Unit tests for battodo.mutate.LogEntry."""

    def setUp(t) -> None:
        t.logged = MagicMock(spec=['ancestry', 'day', 'status', 'attrs'])
        t.logged.ancestry = MagicMock(spec=['path', 'node'])
        t.logged.ancestry.path = 'A task > A subtask of it'
        t.logged.ancestry.node = MagicMock(spec=['schema_fields'])
        t.logged.ancestry.node.schema_fields = {
            'LOE': '2',
            'DUE': '2026-08-20',
        }
        t.logged.day = TODAY
        t.logged.status = 'DONE'
        t.logged.attrs = None
        t.le = LogEntry(LIST_PATH, t.logged)

    @patch.object(LogEntry, 'attributes', new_callable=PropertyMock)
    @patch.object(LogEntry, 'fields', new_callable=PropertyMock)
    def test_text(
        t,
        fields: PropertyMock,
        attributes: PropertyMock,
    ) -> None:
        attributes.return_value = ''

        with t.subTest('the day, the list, the status, the path, the fields'):
            fields.return_value = '[LOE:2]'

            ret = t.le.text

            t.assertEqual(
                ret,
                '2026-08-08 | a-list | DONE | A task > A subtask of it [LOE:2]',
            )

        with t.subTest('a task with no SCHEMA.md field ends at its path'):
            fields.return_value = ''

            ret = t.le.text

            t.assertEqual(
                ret,
                '2026-08-08 | a-list | DONE | A task > A subtask of it',
            )

        with t.subTest('the attributes come last'):
            attributes.return_value = '[attrs:{}]'

            ret = t.le.text

            t.assertEqual(
                ret,
                '2026-08-08 | a-list | DONE | A task > A subtask of it '
                '[attrs:{}]',
            )

    def test_day(t) -> None:
        ret = t.le.day
        t.assertEqual(ret, TODAY)

    def test_category(t) -> None:
        ret = t.le.category
        t.assertEqual(ret, 'a-list')

    def test_status(t) -> None:
        ret = t.le.status
        t.assertEqual(ret, 'DONE')

    def test_title(t) -> None:
        ret = t.le.title
        t.assertEqual(ret, 'A task > A subtask of it')

    def test_fields(t) -> None:
        ret = t.le.fields
        t.assertEqual(ret, '[LOE:2] [DUE:2026-08-20]')

    def test_attributes(t) -> None:
        with t.subTest('a JSON object in a block of its own'):
            t.logged.attrs = {'cost': '45.00', 'note': 'Paid] "cash", cost=5'}

            ret = t.le.attributes

            t.assertEqual(
                ret,
                '[attrs:{"cost": "45.00", "note": "Paid] \\"cash\\", cost=5"}]',
            )

        with t.subTest('in ASCII, so no character can break the line'):
            t.logged.attrs = {'note': 'caf\u00e9\u2028'}
            ret = t.le.attributes
            t.assertEqual(ret, '[attrs:{"note": "caf\\u00e9\\u2028"}]')

        cases: dict[str, dict[str, str] | None] = {
            'no attributes': None,
            'an empty map': {},
        }
        for name, attrs in cases.items():
            with t.subTest(f'{name} write no block'):
                t.logged.attrs = attrs
                ret = t.le.attributes
                t.assertEqual(ret, '')
