"""Contract tests for the id of a task that a write names."""

from typing import Any
from unittest import TestCase

from battodo.journal import Journal
from battodo.mutate.changeset import Mutation
from tests.integration.lists_test import source_dir
from tests.integration.lists_test import write as write_list

from .events import a_step_close, journal_events
from .samples import (
    TODAY,
    TWO_ID_TASKS,
    a_task,
    an_id_choice,
    annotation_of,
    completion_of,
    reopen_of,
    subtask,
    update_of,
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
        updated = update_of(task, {'DUE': '2026-09-01'})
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
        updated = update_of(task, {'DUE': '2026-09-01'})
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
            updated = update_of(task, {'LOE': '2'})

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
