"""Behavioral tests for a reopen, on real files."""

from typing import Any
from unittest import TestCase

from battodo.journal import Journal
from battodo.lib import update_item
from tests.environment import configured
from tests.import_script import files
from tests.integration.mutate.events import (
    a_closed_source,
    a_step_close,
    journal_events,
)
from tests.integration.mutate.samples import NOW, STEPS_BELOW, an_id_choice
from tests.sources import source_dir
from tests.sources import write as write_list


class ReopenTests(TestCase):
    """Behavioral tests for battodo.lib.update_item, on a closed task."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_closed_source(t)
        t.conf: Any = configured({'source_dir': str(t.source)})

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
