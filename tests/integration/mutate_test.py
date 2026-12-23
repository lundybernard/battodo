"""Contract tests for the write objects, against real files.

Inputs are real directories holding real todo lists. Each object
derives the list text, the log entries and the journal events from
them, and this layer asserts those values. Interaction checks stay in
the isolation tests beside the code.
"""

from datetime import date
from functools import partial
from itertools import chain
from os import utime
from pathlib import Path
from secrets import choice
from string import ascii_lowercase
from tempfile import TemporaryDirectory
from typing import Any
from unittest import TestCase
from unittest.mock import MagicMock, PropertyMock, patch

from battodo.journal import Journal
from battodo.lists import ListError, TodoSource
from battodo.mutate import (
    Addition,
    Annotation,
    Backfill,
    Changeset,
    CompletedLog,
    Completion,
    CompletionLines,
    Event,
    Reopen,
    SubtaskAddition,
    TaskCompletion,
    Update,
)
from battodo.mutate.changeset import Mutation
from battodo.mutate.restoration import Restoration
from battodo.mutate.task_edit import TaskEdit
from battodo.parser import Ancestry, TodoDocument
from battodo.repeat import RepeatError
from battodo.selector import SelectionError
from battodo.supplied import SuppliedEdit
from battodo.task import Task
from tests.environment import TZ
from tests.integration.lists_test import source_dir
from tests.integration.lists_test import write as write_list

TODAY = date(2026, 8, 8)
# A completion day the user gives, earlier than TODAY.
GIVEN_DAY = date(2026, 8, 1)
# A list holding every case the writes tell apart. The titles name the
# role each line plays.
A_LIST = """# A list

## Open

- [ ] A task [P:4] [LOE:8] [ADDED:2026-07-06] [ID:9o71lx]
      A note that stays put.
  - [ ] A subtask of it [LOE:2]
  - [ ] A fieldless subtask
- [ ] A task with no id [P:2]
- [ ] A recurring task [P:3] [DUE:2026-08-05] [REPEAT:7d] [ID:rr01ab]
  - [ ] A subtask that does not recur [LOE:1]

- [ ] A task between blank lines [P:1] [ID:bb01cd]

## Done
"""
A_TASK = '- [ ] A task [P:4] [LOE:8] [ADDED:2026-07-06] [ID:9o71lx]'
A_CHILD = '  - [ ] A subtask of it [LOE:2]'
NO_ID_TASK = '- [ ] A task with no id [P:2]'
RENAMED_TASK = (
    '- [ ] A renamed task [P:5] [LOE:8] [ADDED:2026-07-06] [ID:9o71lx] '
    '[DUE:2026-09-01]'
)
# A description, and its lines as a top-level task carries them.
DESCRIPTION = 'A first line.\n  A second line.'
DESCRIPTION_LINES = ['      A first line.', '      A second line.']
# A recurring task with a description line and a child, before and
# after its completion on TODAY.
DESCRIBED_RECURRENCE = (
    '## Open\n'
    '- [ ] A described recurring task [DUE:2026-08-05] [REPEAT:7d] '
    '[ID:dr01ab]\n'
    '      A description line.\n'
    '  - [ ] A subtask that does not recur [LOE:1]\n'
)
RESCHEDULED_RECURRENCE = (
    '## Open\n'
    '- [ ] A described recurring task [DUE:2026-08-15] [REPEAT:7d] '
    '[ID:dr01ab] [ADDED:2026-08-08]\n'
    '      A description line.\n'
)
# The children of A task, as its snapshot records them.
A_TASK_CHILDREN = [
    {'title': 'A subtask of it', 'done': False, 'fields': {'LOE': '2'}},
    {'title': 'A fieldless subtask', 'done': False, 'fields': {}},
]
# The attributes of a note.
A_NOTE = {'note': 'Waiting on the vendor'}
# A second list, its open section empty.
ANOTHER_LIST = '# Another list\n\n## Open\n'
# A list whose one task carries an `[ID:]` with nothing in it.
EMPTY_ID_TASK = '- [ ] A task with an empty id [P:2] [ID:]'
EMPTY_ID_LIST = f'## Open\n\n{EMPTY_ID_TASK}\n'
# A list whose task has no id and two fieldless subtasks, so a write to
# one subtask leaves the task in the list. The titles name the role each
# line plays.
NO_ID_PARENT_LIST = (
    '## Open\n\n- [ ] A parent of subtasks with no id [P:3]\n'
    '  - [ ] A fieldless subtask to write\n'
    '  - [ ] A fieldless subtask that stays open\n'
)
# Two subtasks that a hand edit indented by four and by three spaces, each
# below its parent.
HAND_INDENTED_TASKS = (
    '- [ ] A parent of a hand-indented subtask [P:1] [ID:hp02ab]',
    '    - [ ] A hand-indented subtask [ID:hi01ab]',
    '- [ ] A parent of an oddly indented subtask [P:1] [ID:op01ab]',
    '   - [ ] An oddly indented subtask [ID:oi01ab]',
)
# The scratch of a task whose closed subtask has an `[ID:]` that holds
# nothing: type, stream and payload.
EMPTY_ID_STEP = {
    'title': 'A closed step with an empty id',
    'done': True,
    'fields': {'ID': ''},
}
SCRATCH_PAYLOAD = {
    'delta': {'removed': [False, True]},
    'snapshot': {
        'title': 'A scratched chore',
        'done': False,
        'fields': {'P': '1', 'ID': 'sc02ab'},
        'children': [EMPTY_ID_STEP],
        'list': 'a-list',
    },
    'ancestry': 'A scratched chore',
}
EMPTY_ID_SCRATCH = ('TaskScratched', 'task/sc02ab', SCRATCH_PAYLOAD)
# An open subtask with an `[ID:]` that holds nothing.
EMPTY_ID_TASKS = (
    '- [ ] An open chore [P:1] [ID:oc01ab]',
    '  - [ ] A step with an empty id [ID:]',
    '  - [ ] A step that stays open [ID:so01ab]',
)
# An open and a closed subtask, each with an id that a hand edit wrote in
# upper case.
UPPERCASE_ID_TASKS = (
    '- [ ] A chore [P:1] [ID:oc01ab]',
    '  - [ ] A step [LOE:1] [ID:UC01AB]',
    '  - [ ] A step that stays open [ID:so01ab]',
    '  - [x] A closed step [ID:UC02AB]',
)
# An open and a closed subtask, each with two ids on its line.
TWO_ID_TASKS = (
    '- [ ] A chore [P:1] [ID:oc01ab]',
    '  - [ ] A step with two ids [ID:id01ab] [ID:id02ab]',
    '  - [ ] A step that stays open [ID:so01ab]',
    '  - [x] A closed step [ID:id03ab] [ID:id04ab]',
)
# Two nested subtasks with no id, where the close of the inner one closes
# the outer one.
UNSTAMPED_TASKS = (
    '- [ ] A chore [P:1] [ID:oc02ab]',
    '  - [ ] An outer step',
    '    - [ ] An inner step',
    '  - [ ] A step that stays open [ID:so02ab]',
)
# Nested steps with no id. The titles name the role each line plays.
NO_ID_STEPS = (
    '- [ ] A chore [P:1] [ID:oc03ab]',
    '  - [ ] An outer step',
    '    - [ ] An inner step',
    '      - [x] A closed step below it',
    '  - [ ] A step that stays open [ID:so03ab]',
)
# A closed step that has an id, between two closed steps that have none.
CLOSED_NO_ID_STEPS = (
    '- [ ] A chore [P:1] [ID:oc04ab]',
    '  - [x] An outer closed step',
    '    - [x] A closed step [ID:cs01ab]',
    '      - [x] A closed step below it',
)
# The scratch of a task with two nested steps that have no id: type, stream
# and payload.
NO_ID_STEPS_SCRATCH = (
    'TaskScratched',
    'task/sc03ab',
    {
        'delta': {'removed': [False, True]},
        'snapshot': {
            'title': 'A scratched chore',
            'done': False,
            'fields': {'P': '1', 'ID': 'sc03ab'},
            'children': [
                {
                    'title': 'An outer step',
                    'done': True,
                    'fields': {},
                    'children': [
                        {'title': 'An inner step', 'done': True, 'fields': {}}
                    ],
                }
            ],
            'list': 'a-list',
        },
        'ancestry': 'A scratched chore',
    },
)
# Two chores, each above a step that shares one id.
FIRST_CHORE = '- [ ] A first chore [P:1] [ID:fc01ab]'
LAST_CHORE = '- [ ] A last chore [P:1] [ID:lc01ab]'
# A closed step as the record of its chore holds it, then the same step
# with a note, one level deeper.
RECORDED_STEP = {
    'title': 'A closed step',
    'done': True,
    'fields': {'ID': 'cs01ab'},
}
RECORDED_STEPS = {
    'title': 'An outer step',
    'done': True,
    'fields': {'ID': 'os01ab'},
    'children': [{**RECORDED_STEP, 'description': 'A note on the step.'}],
}
# A closed step above steps with no id, one of them under an open step. The
# titles name the role each line plays.
STEPS_BELOW = (
    '- [ ] A chore [P:1] [ID:oc05ab]',
    '  - [x] A closed step [ID:cs01ab]',
    '    - [x] A first step below it',
    '      - [x] A deeper step',
    '    - [ ] A step that is open [ID:so05ab]',
    '      - [x] A step under an open one',
    '    - [x] A last step below it',
    '  - [x] A step beside it',
)
# The fields the recurring task rr01ab gains at its completion on TODAY.
RR01AB_GAINED = {'DUE': '2026-08-15', 'ADDED': '2026-08-08'}


# A list of chores with repeating steps. The titles name the role each
# line plays.
STEPPED_LIST = (
    '## Open\n'
    '- [ ] A chore [P:2] [ID:ch01ab]\n'
    '  - [ ] A repeating step [DUE:2026-08-05] [REPEAT:7d] [ID:rs01ab]\n'
    '  - [ ] A plain step [LOE:1] [ID:ps01ab]\n'
    '  - [ ] A repeating step with a step [DUE:2026-08-05] [REPEAT:1w] '
    '[ID:rw01ab]\n'
    '    - [ ] A step below it [LOE:2] [ID:sb01ab]\n'
    '- [ ] A chore with one open step [P:1] [ID:co01ab]\n'
    '  - [ ] Its only open step [DUE:2026-08-05] [REPEAT:monthly:5] '
    '[ID:os01ab]\n'
    '  - [x] A finished step [LOE:1]\n'
    '- [ ] A chore with a deep step [P:1] [ID:cd01ab]\n'
    '  - [ ] A plain step above [LOE:1] [ID:pa01ab]\n'
    '    - [ ] A repeating step below [DUE:2026-08-05] [REPEAT:3d] '
    '[ID:rb01ab]\n'
)
# A list whose one task carries every field an update writes, and a
# description line that the file indents by hand.
FIELDED_LIST = (
    '## Open\n'
    '- [ ] A task with every field [P:2] [DUE:2026-09-01] [REPEAT:7d] '
    '[TAGS:a-tag] [ID:ef01ab]\n'
    '    A description line, indented by hand.\n'
)


# A list whose top-level task keeps a closed subtask, and a closed
# subtask below that. The titles name the role each line plays.
HELD_LIST = (
    '## Open\n\n'
    '- [ ] A task with a closed step [P:2] [ID:hp01ab]\n'
    '  - [x] A closed step [LOE:1] [ID:ds02cd]\n'
    '    - [x] A closed step below it [LOE:1] [ID:db03ef]\n'
)
# A list whose open subtask carries the id of the scratched task sc01ab,
# so the list restored from its record holds that id twice. The titles
# name the role each line plays.
TWIN_ID_LIST = (
    '## Open\n\n'
    '- [ ] A task above a twin id [P:2] [ID:tp01ab]\n'
    '  - [ ] An open subtask with a twin id [LOE:1] [ID:sc01ab]\n'
)
# The last snapshot of a finished top-level task with a description, a
# subtask and a subtask with no field.
FINISHED_SNAPSHOT = {
    'title': 'A finished task',
    'done': False,
    'fields': {'P': '2', 'ADDED': '2026-07-01', 'ID': 'ft01ab'},
    'description': 'Its note.',
    'children': [
        {
            'title': 'Its subtask',
            'done': True,
            'fields': {'LOE': '1', 'ID': 'fs02cd'},
        },
        {'title': 'Its fieldless subtask', 'done': True, 'fields': {}},
    ],
    'list': 'a-list',
}
# The finished task as a reopen restores it: closed, each child closed.
FINISHED_BLOCK = [
    '- [x] A finished task [P:2] [ADDED:2026-07-01] [ID:ft01ab]',
    '      Its note.',
    '  - [x] Its subtask [LOE:1] [ID:fs02cd]',
    '  - [x] Its fieldless subtask',
]
# Where a block restored to `a-list` goes: after its last open entry.
RESTORED_INDEX = 13
# Each event of the closed-task journal: type, stream and payload.
CLOSED_EVENTS = (
    (
        'TaskCompleted',
        'task/fs02cd',
        {
            'delta': {'done': [False, True]},
            'snapshot': {
                'title': 'Its subtask',
                'done': False,
                'fields': {'LOE': '1', 'ID': 'fs02cd'},
                'list': 'a-list',
            },
            'ancestry': 'A finished task > Its subtask',
        },
    ),
    (
        'TaskCompleted',
        'task/ft01ab',
        {
            'delta': {'done': [False, True]},
            'snapshot': {
                'title': 'Its fieldless subtask',
                'done': False,
                'fields': {},
                'list': 'a-list',
            },
            'ancestry': 'A finished task > Its fieldless subtask',
            'checklist_item': True,
        },
    ),
    (
        'TaskCompleted',
        'task/ft01ab',
        {
            'delta': {'done': [False, True]},
            'snapshot': FINISHED_SNAPSHOT,
            'ancestry': 'A finished task',
        },
    ),
    (
        'TaskScratched',
        'task/sc01ab',
        {
            'delta': {'removed': [False, True]},
            'snapshot': {
                'title': 'A scratched task',
                'done': False,
                'fields': {'P': '1', 'ID': 'sc01ab'},
                'list': 'a-list',
            },
            'ancestry': 'A scratched task',
        },
    ),
    (
        'TaskScratched',
        'task/ce01ab',
        {
            'delta': {'removed': [False, True]},
            'snapshot': {
                'title': 'A closed task with every field',
                'done': False,
                'fields': {
                    'P': '2',
                    'DUE': '2026-09-01',
                    'REPEAT': '7d',
                    'TAGS': 'a-tag',
                    'ID': 'ce01ab',
                },
                'description': 'Its description.',
                'list': 'a-list',
            },
            'ancestry': 'A closed task with every field',
        },
    ),
    (
        'TaskCompleted',
        'task/db03ef',
        {
            'delta': {'done': [False, True]},
            'snapshot': {
                'title': 'A closed step below it',
                'done': False,
                'fields': {'LOE': '1', 'ID': 'db03ef'},
                'list': 'a-held-list',
            },
            'ancestry': (
                'A task with a closed step > A closed step > '
                'A closed step below it'
            ),
        },
    ),
    (
        'TaskCompleted',
        'task/ds02cd',
        {
            'delta': {'done': [False, True]},
            'snapshot': {
                'title': 'A closed step',
                'done': False,
                'fields': {'LOE': '1', 'ID': 'ds02cd'},
                'list': 'a-held-list',
            },
            'ancestry': 'A task with a closed step > A closed step',
        },
    ),
    (
        'TaskAdded',
        'task/ls01ab',
        {
            'delta': {},
            'snapshot': {'title': 'A lost subtask', 'fields': {'LOE': '1'}},
            'parent': 'lp00ab',
        },
    ),
    (
        'TaskCompleted',
        'task/ls01ab',
        {
            'delta': {'done': [False, True]},
            'snapshot': {
                'title': 'A lost subtask',
                'fields': {'LOE': '1', 'ID': 'ls01ab'},
                'list': 'a-list',
            },
            'ancestry': 'A lost parent > A lost subtask',
        },
    ),
    (
        'TaskCompleted',
        'task/tw01ab',
        {
            'delta': {'done': [False, True]},
            'snapshot': {
                'title': 'A twin task',
                'fields': {},
                'list': 'a-list',
            },
            'ancestry': 'A twin task',
            'completed_on': '2026-08-01',
        },
    ),
    (
        'TaskCompleted',
        'task/tw02cd',
        {
            'delta': {'done': [False, True]},
            'snapshot': {
                'title': 'A twin task',
                'fields': {},
                'list': 'a-list',
            },
            'ancestry': 'A twin task',
            'completed_on': '2026-08-03',
        },
    ),
)


class AdditionTests(TestCase):
    """Contract tests for battodo.mutate.Addition."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_source(t)
        t.id_choice = an_id_choice(t)
        t.ad = Addition(
            TodoSource(t.source),
            'a-list',
            'A new task',
            {'TAGS': 'a-tag', 'P': '3'},
            TODAY,
        )

    def test_write(t) -> None:
        with t.subTest('the list and the journal hold its values'):
            t.ad.write()

            written = (t.source / 'a-list.md').read_text(encoding='utf-8')
            t.assertEqual({t.source / 'a-list.md': written}, t.ad.lists)
            t.assertEqual(journaled(t.source), as_journaled(t.ad.events))

        with t.subTest('an id in use is written again, and names two tasks'):
            t.id_choice.reset_mock()
            # A second id follows, so a new draw fails on the assertion.
            t.id_choice.side_effect = '9o71lxnw01ab'
            source = a_source(t)
            title = 'A task that draws an id in use'
            added = Addition(TodoSource(source), 'a-list', title, {}, TODAY)

            added.write()

            t.assertEqual(journaled(source), [('TaskAdded', 'task/9o71lx')])

            # A second cycle reads the id back from the written list.
            with t.assertRaises(SelectionError) as refused:
                _ = a_task(source, '9o71lx', TODAY).node

            t.assertEqual(
                str(refused.exception),
                "'9o71lx' matches 2 open tasks: 'A task', "
                "'A task that draws an id in use'",
            )

    def test_path(t) -> None:
        with t.subTest('the list whose file the name stems'):
            ret = t.ad.path
            t.assertEqual(ret, t.source / 'a-list.md')

        with t.subTest('a name no list carries'):
            missing = Addition(
                TodoSource(t.source), 'a-missing-list', 'X', {}, TODAY
            )

            with t.assertRaises(ListError) as caught:
                _ = missing.path

            t.assertEqual(
                str(caught.exception),
                f"no list named 'a-missing-list' in {t.source}; "
                'available: a-list, another-list',
            )

    def test_lists(t) -> None:
        with t.subTest('the task last in Open, every other line kept'):
            ret = t.ad.lists
            expected = with_line(A_LIST, 13, t.ad.entry)
            t.assertEqual(ret, {t.source / 'a-list.md': expected})

        with t.subTest('an empty open section takes it under its heading'):
            empty = Addition(
                TodoSource(t.source), 'another-list', 'X', {}, TODAY
            )

            (text,) = empty.lists.values()

            t.assertEqual(text, f'{ANOTHER_LIST}{empty.entry}\n')

        with t.subTest('a description goes under the task line'):
            described = described_addition(t.source, DESCRIPTION)

            (text,) = described.lists.values()

            lines = [described.entry, *DESCRIPTION_LINES]
            t.assertEqual(text, with_lines(A_LIST, 13, lines))

        with t.subTest('an empty description writes no line'):
            undescribed = described_addition(t.source, '')

            (text,) = undescribed.lists.values()

            t.assertEqual(text, with_line(A_LIST, 13, undescribed.entry))

        with t.subTest('a description with a blank line is refused'):
            blank = described_addition(t.source, 'A line.\n\nA line.')

            with t.assertRaises(ValueError) as caught:
                _ = blank.lists

            t.assertEqual(
                str(caught.exception),
                "description line '' is blank",
            )

        refused = {
            'a priority that is not a number': (
                {'P': 'high'},
                "P must be a whole number, not 'high'",
            ),
            'a level of effort under the bound': (
                {'LOE': '0'},
                "LOE must be a whole number of 1 or more, not '0'",
            ),
            'a due date that does not read': (
                {'DUE': 'someday'},
                "DUE must be an ISO date, not 'someday'",
            ),
            'a recurrence the scheduler cannot read': (
                {'REPEAT': 'often'},
                "unrecognised REPEAT value: 'often'",
            ),
        }
        for name, (fields, message) in refused.items():
            with t.subTest(name):
                refusal = Addition(
                    TodoSource(t.source), 'a-list', 'X', fields, TODAY
                )

                with t.assertRaises(ValueError) as caught:
                    _ = refusal.lists

                t.assertEqual(str(caught.exception), message)

        broken = {
            'a title with a line feed': (
                'A new\ntask',
                "title must hold no line break, not 'A new\\ntask'",
            ),
            'a title with a carriage return': (
                'A new\rtask',
                "title must hold no line break, not 'A new\\rtask'",
            ),
        }
        for name, (title, message) in broken.items():
            with t.subTest(name):
                refusal = Addition(
                    TodoSource(t.source), 'a-list', title, {}, TODAY
                )

                with t.assertRaises(ValueError) as caught:
                    _ = refusal.lists

                t.assertEqual(str(caught.exception), message)

    def test_entry(t) -> None:
        with t.subTest('the supplied fields, then the stamps'):
            ret = t.ad.entry
            # The supplied fields in SCHEMA.md order, then the stamps.
            t.assertRegex(
                ret,
                r'^- \[ \] A new task \[P:3\] \[TAGS:a-tag\] '
                r'\[ADDED:2026-08-08\] \[ID:[0-9a-z]{6}\]$',
            )

        titles = {
            'a field in the title takes the supplied value, in its place': (
                'A title [P:9] around it',
                {'P': '3'},
                '- [ ] A title [P:3] around it [ADDED:2026-08-08] [ID:nw01ab]',
            ),
            'an id in the title gives its place to the new id': (
                'A title [ID:tt01aa] around it',
                {},
                '- [ ] A title [ID:nw01ab] around it [ADDED:2026-08-08]',
            ),
            'the space before a title stays, the spaces after it go': (
                ' A spaced title  ',
                {},
                '- [ ]  A spaced title [ADDED:2026-08-08] [ID:nw01ab]',
            ),
            'an empty title leaves one space before the stamps': (
                '',
                {},
                '- [ ] [ADDED:2026-08-08] [ID:nw01ab]',
            ),
        }
        for name, (title, fields, expected) in titles.items():
            with t.subTest(name):
                t.id_choice.reset_mock()
                t.id_choice.side_effect = 'nw01ab'
                added = Addition(
                    TodoSource(t.source), 'a-list', title, fields, TODAY
                )

                ret = added.entry

                t.assertEqual(ret, expected)

    def test_events(t) -> None:
        with t.subTest('one TaskAdded, on the stream of the new task'):
            task_id = id_on(t.ad.entry)

            (ret,) = t.ad.events

            t.assertEqual(
                ret,
                (
                    'TaskAdded',
                    f'task/{task_id}',
                    {
                        'delta': {
                            'P': [None, '3'],
                            'TAGS': [None, 'a-tag'],
                            'ADDED': [None, '2026-08-08'],
                            'ID': [None, task_id],
                        },
                        'snapshot': {
                            'list': 'a-list',
                            'title': 'A new task',
                            'done': False,
                            'fields': {
                                'P': '3',
                                'TAGS': 'a-tag',
                                'ADDED': '2026-08-08',
                                'ID': task_id,
                            },
                        },
                    },
                ),
            )

        with t.subTest('the snapshot holds the description, not the delta'):
            described = described_addition(t.source, DESCRIPTION)

            (ret,) = described.events

            t.assertEqual(
                ret.payload['snapshot']['description'],
                'A first line.\nA second line.',
            )
            t.assertNotIn('description', ret.payload['delta'])

        with t.subTest('the attributes go on its event'):
            added = Addition(
                TodoSource(t.source),
                'a-list',
                'A new task',
                {},
                TODAY,
                attrs={'cost': '45.00'},
            )

            (event,) = added.events

            t.assertEqual(event.payload['attrs'], {'cost': '45.00'})

        with t.subTest('the snapshot holds a field in the title, no delta'):
            t.id_choice.reset_mock()
            t.id_choice.side_effect = 'nw01ab'
            added = Addition(
                TodoSource(t.source),
                'a-list',
                'A title [P:9] around it',
                {},
                TODAY,
            )

            (event,) = added.events

            # The journal line keeps the order of the delta.
            delta = list(event.payload['delta'].items())
            stamps = [
                ('ADDED', [None, '2026-08-08']),
                ('ID', [None, 'nw01ab']),
            ]
            t.assertEqual(delta, stamps)
            # The snapshot title keeps the space on each side of the field.
            t.assertEqual(
                event.payload['snapshot'],
                {
                    'list': 'a-list',
                    'title': 'A title  around it',
                    'done': False,
                    'fields': {
                        'P': '9',
                        'ADDED': '2026-08-08',
                        'ID': 'nw01ab',
                    },
                },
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
        titled = subtask(
            t.source,
            '9o71lx',
            title='A title [LOE:9] around it',
            fields={'LOE': '3'},
        )
        cases = {
            'a field in the title takes the supplied value, in its place': (
                titled,
                '  - [ ] A title [LOE:3] around it [ID:nw01ab]',
            ),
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
            'an id in the title gives its place to the new id': (
                subtask(
                    t.source, '9o71lx', title='A title [ID:tt01aa] around it'
                ),
                '  - [ ] A title [ID:nw01ab] around it',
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


class UpdateTests(TestCase):
    """Contract tests for battodo.mutate.Update."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_source(t)
        t.id_choice = an_id_choice(t)
        t.up = Update(
            a_task(t.source, '9o71lx', TODAY),
            {'P': '5', 'DUE': '2026-09-01'},
            title='A renamed task',
        )

    def test_write(t) -> None:
        t.up.write()

        written = (t.source / 'a-list.md').read_text(encoding='utf-8')

        # The list holds the text the update derives, the journal its
        # event.
        t.assertEqual(written, A_LIST.replace(A_TASK, RENAMED_TASK))
        t.assertEqual(journaled(t.source), as_journaled(t.up.events))

    def test_lists(t) -> None:
        with t.subTest('the fields and title written, every other line kept'):
            ret = t.up.lists
            text = A_LIST.replace(A_TASK, RENAMED_TASK)
            t.assertEqual(ret, {t.source / 'a-list.md': text})

        with t.subTest('a move takes the whole block to the other list'):
            moved = Update(
                a_task(t.source, '9o71lx', TODAY),
                {'P': '5'},
                list_name='another-list',
            )

            ret = moved.lists

            block = [
                A_TASK.replace('[P:4]', '[P:5]'),
                '      A note that stays put.',
                A_CHILD,
                '  - [ ] A fieldless subtask',
            ]
            t.assertEqual(
                ret,
                {
                    t.source / 'a-list.md': without(A_LIST, 4, 5, 6, 7),
                    t.source / 'another-list.md': '\n'.join(
                        ['# Another list', '', '## Open', *block, '']
                    ),
                },
            )

        with t.subTest('a task with no id is given one'):
            unidentified = Update(
                a_task(t.source, 'A task with no id', TODAY),
                {'P': '5'},
            )

            (written,) = unidentified.lists.values()

            (event,) = unidentified.events
            _, task_id = event.payload['delta']['ID']
            line = f'- [ ] A task with no id [P:5] [ID:{task_id}]'
            t.assertEqual(written, A_LIST.replace(NO_ID_TASK, line))

        with t.subTest('a task with no id takes one after its new field'):
            t.id_choice.reset_mock()
            t.id_choice.side_effect = 'nw01ab'
            unidentified = Update(
                a_task(t.source, 'A task with no id', TODAY),
                {'DUE': '2026-09-01'},
            )

            (written,) = unidentified.lists.values()

            line = f'{NO_ID_TASK} [DUE:2026-09-01] [ID:nw01ab]'
            t.assertEqual(written, A_LIST.replace(NO_ID_TASK, line))

        with t.subTest('a description replaces the description lines'):
            described = described_update(t.source, '9o71lx', DESCRIPTION)

            (written,) = described.lists.values()

            replaced = with_lines(without(A_LIST, 5), 5, DESCRIPTION_LINES)
            t.assertEqual(written, replaced)

        with t.subTest('an empty description clears them'):
            cleared = described_update(t.source, '9o71lx', '')
            (written,) = cleared.lists.values()
            t.assertEqual(written, without(A_LIST, 5))

        with t.subTest('a task with none takes them before its children'):
            described = described_update(t.source, 'rr01ab', DESCRIPTION)
            (written,) = described.lists.values()
            t.assertEqual(written, with_lines(A_LIST, 10, DESCRIPTION_LINES))

        with t.subTest('a repeat of None clears it, the due date kept'):
            cleared = Update(
                a_task(t.source, 'rr01ab', TODAY), {'REPEAT': 'None'}
            )
            (written,) = cleared.lists.values()
            t.assertEqual(written, A_LIST.replace(' [REPEAT:7d]', ''))

        with t.subTest('a repeat on a subtask, the due date kept'):
            changed = Update(
                a_task(a_stepped_source(t), 'ps01ab', TODAY), {'REPEAT': '1w'}
            )
            (written,) = changed.lists.values()
            t.assertEqual(
                written,
                STEPPED_LIST.replace(
                    '[LOE:1] [ID:ps01ab]', '[LOE:1] [ID:ps01ab] [REPEAT:1w]'
                ),
            )

        with t.subTest('and None clears the repeat of a subtask'):
            cleared = Update(
                a_task(a_stepped_source(t), 'rs01ab', TODAY),
                {'REPEAT': 'None'},
            )
            (written,) = cleared.lists.values()
            t.assertEqual(written, STEPPED_LIST.replace(' [REPEAT:7d]', ''))

        with t.subTest('a value the task holds is not written again'):
            kept = Update(
                a_task(a_fielded_source(t), 'ef01ab', TODAY),
                {'P': '2', 'TAGS': 'another-tag'},
                description='A description line, indented by hand.',
            )

            (written,) = kept.lists.values()

            t.assertEqual(
                written,
                FIELDED_LIST.replace('[TAGS:a-tag]', '[TAGS:another-tag]'),
            )

    def test_refusals(t) -> None:
        """An update that changes nothing, or that does not read, raises."""
        fielded = a_fielded_source(t)
        refused = {
            'an update that names nothing': (
                Update(a_task(t.source, '9o71lx', TODAY), {}),
                'nothing to update',
            ),
            'a value that does not read': (
                Update(a_task(t.source, '9o71lx', TODAY), {'DUE': 'x'}),
                "DUE must be an ISO date, not 'x'",
            ),
            'the repeat the task carries, and no other change': (
                Update(a_task(t.source, 'rr01ab', TODAY), {'REPEAT': '7d'}),
                'nothing to update',
            ),
            'the title the task holds, and no other change': (
                Update(
                    a_task(fielded, 'ef01ab', TODAY),
                    {},
                    title='A task with every field',
                ),
                'nothing to update',
            ),
            'the title the task holds, a trailing space aside': (
                Update(
                    a_task(fielded, 'ef01ab', TODAY),
                    {},
                    title='A task with every field ',
                ),
                'nothing to update',
            ),
            'the description the task holds, and no other change': (
                described_update(
                    fielded, 'ef01ab', 'A description line, indented by hand.'
                ),
                'nothing to update',
            ),
            'the list the task is in, and no other change': (
                Update(
                    a_task(t.source, '9o71lx', TODAY),
                    {},
                    list_name='a-list',
                ),
                'nothing to update',
            ),
            'an open task with its subtasks': (
                Update(
                    a_task(t.source, '9o71lx', TODAY),
                    {},
                    with_subtasks=True,
                ),
                "'9o71lx' names an open task: --with-subtasks reopens",
            ),
        }
        for name, (refusal, message) in refused.items():
            with t.subTest(name), t.assertRaisesRegex(ValueError, message):
                _ = refusal.lists

    def test_node(t) -> None:
        with t.subTest('the task the selector names'):
            ret = t.up.node
            t.assertEqual(ret.raw, A_TASK)

        with t.subTest('a subtask with no field'):
            dated = Update(
                a_task(t.source, 'A fieldless subtask', TODAY),
                {'DUE': '2026-09-01'},
                title='A renamed task',
            )

            ret = dated.node

            t.assertEqual(ret.raw, '  - [ ] A fieldless subtask')

        refused = {
            'a field only the top-level task carries': (
                Update(a_task(t.source, 'A subtask of', TODAY), {'P': '5'}),
                ValueError,
                'P belongs to the top-level task',
            ),
            'a subtask, which moves with its top-level task': (
                Update(
                    a_task(t.source, 'A subtask of it', TODAY),
                    {},
                    list_name='another-list',
                ),
                ValueError,
                "'A subtask of it' is a subtask",
            ),
            'a selector that names no task': (
                Update(a_task(t.source, 'nothing', TODAY), {'P': '5'}),
                SelectionError,
                "no open task matches 'nothing'",
            ),
        }
        for name, (refusal, error, message) in refused.items():
            with t.subTest(name), t.assertRaisesRegex(error, message):
                _ = refusal.node

    def test_path(t) -> None:
        with t.subTest('the list of the task, where no list is named'):
            ret = t.up.path
            t.assertEqual(ret, t.source / 'a-list.md')

        with t.subTest('the list a move names'):
            t.up = Update(
                a_task(t.source, '9o71lx', TODAY),
                {},
                list_name='another-list',
            )
            ret = t.up.path
            t.assertEqual(ret, t.source / 'another-list.md')

        with t.subTest('a list that is not there is refused'):
            t.up = Update(
                a_task(t.source, '9o71lx', TODAY), {}, list_name='wrk'
            )

            with t.assertRaisesRegex(ListError, "no list named 'wrk'"):
                _ = t.up.path

    def test_entry(t) -> None:
        ret = t.up.entry
        t.assertEqual(ret, RENAMED_TASK)

    def test_title_as_given(t) -> None:
        """A new title goes on the line whole, before the fields."""
        # Each case: the named fields, the new title, the line as written.
        cases = {
            'a field in the title stays beside the written one': (
                {'P': '5'},
                'A new title [P:3] of the task',
                '- [ ] A new title [P:3] of the task [P:5] [ID:nw01ab]',
            ),
            'an id in the title stays beside the drawn one': (
                {},
                'A new title [ID:zz99zz]',
                '- [ ] A new title [ID:zz99zz] [P:2] [ID:nw01ab]',
            ),
            'the outer spaces of the title stay': (
                {},
                '  A new title ',
                '- [ ]   A new title  [P:2] [ID:nw01ab]',
            ),
        }
        for name, (fields, title, line) in cases.items():
            with t.subTest(name):
                t.id_choice.reset_mock()
                t.id_choice.side_effect = 'nw01ab'
                task = a_task(t.source, 'A task with no id', TODAY)
                titled = Update(task, fields, title=title)

                ret = titled.entry

                t.assertEqual(ret, line)

    def test_move(t) -> None:
        """A move gives the list the task leaves, then the list it joins.

        The task moves with its subtasks and with its new description, which
        is longer than the one it replaces.
        """
        moved = Update(
            a_task(t.source, '9o71lx', TODAY),
            {},
            description='A first line.\nA second line.\nA third line.',
            list_name='another-list',
        )

        ret = list(moved.lists.items())

        joined = (
            '# Another list\n\n## Open\n'
            '- [ ] A task [P:4] [LOE:8] [ADDED:2026-07-06] [ID:9o71lx]\n'
            '      A first line.\n'
            '      A second line.\n'
            '      A third line.\n'
            '  - [ ] A subtask of it [LOE:2]\n'
            '  - [ ] A fieldless subtask\n'
        )
        in_order = [
            (t.source / 'a-list.md', without(A_LIST, 4, 5, 6, 7)),
            (t.source / 'another-list.md', joined),
        ]
        t.assertEqual(ret, in_order)

    def test_nothing_named(t) -> None:
        """An update that names nothing is refused before its selector."""
        unnamed = Update(a_task(t.source, 'no such task', TODAY), {})

        # A read of the selector raises SelectionError, which the comparison
        # below then reports.
        with t.assertRaises((ValueError, SelectionError)) as caught:
            _ = unnamed.lists

        message = (
            'nothing to update: name a field, a title, a description or a list'
        )
        refusal = (type(caught.exception), str(caught.exception))
        t.assertEqual(refusal, (ValueError, message))

    def test_events(t) -> None:
        with t.subTest('one TaskUpdated: what changed, and from what'):
            ret = t.up.events
            t.assertEqual(
                ret,
                [
                    (
                        'TaskUpdated',
                        'task/9o71lx',
                        {
                            'delta': {
                                'P': ['4', '5'],
                                'DUE': [None, '2026-09-01'],
                                'title': ['A task', 'A renamed task'],
                            },
                            'snapshot': {
                                'list': 'a-list',
                                'title': 'A task',
                                'done': False,
                                'fields': {
                                    'P': '4',
                                    'LOE': '8',
                                    'ADDED': '2026-07-06',
                                    'ID': '9o71lx',
                                },
                                'description': 'A note that stays put.',
                                'children': A_TASK_CHILDREN,
                            },
                        },
                    )
                ],
            )

        with t.subTest('a task with no id: the stream of its new id'):
            child = Update(
                a_task(t.source, 'A subtask of it', TODAY),
                {'DUE': '2026-09-01'},
            )

            (event,) = child.events

            t.assertEqual(event.stream, f'task/{id_on(child.entry)}')

        with t.subTest('a subtask records where it sits'):
            t.up = Update(
                a_task(t.source, 'A subtask of it', TODAY),
                {'DUE': '2026-09-01'},
            )
            (event,) = t.up.events
            t.assertEqual(
                event.payload['ancestry'], 'A task > A subtask of it'
            )

        with t.subTest('the attributes, where any are given'):
            t.up = Update(
                a_task(t.source, '9o71lx', TODAY),
                {'P': '5'},
                attrs={'cost': '45.00'},
            )
            (event,) = t.up.events
            t.assertEqual(event.payload['attrs'], {'cost': '45.00'})

        with t.subTest('a move: the task as it was, in the list it left'):
            moved = Update(
                a_task(t.source, '9o71lx', TODAY),
                {'P': '5'},
                list_name='another-list',
            )
            (event,) = moved.events
            t.assertEqual(event.payload['snapshot']['list'], 'a-list')

    def test_delta(t) -> None:
        """The event of an update records each value against the old one."""
        with t.subTest('a new id goes after the named fields'):
            t.id_choice.side_effect = 'nw01ab'
            stamped = Update(
                a_task(t.source, 'A task with no id', TODAY),
                {'DUE': '2026-09-01'},
            )

            (event,) = stamped.events

            # The journal line keeps the order of the delta.
            items = list(event.payload['delta'].items())
            in_order = [
                ('DUE', [None, '2026-09-01']),
                ('ID', [None, 'nw01ab']),
            ]
            t.assertEqual(items, in_order)

        t.id_choice.side_effect = choice
        unidentified = Update(
            a_task(t.source, 'A task with no id', TODAY),
            {'P': '5'},
        )
        cases = {
            'a cleared repeat, against null': (
                Update(a_task(t.source, 'rr01ab', TODAY), {'REPEAT': 'None'}),
                {'REPEAT': ['7d', None]},
            ),
            'a value the task holds stays out': (
                Update(
                    a_task(a_fielded_source(t), 'ef01ab', TODAY),
                    {'P': '2', 'DUE': '20260901', 'TAGS': 'another-tag'},
                    title='A task with every field',
                    description='A description line, indented by hand.',
                ),
                {'TAGS': ['a-tag', 'another-tag']},
            ),
            'a new id, against null': (
                unidentified,
                {'P': ['2', '5'], 'ID': [None, id_on(unidentified.entry)]},
            ),
            'a move: the list it leaves and the list it joins': (
                Update(
                    a_task(t.source, '9o71lx', TODAY),
                    {},
                    list_name='another-list',
                ),
                {'list': ['a-list', 'another-list']},
            ),
        }
        for name, (update, expected) in cases.items():
            with t.subTest(name):
                (event,) = update.events
                t.assertEqual(event.payload['delta'], expected)

    def test_recorded_changes(t) -> None:
        """The event of an update records each change, in a fixed order."""
        with t.subTest('the fields as named, the id, the texts, the list'):
            # A second id follows, so a new draw fails on the assertion.
            t.id_choice.side_effect = 'nw01abnw02ab'
            changed = Update(
                a_task(t.source, 'A task with no id', TODAY),
                {'DUE': '2026-09-01', 'P': '5'},
                title='A renamed task',
                description='A new note.',
                list_name='another-list',
            )

            (event,) = changed.events

            delta = list(event.payload['delta'].items())
            in_order = [
                ('DUE', [None, '2026-09-01']),
                ('P', ['2', '5']),
                ('ID', [None, 'nw01ab']),
                ('title', ['A task with no id', 'A renamed task']),
                ('description', [None, 'A new note.']),
                ('list', ['a-list', 'another-list']),
            ]
            t.assertEqual(delta, in_order)

        with t.subTest('the list of the task itself is no change'):
            kept = Update(
                a_task(t.source, '9o71lx', TODAY),
                {'P': '5'},
                list_name='a-list',
            )

            (event,) = kept.events

            delta = list(event.payload['delta'].items())
            t.assertEqual(delta, [('P', ['4', '5'])])


class ReopenTests(TestCase):
    """Contract tests for battodo.mutate.Reopen."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_closed_source(t)
        t.id_choice = an_id_choice(t)
        t.ro = reopen_of(t.source, 'ft01ab', {'P': '5'})

    def test_write(t) -> None:
        with t.subTest('the list and the journal take its values'):
            line = '- [ ] A finished task [P:5] [ADDED:2026-07-01] [ID:ft01ab]'
            text = with_lines(
                A_LIST, RESTORED_INDEX, [line, *FINISHED_BLOCK[1:]]
            )
            # Read before the write: once written, the task is open.
            events = t.ro.events
            before = journaled(t.source)

            t.ro.write()

            written = (t.source / 'a-list.md').read_text(encoding='utf-8')
            # The journal holds the events of the reopen after the events it
            # read.
            t.assertEqual(written, text)
            t.assertEqual(journaled(t.source), before + as_journaled(events))

        with t.subTest('a refused value and a missing list: the value first'):
            refused = reopen_of(
                t.source, 'sc01ab', {'DUE': 'x'}, list_name='wrk'
            )
            before = journaled(t.source)

            with t.assertRaisesRegex(ValueError, 'DUE must be an ISO date'):
                refused.write()

            # The text is read before the list it goes to.
            t.assertEqual(journaled(t.source), before)

        # Each case: the list, the close, the selector, the ids in the
        # order of their draws, the list and the journal as written.
        cases = {
            'two held steps with no id: the outer takes the first id': (
                CLOSED_NO_ID_STEPS,
                a_step_close('cs01ab'),
                'cs01ab',
                'ou01abbe01ab',
                (
                    '# a-list\n\n## Open\n\n'
                    '- [ ] A chore [P:1] [ID:oc04ab]\n'
                    '  - [ ] An outer closed step [ID:ou01ab]\n'
                    '    - [ ] A closed step [ID:cs01ab]\n'
                    '      - [ ] A closed step below it [ID:be01ab]\n'
                ),
                [
                    ('TaskCompleted', 'task/cs01ab'),
                    ('TaskUpdated', 'task/ou01ab'),
                    ('TaskUpdated', 'task/cs01ab'),
                    ('TaskUpdated', 'task/be01ab'),
                ],
            ),
            'two recorded steps with no id: the outer takes the first id': (
                ('- [ ] A task that stays [P:1] [ID:ts01ab]',),
                NO_ID_STEPS_SCRATCH,
                'sc03ab',
                'ou01abin01ab',
                (
                    '# a-list\n\n## Open\n\n'
                    '- [ ] A task that stays [P:1] [ID:ts01ab]\n'
                    '- [ ] A scratched chore [P:1] [ID:sc03ab]\n'
                    '  - [ ] An outer step [ID:ou01ab]\n'
                    '    - [ ] An inner step [ID:in01ab]\n'
                ),
                [
                    ('TaskScratched', 'task/sc03ab'),
                    ('TaskUpdated', 'task/sc03ab'),
                    ('TaskUpdated', 'task/ou01ab'),
                    ('TaskUpdated', 'task/in01ab'),
                ],
            ),
        }
        for name, (tasks, close, selector, drawn, text, log) in cases.items():
            with t.subTest(name):
                t.id_choice.reset_mock()
                t.id_choice.side_effect = drawn
                source = source_dir(t)
                write_list(source, 'a-list', *tasks)
                journal_events(source, close)
                reopen = reopen_of(source, selector, with_subtasks=True)

                reopen.write()

                written = (source / 'a-list.md').read_text(encoding='utf-8')
                t.assertEqual(written, text)
                t.assertEqual(journaled(source), log)

    def test_lists(t) -> None:
        opened = [
            FINISHED_BLOCK[0].replace('[x]', '[ ]').replace('[P:2]', '[P:5]'),
            *FINISHED_BLOCK[1:],
        ]
        with_subtask_open = with_lines(
            A_LIST,
            RESTORED_INDEX,
            [
                FINISHED_BLOCK[0].replace('[x]', '[ ]'),
                FINISHED_BLOCK[1],
                FINISHED_BLOCK[2].replace('[x]', '[ ]'),
                FINISHED_BLOCK[3],
            ],
        )
        cases = {
            'a top-level task, open, its children closed': (
                t.ro,
                with_lines(A_LIST, RESTORED_INDEX, opened),
            ),
            'a reopen that names nothing reopens the task unchanged': (
                reopen_of(t.source, 'A finished task'),
                with_lines(
                    A_LIST,
                    RESTORED_INDEX,
                    [FINISHED_BLOCK[0].replace('[x]', '[ ]')]
                    + FINISHED_BLOCK[1:],
                ),
            ),
            'a description replaces the recorded one': (
                reopen_of(t.source, 'ft01ab', description='A new note.'),
                with_lines(
                    A_LIST,
                    RESTORED_INDEX,
                    [
                        FINISHED_BLOCK[0].replace('[x]', '[ ]'),
                        '      A new note.',
                        *FINISHED_BLOCK[2:],
                    ],
                ),
            ),
            'a scratched task, to the list a reopen names': (
                reopen_of(t.source, 'sc01ab', list_name='another-list'),
                ANOTHER_LIST + '- [ ] A scratched task [P:1] [ID:sc01ab]\n',
            ),
            'a subtask whose line a list holds, each closed task above': (
                reopen_of(t.source, 'db03ef'),
                HELD_LIST.replace('[x]', '[ ]'),
            ),
            'a subtask with the closed subtask below it': (
                reopen_of(t.source, 'ds02cd', with_subtasks=True),
                HELD_LIST.replace('[x]', '[ ]'),
            ),
            'a subtask in the record of its top-level task': (
                reopen_of(t.source, 'fs02cd'),
                with_subtask_open,
            ),
        }
        for name, (reopen, expected) in cases.items():
            with t.subTest(name):
                (written,) = reopen.lists.values()
                t.assertEqual(written, expected)

        with t.subTest('a top-level task with its subtasks, each open'):
            opened = [line.replace('[x]', '[ ]') for line in FINISHED_BLOCK]
            reopen = reopen_of(t.source, 'ft01ab', with_subtasks=True)

            (written,) = reopen.lists.values()

            # The subtask with no field takes an id, on the last line.
            *_, fieldless = reopen.events
            _, task_id = fieldless.payload['delta']['ID']
            opened[-1] += f' [ID:{task_id}]'
            t.assertEqual(written, with_lines(A_LIST, RESTORED_INDEX, opened))

        with t.subTest('a value that does not read is refused'):
            t.ro = reopen_of(t.source, 'ft01ab', {'DUE': 'x'})

            with t.assertRaisesRegex(ValueError, 'DUE must be an ISO date'):
                _ = t.ro.lists

    def test_top_level_changes(t) -> None:
        with t.subTest('a top-level task takes a list and any field'):
            t.ro = reopen_of(t.source, 'ft01ab', list_name='another-list')

            ret = t.ro.lists

            opened = '\n'.join(FINISHED_BLOCK).replace('[x]', '[ ]', 1)
            joined = f'{ANOTHER_LIST}{opened}\n'
            t.assertEqual(ret, {t.source / 'another-list.md': joined})

        refused = {
            'a list for a subtask': (
                reopen_of(t.source, 'fs02cd', list_name='a-list'),
                "'Its subtask' is a subtask: --list moves a top-level task",
            ),
            'a field only the top-level task carries, on a subtask': (
                reopen_of(t.source, 'db03ef', {'P': '3'}),
                'P belongs to the top-level task',
            ),
        }
        for name, (refusal, message) in refused.items():
            with t.subTest(name), t.assertRaisesRegex(ValueError, message):
                _ = refusal.lists

    def test_path(t) -> None:
        cases = {
            'the list its record names': (t.ro, 'a-list.md'),
            'the list a reopen names': (
                reopen_of(t.source, 'sc01ab', list_name='another-list'),
                'another-list.md',
            ),
            'the list that holds the line of a subtask': (
                reopen_of(t.source, 'db03ef'),
                'a-held-list.md',
            ),
            'the list the record of its top-level task names': (
                reopen_of(t.source, 'fs02cd'),
                'a-list.md',
            ),
        }
        for name, (reopen, list_file) in cases.items():
            with t.subTest(name):
                ret = reopen.path
                t.assertEqual(ret, t.source / list_file)

        with t.subTest('a list that is not there is refused'):
            t.ro = reopen_of(t.source, 'ft01ab', list_name='wrk')

            with t.assertRaisesRegex(ListError, "no list named 'wrk'"):
                _ = t.ro.path

    def test_entry(t) -> None:
        ret = t.ro.entry
        t.assertEqual(
            ret,
            '- [ ] A finished task [P:5] [ADDED:2026-07-01] [ID:ft01ab]',
        )

    def test_held_line(t) -> None:
        """A subtask opens in the first list that holds its closed line."""
        # Each case: the step in `a-list` and in `another-list`, the list
        # and the text as written.
        cases = {
            'a closed line in both lists: the first list': (
                '  - [x] A closed step [ID:cs01ab]',
                '  - [x] A closed step [ID:cs01ab]',
                'a-list.md',
                (
                    '# a-list\n\n## Open\n\n'
                    '- [ ] A first chore [P:1] [ID:fc01ab]\n'
                    '  - [ ] A closed step [ID:cs01ab]\n'
                ),
            ),
            'an open line in the first list: the second list': (
                '  - [ ] An open step [ID:cs01ab]',
                '  - [x] A closed step [ID:cs01ab]',
                'another-list.md',
                (
                    '# another-list\n\n## Open\n\n'
                    '- [ ] A last chore [P:1] [ID:lc01ab]\n'
                    '  - [ ] A closed step [ID:cs01ab]\n'
                ),
            ),
        }
        for name, (first, last, list_file, text) in cases.items():
            with t.subTest(name):
                source = source_dir(t)
                write_list(source, 'a-list', FIRST_CHORE, first)
                write_list(source, 'another-list', LAST_CHORE, last)
                journal_events(source, a_step_close('cs01ab'))
                reopen = reopen_of(source, 'cs01ab')

                ret = reopen.lists

                t.assertEqual(ret, {source / list_file: text})

    def test_moved_parent(t) -> None:
        """A step opens in the list that its parent moved to.

        The close of the step names `a-list`, which its parent left. No
        event of the reopen names that list.
        """
        opening = {'done': [True, False]}
        step_opened = (
            'TaskUpdated',
            'task/cs01ab',
            {
                'delta': opening,
                'snapshot': {**RECORDED_STEP, 'list': 'another-list'},
                'ancestry': 'A last chore > A closed step',
            },
        )
        parent_opened = (
            'TaskUpdated',
            'task/lc01ab',
            {
                'delta': opening,
                'snapshot': {
                    'title': 'A last chore',
                    'done': True,
                    'fields': {'P': '1', 'ID': 'lc01ab'},
                    'children': [RECORDED_STEP],
                    'list': 'another-list',
                },
            },
        )
        parent_close = a_parent_close(
            'lc01ab', 'A last chore', RECORDED_STEP, 'another-list'
        )
        # Each case: the block of the parent in `another-list`, the closes
        # after the one of the step, the events of the reopen.
        cases = {
            'the parent is open: the list that holds the step': (
                [LAST_CHORE, '  - [x] A closed step [ID:cs01ab]'],
                [],
                [step_opened],
            ),
            'the parent is closed: the list that its record names': (
                [],
                [parent_close],
                [parent_opened, step_opened],
            ),
        }
        for name, (block, closes, events) in cases.items():
            with t.subTest(name):
                source = source_dir(t)
                write_list(source, 'a-list', A_TASK)
                write_list(source, 'another-list', FIRST_CHORE, *block)
                journal_events(source, a_step_close('cs01ab'), *closes)
                reopen = reopen_of(source, 'cs01ab')

                ret = reopen.lists, reopen.events

                text = (
                    '# another-list\n\n## Open\n\n'
                    '- [ ] A first chore [P:1] [ID:fc01ab]\n'
                    '- [ ] A last chore [P:1] [ID:lc01ab]\n'
                    '  - [ ] A closed step [ID:cs01ab]\n'
                )
                lists = {source / 'another-list.md': text}
                t.assertEqual(ret, (lists, events))

    def test_recorded_block(t) -> None:
        """A task in no list comes back as its last closed record has it."""
        first = a_parent_close('fc01ab', 'A first chore', RECORDED_STEP)
        last = a_parent_close('lc01ab', 'A last chore', RECORDED_STEP)
        # Each case: the selector, the closes and the openings of the
        # chores, the lines that the list gains.
        cases = {
            'a step in two closed records: the last one': (
                'cs01ab',
                [first, last],
                (
                    '- [ ] A last chore [P:1] [ID:lc01ab]\n'
                    '  - [ ] A closed step [ID:cs01ab]\n'
                ),
            ),
            'a step in a record that opened again: the closed one': (
                'cs01ab',
                [first, last, an_opening(last)],
                (
                    '- [ ] A first chore [P:1] [ID:fc01ab]\n'
                    '  - [ ] A closed step [ID:cs01ab]\n'
                ),
            ),
            'a step two levels down in the last record: that record': (
                'cs01ab',
                [
                    first,
                    a_parent_close('lc01ab', 'A last chore', RECORDED_STEPS),
                ],
                (
                    '- [ ] A last chore [P:1] [ID:lc01ab]\n'
                    '  - [ ] An outer step [ID:os01ab]\n'
                    '    - [ ] A closed step [ID:cs01ab]\n'
                    '          A note on the step.\n'
                ),
            ),
            'a top-level task: each step below it, closed, with its note': (
                'lc01ab',
                [a_parent_close('lc01ab', 'A last chore', RECORDED_STEPS)],
                (
                    '- [ ] A last chore [P:1] [ID:lc01ab]\n'
                    '  - [x] An outer step [ID:os01ab]\n'
                    '    - [x] A closed step [ID:cs01ab]\n'
                    '          A note on the step.\n'
                ),
            ),
        }
        for name, (selector, records, block) in cases.items():
            with t.subTest(name):
                source = source_dir(t)
                write_list(source, 'a-list', A_TASK)
                journal_events(source, a_step_close('cs01ab'), *records)
                reopen = reopen_of(source, selector)

                ret = reopen.lists

                text = f'# a-list\n\n## Open\n\n{A_TASK}\n{block}'
                t.assertEqual(ret, {source / 'a-list.md': text})

    def test_steps_below(t) -> None:
        """A reopen with its subtasks opens each closed one in file order.

        A new id goes to each step that has none, in the same order. Only
        the event of the named step carries the changes and the note.
        """
        # Four spare ids follow, so that a new draw on each read fails on an
        # assertion: the list and the events would each draw all four.
        t.id_choice.side_effect = 'fi01abde01abun01abla01ab' + 'nw01ab' * 4
        source = source_dir(t)
        write_list(source, 'a-list', *STEPS_BELOW)
        journal_events(source, a_step_close('cs01ab'))
        reopen = reopen_of(
            source,
            'cs01ab',
            {'LOE': '2'},
            attrs={'note': 'A note'},
            with_subtasks=True,
        )

        reopen.write()

        written = (source / 'a-list.md').read_text(encoding='utf-8')
        text = (
            '# a-list\n\n## Open\n\n'
            '- [ ] A chore [P:1] [ID:oc05ab]\n'
            '  - [ ] A closed step [ID:cs01ab] [LOE:2]\n'
            '    - [ ] A first step below it [ID:fi01ab]\n'
            '      - [ ] A deeper step [ID:de01ab]\n'
            '    - [ ] A step that is open [ID:so05ab]\n'
            '      - [ ] A step under an open one [ID:un01ab]\n'
            '    - [ ] A last step below it [ID:la01ab]\n'
            '  - [x] A step beside it\n'
        )
        t.assertEqual(written, text)
        _, *opened = Journal(source).events
        records = [
            (
                event['stream_id'],
                list(event['payload']['delta'].items()),
                event['payload'].get('attrs'),
            )
            for event in opened
        ]
        done = ('done', [True, False])
        in_order = [
            (
                'task/cs01ab',
                [('LOE', [None, '2']), done],
                {'note': 'A note'},
            ),
            ('task/fi01ab', [('ID', [None, 'fi01ab']), done], None),
            ('task/de01ab', [('ID', [None, 'de01ab']), done], None),
            ('task/un01ab', [('ID', [None, 'un01ab']), done], None),
            ('task/la01ab', [('ID', [None, 'la01ab']), done], None),
        ]
        t.assertEqual(records, in_order)

    def test_steps_below_a_description(t) -> None:
        """A new description moves the steps below it, and each one opens.

        Each new id and each open box stands on the line of its own step.
        """
        # Four spare ids follow, so that a new draw on each read fails on an
        # assertion: the list and the events would each draw all four.
        t.id_choice.side_effect = 'fi01abde01abun01abla01ab' + 'nw01ab' * 4
        source = source_dir(t)
        write_list(source, 'a-list', *STEPS_BELOW)
        journal_events(source, a_step_close('cs01ab'))
        reopen = reopen_of(
            source,
            'cs01ab',
            description='A first line.\nA second line.',
            with_subtasks=True,
        )

        ret = reopen.lists
        events = reopen.events

        text = (
            '# a-list\n\n## Open\n\n'
            '- [ ] A chore [P:1] [ID:oc05ab]\n'
            '  - [ ] A closed step [ID:cs01ab]\n'
            '        A first line.\n'
            '        A second line.\n'
            '    - [ ] A first step below it [ID:fi01ab]\n'
            '      - [ ] A deeper step [ID:de01ab]\n'
            '    - [ ] A step that is open [ID:so05ab]\n'
            '      - [ ] A step under an open one [ID:un01ab]\n'
            '    - [ ] A last step below it [ID:la01ab]\n'
            '  - [x] A step beside it\n'
        )
        t.assertEqual(ret, {source / 'a-list.md': text})
        streams = [event.stream for event in events]
        in_order = [
            'task/cs01ab',
            'task/fi01ab',
            'task/de01ab',
            'task/un01ab',
            'task/la01ab',
        ]
        t.assertEqual(streams, in_order)

    def test_unreadable_journal(t) -> None:
        """A value that does not read is refused before the journal."""
        Journal(t.source).path.write_text('not a record\n', encoding='utf-8')
        refused = reopen_of(t.source, 'ft01ab', {'DUE': 'x'})

        # The journal raises a ValueError too, with a message of its own.
        with t.assertRaises(ValueError) as caught:
            _ = refused.lists

        t.assertEqual(
            str(caught.exception), "DUE must be an ISO date, not 'x'"
        )

    def test_recorded_changes(t) -> None:
        """The event of a reopen records each change, then the opening."""
        with t.subTest('the fields, the texts, the list, the opening'):
            changed = reopen_of(
                t.source,
                'sc01ab',
                {'DUE': '2026-09-01', 'P': '5'},
                title='A renamed task',
                description='A new note.',
                list_name='another-list',
            )

            (event,) = changed.events

            delta = list(event.payload['delta'].items())
            in_order = [
                ('DUE', [None, '2026-09-01']),
                ('P', ['1', '5']),
                ('title', ['A scratched task', 'A renamed task']),
                ('description', [None, 'A new note.']),
                ('list', ['a-list', 'another-list']),
                ('done', [True, False]),
            ]
            t.assertEqual(delta, in_order)
            # The snapshot names the list that the task leaves.
            t.assertEqual(event.payload['snapshot']['list'], 'a-list')

        with t.subTest('the list of the task itself is no change'):
            kept = reopen_of(t.source, 'sc01ab', list_name='a-list')

            (event,) = kept.events

            delta = list(event.payload['delta'].items())
            t.assertEqual(delta, [('done', [True, False])])

    def test_events(t) -> None:
        restored = {
            **FINISHED_SNAPSHOT,
            'done': True,
            'children': [
                {
                    'title': 'Its subtask',
                    'done': True,
                    'fields': {'LOE': '1', 'ID': 'fs02cd'},
                },
                {'title': 'Its fieldless subtask', 'done': True, 'fields': {}},
            ],
        }

        with t.subTest('one TaskUpdated: the opening and the changes'):
            ret = t.ro.events
            t.assertEqual(
                ret,
                [
                    (
                        'TaskUpdated',
                        'task/ft01ab',
                        {
                            'delta': {
                                'P': ['2', '5'],
                                'done': [True, False],
                            },
                            'snapshot': restored,
                        },
                    ),
                ],
            )

        with t.subTest(
            'each closed task above a subtask opens, outermost first'
        ):
            step = reopen_of(t.source, 'db03ef', attrs={'cost': '45.00'})

            above, named = step.events

            t.assertEqual(
                (above.stream, above.payload['delta']),
                ('task/ds02cd', {'done': [True, False]}),
            )
            t.assertEqual(
                above.payload['ancestry'],
                'A task with a closed step > A closed step',
            )
            t.assertEqual(named.stream, 'task/db03ef')
            t.assertEqual(named.payload['attrs'], {'cost': '45.00'})
            t.assertEqual(named.payload['snapshot']['list'], 'a-held-list')

        with t.subTest('with its subtasks, each opens on its own stream'):
            whole = reopen_of(t.source, 'ft01ab', with_subtasks=True)

            top, below, fieldless = whole.events
            (text,) = whole.lists.values()

            # The subtask with no field is the last line of the block.
            task_id = id_on(text.split('\n')[RESTORED_INDEX + 3])
            t.assertEqual(
                [top.stream, below.stream, fieldless.stream],
                ['task/ft01ab', 'task/fs02cd', f'task/{task_id}'],
            )
            t.assertEqual(below.payload['delta'], {'done': [True, False]})
            t.assertEqual(
                fieldless.payload['delta'],
                {'ID': [None, task_id], 'done': [True, False]},
            )
            t.assertEqual(
                below.payload['ancestry'],
                'A finished task > Its subtask',
            )

        with t.subTest('a value it holds is no change, and it still opens'):
            kept = reopen_of(
                t.source,
                'ce01ab',
                {'P': '2', 'DUE': '20260901', 'REPEAT': '7d', 'TAGS': 'a-tag'},
                title='A closed task with every field',
                description='Its description.',
            )

            (event,) = kept.events

            t.assertEqual(event.payload['delta'], {'done': [True, False]})

        with t.subTest('a subtask in a record opens its top-level task'):
            child = reopen_of(t.source, 'fs02cd')

            top, named = child.events

            t.assertEqual(
                [top.stream, named.stream],
                ['task/ft01ab', 'task/fs02cd'],
            )
            t.assertEqual(named.payload['delta'], {'done': [True, False]})


class RestorationTests(TestCase):
    """Contract tests for battodo.mutate.restoration.Restoration."""

    def setUp(t) -> None:
        t.source = a_closed_source(t)

    def test_text(t) -> None:
        with t.subTest('a subtask whose line no list and no record holds'):
            lost = restoration_of(t.source, 'ls01ab')

            with t.assertRaisesRegex(
                ValueError,
                r"'A lost subtask' is a subtask of \[ID:lp00ab\], and "
                'no list and no record of a closed task holds its line',
            ):
                _ = lost.text

    def test_stream(t) -> None:
        with t.subTest('the closed stream the selector names'):
            restoration = restoration_of(t.source, 'ft01ab')
            ret = restoration.stream
            t.assertEqual(ret.task_id, 'ft01ab')

        refused = {
            'a selector that names no task at all': (
                restoration_of(t.source, 'nothing'),
                SelectionError,
                "no open task matches 'nothing'",
            ),
            'a title that names several closed tasks': (
                restoration_of(t.source, 'twin'),
                ValueError,
                (
                    "'twin' matches 2 tasks in the journal:\n"
                    'tw02cd  2026-08-03  A twin task\n'
                    'tw01ab  2026-08-01  A twin task'
                ),
            ),
            'a child whose close an old journal keeps on its parent': (
                restoration_of(t.source, 'Its fieldless subtask'),
                SelectionError,
                "no open task matches 'Its fieldless subtask'",
            ),
        }
        for name, (refusal, error, message) in refused.items():
            with t.subTest(name), t.assertRaisesRegex(error, message):
                _ = refusal.stream

    def test_ancestry(t) -> None:
        # Pins the current match; a ruling may change it.
        twin = t.source / 'a-twin-list.md'
        twin.write_text(TWIN_ID_LIST, encoding='utf-8')
        restoration = restoration_of(t.source, 'sc01ab', 'a-twin-list')

        ret = restoration.ancestry

        # Two tasks hold the id: the shallowest, the restored line.
        t.assertEqual([task.title for task in ret], ['A scratched task'])


class CompletionTests(TestCase):
    """Contract tests for battodo.mutate.Completion."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_source(t)
        t.id_choice = an_id_choice(t)

    def test_write(t) -> None:
        with t.subTest('the list, the log and the journal hold its values'):
            completion = completion_of(t.source, 'A subtask that does not')

            completion.write()

            written = (t.source / 'a-list.md').read_text(encoding='utf-8')
            logged = (t.source / 'completed.md').read_text(encoding='utf-8')
            t.assertEqual(written, completion.lists[completion.path])
            t.assertEqual(logged, '\n'.join(completion.entries) + '\n')
            t.assertEqual(
                journaled(t.source),
                as_journaled(completion.events),
            )

        with t.subTest('each journal line it appends names the given day'):
            source = a_source(t)
            task = a_task(source, 'A subtask that does not', GIVEN_DAY)

            Completion(task).write()

            appended = Journal(source).events
            days = [event['payload']['completed_on'] for event in appended]
            t.assertEqual(days, ['2026-08-01', '2026-08-01'])

        with t.subTest('a fieldless subtask journals its own stamp first'):
            next_id(t.id_choice, 'fs01ab')
            completion = completion_of(
                a_no_id_parent_source(t), 'A fieldless subtask to write'
            )

            completion.write()

            t.assertEqual(
                journaled(completion.source),
                [
                    ('TaskUpdated', 'task/fs01ab'),
                    ('TaskCompleted', 'task/fs01ab'),
                ],
            )

        with t.subTest('a scratch: the list, the log and the journal'):
            source = a_source(t)
            scratched = scratch_of(source, '9o71lx')

            scratched.write()

            written = (source / 'a-list.md').read_text(encoding='utf-8')
            logged = (source / 'completed.md').read_text(encoding='utf-8')
            t.assertEqual(written, scratched.lists[scratched.path])
            t.assertEqual(logged, '\n'.join(scratched.entries) + '\n')
            t.assertEqual(journaled(source), as_journaled(scratched.events))

        with t.subTest('a scratched fieldless subtask journals no stamp'):
            next_id(t.id_choice, 'fs01ab')
            scratched = scratch_of(
                a_no_id_parent_source(t), 'A fieldless subtask to write'
            )

            scratched.write()

            t.assertEqual(
                journaled(scratched.source),
                [('TaskScratched', 'task/fs01ab')],
            )

        # Each case: the list, the selector, the ids in the order of their
        # draws, the list and the journal as written.
        cases = {
            'two steps with no id: the deeper takes the first id': (
                NO_ID_STEPS,
                'An inner step',
                'in01abou01ab',
                (
                    '# a-list\n\n## Open\n\n'
                    '- [ ] A chore [P:1] [ID:oc03ab]\n'
                    '  - [x] An outer step [ID:ou01ab]\n'
                    '    - [x] An inner step [ID:in01ab]\n'
                    '      - [x] A closed step below it\n'
                    '  - [ ] A step that stays open [ID:so03ab]\n'
                ),
                [
                    ('TaskUpdated', 'task/in01ab'),
                    ('TaskUpdated', 'task/ou01ab'),
                    ('TaskCompleted', 'task/in01ab'),
                    ('TaskCompleted', 'task/ou01ab'),
                ],
            ),
            'a step above an open one: it alone takes an id': (
                NO_ID_STEPS,
                'An outer step',
                'ou01ab',
                (
                    '# a-list\n\n## Open\n\n'
                    '- [ ] A chore [P:1] [ID:oc03ab]\n'
                    '  - [x] An outer step [ID:ou01ab]\n'
                    '    - [ ] An inner step\n'
                    '      - [x] A closed step below it\n'
                    '  - [ ] A step that stays open [ID:so03ab]\n'
                ),
                [
                    ('TaskUpdated', 'task/ou01ab'),
                    ('TaskCompleted', 'task/ou01ab'),
                ],
            ),
            'a recurrence with no id: the step below takes the first id': (
                (
                    '- [ ] A recurring chore [REPEAT:7d]',
                    '  - [ ] Its only step',
                ),
                'Its only step',
                'st01abrc01ab',
                (
                    '# a-list\n\n## Open\n\n'
                    '- [ ] A recurring chore [REPEAT:7d] [DUE:2026-08-15] '
                    '[ADDED:2026-08-08] [ID:rc01ab]\n'
                ),
                [
                    ('TaskUpdated', 'task/rc01ab'),
                    ('TaskCompleted', 'task/st01ab'),
                    ('TaskCompleted', 'task/rc01ab'),
                ],
            ),
            'a finished block with no id: its step takes the first id': (
                (
                    '- [ ] A chore with one step',
                    '  - [ ] Its only step',
                    '- [ ] A task that stays [P:1] [ID:ts01ab]',
                ),
                'Its only step',
                'st01abch01ab',
                (
                    '# a-list\n\n## Open\n\n'
                    '- [ ] A task that stays [P:1] [ID:ts01ab]\n'
                ),
                [
                    ('TaskCompleted', 'task/st01ab'),
                    ('TaskCompleted', 'task/ch01ab'),
                ],
            ),
        }
        for name, (tasks, selector, drawn, text, log) in cases.items():
            with t.subTest(name):
                t.id_choice.reset_mock()
                t.id_choice.side_effect = drawn
                source = source_dir(t)
                write_list(source, 'a-list', *tasks)
                completion = completion_of(source, selector)

                completion.write()

                written = (source / 'a-list.md').read_text(encoding='utf-8')
                t.assertEqual(written, text)
                t.assertEqual(journaled(source), log)

    def test_lists(t) -> None:
        with t.subTest('a finished top-level task loses its line'):
            completed = completion_of(t.source, 'A task with no id')
            lists = completed.lists
            t.assertEqual(lists, {t.source / 'a-list.md': without(A_LIST, 8)})

        with t.subTest('a block between blank lines takes one along'):
            completed = completion_of(t.source, 'bb01cd')
            (ret,) = completed.lists.values()
            t.assertEqual(ret, without(A_LIST, 12, 13))

        with t.subTest('a child is stamped and checked, its parent stays'):
            next_id(t.id_choice, 'st01ab')
            completed = completion_of(t.source, 'A subtask of it')

            (ret,) = completed.lists.values()

            line = '  - [x] A subtask of it [LOE:2] [ID:st01ab]'
            t.assertEqual(ret, A_LIST.replace(A_CHILD, line))

        with t.subTest('the last open child finishes a recurring parent'):
            completed = completion_of(t.source, 'A subtask that does not')

            (ret,) = completed.lists.values()

            # The recurrence keeps its line and its id, gains its next due
            # date and the completion day as its `[ADDED:]`, and loses its
            # children.
            rescheduled = A_LIST.replace(
                '[DUE:2026-08-05] [REPEAT:7d] [ID:rr01ab]',
                '[DUE:2026-08-15] [REPEAT:7d] [ID:rr01ab] [ADDED:2026-08-08]',
            )
            t.assertEqual(ret, without(rescheduled, 10))

        with t.subTest('a rescheduled task keeps its description lines'):
            described = t.source / 'a-list.md'
            described.write_text(DESCRIBED_RECURRENCE, encoding='utf-8')
            completed = completion_of(t.source, 'dr01ab')

            (ret,) = completed.lists.values()

            t.assertEqual(ret, RESCHEDULED_RECURRENCE)

        with t.subTest('a repeating subtask is rescheduled, its parent open'):
            completed = completion_of(a_stepped_source(t), 'rs01ab')

            (ret,) = completed.lists.values()

            # The subtask stays open with its next due date, and takes no
            # `[ADDED:]`.
            t.assertEqual(
                ret,
                STEPPED_LIST.replace(
                    '[DUE:2026-08-05] [REPEAT:7d]',
                    '[DUE:2026-08-15] [REPEAT:7d]',
                ),
            )

        with t.subTest('and its last open child reschedules it'):
            completed = completion_of(a_stepped_source(t), 'sb01ab')

            (ret,) = completed.lists.values()

            rescheduled = STEPPED_LIST.replace(
                '[DUE:2026-08-05] [REPEAT:1w]',
                '[DUE:2026-08-15] [REPEAT:1w]',
            )
            t.assertEqual(ret, without(rescheduled, 5))

        with t.subTest('a scratch drops a block that a repeat holds open'):
            scratched = scratch_of(a_stepped_source(t), 'ch01ab')
            (ret,) = scratched.lists.values()
            t.assertEqual(ret, without(STEPPED_LIST, 1, 2, 3, 4, 5))

        with t.subTest('a scratch drops the task, its note and its children'):
            scratched = scratch_of(a_source(t), '9o71lx')
            (ret,) = scratched.lists.values()
            t.assertEqual(ret, without(A_LIST, 4, 5, 6, 7))

        with t.subTest('a scratched recurring task goes, not rescheduled'):
            scratched = scratch_of(a_source(t), 'rr01ab')
            (ret,) = scratched.lists.values()
            t.assertEqual(ret, without(A_LIST, 9, 10))

        with t.subTest('a recurrence with no id takes one after its ADDED'):
            t.id_choice.reset_mock()
            t.id_choice.side_effect = 'nw01ab'
            task_line = '- [ ] A recurrence with no id [REPEAT:7d]'
            write_list(t.source, 'a-no-id-list', task_line)
            completed = completion_of(t.source, 'A recurrence with no id')

            (ret,) = completed.lists.values()

            line = (
                '- [ ] A recurrence with no id [REPEAT:7d] [DUE:2026-08-15] '
                '[ADDED:2026-08-08] [ID:nw01ab]'
            )
            t.assertIn(line, ret.split('\n'))

        with t.subTest('the second of two ids replaces the first'):
            write_list(t.source, 'a-two-id-list', *TWO_ID_TASKS)
            completed = completion_of(t.source, 'A step with two ids')

            (ret,) = completed.lists.values()

            line = '  - [x] A step with two ids [ID:id02ab] [ID:id02ab]'
            t.assertIn(line, ret.split('\n'))

    def test_refusals(t) -> None:
        with t.subTest('a task that a repeating subtask holds open'):
            completed = completion_of(a_stepped_source(t), 'ch01ab')

            with t.assertRaises(ValueError) as refused:
                _ = completed.lists

            t.assertEqual(
                str(refused.exception),
                "'A chore' has a repeating subtask, 'A repeating step' "
                '[ID:rs01ab]: remove its repeat first with update rs01ab '
                '--repeat None',
            )

        with t.subTest('and one that a deeper repeating subtask holds'):
            completed = completion_of(a_stepped_source(t), 'cd01ab')

            with t.assertRaises(ValueError) as refused:
                _ = completed.lists

            t.assertEqual(
                str(refused.exception),
                "'A chore with a deep step' has a repeating subtask, "
                "'A repeating step below' [ID:rb01ab]: remove its repeat "
                'first with update rb01ab --repeat None',
            )

        with t.subTest('a subtask that a repeating subtask holds open'):
            completed = completion_of(a_stepped_source(t), 'pa01ab')

            with t.assertRaises(ValueError) as refused:
                _ = completed.lists

            t.assertEqual(
                str(refused.exception),
                "'A plain step above' has a repeating subtask, "
                "'A repeating step below' [ID:rb01ab]: remove its repeat "
                'first with update rb01ab --repeat None',
            )

        with t.subTest('a recurring task, and a subtask with no id'):
            held = t.source / 'a-list.md'
            held.write_text(
                '## Open\n- [ ] A recurring chore [REPEAT:7d]\n'
                '  - [ ] A hand-written repeating step [REPEAT:3d]\n',
                encoding='utf-8',
            )
            completed = completion_of(t.source, 'A recurring chore')

            with t.assertRaises(ValueError) as refused:
                _ = completed.lists

            t.assertEqual(
                str(refused.exception),
                "'A recurring chore' has a repeating subtask, "
                "'A hand-written repeating step': remove its repeat first "
                "with update 'A hand-written repeating step' --repeat None",
            )

    def test_entries(t) -> None:
        with t.subTest('the task and each ancestor it ends, deepest first'):
            completed = completion_of(t.source, 'A subtask that does not')
            ret = completed.entries
            t.assertEqual(
                ret,
                [
                    (
                        '2026-08-08 | a-list | DONE | A recurring task > '
                        'A subtask that does not recur [LOE:1]'
                    ),
                    (
                        '2026-08-08 | a-list | DONE | A recurring task [P:3] '
                        '[DUE:2026-08-05] [REPEAT:7d]'
                    ),
                ],
            )

        with t.subTest('a fieldless subtask is logged by its path alone'):
            completed = completion_of(t.source, 'A fieldless subtask')
            ret = completed.entries
            t.assertEqual(
                ret,
                ['2026-08-08 | a-list | DONE | A task > A fieldless subtask'],
            )

        with t.subTest('a rescheduled subtask: one record, no ancestor'):
            completed = completion_of(a_stepped_source(t), 'os01ab')
            ret = completed.entries
            t.assertEqual(
                ret,
                [
                    (
                        '2026-08-08 | a-stepped-list | DONE | A chore with '
                        'one open step > Its only open step '
                        '[DUE:2026-08-05] [REPEAT:monthly:5]'
                    )
                ],
            )

        with t.subTest('a scratch: one SCRATCHED record, and no ancestor'):
            scratched = scratch_of(t.source, 'A subtask that does not')
            ret = scratched.entries
            t.assertEqual(
                ret,
                [
                    (
                        '2026-08-08 | a-list | SCRATCHED | A recurring task > '
                        'A subtask that does not recur [LOE:1]'
                    )
                ],
            )

        with t.subTest('a scratched fieldless subtask is logged too'):
            scratched = scratch_of(t.source, 'A fieldless subtask')
            ret = scratched.entries
            t.assertEqual(
                ret,
                [
                    (
                        '2026-08-08 | a-list | SCRATCHED | A task > '
                        'A fieldless subtask'
                    )
                ],
            )

        with t.subTest('a task with no title is logged under no path'):
            held = t.source / 'a-list.md'
            held.write_text('## Open\n- [ ] [ID:un01aa]\n', encoding='utf-8')
            completed = completion_of(t.source, 'un01aa')

            ret = completed.entries

            t.assertEqual(ret, ['2026-08-08 | a-list | DONE | '])

    def test_events(t) -> None:
        with t.subTest('one TaskCompleted a completion, deepest first'):
            next_id(t.id_choice, 'st01ab')
            completed = completion_of(t.source, 'A subtask that does not')

            events = completed.events

            t.assertEqual(
                as_journaled(events),
                [
                    ('TaskCompleted', 'task/st01ab'),
                    ('TaskCompleted', 'task/rr01ab'),
                ],
            )

        with t.subTest('a recurrence records its next due date and ADDED'):
            completed = completion_of(t.source, 'A subtask that does not')

            _, ret = completed.events

            t.assertEqual(
                ret.payload['delta'],
                {
                    'done': [False, True],
                    'DUE': ['2026-08-05', '2026-08-15'],
                    'ADDED': [None, '2026-08-08'],
                },
            )

        with t.subTest('a repeating subtask records its next due date alone'):
            completed = completion_of(a_stepped_source(t), 'rs01ab')

            (ret,) = completed.events

            t.assertEqual(
                ret.payload['delta'],
                {'done': [False, True], 'DUE': ['2026-08-05', '2026-08-15']},
            )

        with t.subTest('a fieldless subtask is stamped, then closed'):
            next_id(t.id_choice, 'fs01ab')
            completed = completion_of(t.source, 'A fieldless subtask')

            events = completed.events

            snapshot = {
                'title': 'A fieldless subtask',
                'done': False,
                'fields': {},
                'list': 'a-list',
            }
            t.assertEqual(
                events,
                [
                    (
                        'TaskUpdated',
                        'task/fs01ab',
                        {
                            'delta': {'ID': [None, 'fs01ab']},
                            'snapshot': snapshot,
                        },
                    ),
                    (
                        'TaskCompleted',
                        'task/fs01ab',
                        {
                            'delta': {'done': [False, True]},
                            'snapshot': snapshot,
                            'ancestry': 'A task > A fieldless subtask',
                            'completed_on': '2026-08-08',
                        },
                    ),
                ],
            )

        with t.subTest('the attributes go on the named task alone'):
            completed = completion_of(
                t.source,
                'A subtask that does not',
                attrs={'cost': '45.00'},
            )

            child, parent = completed.events

            t.assertEqual(child.payload['attrs'], {'cost': '45.00'})
            t.assertNotIn('attrs', parent.payload)

        with t.subTest('a fieldless subtask carries its attributes'):
            completed = completion_of(
                t.source,
                'A fieldless subtask',
                attrs={'note': 'a note'},
            )

            _, ret = completed.events

            t.assertEqual(ret.payload['attrs'], {'note': 'a note'})

        with t.subTest('a scratch: one TaskScratched, on its stream'):
            scratched = scratch_of(t.source, '9o71lx', attrs={'cost': '0'})

            (ret,) = scratched.events

            t.assertEqual(
                (ret.type, ret.stream), ('TaskScratched', 'task/9o71lx')
            )
            t.assertEqual(ret.payload['delta'], {'removed': [False, True]})
            t.assertEqual(ret.payload['attrs'], {'cost': '0'})

        with t.subTest('a scratched task with no id takes no stamp'):
            # Its line goes, so no line keeps the new id.
            next_id(t.id_choice, 'sc01ab')
            scratched = scratch_of(t.source, 'A task with no id')

            (ret,) = scratched.events

            t.assertEqual(ret.stream, 'task/sc01ab')

        with t.subTest('a scratched fieldless subtask: a stream of its own'):
            next_id(t.id_choice, 'fs01ab')
            scratched = scratch_of(
                a_no_id_parent_source(t), 'A fieldless subtask to write'
            )

            (ret,) = scratched.events

            t.assertEqual(
                (ret.type, ret.stream), ('TaskScratched', 'task/fs01ab')
            )

        with t.subTest('a task with no title records its empty path'):
            held = t.source / 'a-list.md'
            held.write_text('## Open\n- [ ] [ID:un01aa]\n', encoding='utf-8')
            completed = completion_of(t.source, 'un01aa')

            (ret,) = completed.events

            t.assertEqual(
                ret.payload,
                {
                    'delta': {'done': [False, True]},
                    'snapshot': {
                        'title': '',
                        'done': False,
                        'fields': {'ID': 'un01aa'},
                        'list': 'a-list',
                    },
                    'ancestry': '',
                    'completed_on': '2026-08-08',
                },
            )

        with t.subTest('each stamp before each close, deepest first'):
            t.id_choice.reset_mock()
            t.id_choice.side_effect = 'in01abou01ab'
            write_list(t.source, 'an-unstamped-list', *UNSTAMPED_TASKS)
            completed = completion_of(t.source, 'An inner step')

            events = completed.events

            recorded = [
                (event.type, event.stream, event.payload['snapshot']['title'])
                for event in events
            ]
            t.assertEqual(
                recorded,
                [
                    ('TaskUpdated', 'task/in01ab', 'An inner step'),
                    ('TaskUpdated', 'task/ou01ab', 'An outer step'),
                    ('TaskCompleted', 'task/in01ab', 'An inner step'),
                    ('TaskCompleted', 'task/ou01ab', 'An outer step'),
                ],
            )

        with t.subTest('a line with two ids: the stream of the second'):
            write_list(t.source, 'a-two-id-list', *TWO_ID_TASKS)
            completed = completion_of(t.source, 'A step with two ids')

            events = completed.events

            t.assertEqual(
                as_journaled(events),
                [('TaskCompleted', 'task/id02ab')],
            )


class AnnotationTests(TestCase):
    """Contract tests for battodo.mutate.Annotation."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_source(t)
        t.an = annotation_of(t.source, '9o71lx')

    def test_write(t) -> None:
        with t.subTest('the list and the journal hold its values'):
            unidentified = annotation_of(t.source, 'A task with no id')

            unidentified.write()

            written = (t.source / 'a-list.md').read_text(encoding='utf-8')
            t.assertEqual(
                {t.source / 'a-list.md': written},
                unidentified.lists,
            )
            t.assertEqual(
                journaled(t.source),
                as_journaled(unidentified.events),
            )

        with t.subTest('a task with an id: the list is not written again'):
            source = a_source(t)
            path = source / 'a-list.md'
            # A known mtime, so a rewrite shows without a wait.
            utime(path, ns=(0, 0))
            noted = annotation_of(source, '9o71lx')

            noted.write()

            t.assertEqual(path.stat().st_mtime_ns, 0)
            t.assertEqual(journaled(source), as_journaled(noted.events))

    def test_lists(t) -> None:
        with t.subTest('a task with an id: the list as read'):
            ret = t.an.lists
            t.assertEqual(ret, {t.source / 'a-list.md': A_LIST})

        with t.subTest('a task with no id is given one'):
            unidentified = annotation_of(t.source, 'A task with no id')

            (text,) = unidentified.lists.values()

            stamp, _ = unidentified.events
            _, task_id = stamp.payload['delta']['ID']
            line = f'{NO_ID_TASK} [ID:{task_id}]'
            t.assertEqual(text, A_LIST.replace(NO_ID_TASK, line))

        with t.subTest('a subtask with no field is given one too'):
            fieldless = annotation_of(t.source, 'A fieldless subtask')

            (text,) = fieldless.lists.values()

            stamp, _ = fieldless.events
            _, task_id = stamp.payload['delta']['ID']
            line = '  - [ ] A fieldless subtask'
            t.assertEqual(
                text,
                A_LIST.replace(line, f'{line} [ID:{task_id}]'),
            )

        refused = {
            'a note that carries nothing, before the selector': (
                Annotation(a_task(t.source, 'nothing', TODAY), {}),
                ValueError,
                'nothing to note: give a note or an attribute',
            ),
            'a selector that names no open task': (
                annotation_of(t.source, 'nothing'),
                SelectionError,
                "no open task matches 'nothing'",
            ),
        }
        for name, (refusal, error, message) in refused.items():
            with t.subTest(name), t.assertRaisesRegex(error, message):
                _ = refusal.lists

    def test_entry(t) -> None:
        ret = t.an.entry
        t.assertEqual(ret, A_TASK)

    def test_events(t) -> None:
        with t.subTest('one TaskAnnotated, on the stream of the task'):
            ret = t.an.events
            t.assertEqual(
                ret,
                [
                    (
                        'TaskAnnotated',
                        'task/9o71lx',
                        {
                            'snapshot': {
                                'list': 'a-list',
                                'title': 'A task',
                                'done': False,
                                'fields': {
                                    'P': '4',
                                    'LOE': '8',
                                    'ADDED': '2026-07-06',
                                    'ID': '9o71lx',
                                },
                                'description': 'A note that stays put.',
                                'children': A_TASK_CHILDREN,
                            },
                            'attrs': {'note': 'Waiting on the vendor'},
                        },
                    )
                ],
            )

        with t.subTest('a task with no id is stamped first, on its own'):
            unidentified = annotation_of(t.source, 'A task with no id')

            stamp, annotated = unidentified.events

            task_id = id_on(unidentified.entry)
            t.assertEqual(
                stamp,
                (
                    'TaskUpdated',
                    f'task/{task_id}',
                    {
                        'delta': {'ID': [None, task_id]},
                        'snapshot': {
                            'list': 'a-list',
                            'title': 'A task with no id',
                            'done': False,
                            'fields': {'P': '2'},
                        },
                    },
                ),
            )
            t.assertEqual(annotated.stream, f'task/{task_id}')

        with t.subTest('a subtask records where it sits'):
            child = annotation_of(t.source, 'A subtask of it')

            _, annotated = child.events

            t.assertEqual(
                annotated.payload['ancestry'],
                'A task > A subtask of it',
            )


class WrittenIdTests(TestCase):
    """Contract tests for the id of a task that a battodo.mutate write names."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        t.id_choice = an_id_choice(t)

    def test_empty_id(t) -> None:
        """A write gives a new id to a task whose `[ID:]` holds nothing."""
        write_list(t.source, 'a-list', *EMPTY_ID_TASKS)
        selector = 'A step with an empty id'
        task = a_task(t.source, selector, TODAY)
        updated = Update(task, {'DUE': '2026-09-01'})
        cases: dict[str, tuple[Mutation, str, list[Any]]] = {
            'a note records the empty id as null': (
                annotation_of(t.source, selector),
                '  - [ ] A step with an empty id [ID:nw01ab]',
                [None, 'nw01ab'],
            ),
            'an update records the empty id as ""': (
                updated,
                '  - [ ] A step with an empty id [ID:nw01ab] [DUE:2026-09-01]',
                ['', 'nw01ab'],
            ),
            'a completion records the empty id as null': (
                completion_of(t.source, selector),
                '  - [x] A step with an empty id [ID:nw01ab]',
                [None, 'nw01ab'],
            ),
        }
        for name, (mutation, line, id_delta) in cases.items():
            with t.subTest(name):
                t.id_choice.reset_mock()
                t.id_choice.side_effect = 'nw01ab'

                (text,) = mutation.lists.values()
                events = mutation.events

                streams = {event.stream for event in events}
                t.assertIn(line, text.split('\n'))
                t.assertEqual(streams, {'task/nw01ab'})
                t.assertEqual(events[0].payload['delta']['ID'], id_delta)

        with t.subTest('an add below it records the empty id as null'):
            t.id_choice.reset_mock()
            # A write draws the id of the new task before the parent's.
            t.id_choice.side_effect = 'nw01abpa01ab'
            source = source_dir(t)
            write_list(source, 'a-list', *EMPTY_ID_TASKS)

            subtask(source, selector).write()

            stamp, _ = Journal(source).events
            t.assertEqual(stamp['payload']['delta'], {'ID': [None, 'pa01ab']})

        with t.subTest('a reopen with subtasks records the empty id as null'):
            t.id_choice.reset_mock()
            t.id_choice.side_effect = 'nw01ab'
            journal_events(t.source, EMPTY_ID_SCRATCH)
            reopened = reopen_of(t.source, 'sc02ab', with_subtasks=True)

            (text,) = reopened.lists.values()
            _, event = reopened.events

            line = '  - [ ] A closed step with an empty id [ID:nw01ab]'
            # The journal line keeps the order of the delta.
            delta = list(event.payload['delta'].items())
            in_order = [('ID', [None, 'nw01ab']), ('done', [True, False])]
            t.assertIn(line, text.split('\n'))
            t.assertEqual(event.stream, 'task/nw01ab')
            t.assertEqual(delta, in_order)

    def test_uppercase_id(t) -> None:
        """A write keeps an id in upper case, on the line and in the event."""
        write_list(t.source, 'a-list', *UPPERCASE_ID_TASKS)

        with t.subTest('an add below it names it in upper case'):
            added = subtask(t.source, 'UC01AB')

            (text,) = added.lists.values()
            (event,) = added.events

            t.assertIn('  - [ ] A step [LOE:1] [ID:UC01AB]', text.split('\n'))
            t.assertEqual(event.payload['parent'], 'UC01AB')

        task = a_task(t.source, 'UC01AB', TODAY)
        updated = Update(task, {'DUE': '2026-09-01'})
        cases: dict[str, tuple[Mutation, str]] = {
            'a note keeps the upper case': (
                annotation_of(t.source, 'UC01AB'),
                '  - [ ] A step [LOE:1] [ID:UC01AB]',
            ),
            'an update keeps the upper case': (
                updated,
                '  - [ ] A step [LOE:1] [ID:UC01AB] [DUE:2026-09-01]',
            ),
            'a completion keeps the upper case': (
                completion_of(t.source, 'UC01AB'),
                '  - [x] A step [LOE:1] [ID:UC01AB]',
            ),
        }
        for name, (mutation, line) in cases.items():
            with t.subTest(name):
                (text,) = mutation.lists.values()
                (event,) = mutation.events

                t.assertIn(line, text.split('\n'))
                t.assertEqual(event.stream, 'task/UC01AB')

        with t.subTest('a reopen keeps the upper case'):
            journal_events(t.source, a_step_close('UC02AB'))
            reopened = reopen_of(t.source, 'UC02AB')

            (text,) = reopened.lists.values()
            (event,) = reopened.events

            t.assertEqual(
                text,
                '# a-list\n\n## Open\n\n'
                '- [ ] A chore [P:1] [ID:oc01ab]\n'
                '  - [ ] A step [LOE:1] [ID:UC01AB]\n'
                '  - [ ] A step that stays open [ID:so01ab]\n'
                '  - [ ] A closed step [ID:UC02AB]\n',
            )
            t.assertEqual(event.stream, 'task/UC02AB')

    def test_two_ids(t) -> None:
        """Each write but a completion keeps two ids, and names the second."""
        write_list(t.source, 'a-list', *TWO_ID_TASKS)
        selector = 'A step with two ids'

        with t.subTest('a note leaves the line, on the stream of the second'):
            noted = annotation_of(t.source, selector)

            (text,) = noted.lists.values()
            (event,) = noted.events

            line = '  - [ ] A step with two ids [ID:id01ab] [ID:id02ab]'
            t.assertIn(line, text.split('\n'))
            t.assertEqual(event.stream, 'task/id02ab')

        with t.subTest('an add below it names the second as its parent'):
            t.id_choice.reset_mock()
            t.id_choice.side_effect = 'nw01ab'
            added = subtask(t.source, selector)

            (text,) = added.lists.values()
            (event,) = added.events

            line = '  - [ ] A step with two ids [ID:id01ab] [ID:id02ab]'
            t.assertIn(line, text.split('\n'))
            t.assertEqual(event.stream, 'task/nw01ab')
            t.assertEqual(event.payload['parent'], 'id02ab')

        with t.subTest('an update keeps both, on the stream of the second'):
            task = a_task(t.source, selector, TODAY)
            updated = Update(task, {'LOE': '2'})

            (text,) = updated.lists.values()
            (event,) = updated.events

            line = (
                '  - [ ] A step with two ids [ID:id01ab] [ID:id02ab] [LOE:2]'
            )
            t.assertIn(line, text.split('\n'))
            t.assertEqual(event.stream, 'task/id02ab')

        with t.subTest('a reopen keeps both, on the stream of the second'):
            journal_events(t.source, a_step_close('id04ab'))
            reopened = reopen_of(t.source, 'id04ab')

            (text,) = reopened.lists.values()
            (event,) = reopened.events

            line = '  - [ ] A closed step [ID:id03ab] [ID:id04ab]'
            t.assertIn(line, text.split('\n'))
            t.assertEqual(event.stream, 'task/id04ab')


class BackfillTests(TestCase):
    """Contract tests for battodo.mutate.Backfill."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_source(t)
        (t.source / 'a-template.md').write_text(
            '## Open\n- [ ] A task dated YYYY-MM-DD [DUE:YYYY-MM-DD]\n',
            encoding='utf-8',
        )

    def test_write(t) -> None:
        backfill = Backfill(t.source, TODAY)

        backfill.write()

        (listed,) = backfill.lists
        written = listed.path.read_text(encoding='utf-8')
        # The one list with a task to stamp holds the text its backfill
        # derives, and the journal holds its events.
        t.assertEqual(written, listed.text)
        t.assertEqual(journaled(t.source), as_journaled(listed.events))

    def test_lists(t) -> None:
        (ret,) = Backfill(t.source, TODAY).lists

        with t.subTest('only a list with an undated task to stamp'):
            t.assertEqual(ret.path, t.source / 'a-list.md')
            t.assertEqual(
                [task.title for task in ret.tasks],
                [
                    'A task with no id',
                    'A recurring task',
                    'A task between blank lines',
                ],
            )

        with t.subTest('each gains its add date, and an id if it has none'):
            stamped = (
                A_LIST.replace(
                    NO_ID_TASK,
                    f'{NO_ID_TASK} [ADDED:2026-08-08] [ID:{ret.ids[8]}]',
                )
                .replace('[ID:rr01ab]', '[ID:rr01ab] [ADDED:2026-08-08]')
                .replace('[ID:bb01cd]', '[ID:bb01cd] [ADDED:2026-08-08]')
            )
            t.assertEqual(ret.text, stamped)

        with t.subTest('one TaskAdded a stamp, marked as a backfill'):
            t.assertEqual(
                [event.stream for event in ret.events],
                [f'task/{ret.ids[8]}', 'task/rr01ab', 'task/bb01cd'],
            )
            t.assertEqual(
                ret.events[0].payload,
                {
                    'delta': {'ADDED': [None, '2026-08-08']},
                    'snapshot': {
                        'list': 'a-list',
                        'title': 'A task with no id',
                        'done': False,
                        'fields': {'P': '2'},
                    },
                    'backfilled': True,
                },
            )


class CompletedLogTests(TestCase):
    """Contract tests for battodo.mutate.CompletedLog."""

    def setUp(t) -> None:
        t.source = a_source(t)
        t.cl = CompletedLog(t.source)
        t.path = t.source / 'completed.md'

    def test_append(t) -> None:
        with t.subTest('a log not there yet is created to hold them'):
            t.cl.append(['a record', 'another record'])
            ret = t.path.read_text(encoding='utf-8')
            t.assertEqual(ret, 'a record\nanother record\n')

        with t.subTest('a log that ends mid-line gains a newline first'):
            t.path.write_text('# A log', encoding='utf-8')

            t.cl.append(['a record'])

            ret = t.path.read_text(encoding='utf-8')
            t.assertEqual(ret, '# A log\na record\n')

        with t.subTest('no record leaves an absent log absent'):
            t.path.unlink()
            t.cl.append([])
            t.assertFalse(t.path.exists())


class ChangesetTests(TestCase):
    """Contract tests for battodo.mutate.Changeset."""

    def setUp(t) -> None:
        t.source = a_source(t)
        t.path = t.source / 'a-list.md'
        closed = {
            'snapshot': {'fields': {}, 'list': 'a-list'},
            'ancestry': 'A task',
            'completed_on': '2026-08-08',
        }
        t.events = [
            Event('TaskUpdated', 'task/zz01ab', {'delta': {}}),
            Event('TaskCompleted', 'task/zz01ab', closed),
        ]
        t.cs = Changeset(
            {
                t.path: 'the list as written\n',
                t.source / 'another-list.md': 'the other list as written\n',
            },
            t.events,
            t.path,
            t.source,
        )

    @patch.object(Completion, 'events', new_callable=PropertyMock)
    def test_from_mutation(t, completion_events: PropertyMock) -> None:
        with t.subTest('the values of the write object, as it reads each'):
            update = Update(a_task(t.source, '9o71lx', TODAY), {'P': '5'})

            ret = Changeset.from_mutation(update)

            t.assertEqual(ret.lists, update.lists)
            t.assertEqual(ret.events, update.events)
            t.assertEqual((ret.path, ret.source), (t.path, t.source))

        with t.subTest('an error in the events leaves every file as it was'):
            completion_events.side_effect = ValueError('refused')
            completion = completion_of(t.source, 'A subtask that does not')

            with t.assertRaisesRegex(ValueError, 'refused'):
                completion.write()

            t.assertEqual(t.path.read_text(encoding='utf-8'), A_LIST)
            t.assertFalse((t.source / 'completed.md').exists())
            t.assertFalse((t.source / '.journal').exists())

    def test_write(t) -> None:
        with t.subTest('the list, the log and the journal take its values'):
            t.cs.write()

            written = t.path.read_text(encoding='utf-8')
            other = t.source / 'another-list.md'
            logged = (t.source / 'completed.md').read_text(encoding='utf-8')
            stamp, close = Journal(t.source).events
            t.assertEqual(written, 'the list as written\n')
            t.assertEqual(
                other.read_text(encoding='utf-8'),
                'the other list as written\n',
            )
            t.assertEqual(logged, '2026-08-08 | a-list | DONE | A task\n')
            for event, expected in zip((stamp, close), t.events):
                t.assertEqual(
                    (event['type'], event['stream_id'], event['payload']),
                    expected,
                )
                t.assertEqual(
                    event['metadata'],
                    {'actor': 'agent', 'source_file': 'a-list.md'},
                )

        with t.subTest('a list that holds the text already is not written'):
            source = a_source(t)
            path = source / 'a-list.md'
            # A known mtime, so a rewrite shows without a wait.
            utime(path, ns=(0, 0))
            unchanged = Changeset({path: A_LIST}, t.events, path, source)

            unchanged.write()

            logged = (source / 'completed.md').read_text(encoding='utf-8')
            t.assertEqual(path.stat().st_mtime_ns, 0)
            t.assertEqual(logged, '2026-08-08 | a-list | DONE | A task\n')
            t.assertEqual(
                journaled(source),
                [
                    ('TaskUpdated', 'task/zz01ab'),
                    ('TaskCompleted', 'task/zz01ab'),
                ],
            )

        with t.subTest('the journal is last: its error leaves list and log'):
            source = a_source(t)
            # The journal cannot make its directory where a file has its name.
            (source / '.journal').write_text('', encoding='utf-8')
            completion = completion_of(source, 'A subtask that does not')

            with t.assertRaises(FileExistsError):
                completion.write()

            written = (source / 'a-list.md').read_text(encoding='utf-8')
            logged = (source / 'completed.md').read_text(encoding='utf-8')
            t.assertEqual(written, completion.lists[completion.path])
            t.assertEqual(logged, '\n'.join(completion.entries) + '\n')

        with t.subTest('an error in a log record leaves every file as it was'):
            source = a_source(t)
            # JSON holds no set, so the log record cannot render.
            attrs: dict[str, Any] = {'cost': {'a set'}}
            completion = completion_of(source, '9o71lx', attrs)

            with t.assertRaisesRegex(TypeError, 'set is not JSON'):
                completion.write()

            written = (source / 'a-list.md').read_text(encoding='utf-8')
            t.assertEqual(written, A_LIST)
            t.assertFalse((source / 'completed.md').exists())
            t.assertFalse((source / '.journal').exists())


class SuppliedEditTests(TestCase):
    """Contract tests for battodo.supplied.SuppliedEdit."""

    def setUp(t) -> None:
        t.se = SuppliedEdit(
            {'P': '5', 'DUE': '20260901'},
            'A new title',
            'A new line.',
            TODAY,
            list_name=None,
        )

    def test_changed(t) -> None:
        with t.subTest('each value read, a due date in ISO form'):
            ret = t.se.changed
            t.assertEqual(ret, {'P': '5', 'DUE': '2026-09-01'})

        with t.subTest('a repeat of None clears the field'):
            t.se.fields = {'P': '5', 'REPEAT': 'None'}
            ret = t.se.changed
            t.assertEqual(ret, {'P': '5', 'REPEAT': None})

        with t.subTest('a due date and tags of None clear each field'):
            t.se.fields = {'P': '5', 'DUE': 'None', 'TAGS': 'None'}
            ret = t.se.changed
            t.assertEqual(ret, {'P': '5', 'DUE': None, 'TAGS': None})

        refused = {
            'a value that does not read': (
                {'DUE': 'x'},
                ValueError,
                "DUE must be an ISO date, not 'x'",
            ),
            'an empty repeat, which is no clear': (
                {'REPEAT': ''},
                RepeatError,
                "unrecognised REPEAT value: ''",
            ),
            'a priority of None, which is no clear': (
                {'P': 'None'},
                ValueError,
                "P must be a whole number, not 'None'",
            ),
        }
        for name, (fields, error, message) in refused.items():
            with t.subTest(name), t.assertRaisesRegex(error, message):
                t.se.fields = fields
                _ = t.se.changed

    def test_checked_title(t) -> None:
        with t.subTest('the named title'):
            ret = t.se.checked_title
            t.assertEqual(ret, 'A new title')

        with t.subTest('none, where none is named'):
            t.se.title = None
            ret = t.se.checked_title
            t.assertIsNone(ret)

        with t.subTest('a title with a line break is refused'):
            t.se.title = 'A new\ntitle'

            with t.assertRaisesRegex(ValueError, 'title must hold no line'):
                _ = t.se.checked_title

    def test_checked_description(t) -> None:
        with t.subTest('the named description, its lines read'):
            ret = t.se.checked_description
            t.assertEqual(ret, ['A new line.'])

        with t.subTest('None clears, as an empty description does'):
            t.se.description = 'None'
            ret = t.se.checked_description
            t.assertEqual(ret, [])

        with t.subTest('none, where none is named'):
            t.se.description = None
            ret = t.se.checked_description
            t.assertIsNone(ret)

        with t.subTest('a line that reads as a task is refused'):
            t.se.description = '- [ ] A task'

            with t.assertRaisesRegex(ValueError, 'reads as a task line'):
                _ = t.se.checked_description

    def test_refuse_nested(t) -> None:
        with t.subTest('a field a subtask carries'):
            t.se.fields = {'DUE': '2026-09-01', 'REPEAT': '7d'}
            t.se.refuse_nested('A subtask')

        with t.subTest('a field only the top-level task carries'):
            t.se.fields = {'P': '5'}

            with t.assertRaisesRegex(ValueError, 'P belongs to the top-level'):
                t.se.refuse_nested('A subtask')


class TaskEditTests(TestCase):
    """Contract tests for battodo.mutate.task_edit.TaskEdit."""

    def setUp(t) -> None:
        # The task with every field, and a task that carries no repeat
        # and no description.
        source = a_fielded_source(t)
        t.task = a_task(source, 'ef01ab', TODAY)
        t.bare = a_task(source, 'A task with no id', TODAY)

    def test_fields(t) -> None:
        cases = {
            'a new value is a change': (
                t.task,
                {'P': '5'},
                {'P': '5'},
            ),
            'each value the task holds is no change': (
                t.task,
                {'P': '2', 'DUE': '20260901', 'REPEAT': '7d', 'TAGS': 'a-tag'},
                {},
            ),
            'a clear of a field the task carries is a change': (
                t.task,
                {'REPEAT': 'None'},
                {'REPEAT': None},
            ),
            'a clear of a field the task does not carry is not': (
                t.bare,
                {'REPEAT': 'None'},
                {},
            ),
            'a clear of a due date and tags the task carries is a change': (
                t.task,
                {'DUE': 'None', 'TAGS': 'None'},
                {'DUE': None, 'TAGS': None},
            ),
            'a clear of a due date and tags it does not carry is not': (
                t.bare,
                {'DUE': 'None', 'TAGS': 'None'},
                {},
            ),
        }
        for name, (task, fields, expected) in cases.items():
            with t.subTest(name):
                edit = edit_of(task, fields)
                ret = edit.fields
                t.assertEqual(ret, expected)

    def test_empty(t) -> None:
        with t.subTest('an edit that names only what the task holds: empty'):
            edit = edit_of(
                t.task,
                {'P': '2', 'DUE': '20260901'},
                'A task with every field',
                'A description line, indented by hand.',
            )
            ret = edit.empty
            t.assertIs(ret, True)

        with t.subTest('an edit that clears the description: not empty'):
            edit = edit_of(t.task, description='None')
            ret = edit.empty
            t.assertIs(ret, False)

    def test_delta(t) -> None:
        held_title = 'A task with every field'
        held_description = 'A description line, indented by hand.'
        # Each case: the edit, the fields written, the delta.
        cases: dict[str, tuple[TaskEdit, dict[str, str | None], Any]] = {
            'each written field, the title, the description': (
                edit_of(
                    t.task, title='A new title', description='A new line.'
                ),
                {'P': '5', 'DUE': '2026-09-01'},
                {
                    'P': ['2', '5'],
                    'DUE': ['2026-09-01', '2026-09-01'],
                    'title': ['A task with every field', 'A new title'],
                    'description': [
                        'A description line, indented by hand.',
                        'A new line.',
                    ],
                },
            ),
            'a cleared description, against null': (
                edit_of(t.task, description=''),
                {},
                {
                    'description': [
                        'A description line, indented by hand.',
                        None,
                    ],
                },
            ),
            'nothing that the task holds': (
                edit_of(
                    t.task, title=held_title, description=held_description
                ),
                {},
                {},
            ),
            'a title that changes the task': (
                edit_of(t.task, title='A new title'),
                {},
                {'title': ['A task with every field', 'A new title']},
            ),
            'no title, where the task holds it': (
                edit_of(t.task, title=held_title),
                {},
                {},
            ),
            'no title, where it holds it, a trailing space aside': (
                edit_of(t.task, title='A task with every field '),
                {},
                {},
            ),
            'a description that changes the task': (
                edit_of(t.task, description='A new line.'),
                {},
                {
                    'description': [
                        'A description line, indented by hand.',
                        'A new line.',
                    ],
                },
            ),
            'no description, where the task holds it, as the file indents it': (
                edit_of(t.task, description=held_description),
                {},
                {},
            ),
            'no description, where it clears a task with none': (
                edit_of(t.bare, description='None'),
                {},
                {},
            ),
        }
        for name, (edit, written, expected) in cases.items():
            with t.subTest(name):
                ret = edit.delta(written)
                t.assertEqual(ret, expected)


class CompletionLinesTests(TestCase):
    """Contract tests for battodo.mutate.CompletionLines."""

    def setUp(t) -> None:
        t.source = a_source(t)
        t.stepped = a_stepped_source(t)

    def test_stamps(t) -> None:
        with t.subTest('a task that stays gains the id of its stream'):
            lines = lines_of(t.source, 'A subtask of it')
            ret = lines.stamps
            t.assertEqual(ret, {6: {'ID': lines.ids[6]}})

        cases = {
            'a recurrence: its next due date, the day as its ADDED': (
                lines_of(t.source, 'A subtask that does not'),
                {
                    9: {
                        'DUE': '2026-08-15',
                        'ADDED': '2026-08-08',
                        'ID': 'rr01ab',
                    }
                },
            ),
            'a repeating subtask: its next due date, no ADDED': (
                lines_of(t.stepped, 'rs01ab'),
                {2: {'DUE': '2026-08-15', 'ID': 'rs01ab'}},
            ),
            'a finished block: nothing, as its lines go': (
                lines_of(t.source, 'A task with no id'),
                {},
            ),
        }
        for name, (lines, expected) in cases.items():
            with t.subTest(name):
                ret = lines.stamps
                t.assertEqual(ret, expected)

    def test_recurrence_fields(t) -> None:
        cases = {
            'a top-level recurrence: its next due date, the day as ADDED': (
                lines_of(t.source, 'A subtask that does not'),
                {'DUE': '2026-08-15', 'ADDED': '2026-08-08'},
            ),
            'a repeating subtask: its next due date alone': (
                lines_of(t.stepped, 'rs01ab'),
                {'DUE': '2026-08-15'},
            ),
            'none without a recurrence': (
                lines_of(t.source, 'A subtask of it'),
                {},
            ),
        }
        for name, (lines, expected) in cases.items():
            with t.subTest(name):
                ret = lines.recurrence_fields
                t.assertEqual(ret, expected)

    def test_checked_off(t) -> None:
        cases = {
            'a task that stays': (lines_of(t.source, 'A subtask of it'), [6]),
            'the last plain step beside a repeating one': (
                lines_of(t.stepped, 'ps01ab'),
                [3],
            ),
            'none where a recurrence stays open': (
                lines_of(t.source, 'A subtask that does not'),
                [],
            ),
            'none once the block goes': (
                lines_of(t.source, 'A task with no id'),
                [],
            ),
            'none for a scratch': (
                lines_of(t.source, 'A subtask of it', scratched=True),
                [],
            ),
        }
        for name, (lines, expected) in cases.items():
            with t.subTest(name):
                ret = lines.checked_off
                t.assertEqual(ret, expected)

    def test_dropped(t) -> None:
        cases = {
            'nothing where the block stays': (
                lines_of(t.source, 'A subtask of it'),
                set(),
            ),
            'a finished block: every line of it': (
                lines_of(t.source, 'A task with no id'),
                {8},
            ),
            'a recurrence: its children, not it': (
                lines_of(t.source, 'A subtask that does not'),
                {10},
            ),
            'a repeating subtask: its children': (
                lines_of(t.stepped, 'rw01ab'),
                {5},
            ),
            'a scratch: the block of the task, its note and children': (
                lines_of(t.source, '9o71lx', scratched=True),
                {4, 5, 6, 7},
            ),
            'a scratched subtask: its line alone': (
                lines_of(t.source, 'A subtask of it', scratched=True),
                {6},
            ),
        }
        for name, (lines, expected) in cases.items():
            with t.subTest(name):
                ret = lines.dropped
                t.assertEqual(ret, expected)

    def test_root_done(t) -> None:
        cases = {
            'a top-level task with no open child': (
                lines_of(t.source, 'A task with no id'),
                True,
            ),
            'a subtask beside an open sibling': (
                lines_of(t.source, 'A subtask of it'),
                False,
            ),
        }
        for name, (lines, expected) in cases.items():
            with t.subTest(name):
                ret = lines.root_done
                t.assertEqual(ret, expected)

    def test_ids(t) -> None:
        with t.subTest('a task keeps its id'):
            lines = lines_of(t.source, 'A subtask that does not')
            ret = lines.ids
            t.assertEqual(ret[9], 'rr01ab')

        with t.subTest('a fieldless subtask takes one, drawn once'):
            lines = lines_of(
                a_no_id_parent_source(t), 'A fieldless subtask to write'
            )

            ret = lines.ids
            again = lines.ids

            t.assertEqual(list(ret), [3])
            t.assertEqual(again, ret)

    def test_rescheduled(t) -> None:
        cases = {
            'the next due date of the recurrence': (
                lines_of(t.source, 'A subtask that does not'),
                date(2026, 8, 15),
            ),
            'from the given day': (
                lines_of(t.source, 'A subtask that does not', GIVEN_DAY),
                date(2026, 8, 8),
            ),
            'a monthly repeat of a subtask': (
                lines_of(t.stepped, 'os01ab'),
                date(2026, 9, 5),
            ),
            'none without a recurrence': (
                lines_of(t.source, 'A subtask of it'),
                None,
            ),
        }
        for name, (lines, expected) in cases.items():
            with t.subTest(name):
                ret = lines.rescheduled
                t.assertEqual(ret, expected)

        with t.subTest('a repeat that does not read is refused'):
            odd = t.source / 'a-list.md'
            odd.write_text('## Open\n- [ ] An odd one [REPEAT:often]\n')
            lines = lines_of(t.source, 'An odd one')

            with t.assertRaisesRegex(RepeatError, "'often'"):
                _ = lines.rescheduled

    def test_recurrence(t) -> None:
        cases = {
            'the last task finished, where it repeats': (
                lines_of(t.source, 'A subtask that does not'),
                TodoDocument(A_LIST).tasks[2],
            ),
            'none where it does not repeat': (
                lines_of(t.source, 'A subtask of it'),
                None,
            ),
            'none for a scratch': (
                lines_of(t.source, 'rr01ab', scratched=True),
                None,
            ),
        }
        for name, (lines, expected) in cases.items():
            with t.subTest(name):
                ret = lines.recurrence
                t.assertEqual(ret, expected)

    def test_root(t) -> None:
        lines = lines_of(t.source, 'A subtask of it')
        ret = lines.root
        t.assertEqual(ret.title, 'A task')

    def test_ancestries(t) -> None:
        cases = {
            'an open sibling stops the cascade': (
                lines_of(t.source, 'A subtask of it'),
                ['A task > A subtask of it'],
            ),
            'the last open child completes its parent': (
                lines_of(t.source, 'A subtask that does not'),
                [
                    'A recurring task > A subtask that does not recur',
                    'A recurring task',
                ],
            ),
            'a repeating subtask finishes no parent': (
                lines_of(t.stepped, 'os01ab'),
                ['A chore with one open step > Its only open step'],
            ),
            'a scratch finishes nothing above it': (
                lines_of(t.source, 'A subtask that does not', scratched=True),
                ['A recurring task > A subtask that does not recur'],
            ),
        }
        for name, (lines, expected) in cases.items():
            with t.subTest(name):
                ret = [ancestry.path for ancestry in lines.ancestries]
                t.assertEqual(ret, expected)


class TaskCompletionTests(TestCase):
    """Contract tests for battodo.mutate.TaskCompletion."""

    def setUp(t) -> None:
        t.source = a_source(t)

    def test_recorded_changes(t) -> None:
        cases = {
            'a completion: the done': (
                record_of(t.source, '9o71lx'),
                {'done': [False, True]},
            ),
            'a recurrence: each field it gains, against its own': (
                record_of(t.source, 'rr01ab', RR01AB_GAINED),
                {
                    'done': [False, True],
                    'DUE': ['2026-08-05', '2026-08-15'],
                    'ADDED': [None, '2026-08-08'],
                },
            ),
            'a rescheduled subtask: the one field it gains': (
                record_of(
                    a_stepped_source(t), 'os01ab', {'DUE': '2026-09-05'}
                ),
                {
                    'done': [False, True],
                    'DUE': ['2026-08-05', '2026-09-05'],
                },
            ),
            'a scratch: the removal': (
                record_of(t.source, '9o71lx', scratched=True),
                {'removed': [False, True]},
            ),
        }
        for name, (record, expected) in cases.items():
            with t.subTest(name):
                ret = record.event
                t.assertEqual(ret.payload['delta'], expected)

    def test_event(t) -> None:
        with t.subTest('the delta, the task as it was, its path, its day'):
            record = record_of(t.source, 'rr01ab', RR01AB_GAINED)

            ret = record.event

            t.assertEqual(
                (ret.type, ret.stream), ('TaskCompleted', 'task/rr01ab')
            )
            t.assertEqual(
                ret.payload,
                {
                    'delta': {
                        'done': [False, True],
                        'DUE': ['2026-08-05', '2026-08-15'],
                        'ADDED': [None, '2026-08-08'],
                    },
                    'snapshot': {
                        'list': 'a-list',
                        'title': 'A recurring task',
                        'done': False,
                        'fields': {
                            'P': '3',
                            'DUE': '2026-08-05',
                            'REPEAT': '7d',
                            'ID': 'rr01ab',
                        },
                        'children': [
                            {
                                'title': 'A subtask that does not recur',
                                'done': False,
                                'fields': {'LOE': '1'},
                            },
                        ],
                    },
                    'ancestry': 'A recurring task',
                    'completed_on': '2026-08-08',
                },
            )

        with t.subTest('the attributes it is given'):
            record = record_of(t.source, '9o71lx', attrs={'cost': '45.00'})
            ret = record.event
            t.assertEqual(ret.payload['attrs'], {'cost': '45.00'})


def a_task(source: Path, selector: str, today: date) -> Task:
    """The task `selector` names in `source`, on the day `today`."""
    return Task(TodoSource(source), selector, today)


def a_source(t: TestCase) -> Path:
    """A source directory holding both lists, removed at the end."""
    tmp = TemporaryDirectory()
    t.addCleanup(tmp.cleanup)
    source = Path(tmp.name)
    (source / 'a-list.md').write_text(A_LIST, encoding='utf-8')
    (source / 'another-list.md').write_text(ANOTHER_LIST, encoding='utf-8')
    return source


def an_id_choice(t: TestCase) -> MagicMock:
    """The choice of each character of a new id, at random until set.

    A test sets its `side_effect` to the characters of the ids it draws.
    The patch sits below `new_task_id`, so it holds for every write.
    """
    patcher = patch(
        'battodo.journal.choice', autospec=True, side_effect=choice
    )
    t.addCleanup(patcher.stop)
    return patcher.start()


def next_id(id_choice: MagicMock, task_id: str) -> None:
    """Make `task_id` the next new id. Each id after it is random."""
    id_choice.reset_mock()
    id_choice.side_effect = chain(
        task_id, iter(partial(choice, ascii_lowercase), None)
    )


def a_closed_source(t: TestCase) -> Path:
    """A source whose journal holds CLOSED_EVENTS, beside HELD_LIST."""
    source = a_source(t)
    held = source / 'a-held-list.md'
    held.write_text(HELD_LIST, encoding='utf-8')
    journal_events(source, *CLOSED_EVENTS)
    return source


def journal_events(source: Path, *events: tuple[str, str, Any]) -> None:
    """Append each of `events`, a type, a stream and a payload, in order."""
    journal = Journal(source)
    for event_type, stream_id, payload in events:
        journal.append(
            event_type,
            stream_id,
            payload,
            actor='agent',
            source_file='a-list.md',
        )


def a_step_close(step_id: str) -> tuple[str, str, Any]:
    """The close of 'A closed step', a subtask whose id is `step_id`."""
    snapshot = {
        'title': 'A closed step',
        'done': False,
        'fields': {'ID': step_id},
        'list': 'a-list',
    }
    payload = {
        'delta': {'done': [False, True]},
        'snapshot': snapshot,
        'ancestry': 'A chore > A closed step',
    }
    return 'TaskCompleted', f'task/{step_id}', payload


def a_task_close(
    task_id: str, title: str, fields: dict[str, str]
) -> tuple[str, str, Any]:
    """The close of a top-level task of `a-list`, on the stream `task_id`."""
    snapshot = {
        'title': title,
        'done': False,
        'fields': fields,
        'list': 'a-list',
    }
    payload = {
        'delta': {'done': [False, True]},
        'snapshot': snapshot,
        'ancestry': title,
    }
    return 'TaskCompleted', f'task/{task_id}', payload


def a_parent_close(
    task_id: str, title: str, step: dict[str, Any], list_name: str = 'a-list'
) -> tuple[str, str, Any]:
    """The close of a task of `list_name` whose record holds `step`."""
    event_type, stream_id, payload = a_task_close(
        task_id, title, {'P': '1', 'ID': task_id}
    )
    snapshot = {**payload['snapshot'], 'children': [step], 'list': list_name}
    return event_type, stream_id, {**payload, 'snapshot': snapshot}


def an_opening(close: tuple[str, str, Any]) -> tuple[str, str, Any]:
    """The event that opens the task of `close` again."""
    _, stream_id, payload = close
    return (
        'TaskUpdated',
        stream_id,
        {**payload, 'delta': {'done': [True, False]}},
    )


def reopen_of(
    source: Path,
    selector: str,
    fields: dict[str, str] | None = None,
    **named: Any,
) -> Reopen:
    """A reopen of the closed task `selector` names in `source`."""
    return Reopen(a_task(source, selector, TODAY), TZ, fields or {}, **named)


def restoration_of(
    source: Path, selector: str, list_name: str | None = None
) -> Restoration:
    """The closed task `selector` names in `source`, in its list."""
    return Restoration(a_task(source, selector, TODAY), TZ, list_name)


def edit_of(
    task: Task,
    fields: dict[str, str] | None = None,
    title: str | None = None,
    description: str | None = None,
) -> TaskEdit:
    """The edit of `task` that names these values, and no list."""
    supplied = SuppliedEdit(
        fields or {}, title, description, TODAY, list_name=None
    )
    return TaskEdit(supplied, task)


def a_no_id_parent_source(t: TestCase) -> Path:
    """A source directory holding both lists and the no-id parent list."""
    source = a_source(t)
    parent = source / 'a-no-id-parent-list.md'
    parent.write_text(NO_ID_PARENT_LIST, encoding='utf-8')
    return source


def a_stepped_source(t: TestCase) -> Path:
    """A source directory holding both lists and the stepped list."""
    source = a_source(t)
    stepped = source / 'a-stepped-list.md'
    stepped.write_text(STEPPED_LIST, encoding='utf-8')
    return source


def a_fielded_source(t: TestCase) -> Path:
    """A source directory holding both lists and the fielded list."""
    source = a_source(t)
    fielded = source / 'a-fielded-list.md'
    fielded.write_text(FIELDED_LIST, encoding='utf-8')
    return source


def lines_of(
    source: Path,
    selector: str,
    day: date = TODAY,
    scratched: bool = False,
) -> CompletionLines:
    """The lines a close of the task `selector` names edits, on `day`."""
    ancestry = a_task(source, selector, day).ancestry
    return CompletionLines(ancestry, day, scratched)


def record_of(
    source: Path,
    task_id: str,
    recurrence_fields: dict[str, str] | None = None,
    attrs: dict[str, str] | None = None,
    scratched: bool = False,
) -> TaskCompletion:
    """The record of a close of the task `task_id` names, on TODAY."""
    ancestry = Ancestry(a_task(source, task_id, TODAY).ancestry)
    gained = recurrence_fields or {}
    return TaskCompletion(
        ancestry, task_id, gained, TODAY, 'a-list', attrs, scratched
    )


def with_line(text: str, index: int, line: str) -> str:
    """`text` with `line` inserted at `index`."""
    lines = text.split('\n')
    lines.insert(index, line)
    return '\n'.join(lines)


def with_lines(text: str, index: int, lines: list[str]) -> str:
    """`text` with `lines` inserted in order from `index`."""
    found = text.split('\n')
    found[index:index] = lines
    return '\n'.join(found)


def described_addition(source: Path, description: str) -> Addition:
    """A new task in `a-list` that carries `description`."""
    return Addition(
        TodoSource(source),
        'a-list',
        'A new task',
        {},
        TODAY,
        description=description,
    )


def described_update(source: Path, selector: str, description: str) -> Update:
    """An update that names only a description."""
    return Update(a_task(source, selector, TODAY), {}, description=description)


def id_on(line: str) -> str:
    """The `[ID:]` value a write stamped on `line`."""
    return line.split('[ID:')[1].removesuffix(']')


def subtask(
    source: Path,
    parent: str,
    *,
    list_name: str = 'a-list',
    fields: dict[str, str] | None = None,
    title: str = 'A new subtask',
    description: str | None = None,
) -> SubtaskAddition:
    """A new subtask under the task `parent` names."""
    return SubtaskAddition(
        a_task(source, parent, TODAY),
        list_name,
        title,
        fields or {},
        description=description,
    )


def without(text: str, *indices: int) -> str:
    """`text` without the lines at `indices`."""
    return '\n'.join(
        line
        for index, line in enumerate(text.split('\n'))
            if index not in indices
    )  # fmt: skip


def completion_of(
    source: Path,
    selector: str,
    attrs: dict[str, str] | None = None,
) -> Completion:
    """The completion of the task `selector` names."""
    return Completion(a_task(source, selector, TODAY), attrs=attrs)


def scratch_of(
    source: Path,
    selector: str,
    attrs: dict[str, str] | None = None,
) -> Completion:
    """The scratch of the task `selector` names."""
    task = a_task(source, selector, TODAY)
    return Completion(task, attrs=attrs, scratched=True)


def annotation_of(source: Path, selector: str) -> Annotation:
    """A note on the task `selector` names."""
    return Annotation(a_task(source, selector, TODAY), A_NOTE)


def under_an_empty_id(source: Path) -> SubtaskAddition:
    """A new subtask under a parent whose `[ID:]` holds nothing."""
    list_file = source / 'an-empty-id-list.md'
    list_file.write_text(EMPTY_ID_LIST, encoding='utf-8')
    return subtask(
        source,
        'A task with an empty id',
        list_name='an-empty-id-list',
    )


def journaled(source: Path) -> list[tuple[str, str]]:
    """The type and stream of each event the journal of `source` holds."""
    return [
        (event['type'], event['stream_id']) for event in Journal(source).events
    ]


def as_journaled(events: list[Event]) -> list[tuple[str, str]]:
    """The type and stream of each of `events`."""
    return [(event.type, event.stream) for event in events]
