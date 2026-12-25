"""CLI tests for a command that names a closed task by its id.

The title of an open task can quote the id of a closed one, as the title
of a follow-up does. A read and an `update` then reach the open task.
"""

from pathlib import Path
from unittest import TestCase

from tests.environment import SOURCE_VAR
from tests.sources import held, source_dir, temporary_source, write

from .cli_runner import run_cli

A_TASK = '- [ ] A task [P:1] [ID:ta01ab]'
A_FOLLOW_UP = '- [ ] A follow-up of ta01ab [P:2] [ID:fu01ab]'
REFUSAL = "no open task has the id 'ta01ab'\n"
WRITES = {
    'done': ('done',),
    'done --scratch': ('done', '--scratch'),
    'note': ('note', 'A note'),
    'add': ('add', 'A step'),
}


class ClosedIdTests(TestCase):
    """CLI tests for the commands of `task` on the id of a closed task."""

    def run_on(t, source: Path, *args: str) -> tuple[str, str, int]:
        """Run a command on the task `ta01ab` of `source`."""
        return run_cli(['task', 'ta01ab', *args], {SOURCE_VAR: str(source)})

    def closed(t, *items: str) -> Path:
        """A source whose list held `items`, with the task `ta01ab` closed."""
        source = source_dir(t)
        write(source, 'a-list', *items)
        _, err, code = t.run_on(source, 'done')
        t.assertEqual((err, code), ('', 0))
        return source

    def test_writes(t) -> None:
        """Each write but `update` refuses, and leaves each file as it was."""
        cases = {
            'quoted by an open title': (A_TASK, A_FOLLOW_UP),
            'quoted by no title': (A_TASK,),
            'a subtask that its list keeps': (
                '- [ ] A parent [ID:pa01ab]',
                '  - [ ] A step [ID:ta01ab]',
                '  - [ ] A step after ta01ab [ID:st02ab]',
            ),
        }
        for case, items in cases.items():
            for name, args in WRITES.items():
                with t.subTest(case, command=name):
                    source = t.closed(*items)
                    before = held(source)

                    ret = t.run_on(source, *args)

                    t.assertEqual(ret, ('', REFUSAL, 1))
                    t.assertEqual(held(source), before)

    def test_line_checked_off_by_hand(t) -> None:
        """The journal does not know the close of such a line."""
        for name, args in WRITES.items():
            with t.subTest(command=name), temporary_source() as source:
                write(
                    source, 'a-list', '- [x] A task [ID:ta01ab]', A_FOLLOW_UP
                )
                before = held(source)

                ret = t.run_on(source, *args)

                t.assertEqual(ret, ('', REFUSAL, 1))
                t.assertEqual(held(source), before)

    def test_subtask_left_open(t) -> None:
        """The journal holds no close of a subtask that its parent left open."""
        for name, args in WRITES.items():
            with t.subTest(command=name), temporary_source() as source:
                write(
                    source,
                    'a-list',
                    '- [ ] A parent [ID:pa01ab]',
                    '  - [ ] A step [ID:ta01ab]',
                    A_FOLLOW_UP,
                )
                noted = t.run_on(source, 'note', 'A note')
                closed = run_cli(
                    ['task', 'pa01ab', 'done'], {SOURCE_VAR: str(source)}
                )
                t.assertEqual((noted[1:], closed[1:]), (('', 0), ('', 0)))
                before = held(source)

                ret = t.run_on(source, *args)

                t.assertEqual(ret, ('', REFUSAL, 1))
                t.assertEqual(held(source), before)

    def test_update(t) -> None:
        with t.subTest('reopens the task where no open title quotes the id'):
            source = t.closed(A_TASK)

            ret = t.run_on(source, 'update')

            path = source / 'a-list.md'
            t.assertEqual(ret, (f'{A_TASK}\n{path}\n', '', 0))

        with t.subTest('changes the open task whose title quotes the id'):
            source = t.closed(A_TASK, A_FOLLOW_UP)

            ret = t.run_on(source, 'update', '-p', '3')

            line = '- [ ] A follow-up of ta01ab [P:3] [ID:fu01ab]'
            path = source / 'a-list.md'
            t.assertEqual(ret, (f'{line}\n{path}\n', '', 0))

    def test_show(t) -> None:
        """A read keeps the fallback to a part of a title."""
        source = t.closed(A_TASK, A_FOLLOW_UP)

        out, err, code = t.run_on(source, 'show')

        t.assertIn('A follow-up of ta01ab', out)
        t.assertEqual((err, code), ('', 0))
