"""CLI tests for the record of a move, alone or with an edit of the task.

Each test runs one `update` that moves a task to another list. It compares
the whole output, the text of each list and each event of the journal.
"""

from unittest import TestCase

from tests.integration.lists_test import source_dir, write
from tests.integration.mutate_test import (
    a_task_close,
    an_id_choice,
    journal_events,
)

from .close_record_cli_test import records
from .reopen_line_cli_test import a_closed_source, cli_update


class MoveRecordTests(TestCase):
    """CLI tests for `update --list`, alone or beside a change of a field."""

    maxDiff = None

    def test_open_task(t) -> None:
        """The list stands last in the delta, after the new id."""
        an_id_choice(t).side_effect = 'ni01ab'
        source = source_dir(t)
        stays = '- [ ] A task that stays [P:1] [ID:ts01ab]'
        left = write(source, 'a-list', stays, '- [ ] A task with no id [P:3]')
        other = '- [ ] A task of the other list [ID:ol01ab]'
        joined = write(source, 'b-list', other)

        ret = cli_update(
            source,
            'no id',
            '-p',
            '2',
            '--due',
            '2026-09-01',
            '--list',
            'b-list',
        )

        line = '- [ ] A task with no id [P:2] [DUE:2026-09-01] [ID:ni01ab]'
        move = (
            '{"delta": {"P": ["3", "2"], "DUE": [null, "2026-09-01"], '
            '"ID": [null, "ni01ab"], "list": ["a-list", "b-list"]}, '
            '"snapshot": {"title": "A task with no id", "done": false, '
            '"fields": {"P": "3"}, "list": "a-list"}}'
        )
        t.assertEqual(ret, (f'{line}\n{joined}\n', '', 0))
        t.assertEqual(
            left.read_text(encoding='utf-8'),
            f'# a-list\n\n## Open\n\n{stays}\n',
        )
        t.assertEqual(
            joined.read_text(encoding='utf-8'),
            f'# b-list\n\n## Open\n\n{other}\n{line}\n',
        )
        t.assertEqual(records(source), [('TaskUpdated', 'task/ni01ab', move)])

    def test_lists_of_one_name(t) -> None:
        """A move between two files of one name records the name twice.

        `.md` and `.md.md` are both the list `.md`.
        """
        source = source_dir(t)
        stays = '- [ ] A task that stays [P:1] [ID:ts01ab]'
        line = '- [ ] A task that moves [ID:tm01ab]'
        left = write(source, '.md', stays, line)
        other = '- [ ] A task of the other list [ID:ol01ab]'
        joined = write(source, '', other)

        ret = cli_update(source, 'tm01ab', '--list', '.md')

        move = (
            '{"delta": {"list": [".md", ".md"]}, '
            '"snapshot": {"title": "A task that moves", "done": false, '
            '"fields": {"ID": "tm01ab"}, "list": ".md"}}'
        )
        t.assertEqual(ret, (f'{line}\n{joined}\n', '', 0))
        t.assertEqual(
            left.read_text(encoding='utf-8'), f'# .md\n\n## Open\n\n{stays}\n'
        )
        t.assertEqual(
            joined.read_text(encoding='utf-8'),
            f'# \n\n## Open\n\n{other}\n{line}\n',
        )
        t.assertEqual(records(source), [('TaskUpdated', 'task/tm01ab', move)])

    def test_names_that_differ_in_case(t) -> None:
        """A move from `a-list` to `A-list` records both names."""
        source = source_dir(t)
        stays = '- [ ] A task that stays [P:1] [ID:ts01ab]'
        line = '- [ ] A task that moves [ID:tm01ab]'
        left = write(source, 'a-list', stays, line)
        if (source / 'A-list.md').exists():
            t.skipTest('the file system ignores case, so one file is left')
        other = '- [ ] A task of the other list [ID:ol01ab]'
        joined = write(source, 'A-list', other)

        ret = cli_update(source, 'tm01ab', '--list', 'A-list')

        move = (
            '{"delta": {"list": ["a-list", "A-list"]}, '
            '"snapshot": {"title": "A task that moves", "done": false, '
            '"fields": {"ID": "tm01ab"}, "list": "a-list"}}'
        )
        t.assertEqual(ret, (f'{line}\n{joined}\n', '', 0))
        t.assertEqual(
            left.read_text(encoding='utf-8'),
            f'# a-list\n\n## Open\n\n{stays}\n',
        )
        t.assertEqual(
            joined.read_text(encoding='utf-8'),
            f'# A-list\n\n## Open\n\n{other}\n{line}\n',
        )
        t.assertEqual(records(source), [('TaskUpdated', 'task/tm01ab', move)])

    def test_closed_task(t) -> None:
        """The list stands after the field in the delta of a reopen."""
        source = a_closed_source(t, 'A closed task', {'ID': 'cl01ab'})
        left = source / 'a-list.md'
        other = '- [ ] A task of the other list [ID:ol01ab]'
        joined = write(source, 'b-list', other)

        ret = cli_update(source, 'cl01ab', '-p', '2', '--list', 'b-list')

        line = '- [ ] A closed task [ID:cl01ab] [P:2]'
        close = (
            '{"delta": {"done": [false, true]}, '
            '"snapshot": {"title": "A closed task", "done": false, '
            '"fields": {"ID": "cl01ab"}, "list": "a-list"}, '
            '"ancestry": "A closed task"}'
        )
        opening = (
            '{"delta": {"P": [null, "2"], "list": ["a-list", "b-list"], '
            '"done": [true, false]}, '
            '"snapshot": {"title": "A closed task", "done": true, '
            '"fields": {"ID": "cl01ab"}, "list": "a-list"}}'
        )
        t.assertEqual(ret, (f'{line}\n{joined}\n', '', 0))
        t.assertEqual(
            left.read_text(encoding='utf-8'),
            '# a-list\n\n## Open\n\n'
            '- [ ] A task that stays [P:1] [ID:ts01ab]\n',
        )
        t.assertEqual(
            joined.read_text(encoding='utf-8'),
            f'# b-list\n\n## Open\n\n{other}\n{line}\n',
        )
        t.assertEqual(
            records(source),
            [
                ('TaskCompleted', 'task/cl01ab', close),
                ('TaskUpdated', 'task/cl01ab', opening),
            ],
        )

    def test_closed_task_in_lists_of_one_name(t) -> None:
        """A reopen in another file of the same name records no list.

        `.md` and `.md.md` are both the list `.md`.
        """
        source = source_dir(t)
        stays = '- [ ] A task that stays [P:1] [ID:ts01ab]'
        left = write(source, '.md', stays)
        other = '- [ ] A task of the other list [ID:ol01ab]'
        joined = write(source, '', other)
        closed = a_task_close('cl01ab', 'A closed task', {'ID': 'cl01ab'})
        closed[2]['snapshot']['list'] = '.md'
        journal_events(source, closed)

        ret = cli_update(source, 'cl01ab', '--list', '.md')

        line = '- [ ] A closed task [ID:cl01ab]'
        close = (
            '{"delta": {"done": [false, true]}, '
            '"snapshot": {"title": "A closed task", "done": false, '
            '"fields": {"ID": "cl01ab"}, "list": ".md"}, '
            '"ancestry": "A closed task"}'
        )
        opening = (
            '{"delta": {"done": [true, false]}, '
            '"snapshot": {"title": "A closed task", "done": true, '
            '"fields": {"ID": "cl01ab"}, "list": ".md"}}'
        )
        t.assertEqual(ret, (f'{line}\n{joined}\n', '', 0))
        t.assertEqual(
            left.read_text(encoding='utf-8'), f'# .md\n\n## Open\n\n{stays}\n'
        )
        t.assertEqual(
            joined.read_text(encoding='utf-8'),
            f'# \n\n## Open\n\n{other}\n{line}\n',
        )
        t.assertEqual(
            records(source),
            [
                ('TaskCompleted', 'task/cl01ab', close),
                ('TaskUpdated', 'task/cl01ab', opening),
            ],
        )
