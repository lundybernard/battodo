"""Behavioral tests for a reopen that requires the exact id, on real files."""

from pathlib import Path
from typing import Any
from unittest import TestCase

from battodo.journal import Journal
from battodo.lib import complete_item, update_item
from battodo.refusal import RefusalError
from tests.environment import NOW, configured
from tests.sources import held, source_dir, write

A_TASK = '- [ ] A task [P:1] [ID:ta01ab]'
STEP = '  - [ ] A step [ID:st01ab]'
TICKED_BY_HAND = STEP.replace('[ ]', '[x]')
A_COPY = '- [ ] Another task [P:2] [ID:st01ab]'
ANOTHER_TASK = '- [ ] Another task [P:2] [ID:ta02ab]'
GROUP = '  - [ ] A group [ID:gr01ab]'
A_FOLLOW_UP = '- [ ] A follow-up of st01ab [P:2] [ID:fu01ab]'
ANOTHER_STEP = '  - [ ] Another step [ID:st02ab]'


class ExactIdReopenTests(TestCase):
    """Behavioral tests for battodo.lib.update_item with `exact_id`."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        t.conf: Any = configured({'source_dir': str(t.source)})

    def close(t, *lines: str, task_id: str = 'st01ab') -> Path:
        """The path of a list, after the close of one of its tasks."""
        path = write(t.source, 'a-list', *lines)
        complete_item(t.conf, NOW, front_end='cli', selector=task_id)
        return path

    def refusal(t, selector: str, **values: Any) -> RefusalError:
        """The refusal of a reopen, which leaves each file as it was."""
        before = held(t.source)

        with t.assertRaises(RefusalError) as caught:
            update_item(
                t.conf,
                NOW,
                front_end='cli',
                selector=selector,
                exact_id=True,
                **values,
            )

        t.assertEqual(held(t.source), before)
        return caught.exception

    def test_quoted_id(t) -> None:
        """An open task whose title quotes the closed id does not count."""
        path = t.close(A_FOLLOW_UP, A_TASK, STEP, ANOTHER_STEP)

        ret = update_item(
            t.conf, NOW, front_end='cli', selector='st01ab', exact_id=True
        )

        t.assertEqual(ret.entries, (STEP,))
        t.assertEqual(
            path.read_text(encoding='utf-8'),
            f'# a-list\n\n## Open\n\n{A_FOLLOW_UP}\n{A_TASK}\n{STEP}\n'
            f'{ANOTHER_STEP}\n',
        )

    def test_quoted_id_of_no_task(t) -> None:
        """A closed task whose title quotes the id stays closed."""
        t.close(A_FOLLOW_UP, A_TASK, task_id='fu01ab')

        ret = t.refusal('st01ab')

        t.assertEqual(
            str(ret), "no closed task in the journal has the id 'st01ab'"
        )
        t.assertEqual(ret.field, 'selector')

    def test_parked_twin(t) -> None:
        """The line of a parked list counts, also with the subtasks."""
        twin = (ANOTHER_TASK, TICKED_BY_HAND)
        write(t.source, 'parked-list', *twin, parked=True)
        t.close(A_TASK, STEP, ANOTHER_STEP)

        ret = t.refusal('st01ab', with_subtasks=True)

        t.assertEqual(
            str(ret),
            "more than one closed line holds the id 'st01ab': give one of "
            'them another id',
        )

    def test_repeated_id(t) -> None:
        """No closed line opens in place of another one with its id."""
        ticked_group = GROUP.replace('[ ]', '[x]')
        ticked_task = ANOTHER_TASK.replace('[ ]', '[x]')
        for label, lines, another_list, task_id in (
            (
                'two ticked lines in one list',
                (A_TASK, STEP, ANOTHER_STEP, ANOTHER_TASK, TICKED_BY_HAND),
                (),
                'st01ab',
            ),
            (
                'two ticked lines in two lists',
                (A_TASK, STEP, ANOTHER_STEP),
                (ANOTHER_TASK, TICKED_BY_HAND),
                'st01ab',
            ),
            (
                'a ticked line below a ticked top-level task',
                (ticked_task, TICKED_BY_HAND, A_TASK, STEP, ANOTHER_STEP),
                (),
                'st01ab',
            ),
            (
                'a closed top-level task and a ticked line',
                (A_TASK, TICKED_BY_HAND, A_COPY),
                (),
                'st01ab',
            ),
            (
                'the id of the ticked task above',
                (A_TASK, ticked_group, f'  {STEP}', ANOTHER_STEP),
                (ANOTHER_TASK, ticked_group),
                'gr01ab',
            ),
        ):
            with t.subTest(label):
                t.source = source_dir(t)
                t.conf = configured({'source_dir': str(t.source)})
                write(t.source, 'another-list', *another_list)
                t.close(*lines)

                ret = t.refusal('st01ab')

                t.assertEqual(
                    str(ret),
                    f'more than one closed line holds the id {task_id!r}: '
                    'give one of them another id',
                )
                t.assertEqual(ret.field, 'selector')

    def test_recorded_line(t) -> None:
        """The line in the record of a closed task counts too."""
        ticked_task = ANOTHER_TASK.replace('[ ]', '[x]')
        ticked_copy = A_TASK.replace('[ ]', '[x]')
        for label, lines, closing in (
            (
                'a ticked line below a ticked task',
                (ticked_task, TICKED_BY_HAND),
                (),
            ),
            (
                'a ticked copy of the whole task',
                (ticked_copy, TICKED_BY_HAND),
                (),
            ),
            (
                'a ticked line below an open task',
                (ANOTHER_TASK, TICKED_BY_HAND),
                (),
            ),
            (
                'a line in the record of another task',
                (ANOTHER_TASK, TICKED_BY_HAND),
                ('ta02ab',),
            ),
            ('a closed top-level task with the id', (A_COPY,), ('st01ab',)),
        ):
            with t.subTest(label):
                t.source = source_dir(t)
                t.conf = configured({'source_dir': str(t.source)})
                t.close(A_TASK, STEP, ANOTHER_STEP)
                write(t.source, 'another-list', *lines)
                for task_id in ('ta01ab', *closing):
                    complete_item(
                        t.conf, NOW, front_end='cli', selector=task_id
                    )

                ret = t.refusal('st01ab')

                t.assertEqual(
                    str(ret),
                    "more than one closed line holds the id 'st01ab': give "
                    'one of them another id',
                )

    def test_record_of_its_parent(t) -> None:
        """A step opens from the record of its own closed parent."""
        path = t.close(A_TASK, STEP, ANOTHER_STEP)
        complete_item(t.conf, NOW, front_end='cli', selector='ta01ab')

        ret = update_item(
            t.conf, NOW, front_end='cli', selector='st01ab', exact_id=True
        )

        t.assertEqual(ret.entries, (STEP,))
        t.assertEqual(
            path.read_text(encoding='utf-8'),
            f'# a-list\n\n## Open\n{A_TASK}\n{STEP}\n'
            f'{ANOTHER_STEP.replace("[ ]", "[x]")}\n',
        )

    def test_task_typed_back(t) -> None:
        """A step opens below its closed parent that someone typed as open."""
        t.close(A_TASK, STEP, ANOTHER_STEP)
        complete_item(t.conf, NOW, front_end='cli', selector='ta01ab')
        path = write(t.source, 'a-list', A_TASK, TICKED_BY_HAND)

        ret = update_item(
            t.conf, NOW, front_end='cli', selector='st01ab', exact_id=True
        )

        t.assertEqual(ret.entries, (STEP,))
        t.assertEqual(
            path.read_text(encoding='utf-8'),
            f'# a-list\n\n## Open\n\n{A_TASK}\n{STEP}\n',
        )

    def test_repeating_parent(t) -> None:
        """The next occurrence of the parent does not hold the ticked line."""
        t.close(f'{A_TASK} [DUE:2026-08-05] [REPEAT:7d]', STEP, ANOTHER_STEP)
        complete_item(t.conf, NOW, front_end='cli', selector='ta01ab')

        ret = t.refusal('st01ab')

        t.assertEqual(
            str(ret),
            "'A step' is a subtask of 'A task', and no list and no record of "
            'a closed task holds its line',
        )

    def test_part_of_a_title(t) -> None:
        t.close(A_TASK, STEP, ANOTHER_STEP)

        ret = t.refusal('A step')

        t.assertEqual(
            str(ret), "no closed task in the journal has the id 'A step'"
        )

    def test_day(t) -> None:
        """A day goes into the record, and the id must still be exact."""
        path = t.close(A_FOLLOW_UP, A_TASK, STEP, ANOTHER_STEP)

        with t.subTest('a part of a title'):
            ret = t.refusal('A step', date='2026-08-01')

            t.assertEqual(
                str(ret), "no closed task in the journal has the id 'A step'"
            )
            t.assertEqual(ret.field, 'selector')

        with t.subTest('the id, which an open title quotes'):
            receipt = update_item(
                t.conf,
                NOW,
                front_end='cli',
                selector='st01ab',
                date='2026-08-01',
                exact_id=True,
            )

            *_, event = Journal(t.source).events
            t.assertEqual(receipt.entries, (STEP,))
            t.assertEqual(
                (event['stream_id'], event['payload']['date']),
                ('task/st01ab', '2026-08-01'),
            )
            t.assertEqual(
                path.read_text(encoding='utf-8'),
                f'# a-list\n\n## Open\n\n{A_FOLLOW_UP}\n{A_TASK}\n{STEP}\n'
                f'{ANOTHER_STEP}\n',
            )

    def test_open_task(t) -> None:
        """The open task with the id changes, and no title that quotes it."""
        write(t.source, 'a-list', A_FOLLOW_UP, A_TASK, STEP)

        ret = update_item(
            t.conf,
            NOW,
            front_end='cli',
            selector='st01ab',
            title='A new title',
            exact_id=True,
        )

        t.assertEqual(ret.entries, ('  - [ ] A new title [ID:st01ab]',))
