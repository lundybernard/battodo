from io import TextIOWrapper
from pathlib import Path
from typing import Any
from unittest import TestCase
from unittest.mock import MagicMock, PropertyMock, call, patch, sentinel

from ...tests.samples import LIST_PATH, SOURCE
from ..changeset import (
    Changeset,
    CompletedLog,
    Event,
    LogEntry,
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
        named = {'__str__.return_value': 'another-list.md'}
        t.other = MagicMock(spec=Path, **named)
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
            t.events,
            t.path,
            SOURCE,
        )

    def test_from_mutation(t) -> None:
        members = ['lists', 'events', 'path', 'source']
        values = [{LIST_PATH: 'the list'}, t.events, LIST_PATH]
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
                [ret.lists, ret.events, ret.path, ret.source],
                [*values, SOURCE],
            )

        refused = {
            'a refused list: nothing else is read': 1,
            'a refused event: nothing after it is read': 2,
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
    @patch.object(Changeset, '_changed', new_callable=PropertyMock)
    @patch.object(Changeset, '_entries', new_callable=PropertyMock)
    def test_write(
        t,
        entries: PropertyMock,
        changed: PropertyMock,
        completed_log: MagicMock,
        journal: MagicMock,
    ) -> None:
        steps: list[str] = []

        def read(step: str, value: Any) -> Any:
            steps.append(step)
            return value

        entries.side_effect = lambda: read('records', ['a record'])
        changed.side_effect = lambda: read('comparison', t.cs.lists)
        t.path.write_text.side_effect = lambda text: steps.append('list')
        t.other.write_text.side_effect = lambda text: steps.append('other')
        log = completed_log.return_value
        log.append.side_effect = lambda entries: steps.append('log')
        appended = journal.return_value.append
        appended.side_effect = lambda *args, **kwargs: steps.append('event')

        t.cs.write()

        with t.subTest('each read, each list, the log, then each event'):
            t.assertEqual(
                steps,
                [
                    'records',
                    'comparison',
                    'list',
                    'other',
                    'log',
                    'event',
                    'event',
                ],
            )

        with t.subTest('each text goes to its list file'):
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

        with t.subTest('a list that does not change is left alone'):
            steps.clear()
            changed.side_effect = None
            changed.return_value = {t.other: 'the other list as written'}

            t.cs.write()

            t.assertEqual(steps, ['records', 'other', 'log', 'event', 'event'])

        with t.subTest('a failed write names its file, and nothing follows'):
            t.other.write_text.reset_mock()
            steps.clear()
            changed.return_value = {
                t.other: 'the other list as written',
                t.path: 'the list as written',
            }
            failure = OSError(28, 'No space left on device')
            t.other.write_text.side_effect = failure

            with t.assertRaises(OSError) as caught:
                t.cs.write()

            t.assertIs(caught.exception, failure)
            t.assertEqual(
                str(caught.exception),
                "[Errno 28] No space left on device: 'another-list.md'",
            )
            t.assertEqual(steps, ['records'])

    @patch.object(Changeset, '_ordered', new_callable=PropertyMock)
    def test__changed(t, ordered: PropertyMock) -> None:
        in_order = [
            (t.other, 'the other list as written'),
            (t.path, 'the list as written'),
        ]
        ordered.return_value = in_order

        with t.subTest('each list whose file holds another text, in order'):
            ret = t.cs._changed
            t.assertEqual([*ret.items()], in_order)

        with t.subTest('no list whose file holds its text'):
            ordered.reset_mock()
            t.path.read_text.return_value = 'the list as written'

            ret = t.cs._changed

            t.assertEqual(ret, {t.other: 'the other list as written'})

    def test__ordered(t) -> None:
        at_path = (t.path, 'the list at path')
        others = [
            (t.other, 'the other list'),
            (sentinel.third, 'the third list'),
        ]
        t.cs.lists = dict([*others, at_path])

        ret = t.cs._ordered

        # `path` comes first. The other lists keep their order.
        t.assertEqual(ret, [at_path, *others])

    @patch(f'{SRC}.LogEntry', autospec=True)
    def test__entries(t, log_entry: MagicMock) -> None:
        log_entry.return_value.text = 'a record'

        with t.subTest('a record of each close, in the order of the events'):
            done = Event('TaskCompleted', 'task/cc03ef', sentinel.done)
            scratched = Event('TaskScratched', 'task/pp02cd', sentinel.gone)
            t.cs.events = [t.events[0], done, scratched]

            ret = t.cs._entries

            t.assertEqual(
                log_entry.call_args_list,
                [call(done), call(scratched)],
            )
            t.assertEqual(ret, ['a record', 'a record'])

        with t.subTest('no other event takes a record'):
            log_entry.reset_mock()
            others = ['TaskAdded', 'TaskUpdated', 'TaskAnnotated']
            t.cs.events = [Event(other, 'task/pp02cd', {}) for other in others]

            ret = t.cs._entries

            t.assertEqual(ret, [])


class LogEntryTests(TestCase):
    """Unit tests for battodo.mutate.LogEntry."""

    def setUp(t) -> None:
        t.payload = {
            'snapshot': {
                'fields': {
                    'TAGS': 'a-tag',
                    'ID': 'zz01ab',
                    'REPEAT': '7d',
                    'ADDED': '2026-07-01',
                    'DUE': '2026-08-20',
                    'LOE': '1',
                    'P': '2',
                },
                'list': 'a-list',
            },
            'ancestry': 'A task > A subtask of it',
            'completed_on': '2026-08-08',
        }
        t.le = LogEntry(Event('TaskCompleted', 'task/zz01ab', t.payload))

    @patch.object(LogEntry, '_attributes', new_callable=PropertyMock)
    @patch.object(LogEntry, '_fields', new_callable=PropertyMock)
    @patch.object(LogEntry, '_columns', new_callable=PropertyMock)
    def test_text(
        t,
        columns: PropertyMock,
        fields: PropertyMock,
        attributes: PropertyMock,
    ) -> None:
        columns.return_value = 'the columns'
        cases = {
            'the columns, the fields, the attributes': (
                '[LOE:2]',
                '[attrs:{}]',
                'the columns [LOE:2] [attrs:{}]',
            ),
            'no SCHEMA.md field': ('', '[attrs:{}]', 'the columns [attrs:{}]'),
            'no attributes': ('[LOE:2]', '', 'the columns [LOE:2]'),
            'neither: it ends at the path': ('', '', 'the columns'),
        }
        for name, (shown, block, expected) in cases.items():
            with t.subTest(name):
                fields.return_value = shown
                attributes.return_value = block

                ret = t.le.text

                t.assertEqual(ret, expected)

    def test__columns(t) -> None:
        ret = t.le._columns
        # The day, the list, the status and the path.
        t.assertEqual(
            ret,
            '2026-08-08 | a-list | DONE | A task > A subtask of it',
        )

    def test__fields(t) -> None:
        with t.subTest('the fields of SCHEMA.md, in its order'):
            ret = t.le._fields
            t.assertEqual(
                ret,
                '[P:2] [LOE:1] [DUE:2026-08-20] [REPEAT:7d] [TAGS:a-tag]',
            )

        with t.subTest('a task that carries none of them'):
            t.payload['snapshot'] = {'fields': {'ID': 'zz01ab'}}
            ret = t.le._fields
            t.assertEqual(ret, '')

    def test__attributes(t) -> None:
        with t.subTest('no attributes write no block'):
            ret = t.le._attributes
            t.assertEqual(ret, '')

        with t.subTest('a JSON object in a block of its own'):
            t.payload['attrs'] = {
                'cost': '45.00',
                'note': 'Paid] "cash", cost=5',
            }

            ret = t.le._attributes

            t.assertEqual(
                ret,
                '[attrs:{"cost": "45.00", "note": "Paid] \\"cash\\", cost=5"}]',
            )

        with t.subTest('in ASCII, so no character can break the line'):
            t.payload['attrs'] = {'note': 'caf\u00e9\u2028'}
            ret = t.le._attributes
            t.assertEqual(ret, '[attrs:{"note": "caf\\u00e9\\u2028"}]')

    def test__day(t) -> None:
        ret = t.le._day
        t.assertEqual(ret, '2026-08-08')

    def test__category(t) -> None:
        ret = t.le._category
        t.assertEqual(ret, 'a-list')

    def test__status(t) -> None:
        cases = {'TaskCompleted': 'DONE', 'TaskScratched': 'SCRATCHED'}
        for event_type, expected in cases.items():
            with t.subTest(event_type):
                t.le._event = Event(event_type, 'task/zz01ab', t.payload)
                ret = t.le._status
                t.assertEqual(ret, expected)

    def test__title(t) -> None:
        ret = t.le._title
        t.assertEqual(ret, 'A task > A subtask of it')

    def test__task_fields(t) -> None:
        t.payload['snapshot'] = {'fields': {'ID': 'zz01ab'}}
        ret = t.le._task_fields
        t.assertEqual(ret, {'ID': 'zz01ab'})

    def test__snapshot(t) -> None:
        ret = t.le._snapshot
        t.assertIs(ret, t.payload['snapshot'])
