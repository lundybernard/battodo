"""Behavioral tests for a reopen, on real files."""

from typing import Any
from unittest import TestCase

from battodo.journal import Journal
from battodo.lib import update_item
from tests.environment import configured
from tests.events import (
    FINISHED_BLOCK,
    HELD_LIST,
    RESTORED_INDEX,
    a_closed_source,
    a_step_close,
    journal_events,
    journaled,
)
from tests.import_script import files
from tests.samples import (
    A_LIST,
    ANOTHER_LIST,
    STEPS_BELOW,
    TODAY_MORNING,
    an_id_choice,
    id_on,
    with_lines,
)
from tests.sources import source_dir
from tests.sources import write as write_list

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


class ReopenTests(TestCase):
    """Behavioral tests for battodo.lib.update_item, on a closed task."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_closed_source(t)
        t.conf: Any = configured({'source_dir': str(t.source)})

    def test_written_list(t) -> None:
        """A reopen writes the list it opens the task in, and no other."""
        task, note, step, last_step = FINISHED_BLOCK
        task_open = task.replace('[x]', '[ ]')
        step_open = step.replace('[x]', '[ ]')
        # Each case: the inputs, the list written, its text.
        cases: dict[str, tuple[dict[str, Any], str, str]] = {
            'a reopen that names nothing reopens the task unchanged': (
                {'selector': 'A finished task'},
                'a-list',
                with_lines(
                    A_LIST, RESTORED_INDEX, [task_open, note, step, last_step]
                ),
            ),
            'a description replaces the recorded one': (
                {'selector': 'ft01ab', 'description': 'A new note.'},
                'a-list',
                with_lines(
                    A_LIST,
                    RESTORED_INDEX,
                    [task_open, '      A new note.', step, last_step],
                ),
            ),
            'an effort, on a task that closed with none': (
                {'selector': 'ft01ab', 'loe': '3'},
                'a-list',
                with_lines(
                    A_LIST,
                    RESTORED_INDEX,
                    [f'{task_open} [LOE:3]', note, step, last_step],
                ),
            ),
            'a scratched task, to the list a reopen names': (
                {'selector': 'sc01ab', 'list_name': 'another-list'},
                'another-list',
                ANOTHER_LIST + '- [ ] A scratched task [P:1] [ID:sc01ab]\n',
            ),
            'a subtask whose line a list holds, each closed task above': (
                {'selector': 'db03ef'},
                'a-held-list',
                HELD_LIST.replace('[x]', '[ ]'),
            ),
            'a subtask with the closed subtask below it': (
                {'selector': 'ds02cd', 'with_subtasks': True},
                'a-held-list',
                HELD_LIST.replace('[x]', '[ ]'),
            ),
            'a subtask in the record of its top-level task': (
                {'selector': 'fs02cd'},
                'a-list',
                with_lines(
                    A_LIST,
                    RESTORED_INDEX,
                    [task_open, note, step_open, last_step],
                ),
            ),
            'a task with subtasks, to the list a reopen names': (
                {'selector': 'ft01ab', 'list_name': 'another-list'},
                'another-list',
                with_lines(
                    ANOTHER_LIST, 3, [task_open, note, step, last_step]
                ),
            ),
        }
        for name, (inputs, list_name, text) in cases.items():
            with t.subTest(name):
                source = a_closed_source(t)
                conf: Any = configured({'source_dir': str(source)})
                before = files(source)

                update_item(conf, TODAY_MORNING, front_end='cli', **inputs)

                t.assertEqual(files(source), {**before, list_name: text})

    def test_answer(t) -> None:
        """A reopen answers with the written line and the list it is in."""
        # Each case: the inputs, the line, the list file.
        cases: dict[str, tuple[dict[str, Any], str, str]] = {
            'the list a reopen names': (
                {'selector': 'sc01ab', 'list_name': 'another-list'},
                '- [ ] A scratched task [P:1] [ID:sc01ab]',
                'another-list.md',
            ),
            'the list that holds the line of a subtask': (
                {'selector': 'db03ef'},
                '    - [ ] A closed step below it [LOE:1] [ID:db03ef]',
                'a-held-list.md',
            ),
            'the list the record of its top-level task names': (
                {'selector': 'fs02cd'},
                '  - [ ] Its subtask [LOE:1] [ID:fs02cd]',
                'a-list.md',
            ),
        }
        for name, (inputs, line, list_file) in cases.items():
            with t.subTest(name):
                source = a_closed_source(t)
                conf: Any = configured({'source_dir': str(source)})

                ret = update_item(
                    conf, TODAY_MORNING, front_end='cli', **inputs
                )

                t.assertEqual(
                    (ret.entries, ret.path), ((line,), source / list_file)
                )

    def test_new_ids(t) -> None:
        """A reopen with its subtasks gives an id to each step with none."""
        with t.subTest('a top-level task with its subtasks, each open'):
            source = a_closed_source(t)
            conf: Any = configured({'source_dir': str(source)})
            before = files(source)

            update_item(
                conf,
                TODAY_MORNING,
                front_end='cli',
                selector='ft01ab',
                with_subtasks=True,
            )

            *_, fieldless = Journal(source).events
            _, task_id = fieldless['payload']['delta']['ID']
            opened = [line.replace('[x]', '[ ]') for line in FINISHED_BLOCK]
            # The subtask with no field is the last line of the block.
            opened[-1] += f' [ID:{task_id}]'
            text = with_lines(A_LIST, RESTORED_INDEX, opened)
            t.assertEqual(files(source), {**before, 'a-list': text})

        id_choice = an_id_choice(t)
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
                id_choice.reset_mock()
                id_choice.side_effect = drawn
                source = source_dir(t)
                write_list(source, 'a-list', *tasks)
                journal_events(source, close)
                conf = configured({'source_dir': str(source)})

                update_item(
                    conf,
                    TODAY_MORNING,
                    front_end='cli',
                    selector=selector,
                    with_subtasks=True,
                )

                t.assertEqual(files(source), {'a-list': text})
                t.assertEqual(journaled(source), log)

    def test_steps_below_a_description(t) -> None:
        """A new description moves the steps below it, and each one opens.

        Each new id and each open box stands on the line of its own step.
        """
        # A new draw on each read runs past the spare ids: `StopIteration`.
        id_choice = an_id_choice(t)
        id_choice.side_effect = 'fi01abde01abun01abla01ab' + 'nw01ab' * 4
        source = source_dir(t)
        write_list(source, 'a-list', *STEPS_BELOW)
        journal_events(source, a_step_close('cs01ab'))
        conf: Any = configured({'source_dir': str(source)})

        update_item(
            conf,
            TODAY_MORNING,
            front_end='cli',
            selector='cs01ab',
            description='A first line.\nA second line.',
            with_subtasks=True,
        )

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
        t.assertEqual(files(source), {'a-list': text})
        _, *opened = Journal(source).events
        streams = [event['stream_id'] for event in opened]
        in_order = [
            'task/cs01ab',
            'task/fi01ab',
            'task/de01ab',
            'task/un01ab',
            'task/la01ab',
        ]
        t.assertEqual(streams, in_order)

    def test_recorded_openings(t) -> None:
        """A reopen records each task that it opens, outermost first."""
        opening = {'done': [True, False]}

        with t.subTest(
            'each closed task above a subtask opens, outermost first'
        ):
            source = a_closed_source(t)
            conf: Any = configured({'source_dir': str(source)})
            before = Journal(source).events

            update_item(
                conf,
                TODAY_MORNING,
                front_end='cli',
                selector='db03ef',
                attrs='a_number=4.50',
            )

            above, named = Journal(source).events[len(before) :]
            t.assertEqual(
                (above['stream_id'], above['payload']['delta']),
                ('task/ds02cd', opening),
            )
            t.assertEqual(
                above['payload']['ancestry'],
                'A task with a closed step > A closed step',
            )
            t.assertEqual(named['stream_id'], 'task/db03ef')
            t.assertEqual(named['payload']['attrs'], {'a_number': '4.50'})
            t.assertEqual(named['payload']['snapshot']['list'], 'a-held-list')

        with t.subTest('with its subtasks, each opens on its own stream'):
            source = a_closed_source(t)
            conf = configured({'source_dir': str(source)})
            before = Journal(source).events

            update_item(
                conf,
                TODAY_MORNING,
                front_end='cli',
                selector='ft01ab',
                with_subtasks=True,
            )

            top, below, fieldless = Journal(source).events[len(before) :]
            lines = files(source)['a-list'].split('\n')
            # The subtask with no field is the last line of the block.
            task_id = id_on(lines[RESTORED_INDEX + 3])
            t.assertEqual(
                [top['stream_id'], below['stream_id'], fieldless['stream_id']],
                ['task/ft01ab', 'task/fs02cd', f'task/{task_id}'],
            )
            t.assertEqual(below['payload']['delta'], opening)
            t.assertEqual(
                fieldless['payload']['delta'],
                {'ID': [None, task_id], **opening},
            )
            t.assertEqual(
                below['payload']['ancestry'], 'A finished task > Its subtask'
            )

        with t.subTest('a subtask in a record opens its top-level task'):
            source = a_closed_source(t)
            conf = configured({'source_dir': str(source)})
            before = Journal(source).events

            update_item(
                conf, TODAY_MORNING, front_end='cli', selector='fs02cd'
            )

            top, named = Journal(source).events[len(before) :]
            t.assertEqual(
                [top['stream_id'], named['stream_id']],
                ['task/ft01ab', 'task/fs02cd'],
            )
            t.assertEqual(named['payload']['delta'], opening)

    def test_recorded_changes(t) -> None:
        """The event of a reopen records only what changed."""
        with t.subTest('the list of the task itself is no change'):
            before = Journal(t.source).events

            update_item(
                t.conf,
                TODAY_MORNING,
                front_end='cli',
                selector='sc01ab',
                list_name='a-list',
            )

            (event,) = Journal(t.source).events[len(before) :]
            delta = list(event['payload']['delta'].items())
            t.assertEqual(delta, [('done', [True, False])])

        with t.subTest('a value it holds is no change, and it still opens'):
            source = a_closed_source(t)
            conf: Any = configured({'source_dir': str(source)})
            before = Journal(source).events

            update_item(
                conf,
                TODAY_MORNING,
                front_end='cli',
                selector='ce01ab',
                title='A closed task with every field',
                priority='2',
                due='20260901',
                repeat='7d',
                tags='a-tag',
                description='Its description.',
            )

            (event,) = Journal(source).events[len(before) :]
            t.assertEqual(event['payload']['delta'], {'done': [True, False]})
