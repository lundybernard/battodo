"""Behavioral tests for a reopen from a list or a record, on real files."""

from typing import Any
from unittest import TestCase

from battodo.journal import Journal
from battodo.lib import update_item
from tests.environment import configured
from tests.events import (
    a_parent_close,
    a_step_close,
    journal_events,
)
from tests.import_script import files
from tests.samples import (
    A_TASK,
    FIRST_CHORE,
    LAST_CHORE,
    TODAY_MORNING,
)
from tests.sources import source_dir
from tests.sources import write as write_list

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


class ReopenRecordTests(TestCase):
    """Behavioral tests for battodo.lib.update_item, on a closed task.

    The call finds the task in a list, or in the record of a closed task.
    """

    maxDiff = None

    def test_held_line(t) -> None:
        """A subtask opens in the first list that holds its closed line."""
        with t.subTest('a closed line in both lists: the first list'):
            source = source_dir(t)
            step = '  - [x] A closed step [ID:cs01ab]'
            write_list(source, 'a-list', FIRST_CHORE, step)
            write_list(source, 'another-list', LAST_CHORE, step)
            journal_events(source, a_step_close('cs01ab'))
            conf: Any = configured({'source_dir': str(source)})
            before = files(source)

            update_item(
                conf, TODAY_MORNING, front_end='cli', selector='cs01ab'
            )

            text = (
                '# a-list\n\n## Open\n\n'
                '- [ ] A first chore [P:1] [ID:fc01ab]\n'
                '  - [ ] A closed step [ID:cs01ab]\n'
            )
            after = {**before, 'a-list': text}
            t.assertEqual(files(source), after)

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
                conf: Any = configured({'source_dir': str(source)})
                before = files(source)

                update_item(
                    conf, TODAY_MORNING, front_end='cli', selector='cs01ab'
                )

                text = (
                    '# another-list\n\n## Open\n\n'
                    '- [ ] A first chore [P:1] [ID:fc01ab]\n'
                    '- [ ] A last chore [P:1] [ID:lc01ab]\n'
                    '  - [ ] A closed step [ID:cs01ab]\n'
                )
                after = {**before, 'another-list': text}
                opened = [
                    (event['type'], event['stream_id'], event['payload'])
                    for event in Journal(source).events[1 + len(closes) :]
                ]
                t.assertEqual((files(source), opened), (after, events))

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
                conf: Any = configured({'source_dir': str(source)})

                update_item(
                    conf, TODAY_MORNING, front_end='cli', selector=selector
                )

                text = f'# a-list\n\n## Open\n\n{A_TASK}\n{block}'
                t.assertEqual(files(source), {'a-list': text})


def an_opening(close: tuple[str, str, Any]) -> tuple[str, str, Any]:
    """The event that opens the task of `close` again."""
    _, stream_id, payload = close
    return (
        'TaskUpdated',
        stream_id,
        {**payload, 'delta': {'done': [True, False]}},
    )
