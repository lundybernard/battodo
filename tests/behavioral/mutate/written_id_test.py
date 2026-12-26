"""Behavioral tests for the id of a task that a write names."""

from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any
from unittest import TestCase

from battodo.journal import Journal
from battodo.lib import (
    add_subtask,
    annotate_item,
    complete_item,
    update_item,
)
from tests.environment import configured
from tests.events import a_step_close, journal_events
from tests.samples import TODAY_MORNING, TWO_ID_TASKS, an_id_choice
from tests.sources import source_dir
from tests.sources import write as write_list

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
    """Behavioral tests for the id of a task that a battodo.lib call names."""

    maxDiff = None

    def setUp(t) -> None:
        t.id_choice = an_id_choice(t)

    def test_empty_id(t) -> None:
        """A write gives a new id to a task whose `[ID:]` holds nothing."""
        selector = 'A step with an empty id'
        # Each case: the call, the line it writes, the delta of the id.
        cases: dict[str, tuple[Callable[..., Any], str, list[Any]]] = {
            'a note records the empty id as null': (
                partial(annotate_item, text='A note'),
                '  - [ ] A step with an empty id [ID:nw01ab]',
                [None, 'nw01ab'],
            ),
            'an update records the empty id as ""': (
                partial(update_item, due='2026-09-01'),
                '  - [ ] A step with an empty id [ID:nw01ab] [DUE:2026-09-01]',
                ['', 'nw01ab'],
            ),
            'a completion records the empty id as null': (
                complete_item,
                '  - [x] A step with an empty id [ID:nw01ab]',
                [None, 'nw01ab'],
            ),
        }
        for name, (write, line, id_delta) in cases.items():
            with t.subTest(name):
                t.id_choice.reset_mock()
                t.id_choice.side_effect = 'nw01ab'
                source, conf = a_source_of(t, *EMPTY_ID_TASKS)

                write(conf, TODAY_MORNING, front_end='cli', selector=selector)

                text = (source / 'a-list.md').read_text(encoding='utf-8')
                events = Journal(source).events
                streams = {event['stream_id'] for event in events}
                t.assertIn(line, text.split('\n'))
                t.assertEqual(streams, {'task/nw01ab'})
                t.assertEqual(events[0]['payload']['delta']['ID'], id_delta)

        with t.subTest('an add below it records the empty id as null'):
            t.id_choice.reset_mock()
            # A write draws the id of the new task before the parent's.
            t.id_choice.side_effect = 'nw01abpa01ab'
            source, conf = a_source_of(t, *EMPTY_ID_TASKS)

            add_subtask(
                conf,
                TODAY_MORNING,
                front_end='cli',
                selector=selector,
                title='A new subtask',
            )

            stamp, _ = Journal(source).events
            t.assertEqual(stamp['payload']['delta'], {'ID': [None, 'pa01ab']})

        with t.subTest('a reopen with subtasks records the empty id as null'):
            t.id_choice.reset_mock()
            t.id_choice.side_effect = 'nw01ab'
            source, conf = a_source_of(t, *EMPTY_ID_TASKS)
            journal_events(source, EMPTY_ID_SCRATCH)

            update_item(
                conf,
                TODAY_MORNING,
                front_end='cli',
                selector='sc02ab',
                with_subtasks=True,
            )

            text = (source / 'a-list.md').read_text(encoding='utf-8')
            _, _, event = Journal(source).events
            line = '  - [ ] A closed step with an empty id [ID:nw01ab]'
            # The journal line keeps the order of the delta.
            delta = list(event['payload']['delta'].items())
            in_order = [('ID', [None, 'nw01ab']), ('done', [True, False])]
            t.assertIn(line, text.split('\n'))
            t.assertEqual(event['stream_id'], 'task/nw01ab')
            t.assertEqual(delta, in_order)

    def test_uppercase_id(t) -> None:
        """A write keeps an id in upper case, on the line and in the event."""
        with t.subTest('an add below it names it in upper case'):
            source, conf = a_source_of(t, *UPPERCASE_ID_TASKS)

            add_subtask(
                conf,
                TODAY_MORNING,
                front_end='cli',
                selector='UC01AB',
                title='A new subtask',
            )

            text = (source / 'a-list.md').read_text(encoding='utf-8')
            (event,) = Journal(source).events
            t.assertIn('  - [ ] A step [LOE:1] [ID:UC01AB]', text.split('\n'))
            t.assertEqual(event['payload']['parent'], 'UC01AB')

        # Each case: the call, the line it writes.
        cases: dict[str, tuple[Callable[..., Any], str]] = {
            'a note keeps the upper case': (
                partial(annotate_item, text='A note'),
                '  - [ ] A step [LOE:1] [ID:UC01AB]',
            ),
            'an update keeps the upper case': (
                partial(update_item, due='2026-09-01'),
                '  - [ ] A step [LOE:1] [ID:UC01AB] [DUE:2026-09-01]',
            ),
            'a completion keeps the upper case': (
                complete_item,
                '  - [x] A step [LOE:1] [ID:UC01AB]',
            ),
        }
        for name, (write, line) in cases.items():
            with t.subTest(name):
                source, conf = a_source_of(t, *UPPERCASE_ID_TASKS)

                write(conf, TODAY_MORNING, front_end='cli', selector='UC01AB')

                text = (source / 'a-list.md').read_text(encoding='utf-8')
                (event,) = Journal(source).events
                t.assertIn(line, text.split('\n'))
                t.assertEqual(event['stream_id'], 'task/UC01AB')

        with t.subTest('a reopen keeps the upper case'):
            source, conf = a_source_of(t, *UPPERCASE_ID_TASKS)
            journal_events(source, a_step_close('UC02AB'))

            update_item(
                conf, TODAY_MORNING, front_end='cli', selector='UC02AB'
            )

            text = (source / 'a-list.md').read_text(encoding='utf-8')
            _, event = Journal(source).events
            t.assertEqual(
                text,
                '# a-list\n\n## Open\n\n'
                '- [ ] A chore [P:1] [ID:oc01ab]\n'
                '  - [ ] A step [LOE:1] [ID:UC01AB]\n'
                '  - [ ] A step that stays open [ID:so01ab]\n'
                '  - [ ] A closed step [ID:UC02AB]\n',
            )
            t.assertEqual(event['stream_id'], 'task/UC02AB')

    def test_two_ids(t) -> None:
        """A note, an add and a reopen keep two ids, and name the second."""
        selector = 'A step with two ids'

        with t.subTest('a note leaves the line, on the stream of the second'):
            source, conf = a_source_of(t, *TWO_ID_TASKS)

            annotate_item(
                conf,
                TODAY_MORNING,
                front_end='cli',
                selector=selector,
                text='A note',
            )

            text = (source / 'a-list.md').read_text(encoding='utf-8')
            (event,) = Journal(source).events
            line = '  - [ ] A step with two ids [ID:id01ab] [ID:id02ab]'
            t.assertIn(line, text.split('\n'))
            t.assertEqual(event['stream_id'], 'task/id02ab')

        with t.subTest('an add below it names the second as its parent'):
            t.id_choice.reset_mock()
            t.id_choice.side_effect = 'nw01ab'
            source, conf = a_source_of(t, *TWO_ID_TASKS)

            add_subtask(
                conf,
                TODAY_MORNING,
                front_end='cli',
                selector=selector,
                title='A new subtask',
            )

            text = (source / 'a-list.md').read_text(encoding='utf-8')
            (event,) = Journal(source).events
            line = '  - [ ] A step with two ids [ID:id01ab] [ID:id02ab]'
            t.assertIn(line, text.split('\n'))
            t.assertEqual(event['stream_id'], 'task/nw01ab')
            t.assertEqual(event['payload']['parent'], 'id02ab')

        with t.subTest('a reopen keeps both, on the stream of the second'):
            source, conf = a_source_of(t, *TWO_ID_TASKS)
            journal_events(source, a_step_close('id04ab'))

            update_item(
                conf, TODAY_MORNING, front_end='cli', selector='id04ab'
            )

            text = (source / 'a-list.md').read_text(encoding='utf-8')
            _, event = Journal(source).events
            line = '  - [ ] A closed step [ID:id03ab] [ID:id04ab]'
            t.assertIn(line, text.split('\n'))
            t.assertEqual(event['stream_id'], 'task/id04ab')


def a_source_of(t: TestCase, *tasks: str) -> tuple[Path, Any]:
    """A source whose `a-list` holds `tasks`, and its configuration.

    Each case takes a new one, because a write changes the source.
    """
    source = source_dir(t)
    write_list(source, 'a-list', *tasks)
    return source, configured({'source_dir': str(source)})
