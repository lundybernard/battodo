from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest import TestCase
from unittest.mock import (
    MagicMock,
    Mock,
    PropertyMock,
    call,
    patch,
    sentinel,
)

from ...tests.samples import LIST_PATH, SOURCE
from ..changeset import (
    Changeset,
    Event,
    LogEntry,
    _text_of,
)

SRC = 'battodo.mutate.changeset'


class ChangesetTests(TestCase):
    """Unit tests for battodo.mutate.changeset.Changeset."""

    def setUp(t) -> None:
        t.path = SOURCE / 'a-list.md'
        t.other = SOURCE / 'another-list.md'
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
            {
                t.path: 'the list as read',
                t.other: 'the other list as read',
            },
        )

    def test_from_mutation(t) -> None:
        members = ['lists', 'events', 'path', 'source', 'lists_read']
        values = [
            {LIST_PATH: 'the list'},
            t.events,
            LIST_PATH,
            SOURCE,
            {LIST_PATH: 'the list as read'},
        ]
        mutation = MagicMock(spec=members)
        # Each read of the write object goes on one record, in order.
        reads = MagicMock(spec=members)
        for name, value in zip(members, values):
            read = PropertyMock(return_value=value)
            setattr(type(mutation), name, read)
            reads.attach_mock(read, name)
        every_read = [getattr(call, name)() for name in members]

        with t.subTest('each value, the lists first, the texts read last'):
            ret = Changeset.from_mutation(mutation)

            t.assertEqual(reads.mock_calls, every_read)
            t.assertEqual(
                [
                    ret._lists,
                    ret._events,
                    ret._path,
                    ret._source,
                    ret._lists_read,
                ],
                values,
            )

        refused = {
            'nothing else is read': (1, 'a refused list'),
            'nothing after it is read': (2, 'a refused event'),
        }
        for name, (count, message) in refused.items():
            with t.subTest(f'{message}: {name}'):
                reads.reset_mock()
                refusal = getattr(reads, members[count - 1])
                refusal.side_effect = ValueError(message)

                with t.assertRaises(ValueError) as caught:
                    Changeset.from_mutation(mutation)

                t.assertEqual(str(caught.exception), message)
                t.assertEqual(reads.mock_calls, every_read[:count])
                refusal.side_effect = None

    @patch(f'{SRC}._text_of', autospec=True)
    def test_refuse_changed(t, text_of: MagicMock) -> None:
        with t.subTest('each file holds the text read: no refusal'):
            text_of.side_effect = t.cs._lists_read.get

            t.cs.refuse_changed()

            t.assertEqual(
                text_of.call_args_list, [call(t.path), call(t.other)]
            )

        cases = {
            'another text': 'the text of another writer',
            'no text': None,
        }
        for name, text in cases.items():
            with t.subTest(name):
                text_of.reset_mock()
                text_of.side_effect = ['the list as read', text]

                with t.assertRaises(ValueError) as caught:
                    t.cs.refuse_changed()

                t.assertEqual(
                    str(caught.exception),
                    f"'{t.other}' changed after btodo read it: read the list "
                    'again, then repeat the change',
                )

    @patch(f'{SRC}.Journal', autospec=True)
    @patch(f'{SRC}.CompletedLog', autospec=True)
    @patch(f'{SRC}.Replacement', autospec=True)
    @patch.object(Changeset, '_changed', new_callable=PropertyMock)
    @patch.object(Changeset, 'refuse_changed', autospec=True)
    @patch.object(Changeset, '_entries', new_callable=PropertyMock)
    def test_write(
        t,
        entries: PropertyMock,
        refuse_changed: MagicMock,
        changed: PropertyMock,
        replacement: MagicMock,
        completed_log: MagicMock,
        journal: MagicMock,
    ) -> None:
        steps: list[str] = []
        listed = {
            t.path: Mock(spec=['write']),
            t.other: Mock(spec=['write']),
        }
        replacement.side_effect = lambda path, text: listed[path]

        def read(step: str, value: Any) -> Any:
            steps.append(step)
            return value

        @contextmanager
        def appended(step: str) -> Iterator[None]:
            steps.append(step)
            try:
                yield
            except OSError:
                steps.append(f'no {step}')
                raise

        entries.side_effect = lambda: read('records', ['a record'])
        refuse_changed.side_effect = lambda changeset: steps.append('check')
        changed.side_effect = lambda: read('comparison', t.cs._lists)
        listed[t.path].write.side_effect = lambda: steps.append('list')
        listed[t.other].write.side_effect = lambda: steps.append('other')
        log = completed_log.return_value
        log.appended.side_effect = lambda entries: appended('log')
        extended = journal.return_value.extended
        extended.side_effect = lambda *args, **kwargs: appended('events')

        t.cs.write()

        with t.subTest('each check, the events, the log, then each list'):
            t.assertEqual(
                steps,
                [
                    'records',
                    'check',
                    'events',
                    'log',
                    'comparison',
                    'list',
                    'other',
                ],
            )

        with t.subTest('each text replaces its list file'):
            t.assertEqual(
                replacement.call_args_list,
                [
                    call(t.path, 'the list as written'),
                    call(t.other, 'the other list as written'),
                ],
            )

        with t.subTest('the log of the source takes the records'):
            completed_log.assert_called_once_with(SOURCE)
            log.appended.assert_called_once_with(['a record'])

        with t.subTest('one write of the events names the agent and the list'):
            journal.assert_called_once_with(SOURCE)
            extended.assert_called_once_with(
                t.events, actor='agent', source_file='a-list.md'
            )

        with t.subTest('a list that does not change is left alone'):
            changed.reset_mock()
            steps.clear()
            changed.side_effect = None
            changed.return_value = {t.other: 'the other list as written'}

            t.cs.write()

            t.assertEqual(
                steps, ['records', 'check', 'events', 'log', 'other']
            )

        with t.subTest('a failed list: the log and the events go again'):
            changed.reset_mock()
            listed[t.other].write.reset_mock()
            steps.clear()
            changed.return_value = {
                t.other: 'the other list as written',
                t.path: 'the list as written',
            }
            failure = OSError(28, 'No space left on device')
            listed[t.other].write.side_effect = failure

            with t.assertRaises(OSError) as caught:
                t.cs.write()

            t.assertIs(caught.exception, failure)
            t.assertEqual(
                steps,
                ['records', 'check', 'events', 'log', 'no log', 'no events'],
            )

        with t.subTest('a changed list: nothing follows'):
            refuse_changed.reset_mock()
            steps.clear()
            refusal = ValueError('a refused list')
            refuse_changed.side_effect = refusal

            with t.assertRaises(ValueError) as refused:
                t.cs.write()

            t.assertIs(refused.exception, refusal)
            t.assertEqual(steps, ['records'])

    @patch.object(Changeset, '_ordered', new_callable=PropertyMock)
    def test__changed(t, ordered: PropertyMock) -> None:
        in_order = [
            (t.other, 'the other list as written'),
            (t.path, 'the list as written'),
        ]
        ordered.return_value = in_order

        with t.subTest('each list that was read with another text, in order'):
            ret = t.cs._changed
            t.assertEqual([*ret.items()], in_order)

        with t.subTest('no list that was read with its text'):
            ordered.reset_mock()
            t.cs._lists_read[t.path] = 'the list as written'

            ret = t.cs._changed

            t.assertEqual(ret, {t.other: 'the other list as written'})

    def test__ordered(t) -> None:
        at_path = (t.path, 'the list at path')
        others = [
            (t.other, 'the other list'),
            (sentinel.third, 'the third list'),
        ]
        t.cs._lists = dict([*others, at_path])

        ret = t.cs._ordered

        # `path` comes first. The other lists keep their order.
        t.assertEqual(ret, [at_path, *others])

    @patch(f'{SRC}.LogEntry', autospec=True)
    def test__entries(t, log_entry: MagicMock) -> None:
        log_entry.return_value.text = 'a record'

        with t.subTest('a record of each close, in the order of the events'):
            done = Event('TaskCompleted', 'task/cc03ef', sentinel.done)
            scratched = Event('TaskScratched', 'task/pp02cd', sentinel.gone)
            t.cs._events = [t.events[0], done, scratched]

            ret = t.cs._entries

            t.assertEqual(
                log_entry.call_args_list,
                [call(done), call(scratched)],
            )
            t.assertEqual(ret, ['a record', 'a record'])

        with t.subTest('no other event takes a record'):
            log_entry.reset_mock()
            others = ['TaskAdded', 'TaskUpdated', 'TaskAnnotated']
            t.cs._events = [
                Event(other, 'task/pp02cd', {}) for other in others
            ]

            ret = t.cs._entries

            t.assertEqual(ret, [])


class TextOfTests(TestCase):
    """Unit tests for battodo.mutate.changeset._text_of."""

    def test_text(t) -> None:
        path = Mock(spec=Path)
        path.read_text.return_value = 'the list on the disk'

        ret = _text_of(path)

        t.assertEqual(ret, 'the list on the disk')

    def test_no_text(t) -> None:
        cases = {
            'no file': FileNotFoundError(2, 'No such file or directory'),
            'no UTF-8': UnicodeDecodeError('utf-8', b'\xff', 0, 1, 'a reason'),
        }
        for name, error in cases.items():
            with t.subTest(name):
                path = Mock(spec=Path)
                path.read_text.side_effect = error

                ret = _text_of(path)

                t.assertIsNone(ret)


class LogEntryTests(TestCase):
    """Unit tests for battodo.mutate.changeset.LogEntry."""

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
                fields.reset_mock()
                attributes.reset_mock()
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
                'a_number': '4.50',
                'note': 'A note] "quoted", a_key=5',
            }

            ret = t.le._attributes

            t.assertEqual(
                ret,
                '[attrs:{"a_number": "4.50", '
                '"note": "A note] \\"quoted\\", a_key=5"}]',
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
