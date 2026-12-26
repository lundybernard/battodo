from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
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
    RefusalError,
    _text_of,
)

SRC = 'battodo.mutate.changeset'


class ChangesetTests(TestCase):
    """Unit tests for battodo.mutate.changeset.Changeset."""

    def setUp(t) -> None:
        t.author = Mock(
            spec=['actor', 'front_end'], actor='a-writer', front_end='tui'
        )
        t.path = SOURCE / 'a-list.md'
        t.other = SOURCE / 'another-list.md'
        t.events = [
            Event('TaskUpdated', 'task/pp02cd', sentinel.stamp),
            Event('TaskAdded', 'task/cc03ef', sentinel.added),
        ]
        t.cs = Changeset(
            {
                t.path: '# A title as written',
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

    @patch(f'{SRC}.TodoSource', autospec=True)
    @patch.object(Changeset, '_list_files', new_callable=PropertyMock)
    @patch(f'{SRC}._text_of', autospec=True)
    def test_refuse_changed(
        t,
        text_of: MagicMock,
        list_files: PropertyMock,
        todo_source: MagicMock,
    ) -> None:
        with t.subTest('a link in the source'):
            refuse_links = todo_source.return_value.refuse_links
            link = ValueError('a link in the source')
            refuse_links.side_effect = link

            with t.assertRaises(ValueError) as linked:
                t.cs.refuse_changed()

            t.assertIs(linked.exception, link)
            todo_source.assert_called_once_with(SOURCE)
            refuse_links.side_effect = None

        with t.subTest('after an import: each edit of a list file'):
            t.cs._imported = True
            refusal = ValueError('an edit of a list file')
            list_files.return_value = Mock(spec=['refuse_edits'])
            refuse_edits = list_files.return_value.refuse_edits
            refuse_edits.side_effect = [None, refusal]

            # Two calls: the first one finds no edit.
            t.cs.refuse_changed()

            with t.assertRaises(ValueError) as refused:
                t.cs.refuse_changed()

            t.assertIs(refused.exception, refusal)
            t.cs._imported = False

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

                with t.assertRaises(RefusalError) as caught:
                    t.cs.refuse_changed()

                t.assertEqual(
                    str(caught.exception),
                    f"'{t.other}' changed after btodo read it: read the list "
                    'again, then repeat the change',
                )
                t.assertIsNone(caught.exception.field)

    @patch(f'{SRC}.Journal', autospec=True)
    @patch(f'{SRC}.CompletedLog', autospec=True)
    @patch.object(Changeset, '_list_files', new_callable=PropertyMock)
    @patch.object(Changeset, '_write_lists', autospec=True)
    @patch.object(Changeset, '_refuse_unencodable', autospec=True)
    @patch.object(Changeset, 'refuse_changed', autospec=True)
    @patch.object(Changeset, '_entries', new_callable=PropertyMock)
    def test_write(
        t,
        entries: PropertyMock,
        refuse_changed: MagicMock,
        refuse_unencodable: MagicMock,
        write_lists: MagicMock,
        list_files: PropertyMock,
        completed_log: MagicMock,
        journal: MagicMock,
    ) -> None:
        steps: list[str] = []

        def read_entries() -> list[str]:
            steps.append('records')
            return ['a record']

        def generate_files() -> tuple[str, ...]:
            steps.append('files')
            return ('a warning',)

        @contextmanager
        def appended(step: str) -> Iterator[None]:
            steps.append(step)
            try:
                yield
            except OSError:
                steps.append(f'no {step}')
                raise
            steps.append(f'{step} kept')

        entries.side_effect = read_entries
        refuse_changed.side_effect = lambda changeset: steps.append('check')
        refuse_unencodable.side_effect = lambda changeset: steps.append('text')
        write_lists.side_effect = lambda changeset: steps.append('lists')
        list_files.return_value = Mock(spec=['generate'])
        generate = list_files.return_value.generate
        generate.side_effect = generate_files
        log = completed_log.return_value
        log.appended.side_effect = lambda entries: appended('log')
        extended = journal.return_value.extended
        extended.side_effect = lambda *args, **kwargs: appended('events')
        appends = ['records', 'check', 'text', 'events', 'log']
        t.cs._imported = False

        ret = t.cs.write(t.author)

        with t.subTest('no import: the lists go inside both appends'):
            t.assertEqual(
                steps, [*appends, 'lists', 'log kept', 'events kept']
            )
            t.assertEqual(ret, ())

        with t.subTest('the log of the source takes the records'):
            completed_log.assert_called_once_with(SOURCE)
            log.appended.assert_called_once_with(['a record'])

        with t.subTest(
            'one write of the events names the author and the list'
        ):
            journal.assert_called_once_with(SOURCE)
            extended.assert_called_once_with(
                t.events,
                actor='a-writer',
                source_file='a-list.md',
                front_end='tui',
            )

        with t.subTest('a failed list: the log and the events go again'):
            steps.clear()
            failure = OSError(28, 'No space left on device')
            write_lists.side_effect = failure

            with t.assertRaises(OSError) as caught:
                t.cs.write(t.author)

            t.assertIs(caught.exception, failure)
            t.assertEqual(steps, [*appends, 'no log', 'no events'])

        with t.subTest('an import: the files follow, once both are kept'):
            steps.clear()
            t.cs._imported = True

            ret = t.cs.write(t.author)

            t.assertEqual(
                steps, [*appends, 'log kept', 'events kept', 'files']
            )
            t.assertEqual(ret, ('a warning',))

        refusals = {
            'a text that no file can hold': (refuse_unencodable, 2),
            'a changed list': (refuse_changed, 1),
        }
        for name, (check, count) in refusals.items():
            with t.subTest(f'{name}: nothing follows'):
                steps.clear()
                refusal = ValueError(name)
                check.side_effect = refusal

                with t.assertRaises(ValueError) as refused:
                    t.cs.write(t.author)

                t.assertIs(refused.exception, refusal)
                t.assertEqual(steps, appends[:count])

    @patch(f'{SRC}.TodoSource', autospec=True)
    def test__imported(t, todo_source: MagicMock) -> None:
        with t.subTest('as the journal says, from one read'):
            ret = t.cs._imported
            again = t.cs._imported

            t.assertIs(ret, todo_source.return_value.imported)
            t.assertIs(again, ret)
            todo_source.assert_called_once_with(SOURCE)

        with t.subTest('the write brings the first import'):
            todo_source.return_value.imported = False
            t.cs._events = [
                Event('ListImported', 'list/li01ab', sentinel.payload)
            ]
            del t.cs._imported

            ret = t.cs._imported

            t.assertIs(ret, True)

    @patch(f'{SRC}.TodoSource', autospec=True)
    @patch(f'{SRC}.ListFiles', autospec=True)
    def test__list_files(
        t, list_files: MagicMock, todo_source: MagicMock
    ) -> None:
        ret = t.cs._list_files

        t.assertIs(ret, list_files.return_value)
        list_files.assert_called_once_with(todo_source.return_value)
        todo_source.assert_called_once_with(SOURCE)

    @patch(f'{SRC}.Replacement', autospec=True)
    @patch.object(Changeset, '_changed', new_callable=PropertyMock)
    def test__refuse_unencodable(
        t, changed: PropertyMock, replacement: MagicMock
    ) -> None:
        changed.return_value = t.cs._lists

        t.cs._refuse_unencodable()

        t.assertEqual(
            replacement.mock_calls,
            [
                call(t.path, '# A title as written'),
                call().refuse_unencodable(),
                call(t.other, 'the other list as written'),
                call().refuse_unencodable(),
            ],
        )

    @patch(f'{SRC}.Replacement', autospec=True)
    @patch.object(Changeset, '_changed', new_callable=PropertyMock)
    def test__write_lists(
        t, changed: PropertyMock, replacement: MagicMock
    ) -> None:
        changed.return_value = t.cs._lists

        t.cs._write_lists()

        t.assertEqual(
            replacement.mock_calls,
            [
                call(t.path, '# A title as written'),
                call().write(),
                call(t.other, 'the other list as written'),
                call().write(),
            ],
        )

    @patch.object(Changeset, '_ordered', new_callable=PropertyMock)
    def test__changed(t, ordered: PropertyMock) -> None:
        in_order = [
            (t.other, 'the other list as written'),
            (t.path, '# A title as written'),
        ]
        ordered.return_value = in_order

        with t.subTest('each list that was read with another text, in order'):
            ret = t.cs._changed
            t.assertEqual([*ret.items()], in_order)

        with t.subTest('no list that was read with its text'):
            ordered.reset_mock()
            t.cs._lists_read[t.path] = '# A title as written'

            ret = t.cs._changed

            t.assertEqual(ret, {t.other: 'the other list as written'})

    def test__ordered(t) -> None:
        at_path = (t.path, '# A title at path')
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
        path.read_text.assert_called_once_with(encoding='utf-8')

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
