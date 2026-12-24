"""Contract tests for list discovery, against real files.

Inputs are a real directory holding real todo lists. This layer
asserts state; interaction checks stay in the isolation tests beside
the code.
"""

from unittest import TestCase

from battodo.lists import TodoSource
from tests.sources import source_dir, write

# A document with a longer heading that starts with `## Open`.
LONGER_HEADING = '# Longer heading\n\n## Open-prefixed heading\n'
# A document that shows the list format in a fenced example.
GUIDE = '# Guide\n\n```markdown\n## Open\n\n- [ ] fenced example task\n```\n'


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

    def test_named(t) -> None:
        source = source_dir(t)
        write(source, 'a-longer-list', '- [ ] Another task')
        path = write(source, 'list', '- [ ] A task')

        ret = TodoSource(source).named('list')

        # The longer name leads by path, and holds the shorter one.
        t.assertEqual(ret.path, path)
