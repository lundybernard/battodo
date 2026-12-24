from unittest import TestCase

from ..parser import Section, TaskLine, TaskNode

# A section that holds every kind of line a task note range meets.
SECTION_LINES = [
    '## Open',
    'A note line before any task.',
    '- [ ] A task [P:1]',
    '      A note line.',
    '<!-- A comment. -->',
    '',
    '      Another note line.',
    '  - [x] A done subtask [LOE:2]',
    '      A note of the subtask.',
    '## Done',
]
SECTION_INDICES = list(range(1, 9))
# Task lines whose indent goes down by less than it went up.
NESTED_LINES = [
    '- [ ] A task',
    '    - [ ] A deep subtask',
    '  - [ ] A shallow subtask',
    '      - [ ] A fieldless subtask',
    '- [ ] Another task',
]


class SectionTests(TestCase):
    """Unit tests for battodo.parser.Section."""

    maxDiff = None

    def setUp(t) -> None:
        t.sn = Section(SECTION_LINES, SECTION_INDICES)

    def test_nodes(t) -> None:
        ret = t.sn.nodes

        t.assertEqual(
            ret,
            [
                TaskNode(
                    raw_index=2,
                    indent=0,
                    done=False,
                    title='A task',
                    fields={'P': '1'},
                    raw='- [ ] A task [P:1]',
                    # Default: children=[],
                    note_indices=[3, 6],
                    description_lines=['A note line.', 'Another note line.'],
                ),
                TaskNode(
                    raw_index=7,
                    indent=2,
                    done=True,
                    title='A done subtask',
                    fields={'LOE': '2'},
                    raw='  - [x] A done subtask [LOE:2]',
                    note_indices=[8],
                    description_lines=['A note of the subtask.'],
                ),
            ],
        )

    def test_task_lines(t) -> None:
        ret = t.sn._task_lines

        t.assertEqual(
            ret,
            [
                TaskLine(2, '- [ ] A task [P:1]'),
                TaskLine(7, '  - [x] A done subtask [LOE:2]'),
            ],
        )

    def test_notes(t) -> None:
        ret = t.sn._notes
        # The note before the first task line falls in no range.
        t.assertEqual(ret, [[3, 6], [8]])

    def test_stops(t) -> None:
        with t.subTest('the next task line, then the end of the section'):
            ret = t.sn._stops
            t.assertEqual(ret, [7, 9])

        with t.subTest('none, where the section is empty'):
            t.sn.indices = []
            ret = t.sn._stops
            t.assertEqual(ret, [])

    def test__starts(t) -> None:
        ret = t.sn._starts
        t.assertEqual(ret, [2, 7])

    def test_end(t) -> None:
        with t.subTest('the index after the last line of the section'):
            ret = t.sn._end
            t.assertEqual(ret, 9)

        with t.subTest('0, where the section is empty'):
            t.sn.indices = []
            ret = t.sn._end
            t.assertEqual(ret, 0)

    def test__stripped_lines(t) -> None:
        t.sn.indices = [3, 4, 5]

        ret = t.sn._stripped_lines

        # The lines of the section alone, a comment and a blank one too.
        t.assertEqual(
            ret, {3: 'A note line.', 4: '<!-- A comment. -->', 5: ''}
        )

    def test_texts(t) -> None:
        ret = t.sn._texts

        # A blank line and a comment hold no text.
        t.assertEqual(
            ret,
            {
                1: 'A note line before any task.',
                2: '- [ ] A task [P:1]',
                3: 'A note line.',
                6: 'Another note line.',
                7: '- [x] A done subtask [LOE:2]',
                8: 'A note of the subtask.',
            },
        )

    def test_descriptions(t) -> None:
        ret = t.sn._descriptions

        t.assertEqual(
            ret,
            [
                ['A note line.', 'Another note line.'],
                ['A note of the subtask.'],
            ],
        )

    def test_parents(t) -> None:
        with t.subTest('the position of each parent, None at the top'):
            ret = t.sn.parents
            t.assertEqual(ret, [None, 0])

        with t.subTest('the nearest earlier line with a lower indent'):
            t.sn.lines = NESTED_LINES
            t.sn.indices = [0, 1, 2, 3, 4]

            ret = t.sn.parents

            t.assertEqual(ret, [None, 0, 0, 2, None])

    def test__shallower_positions(t) -> None:
        t.sn.lines = NESTED_LINES
        t.sn.indices = [0, 1, 2, 3, 4]

        ret = t.sn._shallower_positions

        # A line with an equal indent is not one of them.
        t.assertEqual(ret, [[], [0], [0], [0, 1, 2], []])
