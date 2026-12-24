"""Contract tests for round-trip byte identity (ADR 0004).

The markdown files stay authoritative and hand-edited, so btodo must
never reformat a file it did not mean to change. This suite pins that
guarantee against the committed list fixtures and against every shape
the parser distinguishes. It outlives the property refactor.
"""

from pathlib import Path
from unittest import TestCase

from battodo.parser import TodoDocument

TODO_DIR = Path(__file__).parent.parent / 'cli' / 'data' / 'todo'
WORK = TODO_DIR / 'work.md'
# The first open task of `work.md`, and the same line once btodo
# stamps an id on it.
OVERDUE_INDEX = 4
OVERDUE = '- [ ] Overdue task [P:4] [LOE:2] [DUE:2026-08-01]'
STAMPED = f'{OVERDUE} [ID:zz01ab]'
# The line an appended entry takes: after the last open entry, and
# before the blank run that precedes the next heading.
APPENDED_INDEX = 15
# The task with children in `work.md`, and every line of its block.
PARENT_INDEX = 6
PARENT_BLOCK = {6, 7, 8, 9}

# A task with description lines, and a child with one of its own.
DESCRIBED = (
    '## Open\n\n- [ ] Parent task [P:1]\n'
    '      A first line.\n'
    '        A second line.\n'
    '  - [ ] Child task [LOE:2]\n'
    '        A line of the child.\n'
)

# Every construct the parser branches on, one case each. The titles
# name the role the line plays, not any real task.
SHAPES = {
    'blank runs between entries': (
        '# Roles\n\n## Open\n\n\n- [ ] First task [P:1]\n\n\n\n'
        '- [ ] Second task [P:2]\n\n## Done\n'
    ),
    'nested children': (
        '## Open\n\n- [ ] Parent task [P:1]\n'
        '  - [ ] Child task [LOE:2]\n'
        '    - [ ] Grandchild task [LOE:1]\n'
    ),
    'fieldless subtasks and note lines': (
        '## Open\n\n- [ ] Parent task [P:1]\n'
        '      A note line under the parent.\n'
        '  - [ ] Fieldless subtask\n'
    ),
    'fields in any order': (
        '## Open\n\n- [ ] First task [LOE:2] [P:1] [DUE:2026-01-01]\n'
        '- [ ] Second task [DUE:2026-01-02] [TAGS:a,b] [P:3] [LOE:1]\n'
    ),
    'trailing whitespace': '## Open\n\n- [ ] First task [P:1]   \n   \n',
    'no trailing newline': '## Open\n\n- [ ] First task [P:1]',
    'a checked task': '## Open\n\n- [x] First task [P:1]\n\n## Done\n',
    'a comment line after a task': (
        '## Open\n\n- [ ] First task [P:1]\n<!-- Not a note. -->\n'
    ),
    'no open section': '# Roles\n\nProse, and no section at all.\n',
    'an empty document': '',
}


def round_trip(text: str) -> str:
    """Return `text` as the parser gives it back."""
    return TodoDocument(text).text


class RoundTripTests(TestCase):
    """Contract tests for battodo.parser.TodoDocument byte identity."""

    maxDiff = None

    def test_list_files(t) -> None:
        paths = sorted(TODO_DIR.glob('*.md'))
        t.assertTrue(paths, f'no fixture lists in {TODO_DIR}')

        for path in paths:
            with t.subTest(path.name):
                text = path.read_text(encoding='utf-8')
                ret = round_trip(text)
                t.assertEqual(ret, text)

    def test_parsed_shapes(t) -> None:
        for name, text in SHAPES.items():
            with t.subTest(name):
                ret = round_trip(text)
                t.assertEqual(ret, text)


class TaskNodeTests(TestCase):
    """Contract tests for battodo.parser.TaskNode, against a real list."""

    def setUp(t) -> None:
        tasks = TodoDocument(WORK.read_text(encoding='utf-8')).tasks
        t.tk = next(task for task in tasks if task.raw_index == PARENT_INDEX)

    def test_block(t) -> None:
        ret = t.tk.block
        # The task line, then its three children, one level down.
        t.assertEqual(ret, PARENT_BLOCK)

    def test_snapshot(t) -> None:
        with t.subTest('a task with no description lines has no description'):
            ret = t.tk.snapshot
            t.assertNotIn('description', ret)

        with t.subTest('each child as its own snapshot, done ones too'):
            ret = t.tk.snapshot
            t.assertEqual(
                ret['children'],
                [
                    {
                        'title': 'Open fieldless subtask',
                        'done': False,
                        'fields': {},
                    },
                    {
                        'title': 'Open subtask',
                        'done': False,
                        'fields': {'LOE': '1'},
                    },
                    {
                        'title': 'Completed fieldless subtask',
                        'done': True,
                        'fields': {},
                    },
                ],
            )

        (parent,) = TodoDocument(DESCRIBED).tasks
        (child,) = parent.children

        with t.subTest('the description lines, stripped and joined'):
            ret = parent.snapshot
            t.assertEqual(ret['description'], 'A first line.\nA second line.')

        with t.subTest('a child holds its own'):
            ret = child.snapshot
            t.assertEqual(ret['description'], 'A line of the child.')

    def test_listed_snapshot(t) -> None:
        ret = t.tk.listed_snapshot('work')
        # The snapshot, and the list that holds the task.
        t.assertEqual(ret, {**t.tk.snapshot, 'list': 'work'})


class TodoDocumentTests(TestCase):
    """Contract tests for battodo.parser.TodoDocument, against a real list."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = WORK.read_text(encoding='utf-8')
        t.td = TodoDocument(t.source)

    def test_lines(t) -> None:
        ret = t.td.lines

        with t.subTest('every line of the file, verbatim and in order'):
            t.assertEqual(ret, t.source.split('\n'))

        with t.subTest('addressed by the index a task carries'):
            t.assertEqual(ret[OVERDUE_INDEX], OVERDUE)

    def test_tasks(t) -> None:
        ret = t.td.tasks

        with t.subTest('the open section, top level in file order'):
            titles = [task.title for task in ret]

            t.assertEqual(
                titles,
                [
                    'Overdue task',
                    'Due today task',
                    'Legacy priority task',
                    (
                        'A very long task title that the task column '
                        'has to clip to fit'
                    ),
                    'Placeholder due date task',
                    'Lowest ranked task',
                    'Completed task',
                    'Future recurring task',
                ],
            )

        with t.subTest('a task addresses its own line'):
            first = ret[0]
            t.assertEqual(first.raw_index, OVERDUE_INDEX)
            t.assertEqual(first.raw, OVERDUE)

        with t.subTest('children hang off the task they are indented under'):
            titles = [task.title for task in ret[2].children]

            t.assertEqual(
                titles,
                [
                    'Open fieldless subtask',
                    'Open subtask',
                    'Completed fieldless subtask',
                ],
            )

        with t.subTest('a section that is not Open yields no task'):
            titles = [task.title for task in ret]
            t.assertNotIn('Task outside the open section', titles)

        with t.subTest('two Open sections give the tasks of both, in order'):
            tasks = TodoDocument(
                '## Open\n\n- [ ] First task [P:1]\n\n## Done\n\n'
                '- [ ] Closed-section task\n\n## Open\n\n'
                '- [ ] Second task [P:2]\n'
            ).tasks

            titles = [task.title for task in tasks]
            t.assertEqual(titles, ['First task', 'Second task'])

        with t.subTest('a ### heading in Open is a line of the task above'):
            # Suspect: #126 decides this edge.
            parent, after = TodoDocument(
                '## Open\n\n- [ ] Parent task [P:1]\n### Sub heading\n'
                '- [ ] Next task [P:2]\n'
            ).tasks

            t.assertEqual(parent.description_lines, ['### Sub heading'])
            t.assertEqual(after.title, 'Next task')

        with t.subTest('a comment tail on its own line is a description'):
            # Suspect: #126 decides this edge.
            (parent,) = TodoDocument(
                '## Open\n\n- [ ] Parent task [P:1]\n<!-- one\ntwo -->\n'
            ).tasks
            t.assertEqual(parent.description_lines, ['two -->'])

        with t.subTest('a note line before any task is dropped'):
            (first,) = TodoDocument(
                '## Open\n\nA note line before any task.\n'
                '- [ ] First task [P:1]\n'
            ).tasks
            t.assertEqual(first.description_lines, [])

        with t.subTest('indents 0, 4, 2 make the 4 and the 2 children of 0'):
            (parent,) = TodoDocument(
                '## Open\n\n- [ ] Parent task [P:1]\n'
                '    - [ ] Deep child\n  - [ ] Shallow child\n'
            ).tasks

            titles = [task.title for task in parent.children]
            t.assertEqual(titles, ['Deep child', 'Shallow child'])

        with t.subTest('a tab indent is a child, one column deep'):
            (parent,) = TodoDocument(
                '## Open\n\n- [ ] Parent task [P:1]\n\t- [ ] Tab child\n'
            ).tasks

            (child,) = parent.children
            t.assertEqual(child.indent, 1)

    def test_ancestries(t) -> None:
        ret = t.td.ancestries

        with t.subTest('every open task at any depth, in file order'):
            paths = [' > '.join(task.title for task in found) for found in ret]
            t.assertEqual(
                paths,
                [
                    'Overdue task',
                    'Due today task',
                    'Legacy priority task',
                    'Legacy priority task > Open fieldless subtask',
                    'Legacy priority task > Open subtask',
                    'Legacy priority task > Completed fieldless subtask',
                    (
                        'A very long task title that the task column '
                        'has to clip to fit'
                    ),
                    'Placeholder due date task',
                    'Lowest ranked task',
                    'Completed task',
                    'Future recurring task',
                ],
            )

        with t.subTest('each one holds the nodes of the task tree'):
            parent = t.td.tasks[2]
            t.assertIs(ret[2][0], parent)
            t.assertIs(ret[3][1], parent.children[0])

    def test_text(t) -> None:
        with t.subTest('the source, byte for byte, until a method writes'):
            ret = t.td.text
            t.assertEqual(ret, t.source)

        with t.subTest('and the edited file after one'):
            t.td.set_field(OVERDUE_INDEX, 'ID', 'zz01ab')
            ret = t.td.text
            t.assertEqual(ret, t.source.replace(OVERDUE, STAMPED))

    def test_set_field(t) -> None:
        with t.subTest('an absent field is appended, and the line returned'):
            ret = t.td.set_field(OVERDUE_INDEX, 'ID', 'zz01ab')
            t.assertEqual(ret, STAMPED)
            t.assertEqual(t.td.lines[OVERDUE_INDEX], STAMPED)

        with t.subTest('an existing field is replaced where it stands'):
            ret = t.td.set_field(OVERDUE_INDEX, 'P', '2')
            t.assertEqual(ret, STAMPED.replace('[P:4]', '[P:2]'))

        with t.subTest('a value is written as given, a backslash too'):
            ret = t.td.set_field(OVERDUE_INDEX, 'P', r'a\nb')
            t.assertEqual(ret, STAMPED.replace('[P:4]', r'[P:a\nb]'))

    def test_set_fields(t) -> None:
        stamped = STAMPED.replace('[P:4]', '[P:2]')

        ret = t.td.set_fields(OVERDUE_INDEX, {'P': '2', 'ID': 'zz01ab'})

        with t.subTest('each field in turn, and the line returned'):
            t.assertEqual(ret, stamped)
            t.assertEqual(t.td.lines[OVERDUE_INDEX], stamped)

    def test_set_title(t) -> None:
        renamed = OVERDUE.replace('Overdue task', 'Renamed task')

        with t.subTest('the title changes, every field keeps its place'):
            ret = t.td.set_title(OVERDUE_INDEX, 'Renamed task')
            t.assertEqual(ret, renamed)
            t.assertEqual(t.td.lines[OVERDUE_INDEX], renamed)

        with t.subTest('a line that is not a task is rejected'):
            with t.assertRaises(ValueError) as caught:
                t.td.set_title(0, 'Renamed task')

            t.assertEqual(
                str(caught.exception),
                "not a task line: '# Work'",
            )

    def test_append_open(t) -> None:
        entry = '- [ ] Added task [P:1]'
        expected = t.source.split('\n')
        expected.insert(APPENDED_INDEX, entry)

        ret = t.td.append_open(entry)

        with t.subTest('the entry lands last in the open section'):
            t.assertEqual(ret, APPENDED_INDEX)
            t.assertEqual(t.td.lines[APPENDED_INDEX], entry)

        with t.subTest('and every other line keeps its text and order'):
            t.assertEqual(t.td.text, '\n'.join(expected))

    def test_open_end(t) -> None:
        ret = t.td.open_end
        # After the last open entry, before the blank run that ends it.
        t.assertEqual(ret, APPENDED_INDEX)

    def test_insert(t) -> None:
        line = '  - [ ] Inserted subtask [LOE:1]'
        index = max(PARENT_BLOCK) + 1
        expected = t.source.split('\n')
        expected.insert(index, line)

        t.td.insert(index, line)

        with t.subTest('the line takes the index, every later line moves'):
            t.assertEqual(t.td.text, '\n'.join(expected))

    def test_insert_description(t) -> None:
        lines = ['A first line.', 'A second line.']

        with t.subTest('under a task line, past its checkbox'):
            t.td.insert_description(OVERDUE_INDEX, lines)

            ret = t.td.lines[OVERDUE_INDEX : OVERDUE_INDEX + 4]

            t.assertEqual(
                ret,
                [
                    OVERDUE,
                    '      A first line.',
                    '      A second line.',
                    '- [ ] Due today task [P:3] [LOE:1] [DUE:2026-08-05]',
                ],
            )

        with t.subTest('and the parser reads them back as its description'):
            (overdue, *_) = TodoDocument(t.td.text).tasks
            t.assertEqual(overdue.description, 'A first line.\nA second line.')

        with t.subTest('a subtask line takes them one level deeper'):
            fresh = TodoDocument(t.source)
            subtask_index = PARENT_INDEX + 2

            fresh.insert_description(subtask_index, ['A line.'])

            written = fresh.lines[subtask_index + 1]
            t.assertEqual(written, '        A line.')

    def test_drop(t) -> None:
        with t.subTest('the lines go, and every other line stays'):
            kept = [
                line
                for index, line in enumerate(t.source.split('\n'))
                    if index not in PARENT_BLOCK
            ]  # fmt: skip

            t.td.drop(PARENT_BLOCK)

            t.assertEqual(t.td.text, '\n'.join(kept))

        with t.subTest('a blank on either side leaves one blank behind'):
            spaced = TodoDocument(SHAPES['blank runs between entries'])

            spaced.drop({9})

            t.assertEqual(
                spaced.text,
                '# Roles\n\n## Open\n\n\n- [ ] First task [P:1]\n\n\n\n'
                '## Done\n',
            )

    def test_mark_done(t) -> None:
        t.td.mark_done(OVERDUE_INDEX)
        ret = t.td.lines[OVERDUE_INDEX]
        t.assertEqual(ret, OVERDUE.replace('- [ ]', '- [x]'))

    def test_mark_open(t) -> None:
        t.td.mark_done(OVERDUE_INDEX)
        t.td.mark_open(OVERDUE_INDEX)
        # A box checked and cleared again gives the line back.
        t.assertEqual(t.td.text, WORK.read_text(encoding='utf-8'))
