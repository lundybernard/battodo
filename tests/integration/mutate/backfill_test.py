"""Contract tests for Backfill, against real files."""

from unittest import TestCase

from battodo.lists import TodoSource
from battodo.mutate import Backfill
from tests.events import as_journaled, journaled
from tests.samples import A_LIST, AUTHOR, NO_ID_TASK, TODAY, a_source


class BackfillTests(TestCase):
    """Contract tests for battodo.mutate.Backfill."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_source(t)
        (t.source / 'a-template.md').write_text(
            '## Open\n- [ ] A task dated YYYY-MM-DD [DUE:YYYY-MM-DD]\n',
            encoding='utf-8',
        )

    def test_write(t) -> None:
        backfill = Backfill(TodoSource(t.source), TODAY)

        backfill.write(AUTHOR)

        (listed,) = backfill._lists
        written = listed.path.read_text(encoding='utf-8')
        # The one list with a task to stamp holds the text its backfill
        # derives, and the journal holds its events.
        t.assertEqual(written, listed.text)
        t.assertEqual(journaled(t.source), as_journaled(listed.events))

    def test_lists(t) -> None:
        (ret,) = Backfill(TodoSource(t.source), TODAY)._lists

        with t.subTest('only a list with an undated task to stamp'):
            t.assertEqual(ret.path, t.source / 'a-list.md')
            t.assertEqual(
                [task.title for task in ret.tasks],
                [
                    'A task with no id',
                    'A recurring task',
                    'A task between blank lines',
                ],
            )

        with t.subTest('each gains its add date, and an id if it has none'):
            stamped = (
                A_LIST.replace(
                    NO_ID_TASK,
                    f'{NO_ID_TASK} [ADDED:2026-08-08] [ID:{ret.ids[8]}]',
                )
                .replace('[ID:rr01ab]', '[ID:rr01ab] [ADDED:2026-08-08]')
                .replace('[ID:bb01cd]', '[ID:bb01cd] [ADDED:2026-08-08]')
            )
            t.assertEqual(ret.text, stamped)

        with t.subTest('one TaskAdded a stamp, marked as a backfill'):
            t.assertEqual(
                [event.stream for event in ret.events],
                [f'task/{ret.ids[8]}', 'task/rr01ab', 'task/bb01cd'],
            )
            t.assertEqual(
                ret.events[0].payload,
                {
                    'delta': {'ADDED': [None, '2026-08-08']},
                    'snapshot': {
                        'list': 'a-list',
                        'title': 'A task with no id',
                        'done': False,
                        'fields': {'P': '2'},
                    },
                    'backfilled': True,
                },
            )
