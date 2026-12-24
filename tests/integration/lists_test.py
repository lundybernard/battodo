"""Contract tests for list discovery, against real files.

Inputs are a real directory holding real todo lists. This layer
asserts state; interaction checks stay in the isolation tests beside
the code.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from battodo.lists import TodoSource, discover_lists

PARKED = '<!-- battodo:parked -->'
# A document with a longer heading that starts with `## Open`.
LONGER_HEADING = '# Longer heading\n\n## Open-prefixed heading\n'
# A document that shows the list format in a fenced example.
GUIDE = '# Guide\n\n```markdown\n## Open\n\n- [ ] fenced example task\n```\n'


def source_dir(t: TestCase) -> Path:
    """An empty source directory, removed when the test ends."""
    tmp = TemporaryDirectory()
    t.addCleanup(tmp.cleanup)
    return Path(tmp.name)


def write(source: Path, name: str, *items: str, parked: bool = False) -> Path:
    """Write the list `name`, holding `items` in its open section."""
    marker = f'{PARKED}\n\n' if parked else ''
    path = source / f'{name}.md'
    body = '\n'.join(items)
    path.write_text(
        f'# {name}\n\n{marker}## Open\n\n{body}\n',
        encoding='utf-8',
    )
    return path


class DiscoverListsTests(TestCase):
    """Contract tests for battodo.lists.discover_lists."""

    def setUp(t) -> None:
        t.source = source_dir(t)

    def test_lists(t) -> None:
        career = write(t.source, 'career', '- [ ] A visible task [P:2]')
        study = write(
            t.source,
            'study',
            '- [ ] A parked task [P:2]',
            parked=True,
        )

        ret = discover_lists(t.source)

        # Every list is found, in the order of the file paths.
        t.assertEqual(ret, [career, study])

    def test_open_section(t) -> None:
        write(t.source, 'career', '- [ ] A visible task [P:2]')
        loose = t.source / 'notes.md'
        loose.write_text('# Notes\n\nNothing open here.\n', encoding='utf-8')
        longer = t.source / 'longer-heading.md'
        longer.write_text(LONGER_HEADING, encoding='utf-8')
        guide = t.source / 'format-guide.md'
        guide.write_text(GUIDE, encoding='utf-8')

        ret = discover_lists(t.source)

        with t.subTest('a file with no open section is not a list'):
            t.assertNotIn(loose, ret)

        with t.subTest('nor is one whose heading only starts with Open'):
            t.assertNotIn(longer, ret)

        with t.subTest('nor is one whose open heading is a fenced example'):
            t.assertNotIn(guide, ret)

    def test_names(t) -> None:
        listed = write(t.source, 'a-list', '- [ ] A task')
        unnamed = {
            'a file that is the extension alone': '',
            'a file that is blank before the extension': ' ',
            'a file whose name starts with a dot': '.hidden',
            'a file whose name is the extension twice': '.md',
        }
        for name in unnamed.values():
            write(t.source, name, '- [ ] An odd task')

        ret = discover_lists(t.source)

        t.assertIn(listed, ret)
        for case, name in unnamed.items():
            with t.subTest(f'{case} is not a list'):
                t.assertNotIn(t.source / f'{name}.md', ret)

    def test_absent(t) -> None:
        ret = discover_lists(t.source / 'absent')
        t.assertEqual(ret, [])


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

    def test_named(t) -> None:
        source = source_dir(t)
        write(source, 'a-longer-list', '- [ ] Another task')
        path = write(source, 'list', '- [ ] A task')

        ret = TodoSource(source).named('list')

        # The longer name leads by path, and holds the shorter one.
        t.assertEqual(ret.path, path)
