"""Behavioral tests for a reopen, on real files."""

from typing import Any
from unittest import TestCase

from battodo.journal import Journal
from battodo.lib import update_item
from battodo.lists import ListError
from battodo.selector import SelectionError
from tests.environment import configured
from tests.import_script import files
from tests.integration.mutate.events import (
    a_closed_source,
    a_parent_close,
    a_step_close,
    journal_events,
)
from tests.integration.mutate.samples import (
    A_TASK,
    FIRST_CHORE,
    LAST_CHORE,
    NOW,
    STEPS_BELOW,
    an_id_choice,
)
from tests.sources import held, source_dir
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


class ReopenTests(TestCase):
    """Behavioral tests for battodo.lib.update_item, on a closed task."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_closed_source(t)
        t.conf: Any = configured({'source_dir': str(t.source)})

    def test_refusals(t) -> None:
        with t.subTest('a refused value and a missing list: the value first'):
            before = held(t.source)

            with t.assertRaises(ValueError) as caught:
                update_item(
                    t.conf, NOW, selector='sc01ab', due='x', list_name='wrk'
                )

            # The text is read before the list it goes to.
            t.assertEqual(
                str(caught.exception), "DUE must be an ISO date, not 'x'"
            )
            t.assertEqual(held(t.source), before)

        with t.subTest('a value that does not read is refused'):
            # One source per case: a call that does not refuse writes.
            source = a_closed_source(t)
            conf: Any = configured({'source_dir': str(source)})
            before = held(source)

            with t.assertRaises(ValueError) as caught:
                update_item(conf, NOW, selector='ft01ab', due='x')

            t.assertEqual(
                str(caught.exception), "DUE must be an ISO date, not 'x'"
            )
            t.assertEqual(held(source), before)

        # Each case: the inputs, the message.
        refused: dict[str, tuple[dict[str, Any], str]] = {
            'a list for a subtask': (
                {'selector': 'fs02cd', 'list_name': 'a-list'},
                (
                    "'Its subtask' is a subtask: --list moves a top-level "
                    'task, and its subtasks with it'
                ),
            ),
            'a field only the top-level task carries, on a subtask': (
                {'selector': 'db03ef', 'priority': '3'},
                'P belongs to the top-level task, not to a subtask',
            ),
        }
        for name, (inputs, message) in refused.items():
            with t.subTest(name):
                source = a_closed_source(t)
                conf = configured({'source_dir': str(source)})
                before = held(source)

                with t.assertRaises(ValueError) as caught:
                    update_item(conf, NOW, **inputs)

                t.assertEqual(str(caught.exception), message)
                t.assertEqual(held(source), before)

        with t.subTest('a list that is not there is refused'):
            source = a_closed_source(t)
            conf = configured({'source_dir': str(source)})
            before = held(source)

            with t.assertRaises(ListError) as unlisted:
                update_item(conf, NOW, selector='ft01ab', list_name='wrk')

            t.assertEqual(
                str(unlisted.exception),
                f"no list named 'wrk' in {source}; "
                'available: a-held-list, a-list, another-list',
            )
            t.assertEqual(held(source), before)

    def test_unreadable_journal(t) -> None:
        """A value that does not read is refused before the journal."""
        Journal(t.source).path.write_text('not a record\n', encoding='utf-8')
        before = held(t.source)

        # The journal raises a ValueError too, with a message of its own.
        with t.assertRaises(ValueError) as caught:
            update_item(t.conf, NOW, selector='ft01ab', due='x')

        t.assertEqual(
            str(caught.exception), "DUE must be an ISO date, not 'x'"
        )
        t.assertEqual(held(t.source), before)

    def test_selector(t) -> None:
        """A selector that does not name one closed task is refused."""
        # Each case: the selector, the error, the message.
        refused: dict[str, tuple[str, type[Exception], str]] = {
            'a selector that names no task at all': (
                'nothing',
                SelectionError,
                "no open task matches 'nothing'",
            ),
            'a title that names several closed tasks': (
                'twin',
                ValueError,
                (
                    "'twin' matches 2 tasks in the journal:\n"
                    'tw02cd  2026-08-03  A twin task\n'
                    'tw01ab  2026-08-01  A twin task'
                ),
            ),
            'a child whose close an old journal keeps on its parent': (
                'Its fieldless subtask',
                SelectionError,
                "no open task matches 'Its fieldless subtask'",
            ),
        }
        for name, (selector, error, message) in refused.items():
            with t.subTest(name):
                source = a_closed_source(t)
                conf: Any = configured({'source_dir': str(source)})
                before = held(source)

                with t.assertRaises(error) as caught:
                    update_item(conf, NOW, selector=selector)

                t.assertEqual(str(caught.exception), message)
                t.assertEqual(held(source), before)

    def test_lost_line(t) -> None:
        """The refusal of a closed subtask whose line is lost names its
        parent.
        """
        with t.subTest('a subtask whose line no list and no record holds'):
            before = held(t.source)

            with t.assertRaises(ValueError) as caught:
                update_item(t.conf, NOW, selector='ls01ab')

            t.assertEqual(
                str(caught.exception),
                "'A lost subtask' is a subtask of [ID:lp00ab], and "
                'no list and no record of a closed task holds its line',
            )
            t.assertEqual(held(t.source), before)

        with t.subTest('and no parent id: the path of its last event'):
            source = a_closed_source(t)
            conf: Any = configured({'source_dir': str(source)})
            snapshot = {'title': 'A lost step'}
            moved = {
                'snapshot': snapshot,
                'ancestry': 'A task > A lost step',
            }
            closed = {
                'delta': {'done': [False, True]},
                'snapshot': snapshot,
                'ancestry': 'A task > A subtask > A lost step',
            }
            journal_events(
                source,
                ('TaskUpdated', 'task/ls02ab', moved),
                ('TaskCompleted', 'task/ls02ab', closed),
            )
            before = held(source)

            with t.assertRaises(ValueError) as caught:
                update_item(conf, NOW, selector='ls02ab')

            t.assertEqual(
                str(caught.exception),
                "'A lost step' is a subtask of 'A task > A subtask', and "
                'no list and no record of a closed task holds its line',
            )
            t.assertEqual(held(source), before)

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

            update_item(conf, NOW, selector='cs01ab')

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

                update_item(conf, NOW, selector='cs01ab')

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

                update_item(conf, NOW, selector=selector)

                text = f'# a-list\n\n## Open\n\n{A_TASK}\n{block}'
                t.assertEqual(files(source), {'a-list': text})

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
            NOW,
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

    def test_recorded_changes(t) -> None:
        """The event of a reopen records only what changed."""
        with t.subTest('the list of the task itself is no change'):
            before = Journal(t.source).events

            update_item(t.conf, NOW, selector='sc01ab', list_name='a-list')

            (event,) = Journal(t.source).events[len(before) :]
            delta = list(event['payload']['delta'].items())
            t.assertEqual(delta, [('done', [True, False])])


def an_opening(close: tuple[str, str, Any]) -> tuple[str, str, Any]:
    """The event that opens the task of `close` again."""
    _, stream_id, payload = close
    return (
        'TaskUpdated',
        stream_id,
        {**payload, 'delta': {'done': [True, False]}},
    )
