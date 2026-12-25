"""Contract tests for list discovery, against real files.

Inputs are a real directory holding real todo lists. This layer
asserts state; interaction checks stay in the isolation tests beside
the code.
"""

from json import dumps
from pathlib import Path
from unittest import TestCase

from battodo.lists import TodoList, TodoSource
from tests.journals import a_list, an_import
from tests.sources import source_dir, write

A_TIME = '2026-10-01T00:00:00+00:00'
# A document with a longer heading that starts with `## Open`.
LONGER_HEADING = '# Longer heading\n\n## Open-prefixed heading\n'
# A document that shows the list format in a fenced example.
GUIDE = '# Guide\n\n```markdown\n## Open\n\n- [ ] fenced example task\n```\n'
MARK = '<!-- battodo:parked -->'
OPEN = '## Open\n\n'
TASK = '- [ ] A task\n'


class TodoSourceTests(TestCase):
    """Contract tests for battodo.lists.TodoSource."""

    def test_lists(t) -> None:
        source = source_dir(t)
        write(source, 'work', '- [ ] A task', '- [ ] Another task')
        write(source, 'chores', '- [ ] A chore')
        completed = source / 'completed.md'
        completed.write_text('# Completed Tasks\n', encoding='utf-8')

        lists = TodoSource(source).lists

        with t.subTest('every todo list, in path order, completed.md aside'):
            t.assertEqual(
                [todo.path.name for todo in lists],
                ['chores.md', 'work.md'],
            )

        with t.subTest('each one parsed'):
            t.assertEqual(
                [task.title for todo in lists for task in todo.document.tasks],
                ['A chore', 'A task', 'Another task'],
            )

        with t.subTest('a parked list too, in path order'):
            source = source_dir(t)
            career = write(source, 'career', '- [ ] A visible task [P:2]')
            study = write(
                source, 'study', '- [ ] A parked task [P:2]', parked=True
            )

            lists = TodoSource(source).lists

            t.assertEqual([todo.path for todo in lists], [career, study])

        with t.subTest('no file without an open heading of its own'):
            source = source_dir(t)
            career = write(source, 'career', '- [ ] A visible task [P:2]')
            unlisted = {
                'notes.md': '# Notes\n\nNothing open here.\n',
                'longer-heading.md': LONGER_HEADING,
                'format-guide.md': GUIDE,
            }
            for file, text in unlisted.items():
                (source / file).write_text(text, encoding='utf-8')

            lists = TodoSource(source).lists

            t.assertEqual([todo.path for todo in lists], [career])

        with t.subTest('no file whose name is blank'):
            source = source_dir(t)
            listed = write(source, 'a-list', '- [ ] A task')
            write(source, ' ', '- [ ] An odd task')

            lists = TodoSource(source).lists

            t.assertEqual([todo.path for todo in lists], [listed])

        with t.subTest('no file whose name starts with a dot'):
            source = source_dir(t)
            listed = write(source, 'a-list', '- [ ] A task')
            # The name '' is the file `.md`, the extension alone.
            for name in ('', '.hidden', '.md'):
                write(source, name, '- [ ] An odd task')

            lists = TodoSource(source).lists

            t.assertEqual([todo.path for todo in lists], [listed])

        with t.subTest('none, where the directory is missing'):
            lists = TodoSource(source_dir(t) / 'absent').lists
            t.assertEqual(lists, [])

    def test_imported_lists(t) -> None:
        source = source_dir(t)
        write(source, 'a', '- [ ] An edited task')
        write(source, 'by-hand', '- [ ] A task by hand')
        texts = {
            'a': a_list('- [ ] A task [ID:ta01ab]'),
            # This list has no file.
            'a-b': a_list('- [ ] Another task [ID:ta02ab]'),
        }
        journal = source / '.journal' / 'log.jsonl'
        records = [an_import(name, text) for name, text in texts.items()]
        journal.write_text(''.join(f'{dumps(one)}\n' for one in records))

        with t.subTest('lists: the text of the journal, in path order'):
            lists = TodoSource(source).lists
            t.assertEqual(
                [(todo.path, todo.text) for todo in lists],
                [
                    (source / 'a-b.md', texts['a-b']),
                    (source / 'a.md', texts['a']),
                ],
            )

        with t.subTest('file_lists: the text of each file'):
            lists = TodoSource(source).file_lists
            t.assertEqual(
                [todo.document.tasks[0].title for todo in lists],
                ['An edited task', 'A task by hand'],
            )

        with t.subTest('no import: the files, whatever a record lacks'):
            short = {'stream_id': 'task/ta01ab', 'occurred_at': A_TIME}
            journal.write_text(f'{dumps(short)}\n')

            lists = TodoSource(source).lists

            t.assertEqual(
                [todo.path.name for todo in lists], ['a.md', 'by-hand.md']
            )

    def test_named(t) -> None:
        source = source_dir(t)
        write(source, 'a-longer-list', '- [ ] Another task')
        path = write(source, 'list', '- [ ] A task')

        ret = TodoSource(source).named('list')

        # The longer name leads by path, and holds the shorter one.
        t.assertEqual(ret.path, path)


class TodoListTests(TestCase):
    """Contract tests for battodo.lists.TodoList."""

    def test_parked(t) -> None:
        cases = {
            'the header': (f'# A list\n\n{MARK}\n\n{OPEN}{TASK}', True),
            'the title line': (f'# A list {MARK}\n\n{OPEN}{TASK}', True),
            'above the first task': (f'{OPEN}{MARK}\n{TASK}', True),
            'a comment line under a task': (
                f'{OPEN}{TASK}      {MARK}\n      A line.\n',
                True,
            ),
            'a comment line between two tasks': (
                f'{OPEN}{TASK}\n{MARK}\n\n- [ ] Another task\n',
                True,
            ),
            # The parser reads such a line as a description line.
            'a plain line between two tasks': (
                f'{OPEN}{TASK}\nbattodo:parked\n\n- [ ] Another task\n',
                False,
            ),
            'the footer': (f'{OPEN}{TASK}\n## Notes\n\n{MARK}\n', True),
            'a task below Done': (
                f'{OPEN}{TASK}\n## Done\n\n- [x] A battodo:parked task\n',
                True,
            ),
            'a list with no task': (f'# A list\n\n{MARK}\n\n{OPEN}', True),
            'no line': (f'# A list\n\n{OPEN}{TASK}', False),
            'the title of a task': (
                f'{OPEN}- [ ] A battodo:parked task\n',
                False,
            ),
            'the title of a closed task': (
                f'{OPEN}- [x] A battodo:parked task\n',
                False,
            ),
            'a tag': (f'{OPEN}- [ ] A task [TAGS:battodo:parked]\n', False),
            'a description line': (f'{OPEN}{TASK}      See {MARK}\n', False),
            'a subtask': (
                f'{OPEN}{TASK}  - [ ] A battodo:parked subtask\n',
                False,
            ),
            'a description line of a subtask': (
                f'{OPEN}{TASK}  - [ ] A subtask\n        See {MARK}\n',
                False,
            ),
        }
        for name, (text, expected) in cases.items():
            with t.subTest(f'the marker in {name}'):
                ret = TodoList(Path('/a-source/a-list.md'), text).parked
                t.assertIs(ret, expected)
