"""Contract tests for Completion, against real files."""

from unittest import TestCase

from battodo.journal import Journal
from battodo.mutate import Completion
from tests.events import as_journaled, journaled
from tests.samples import (
    A_CHILD,
    A_LIST,
    AUTHOR,
    GIVEN_DAY,
    STEPPED_LIST,
    TWO_ID_TASKS,
    a_no_id_parent_source,
    a_source,
    a_stepped_source,
    a_task,
    an_id_choice,
    completion_of,
    next_id,
    scratch_of,
    without,
)
from tests.sources import source_dir
from tests.sources import write as write_list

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
# Nested steps with no id. The titles name the role each line plays.
NO_ID_STEPS = (
    '- [ ] A chore [P:1] [ID:oc03ab]',
    '  - [ ] An outer step',
    '    - [ ] An inner step',
    '      - [x] A closed step below it',
    '  - [ ] A step that stays open [ID:so03ab]',
)


class CompletionTests(TestCase):
    """Contract tests for battodo.mutate.Completion."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_source(t)
        t.id_choice = an_id_choice(t)

    def test_write(t) -> None:
        with t.subTest('the list, the log and the journal hold its values'):
            completion = completion_of(t.source, 'A subtask that does not')

            completion.write(AUTHOR)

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

            Completion(task).write(AUTHOR)

            appended = Journal(source).events
            days = [event['payload']['completed_on'] for event in appended]
            t.assertEqual(days, ['2026-08-01', '2026-08-01'])

        with t.subTest('a fieldless subtask journals its own stamp first'):
            next_id(t.id_choice, 'fs01ab')
            completion = completion_of(
                a_no_id_parent_source(t), 'A fieldless subtask to write'
            )

            completion.write(AUTHOR)

            t.assertEqual(
                journaled(completion.source),
                [
                    ('TaskUpdated', 'task/fs01ab'),
                    ('TaskCompleted', 'task/fs01ab'),
                ],
            )

        with t.subTest('a scratch: the list, the log and the journal'):
            source = a_source(t)
            scratched = scratch_of(source, 'ta01ab')

            scratched.write(AUTHOR)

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

            scratched.write(AUTHOR)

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

                completion.write(AUTHOR)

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
            scratched = scratch_of(a_source(t), 'ta01ab')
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
