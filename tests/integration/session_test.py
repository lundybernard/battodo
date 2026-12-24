"""Contract tests for the session of the screens, against real files."""

from collections import Counter
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from batconf import Namespace

from battodo.conf import get_config
from battodo.tui.demo import DemoLists
from battodo.tui.session import RankedTask, Refusal, Session
from tests.environment import TZ, isolate_environ

NOW = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)

WORK = """# Work

## Open

- [ ] Write the report [P:4] [DUE:2026-08-04] [ADDED:2026-08-04] [ID:wr01ab]
  - [ ] Collect the numbers
  - [x] Choose a title
- [ ] File the form [P:2] [ADDED:2026-08-04]
"""
CHORES = """# Chores

## Open

- [ ] Water the plants [DUE:2026-08-05] [REPEAT:7d] [ID:wp01ab]
- [ ] Buy milk
- [ ] Buy milk chocolate
"""
EMPTY = '# Empty\n\n## Open\n'


def start_session(case: TestCase, source: Path) -> Session:
    """A session on `source` at `NOW`, with no setting of the host."""
    case.enterContext(isolate_environ({'XDG_CONFIG_HOME': str(source)}))
    clock = case.enterContext(
        patch('battodo.tui.session.datetime', autospec=True)
    )
    clock.now.return_value = NOW
    inputs = {
        'battodo.view.source_dir': str(source),
        'battodo.format': 'json',
    }
    return Session(get_config(cli_args=Namespace(**inputs)))


class SessionTests(TestCase):
    """Integration tests for battodo.tui.session.Session."""

    def setUp(t) -> None:
        source = TemporaryDirectory()
        t.addCleanup(source.cleanup)
        t.source = Path(source.name)
        (t.source / 'work.md').write_text(WORK)
        (t.source / 'empty.md').write_text(EMPTY)
        t.session = start_session(t, t.source)

    def test_lists(t) -> None:
        ret = t.session.lists
        t.assertEqual(ret, ['empty', 'work'])

    def test_ranking(t) -> None:
        ret = t.session.ranking(show_all=True)

        t.assertEqual((ret.day, ret.hidden), (date(2026, 8, 5), 0))
        t.assertEqual(
            ret.tasks,
            (
                RankedTask(
                    'work',
                    'wr01ab',
                    'Write the report',
                    8.86,
                    '2026-08-04',
                    1,
                ),
                RankedTask('work', None, 'File the form', 2.07, None, 0),
            ),
        )

    def test_item(t) -> None:
        with t.subTest('an open task, by its id'):
            ret = t.session.item('wr01ab')

            t.assertEqual(ret.title, 'Write the report')
            t.assertEqual(
                [(subtask.title, subtask.done) for subtask in ret.subtasks],
                [('Collect the numbers', False), ('Choose a title', True)],
            )

        with t.subTest('raises Refusal for a selector that names no task'):
            with t.assertRaises(Refusal) as caught:
                t.session.item('zz99zz')

            t.assertEqual(
                str(caught.exception), "no open task matches 'zz99zz'"
            )

    def test_add(t) -> None:
        ret = t.session.add('empty', 'Buy milk', due='2026-08-06')
        added = t.session.item('Buy milk')

        t.assertEqual(
            ret,
            '- [ ] Buy milk [DUE:2026-08-06] [ADDED:2026-08-05] '
            f'[ID:{added.task_id}]',
        )
        t.assertEqual((added.list_name, added.due), ('empty', '2026-08-06'))

    def test_complete(t) -> None:
        chores = t.source / 'chores.md'

        with t.subTest('a scratch with a note'):
            item = t.session.item('wr01ab')

            ret = t.session.complete(item, scratch=True, note='Not needed')

            t.assertEqual(
                ret,
                '2026-08-05 | work | SCRATCHED | Write the report [P:4] '
                '[DUE:2026-08-04] [attrs:{"note": "Not needed"}]',
            )

        with t.subTest('raises Refusal for a task that is closed'):
            with t.assertRaises(Refusal) as caught:
                t.session.complete(item)

            t.assertEqual(
                str(caught.exception), "no open task matches 'wr01ab'"
            )

        with t.subTest('raises Refusal for a recurrence that is closed'):
            chores.write_text(CHORES)
            item = t.session.item('wp01ab')
            t.session.complete(item)
            text = chores.read_text()

            with t.assertRaises(Refusal) as caught:
                t.session.complete(item)

            t.assertEqual(
                str(caught.exception),
                "'Water the plants' changed since this page was read",
            )
            t.assertEqual(chores.read_text(), text)

        with t.subTest('raises Refusal when a longer title answers'):
            chores.write_text(CHORES.replace('- [ ] Buy milk chocolate\n', ''))
            item = t.session.item('Buy milk')
            chores.write_text(CHORES.replace('- [ ] Buy milk\n', ''))

            with t.assertRaises(Refusal) as caught:
                t.session.complete(item)

            t.assertEqual(
                str(caught.exception),
                "'Buy milk' changed since this page was read",
            )

        with t.subTest('raises Refusal when a subtask answers'):
            chores.write_text(
                CHORES.replace('- [ ] Buy milk chocolate', '- [ ] Shop')
                .replace('- [ ] Buy milk\n', '')
                .replace('- [ ] Shop\n', '- [ ] Shop\n  - [ ] Buy milk\n')
            )

            with t.assertRaises(Refusal) as caught:
                t.session.complete(item)

            t.assertEqual(
                str(caught.exception),
                "'Buy milk' changed since this page was read",
            )

        with t.subTest('raises Refusal for a task in another list'):
            (t.source / 'empty.md').write_text(f'{EMPTY}\n- [ ] Buy milk\n')
            chores.write_text('## Open\n')

            with t.assertRaises(Refusal) as caught:
                t.session.complete(item)

            t.assertEqual(
                str(caught.exception),
                "'Buy milk' changed since this page was read",
            )


class DemoListsTests(TestCase):
    """Integration tests for battodo.tui.demo.DemoLists."""

    def test_write(t) -> None:
        with TemporaryDirectory() as home:
            source = Path(home) / 'demo'
            session = start_session(t, source)

            DemoLists(source, NOW.date()).write()

            ranking = session.ranking(show_all=True)
        counts = Counter(task.list_name for task in ranking.tasks)
        labels = {task.due_label(ranking.day) for task in ranking.tasks}

        t.assertEqual(counts, {'work': 7, 'chores': 3, 'study': 2})
        t.assertLessEqual({'OVERDUE', 'TODAY', ''}, labels)
