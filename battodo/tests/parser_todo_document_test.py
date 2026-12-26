from unittest import TestCase
from unittest.mock import Mock, PropertyMock, patch

from ..parser import Section, TaskNode, TodoDocument

OPEN_DOC = """# Work

<!-- Active: Mon-Fri -->

## Open

<!-- Add items here. -->

- [ ] A parent [P:95] [BUMPED:2026-08-08] [ADDED:2026-07-01] [LOE:8] [TAGS:a,b]
      A note line, six-space indented.
  - [ ] The fielded subtask [LOE:3]
    - [ ] Fieldless subtask
  - [ ] Plain fieldless child

- [x] A closed task [P:3] [DUE:2026-01-01] [REPEAT:14d]

## Done
"""

# Line indices into OPEN_DOC.
PARENT_INDEX = 8
NOTE_INDEX = 9
# The parent's subtasks: the one with a field, the one below it, and
# the fieldless one beside it.
SUB_INDICES = (10, 11, 12)
CLOSED_INDEX = 14
APPEND_INDEX = 15
PARENT = (
    '- [ ] A parent [P:95] [BUMPED:2026-08-08] [ADDED:2026-07-01] [LOE:8] '
    '[TAGS:a,b]'
)
CLOSED = '- [x] A closed task [P:3] [DUE:2026-01-01] [REPEAT:14d]'


class TodoDocumentTests(TestCase):
    """Unit tests for battodo.parser.TodoDocument."""

    maxDiff = None

    def setUp(t) -> None:
        t.td = TodoDocument(OPEN_DOC)

    def test_lines(t) -> None:
        ret = t.td.lines

        with t.subTest('the source, split verbatim'):
            t.assertEqual(ret, OPEN_DOC.split('\n'))

        with t.subTest('addressed by the index a task carries'):
            t.assertEqual(ret[CLOSED_INDEX], CLOSED)

    def test_tasks(t) -> None:
        ret = t.td.tasks

        with t.subTest('the open section, top level in file order'):
            titles = [task.title for task in ret]
            t.assertEqual(titles, ['A parent', 'A closed task'])

        with t.subTest('the check mark decides done'):
            flags = [task.done for task in ret]
            t.assertEqual(flags, [False, True])

        with t.subTest('fields parse off the line, and leave the title'):
            fields = ret[0].fields

            t.assertEqual(
                fields,
                {
                    'P': '95',
                    'BUMPED': '2026-08-08',
                    'ADDED': '2026-07-01',
                    'LOE': '8',
                    'TAGS': 'a,b',
                },
            )

        with t.subTest('a task addresses its own line'):
            t.assertEqual(ret[0].raw_index, PARENT_INDEX)
            t.assertEqual(ret[0].raw, t.td.lines[PARENT_INDEX])

        with t.subTest('children nest by indent, at any depth'):
            sub, fieldless = ret[0].children
            titles = [task.title for task in sub.children]

            t.assertEqual(sub.fields, {'LOE': '3'})
            t.assertEqual(fieldless.fields, {})
            t.assertEqual(titles, ['Fieldless subtask'])

        with t.subTest('subtasks in file order, whatever their titles'):
            document = TodoDocument(
                '## Open\n\n- [ ] A parent\n  - [ ] b, first in file\n'
                '  - [ ] a, second\n  - [ ] c, the last one in file\n'
            )

            (parent,) = document.tasks

            t.assertEqual(
                [task.title for task in parent.children],
                ['b, first in file', 'a, second', 'c, the last one in file'],
            )

        with t.subTest('a note line is an index on its task, not a child'):
            t.assertEqual(ret[0].note_indices, [NOTE_INDEX])

        with t.subTest('and its text, stripped, is a description line'):
            t.assertEqual(
                ret[0].description_lines,
                ['A note line, six-space indented.'],
            )

        with t.subTest('a section that is not Open yields no task'):
            outside = TodoDocument(
                '# H\n\n- [ ] Loose\n\n## Done\n\n- [ ] Shut\n'
            )

            outside_tasks = outside.tasks

            t.assertEqual(outside_tasks, [])

    def test_loose_lines(t) -> None:
        t.td.lines = ['# A list', '', '- [ ] A task', 'A note', '## Done']
        t.td._owned = {2, 3}

        ret = t.td.loose_lines

        t.assertEqual(ret, ['# A list', '', '## Done'])

    def test__owned(t) -> None:
        with t.subTest('each line of the block of each task'):
            t.td.tasks = [
                Mock(spec=TaskNode, block=block) for block in ({2, 3}, {5})
            ]

            ret = t.td._owned

            t.assertEqual(ret, {2, 3, 5})

        with t.subTest('cached: one walk of the tasks'):
            again = t.td._owned
            t.assertIs(again, ret)

        with t.subTest('none in a list with no task'):
            empty = TodoDocument('## Open\n')
            empty.tasks = []

            ret = empty._owned

            t.assertEqual(ret, set())

    @patch.object(TodoDocument, '_open_sections', new_callable=PropertyMock)
    def test_sections(t, open_sections: PropertyMock) -> None:
        open_sections.return_value = [[1, 2], [5]]

        ret = t.td._sections

        with t.subTest('a section per list of Open line indices'):
            t.assertEqual(
                ret,
                [Section(t.td.lines, [1, 2]), Section(t.td.lines, [5])],
            )

        with t.subTest('each one reads the lines of the document'):
            t.assertIs(ret[0].lines, t.td.lines)

    def test_open_sections(t) -> None:
        with t.subTest('the line indices under the Open heading'):
            open_indices = list(range(5, APPEND_INDEX + 1))
            ret = t.td._open_sections
            t.assertEqual(ret, [open_indices])

        with t.subTest('one list per Open section, each up to the next one'):
            t.td.lines = [
                '## Open',
                '- [ ] First task',
                '## Done',
                '- [ ] Closed-section task',
                '  ## Open  ',
                '- [ ] Second task',
            ]

            ret = t.td._open_sections

            t.assertEqual(ret, [[1], [5]])

        with t.subTest('none, where no Open heading stands'):
            t.td.lines = ['# A heading', '- [ ] Loose task']
            ret = t.td._open_sections
            t.assertEqual(ret, [])

    def test_open_bounds(t) -> None:
        with t.subTest('the Open heading, then the next heading'):
            ret = t.td._open_bounds
            t.assertEqual(ret, [(4, 16)])

        with t.subTest('a pair per Open section, the last up to the end'):
            t.td.lines = [
                '## Open',
                '- [ ] First task',
                '## Done',
                '- [ ] Closed-section task',
                '  ## Open  ',
                '- [ ] Second task',
            ]

            ret = t.td._open_bounds

            t.assertEqual(ret, [(0, 2), (4, 6)])

        with t.subTest('none, where no Open heading stands'):
            t.td.lines = ['# A heading', '- [ ] Loose task']
            ret = t.td._open_bounds
            t.assertEqual(ret, [])

    @patch.object(TodoDocument, '_heading_indices', new_callable=PropertyMock)
    def test__bounds(t, heading_indices: PropertyMock) -> None:
        heading_indices.return_value = [0, 2]
        t.td.lines = ['## Open', '- [ ] First task', '## Done', '']

        ret = t.td._bounds

        # The end of the file bounds the last section.
        t.assertEqual(ret, [0, 2, 4])

    def test_heading_indices(t) -> None:
        with t.subTest('every level-two heading, in file order'):
            ret = t.td._heading_indices
            t.assertEqual(ret, [4, 16])

        with t.subTest('a deeper heading or a bare ## is none'):
            t.td.lines = [
                '# A title',
                '## Open',
                '### A sub-heading',
                '  ## Done  ',
                '##No-space',
            ]

            ret = t.td._heading_indices

            t.assertEqual(ret, [1, 3])

    def test_open_headings(t) -> None:
        with t.subTest('the index of each Open heading'):
            ret = t.td.open_headings
            t.assertEqual(ret, [4])

        cases = {
            'at the first line too': (['## Open'], [0]),
            'but none in fenced code, which is an example': (
                ['# Guide', '```markdown', '## Open', '```'],
                [],
            ),
            'and one again once the fence closes': (
                ['```', '## Open', '```', '## Open'],
                [3],
            ),
        }

        for name, (lines, expected) in cases.items():
            with t.subTest(name):
                t.td.lines = lines
                ret = t.td.open_headings
                t.assertEqual(ret, expected)

    def test_fences(t) -> None:
        t.td.lines = ['# Guide', '```markdown', '## Open', '```', '## Open']
        ret = t.td._fences
        # The fence that each line opens is open from the next line on.
        t.assertEqual(ret, ['', '', '```', '```', ''])

    def test_fence_after(t) -> None:
        with t.subTest('a plain line opens no fence'):
            ret = t.td._fence_after('', '- [ ] fenced task')
            t.assertEqual(ret, '')

        cases = {
            'a run of three backticks opens one': ('', '```', '```'),
            'without the info string after it': ('', '```markdown', '```'),
            'or the indent before it': ('', '  ```', '```'),
            'a run of tildes opens one too': ('', '~~~', '~~~'),
            'a run of two opens none': ('', '``', ''),
            'inside a fence a plain line keeps it open': (
                '```',
                '## Open',
                '```',
            ),
            'the same run closes it': ('```', '```', ''),
            'with space around it too': ('```', '  ```  ', ''),
            'and so does a longer run': ('```', '````', ''),
            'a shorter run does not': ('````', '```', '````'),
            'nor a run of the other character': ('```', '~~~', '```'),
            'nor a run with text after it': ('```', '```markdown', '```'),
        }

        for name, (fence, line, expected) in cases.items():
            with t.subTest(name):
                ret = t.td._fence_after(fence, line)
                t.assertEqual(ret, expected)

    def test_ancestries(t) -> None:
        below = TaskNode(
            raw_index=3,
            indent=2,
            done=False,
            title='A subtask',
            fields={'LOE': '1'},
        )
        first = TaskNode(
            raw_index=1,
            indent=0,
            done=False,
            title='A task',
            fields={},
        )
        second = TaskNode(
            raw_index=2,
            indent=0,
            done=False,
            title='Another task',
            fields={},
            children=[below],
        )
        t.td.tasks = [first, second]

        ret = t.td.ancestries

        # Each top-level task's ancestries, joined in file order.
        t.assertEqual(ret, [[first], [second], [second, below]])

    @patch.object(TodoDocument, 'ancestries', new_callable=PropertyMock)
    def test_task_ids(t, ancestries: PropertyMock) -> None:
        parent, child, bare, empty = (
            Mock(spec=['task_id'], task_id=task_id)
            for task_id in ('pa01ab', '1h01ab', None, '')
        )
        ancestries.return_value = [[parent], [parent, child], [bare], [empty]]

        ret = t.td.task_ids

        # An `[ID:]` with nothing in it is no id.
        t.assertEqual(ret, {'pa01ab', '1h01ab'})

    def test_text(t) -> None:
        with t.subTest('the source, byte for byte, until a method writes'):
            ret = t.td.text
            t.assertEqual(ret, OPEN_DOC)

        with t.subTest('and the lines as they stand after one'):
            t.td.set_field(CLOSED_INDEX, 'ID', 'zz01ab')

            ret = t.td.text

            t.assertEqual(
                ret,
                OPEN_DOC.replace(CLOSED, f'{CLOSED} [ID:zz01ab]'),
            )

    def test_set_field(t) -> None:
        bumped = CLOSED.replace('[P:3]', '[P:2]')

        with t.subTest('an existing field is replaced where it stands'):
            ret = t.td.set_field(CLOSED_INDEX, 'P', '2')
            t.assertEqual(ret, bumped)

        with t.subTest('the edited line is stored, not only returned'):
            t.assertEqual(t.td.lines[CLOSED_INDEX], bumped)

        with t.subTest('an absent field is appended after the last'):
            ret = t.td.set_field(CLOSED_INDEX, 'ID', 'zz01ab')
            t.assertEqual(ret, f'{bumped} [ID:zz01ab]')

        with t.subTest('a trailing-whitespace line does not gain a gap'):
            spaced = TodoDocument('## Open\n- [ ] X [P:2]   \n')
            ret = spaced.set_field(1, 'ID', 'zz01ab')
            t.assertEqual(ret, '- [ ] X [P:2] [ID:zz01ab]')

        with t.subTest('a replacing value keeps its backslashes'):
            tagged = TodoDocument('## Open\n- [ ] X [TAGS:a-tag]\n')
            ret = tagged.set_field(1, 'TAGS', r'\1\n')
            t.assertEqual(ret, r'- [ ] X [TAGS:\1\n]')

        with t.subTest('None removes a field, and the space before it'):
            t.td.lines[CLOSED_INDEX] = CLOSED

            ret = t.td.set_field(CLOSED_INDEX, 'REPEAT', None)

            t.assertEqual(ret, '- [x] A closed task [P:3] [DUE:2026-01-01]')
            t.assertEqual(t.td.lines[CLOSED_INDEX], ret)

        with t.subTest('None leaves a line with no such field as it is'):
            ret = t.td.set_field(CLOSED_INDEX, 'REPEAT', None)
            t.assertEqual(ret, '- [x] A closed task [P:3] [DUE:2026-01-01]')

        with t.subTest('None removes each copy, so none is left to read'):
            twice = TodoDocument('## Open\n- [ ] X [REPEAT:7d] [REPEAT:14d]\n')
            ret = twice.set_field(1, 'REPEAT', None)
            t.assertEqual(ret, '- [ ] X')

    def test_set_fields(t) -> None:
        with t.subTest('each field in turn, and the edited line returned'):
            stamped = f'{CLOSED.replace("[P:3]", "[P:2]")} [ID:zz01ab]'

            ret = t.td.set_fields(CLOSED_INDEX, {'P': '2', 'ID': 'zz01ab'})

            t.assertEqual(ret, stamped)
            t.assertEqual(t.td.lines[CLOSED_INDEX], stamped)

        with t.subTest('no field leaves the line as it stands'):
            t.td.lines = OPEN_DOC.split('\n')
            ret = t.td.set_fields(CLOSED_INDEX, {})
            t.assertEqual(ret, CLOSED)

    def test_set_title(t) -> None:
        renamed = CLOSED.replace('A closed task', 'A new title')

        with t.subTest('the title changes, every field keeps its place'):
            ret = t.td.set_title(CLOSED_INDEX, 'A new title')
            t.assertEqual(ret, renamed)

        with t.subTest('the edited line is stored, not only returned'):
            t.assertEqual(t.td.lines[CLOSED_INDEX], renamed)

        with t.subTest('a fieldless line is the title alone, indent kept'):
            bare = TodoDocument('## Open\n  - [ ] X\n')
            ret = bare.set_title(1, 'Y')
            t.assertEqual(ret, '  - [ ] Y')

        with t.subTest('an empty title leaves one space before the fields'):
            fielded = TodoDocument('## Open\n- [ ] X [P:1]\n')
            ret = fielded.set_title(1, '')
            t.assertEqual(ret, '- [ ] [P:1]')

        with t.subTest('a line that is not a task is rejected'):
            with t.assertRaises(ValueError) as caught:
                t.td.set_title(NOTE_INDEX, 'A new title')

            t.assertEqual(
                str(caught.exception),
                "not a task line: '      A note line, six-space indented.'",
            )

    def test_append_open(t) -> None:
        entry = '- [ ] New [P:1]'
        expected = OPEN_DOC.split('\n')
        expected.insert(APPEND_INDEX, entry)

        ret = t.td.append_open(entry)

        with t.subTest('the entry lands last in the open section'):
            t.assertEqual(ret, APPEND_INDEX)
            t.assertEqual(t.td.lines[APPEND_INDEX], entry)

        with t.subTest('every other line keeps its text and order'):
            t.assertEqual(t.td.lines, expected)

        with t.subTest('an empty section takes the entry under its heading'):
            empty = TodoDocument('# Work\n\n## Open\n\n## Done\n')

            empty_ret = empty.append_open(entry)

            t.assertEqual(empty_ret, 3)
            t.assertEqual(
                empty.lines,
                ['# Work', '', '## Open', entry, '', '## Done', ''],
            )

        with t.subTest('a file with no open section raises'):
            headless = TodoDocument('# Work\n\n## Done\n')
            # The type is the whole fact: `next` gives the error no text.
            with t.assertRaises(StopIteration):
                headless.append_open(entry)

    def test_open_end(t) -> None:
        with t.subTest('after the last line of the open section'):
            ret = t.td.open_end
            t.assertEqual(ret, APPEND_INDEX)

        with t.subTest('under the heading of an empty section'):
            t.td.lines = ['# Work', '', '## Open', '', '## Done', '']
            ret = t.td.open_end
            t.assertEqual(ret, 3)

        with t.subTest('a file with no open section raises'):
            t.td.lines = ['# Work', '', '## Done', '']
            # The type is the whole fact: `next` gives the error no text.
            with t.assertRaises(StopIteration):
                _ = t.td.open_end

    def test_insert(t) -> None:
        line = '  - [ ] New child [LOE:1]'
        expected = OPEN_DOC.split('\n')
        expected.insert(CLOSED_INDEX - 1, line)

        t.td.insert(CLOSED_INDEX - 1, line)

        # The blank after the block, and every line after it, move down.
        t.assertEqual(t.td.lines, expected)

    def test_insert_description(t) -> None:
        with t.subTest('each line in order, past the checkbox of the task'):
            expected = OPEN_DOC.split('\n')
            expected[NOTE_INDEX:NOTE_INDEX] = [
                '      A line.',
                '      Another line.',
            ]

            t.td.insert_description(PARENT_INDEX, ['A line.', 'Another line.'])

            t.assertEqual(t.td.lines, expected)

        with t.subTest('an indented task line indents them as deep again'):
            t.td = TodoDocument(OPEN_DOC)
            sub_index = SUB_INDICES[0]

            t.td.insert_description(sub_index, ['A line.'])

            t.assertEqual(t.td.lines[sub_index + 1], '        A line.')

        with t.subTest('no line, no edit'):
            t.td = TodoDocument(OPEN_DOC)
            t.td.insert_description(PARENT_INDEX, [])
            t.assertEqual(t.td.lines, OPEN_DOC.split('\n'))

    def test_set_description(t) -> None:
        doc = TodoDocument(
            '## Open\n- [ ] A task\n      An old line.\n'
            '      Another old line.\n- [ ] Another task'
        )
        node = doc.tasks[0]

        doc.set_description(node, ['A new line.'])

        t.assertEqual(
            doc.lines,
            [
                '## Open',
                '- [ ] A task',
                '      A new line.',
                '- [ ] Another task',
            ],
        )

    def test_drop(t) -> None:
        lines = OPEN_DOC.split('\n')

        with t.subTest('a span between blank lines takes one along'):
            t.td.drop({PARENT_INDEX, *SUB_INDICES, NOTE_INDEX})
            # The blank after the span goes, the one before it stays.
            t.assertEqual(t.td.lines, lines[:PARENT_INDEX] + lines[14:])

        with t.subTest('a span beside a non-blank line leaves its blanks'):
            t.td.lines = list(lines)
            t.td.drop(set(SUB_INDICES))
            t.assertEqual(t.td.lines, lines[:10] + lines[13:])

        with t.subTest('a span at the end has no line after it to take'):
            t.td.lines = list(lines)
            t.td.drop({16, 17})
            t.assertEqual(t.td.lines, lines[:16])

        with t.subTest('a span at the start has no line before it'):
            t.td.lines = list(lines)
            t.td.drop({0})
            t.assertEqual(t.td.lines, lines[1:])

        with t.subTest('a span under a blank first line takes one along'):
            t.td.lines = ['', '- [ ] A task', '', '- [ ] Another task']
            t.td.drop({1})
            t.assertEqual(t.td.lines, ['', '- [ ] Another task'])

        with t.subTest('no index leaves every line'):
            t.td.lines = list(lines)
            t.td.drop(set())
            t.assertEqual(t.td.lines, lines)

    def test_mark_done(t) -> None:
        with t.subTest('the box is checked, the rest of the line kept'):
            t.td.mark_done(PARENT_INDEX)
            ret = t.td.lines[PARENT_INDEX]
            t.assertEqual(ret, PARENT.replace('- [ ]', '- [x]'))

        with t.subTest('an indented task keeps its indent'):
            t.td.mark_done(SUB_INDICES[0])
            ret = t.td.lines[SUB_INDICES[0]]
            t.assertEqual(ret, '  - [x] The fielded subtask [LOE:3]')

        with t.subTest('a box quoted in the title is left alone'):
            t.td.lines = ['## Open', '- [ ] Quote - [ ] in a title']
            t.td.mark_done(1)
            ret = t.td.lines[1]
            t.assertEqual(ret, '- [x] Quote - [ ] in a title')

    def test_mark_open(t) -> None:
        cases = {
            'the box is cleared, the rest of the line kept': (
                '- [x] A task [P:2]',
                '- [ ] A task [P:2]',
            ),
            'a capital X too': ('- [X] A task', '- [ ] A task'),
            'an indented task keeps its indent': (
                '    - [x] A subtask [LOE:1]',
                '    - [ ] A subtask [LOE:1]',
            ),
            'a box quoted in the title is left alone': (
                '- [x] Quote - [x] in a title',
                '- [ ] Quote - [x] in a title',
            ),
        }
        for name, (line, expected) in cases.items():
            with t.subTest(name):
                t.td.lines = ['## Open', line]

                t.td.mark_open(1)

                t.assertEqual(t.td.lines[1], expected)
