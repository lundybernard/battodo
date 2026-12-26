"""Contract tests for Changeset, against real files."""

from os import utime
from typing import Any
from unittest import TestCase
from unittest.mock import MagicMock, PropertyMock, patch

from battodo.journal import Event, Journal
from battodo.mutate import Completion
from battodo.mutate.changeset import Changeset
from tests.events import journaled
from tests.samples import (
    A_LIST,
    AUTHOR,
    TODAY,
    a_dir_of_lists,
    a_task,
    completion_of,
    update_of,
)


class ChangesetTests(TestCase):
    """Contract tests for battodo.mutate.changeset.Changeset."""

    def setUp(t) -> None:
        t.source = a_dir_of_lists(t)
        t.path = t.source / 'a-list.md'
        closed = {
            'snapshot': {'fields': {}, 'list': 'a-list'},
            'ancestry': 'A task',
            'completed_on': '2026-08-08',
        }
        t.events = [
            Event('TaskUpdated', 'task/zz01ab', {'delta': {}}),
            Event('TaskCompleted', 'task/zz01ab', closed),
        ]
        other = t.source / 'another-list.md'
        t.cs = Changeset(
            {
                t.path: 'the list as written\n',
                other: 'the other list as written\n',
            },
            t.events,
            t.path,
            t.source,
            {path: path.read_text() for path in (t.path, other)},
        )

    @patch.object(Completion, 'events', new_callable=PropertyMock)
    def test_from_mutation(t, completion_events: PropertyMock) -> None:
        with t.subTest('the values of the write object, as it reads each'):
            update = update_of(a_task(t.source, 'ta01ab', TODAY), {'P': '5'})

            ret = Changeset.from_mutation(update)

            t.assertEqual(ret._lists, update.lists)
            t.assertEqual(ret._events, update.events)
            t.assertEqual((ret._path, ret._source), (t.path, t.source))
            t.assertEqual(ret._lists_read, {t.path: A_LIST})

        with t.subTest('an error in the events leaves every file as it was'):
            completion_events.side_effect = ValueError('a refused event')
            completion = completion_of(t.source, 'A subtask that does not')

            with t.assertRaises(ValueError) as caught:
                completion.write(AUTHOR)

            t.assertEqual(str(caught.exception), 'a refused event')
            t.assertEqual(t.path.read_text(encoding='utf-8'), A_LIST)
            t.assertFalse((t.source / 'completed.md').exists())
            t.assertFalse((t.source / '.journal').exists())

    @patch('battodo.journal.fsync', autospec=True)
    def test_write(t, sync: MagicMock) -> None:
        with t.subTest('the list, the log and the journal take its values'):
            t.cs.write(AUTHOR)

            written = t.path.read_text(encoding='utf-8')
            other = t.source / 'another-list.md'
            logged = (t.source / 'completed.md').read_text(encoding='utf-8')
            stamp, close = Journal(t.source).events
            # The journal is synced once for all the events.
            t.assertEqual(sync.call_count, 1)
            t.assertEqual(written, 'the list as written\n')
            t.assertEqual(
                other.read_text(encoding='utf-8'),
                'the other list as written\n',
            )
            t.assertEqual(logged, '2026-08-08 | a-list | DONE | A task\n')
            for event, expected in zip((stamp, close), t.events):
                t.assertEqual(
                    (event['type'], event['stream_id'], event['payload']),
                    expected[:3],
                )
                t.assertEqual(
                    event['metadata'],
                    {
                        'actor': 'agent',
                        'front_end': 'cli',
                        'source_file': 'a-list.md',
                    },
                )

        with t.subTest('a list that holds the text already is not written'):
            source = a_dir_of_lists(t)
            path = source / 'a-list.md'
            # A known mtime, so a rewrite shows without a wait.
            utime(path, ns=(0, 0))
            listed = {path: A_LIST}
            unchanged = Changeset(listed, t.events, path, source, listed)

            unchanged.write(AUTHOR)

            logged = (source / 'completed.md').read_text(encoding='utf-8')
            t.assertEqual(path.stat().st_mtime_ns, 0)
            t.assertEqual(logged, '2026-08-08 | a-list | DONE | A task\n')
            t.assertEqual(
                journaled(source),
                [
                    ('TaskUpdated', 'task/zz01ab'),
                    ('TaskCompleted', 'task/zz01ab'),
                ],
            )

        with t.subTest('the journal is first: its error leaves list and log'):
            source = a_dir_of_lists(t)
            # The journal cannot make its directory where a file has its name.
            (source / '.journal').write_text('', encoding='utf-8')
            completion = completion_of(source, 'A subtask that does not')

            with t.assertRaises(FileExistsError):
                completion.write(AUTHOR)

            written = (source / 'a-list.md').read_text(encoding='utf-8')
            t.assertEqual(written, A_LIST)
            t.assertFalse((source / 'completed.md').exists())

        with t.subTest('an error in a log record leaves every file as it was'):
            source = a_dir_of_lists(t)
            # JSON holds no set, so the log record cannot render.
            attrs: dict[str, Any] = {'a_key': {'a set'}}
            completion = completion_of(source, 'ta01ab', attrs)

            with t.assertRaises(TypeError) as caught:
                completion.write(AUTHOR)

            written = (source / 'a-list.md').read_text(encoding='utf-8')
            t.assertEqual(
                str(caught.exception),
                'Object of type set is not JSON serializable',
            )
            t.assertEqual(written, A_LIST)
            t.assertFalse((source / 'completed.md').exists())
            t.assertFalse((source / '.journal').exists())
