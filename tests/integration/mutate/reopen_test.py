"""Contract tests for Reopen, against real files."""

from typing import Any
from unittest import TestCase

from battodo.journal import Journal
from battodo.lists import ListError
from tests.integration.lists_test import source_dir
from tests.integration.lists_test import write as write_list

from .events import (
    FINISHED_SNAPSHOT,
    HELD_LIST,
    a_closed_source,
    a_parent_close,
    a_step_close,
    as_journaled,
    journal_events,
    journaled,
)
from .samples import (
    A_LIST,
    A_TASK,
    ANOTHER_LIST,
    an_id_choice,
    id_on,
    reopen_of,
    with_lines,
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


# The finished task as a reopen restores it: closed, each child closed.
FINISHED_BLOCK = [
    '- [x] A finished task [P:2] [ADDED:2026-07-01] [ID:ft01ab]',
    '      Its note.',
    '  - [x] Its subtask [LOE:1] [ID:fs02cd]',
    '  - [x] Its fieldless subtask',
]
# Where a block restored to `a-list` goes: after its last open entry.
RESTORED_INDEX = 13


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


def an_opening(close: tuple[str, str, Any]) -> tuple[str, str, Any]:
    """The event that opens the task of `close` again."""
    _, stream_id, payload = close
    return (
        'TaskUpdated',
        stream_id,
        {**payload, 'delta': {'done': [True, False]}},
    )
