"""Contract tests for SubtaskAddition, against real files."""

from pathlib import Path
from unittest import TestCase

from battodo.lists import ListError
from battodo.mutate import SubtaskAddition
from battodo.selector import SelectionError
from tests.integration.lists_test import source_dir
from tests.integration.lists_test import write as write_list

from .events import as_journaled, journaled
from .samples import (
    A_LIST,
    DESCRIPTION,
    NO_ID_TASK,
    TODAY,
    a_source,
    a_task,
    an_id_choice,
    id_on,
    subtask,
    with_line,
    with_lines,
)

# A list whose one task carries an `[ID:]` with nothing in it.
EMPTY_ID_TASK = '- [ ] A task with an empty id [P:2] [ID:]'
EMPTY_ID_LIST = f'## Open\n\n{EMPTY_ID_TASK}\n'
# Two subtasks that a hand edit indented by four and by three spaces, each
# below its parent.
HAND_INDENTED_TASKS = (
    '- [ ] A parent of a hand-indented subtask [P:1] [ID:hp02ab]',
    '    - [ ] A hand-indented subtask [ID:hi01ab]',
    '- [ ] A parent of an oddly indented subtask [P:1] [ID:op01ab]',
    '   - [ ] An oddly indented subtask [ID:oi01ab]',
)


class SubtaskAdditionTests(TestCase):
    """Contract tests for battodo.mutate.SubtaskAddition."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_source(t)
        t.id_choice = an_id_choice(t)
        t.sa = SubtaskAddition(
            a_task(t.source, '9o71lx', TODAY),
            'a-list',
            'A new subtask',
            {'LOE': '2'},
        )

    def test_write(t) -> None:
        t.sa.write()

        written = (t.source / 'a-list.md').read_text(encoding='utf-8')

        # The list holds the text the add derives, the journal its event.
        t.assertEqual({t.source / 'a-list.md': written}, t.sa.lists)
        t.assertEqual(journaled(t.source), as_journaled(t.sa.events))

        with t.subTest('a parent with no id: the new task takes the first id'):
            t.id_choice.reset_mock()
            t.id_choice.side_effect = 'nw01abpa01ab'
            source = source_dir(t)
            write_list(source, 'a-list', '- [ ] A parent with no id [P:1]')
            added = subtask(source, 'A parent with no id')

            added.write()

            written = (source / 'a-list.md').read_text(encoding='utf-8')
            t.assertEqual(
                written,
                '# a-list\n\n## Open\n\n'
                '- [ ] A parent with no id [P:1] [ID:pa01ab]\n'
                '  - [ ] A new subtask [ID:nw01ab]\n',
            )
            t.assertEqual(
                journaled(source),
                [('TaskUpdated', 'task/pa01ab'), ('TaskAdded', 'task/nw01ab')],
            )

    def test_path(t) -> None:
        ret = t.sa.path
        t.assertEqual(ret, t.source / 'a-list.md')

    def test_lists(t) -> None:
        with t.subTest('last in its parent block, one level deeper'):
            ret = t.sa.lists
            expected = with_line(A_LIST, 8, t.sa.entry)
            t.assertEqual(ret, {t.source / 'a-list.md': expected})

        with t.subTest('a parent with no id is stamped first'):
            unidentified = subtask(t.source, 'A task with no id')

            (text,) = unidentified.lists.values()

            _, added = unidentified.events
            stamp = f'{NO_ID_TASK} [ID:{added.payload["parent"]}]'
            expected = A_LIST.replace(NO_ID_TASK, stamp)
            t.assertEqual(text, with_line(expected, 9, unidentified.entry))

        with t.subTest('a description goes under the subtask line'):
            described = subtask(t.source, '9o71lx', description=DESCRIPTION)

            (text,) = described.lists.values()

            lines = [
                described.entry,
                '        A first line.',
                '        A second line.',
            ]
            t.assertEqual(text, with_lines(A_LIST, 8, lines))

        with t.subTest('a subtask takes a repeat of its own'):
            repeating = subtask(t.source, '9o71lx', fields={'REPEAT': '7d'})
            line = repeating.entry
            t.assertRegex(
                line,
                r'^  - \[ \] A new subtask \[REPEAT:7d\] \[ID:[0-9a-z]{6}\]$',
            )

        with t.subTest('a subtask nests one level under a subtask'):
            deeper = subtask(t.source, 'A subtask of it')
            line = deeper.entry
            t.assertRegex(
                line,
                r'^    - \[ \] A new subtask \[ID:[0-9a-z]{6}\]$',
            )

        with t.subTest('a parent with no field is given an id'):
            below = subtask(t.source, 'A fieldless subtask')

            (text,) = below.lists.values()

            _, added = below.events
            parent_id = added.payload['parent']
            _, added_id = added.payload['delta']['ID']
            t.assertIn(
                f'  - [ ] A fieldless subtask [ID:{parent_id}]\n'
                f'    - [ ] A new subtask [ID:{added_id}]\n',
                text,
            )

        refused = {
            'a list no file carries': (
                subtask(t.source, '9o71lx', list_name='a-missing-list'),
                ListError,
                "no list named 'a-missing-list'",
            ),
            'a field only the top-level task carries': (
                subtask(t.source, '9o71lx', fields={'P': '3'}),
                ValueError,
                'P belongs to the top-level task, not to a subtask',
            ),
            'a parent in another list': (
                subtask(t.source, '9o71lx', list_name='another-list'),
                ValueError,
                "'9o71lx' names a task in a-list.md, not another-list.md",
            ),
            'a parent no selector reaches': (
                subtask(t.source, 'nothing'),
                SelectionError,
                "no open task matches 'nothing'",
            ),
            'a title with a line break': (
                subtask(t.source, '9o71lx', title='A new\nsubtask'),
                ValueError,
                'title must hold no line break',
            ),
            'a title with a field': (
                subtask(t.source, '9o71lx', title='A title [LOE:9] around it'),
                ValueError,
                r"title must hold no field marker '\[LOE:'",
            ),
            'a title with an id': (
                subtask(
                    t.source, '9o71lx', title='A title [ID:tt01aa] around it'
                ),
                ValueError,
                r"title must hold no field marker '\[ID:'",
            ),
            'a description line that reads as a heading': (
                subtask(t.source, '9o71lx', description='## A heading'),
                ValueError,
                "description line '## A heading' reads as a heading",
            ),
        }
        for name, (refusal, error, message) in refused.items():
            with t.subTest(name), t.assertRaisesRegex(error, message):
                _ = refusal.lists

        with t.subTest('a parent whose id is empty is stamped too'):
            unrecorded = under_an_empty_id(t.source)

            (text,) = unrecorded.lists.values()

            _, added = unrecorded.events
            stamp = EMPTY_ID_TASK.replace(
                '[ID:]',
                f'[ID:{added.payload["parent"]}]',
            )
            t.assertEqual(text, f'## Open\n\n{stamp}\n{unrecorded.entry}\n')

        with t.subTest('a description of one line, in the whole list'):
            t.id_choice.reset_mock()
            t.id_choice.side_effect = 'nw01ab'
            described = subtask(t.source, '9o71lx', description='A line.')

            (text,) = described.lists.values()

            t.assertEqual(
                text,
                """# A list

## Open

- [ ] A task [P:4] [LOE:8] [ADDED:2026-07-06] [ID:9o71lx]
      A note that stays put.
  - [ ] A subtask of it [LOE:2]
  - [ ] A fieldless subtask
  - [ ] A new subtask [ID:nw01ab]
        A line.
- [ ] A task with no id [P:2]
- [ ] A recurring task [P:3] [DUE:2026-08-05] [REPEAT:7d] [ID:rr01ab]
  - [ ] A subtask that does not recur [LOE:1]

- [ ] A task between blank lines [P:1] [ID:bb01cd]

## Done
""",
            )

    def test_entry(t) -> None:
        with t.subTest('the supplied fields, then the id'):
            ret = t.sa.entry
            t.assertRegex(
                ret,
                r'^  - \[ \] A new subtask \[LOE:2\] \[ID:\w{6}\]$',
            )

        write_list(t.source, 'a-hand-indented-list', *HAND_INDENTED_TASKS)
        cases = {
            'the space before a title stays, the spaces after it go': (
                subtask(t.source, '9o71lx', title=' A spaced title  '),
                '  - [ ]  A spaced title [ID:nw01ab]',
            ),
            'two spaces deeper than a parent that a hand indented by four': (
                subtask(t.source, 'hi01ab', list_name='a-hand-indented-list'),
                '      - [ ] A new subtask [ID:nw01ab]',
            ),
            'two spaces deeper than a parent that a hand indented by three': (
                subtask(t.source, 'oi01ab', list_name='a-hand-indented-list'),
                '     - [ ] A new subtask [ID:nw01ab]',
            ),
        }
        for name, (added, expected) in cases.items():
            with t.subTest(name):
                t.id_choice.reset_mock()
                t.id_choice.side_effect = 'nw01ab'

                ret = added.entry

                t.assertEqual(ret, expected)

    def test_events(t) -> None:
        with t.subTest('one TaskAdded, which names the parent by id'):
            child_id = id_on(t.sa.entry)

            (ret,) = t.sa.events

            t.assertEqual(
                ret,
                (
                    'TaskAdded',
                    f'task/{child_id}',
                    {
                        'delta': {'LOE': [None, '2'], 'ID': [None, child_id]},
                        'snapshot': {
                            'list': 'a-list',
                            'title': 'A new subtask',
                            'done': False,
                            'fields': {'LOE': '2', 'ID': child_id},
                        },
                        'parent': '9o71lx',
                    },
                ),
            )

        with t.subTest('the snapshot carries the description'):
            described = subtask(t.source, '9o71lx', description=DESCRIPTION)

            (event,) = described.events

            t.assertEqual(
                event.payload['snapshot']['description'],
                'A first line.\nA second line.',
            )

        with t.subTest('a parent stamped first records the stamp first'):
            unidentified = subtask(t.source, 'A task with no id')

            stamp, added = unidentified.events

            # The parent is at index 8 in the lines as written.
            (text,) = unidentified.lists.values()
            parent_id = id_on(text.split('\n')[8])
            t.assertEqual(
                stamp,
                (
                    'TaskUpdated',
                    f'task/{parent_id}',
                    {
                        'delta': {'ID': [None, parent_id]},
                        'snapshot': {
                            'list': 'a-list',
                            'title': 'A task with no id',
                            'done': False,
                            'fields': {'P': '2'},
                        },
                    },
                ),
            )
            t.assertEqual(added.payload['parent'], parent_id)

        with t.subTest('the attributes go on the TaskAdded alone'):
            unidentified = SubtaskAddition(
                a_task(t.source, 'A task with no id', TODAY),
                'a-list',
                'A new subtask',
                {},
                attrs={'cost': '45.00'},
            )

            stamp, added = unidentified.events

            t.assertNotIn('attrs', stamp.payload)
            t.assertEqual(added.payload['attrs'], {'cost': '45.00'})

        with t.subTest('a parent whose id is empty is stamped first too'):
            unrecorded = under_an_empty_id(t.source)

            streams = [event.stream for event in unrecorded.events]

            # The parent is at index 2 in the lines as written.
            (text,) = unrecorded.lists.values()
            parent_id = id_on(text.split('\n')[2])
            added_id = id_on(unrecorded.entry)
            t.assertEqual(streams, [f'task/{parent_id}', f'task/{added_id}'])


def under_an_empty_id(source: Path) -> SubtaskAddition:
    """A new subtask under a parent whose `[ID:]` holds nothing."""
    list_file = source / 'an-empty-id-list.md'
    list_file.write_text(EMPTY_ID_LIST, encoding='utf-8')
    return subtask(
        source,
        'A task with an empty id',
        list_name='an-empty-id-list',
    )
