"""Contract tests for the session of the screens, against real files."""

from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from batconf import Namespace

from battodo.conf import get_config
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
EMPTY = '# Empty\n\n## Open\n'


class SessionTests(TestCase):
    """Integration tests for battodo.tui.session.Session."""

    def setUp(t) -> None:
        source = TemporaryDirectory()
        t.addCleanup(source.cleanup)
        t.source = Path(source.name)
        (t.source / 'work.md').write_text(WORK)
        (t.source / 'empty.md').write_text(EMPTY)
        t.enterContext(isolate_environ({'XDG_CONFIG_HOME': source.name}))
        clock = t.enterContext(
            patch('battodo.tui.session.datetime', autospec=True)
        )
        clock.now.return_value = NOW

        inputs = {
            'battodo.view.source_dir': source.name,
            'battodo.format': 'json',
        }
        t.session = Session(get_config(cli_args=Namespace(**inputs)))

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
