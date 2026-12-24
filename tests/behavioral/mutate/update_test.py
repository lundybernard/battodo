"""Behavioral tests for an update, on real files."""

from typing import Any
from unittest import TestCase

from battodo.journal import Journal
from battodo.lib import update_item
from battodo.lists import ListError
from tests.environment import configured
from tests.integration.mutate.samples import NOW, a_fielded_source, a_source


class UpdateItemTests(TestCase):
    """Behavioral tests for battodo.lib.update_item, on an open task."""

    def test_refusals(t) -> None:
        """An update that does not read or fit, or is no change, raises."""
        # Each case: the inputs, a pattern of the message.
        refused: dict[str, tuple[dict[str, Any], str]] = {
            'an update that names nothing': (
                {'selector': '9o71lx'},
                'nothing to update',
            ),
            'a value that does not read': (
                {'selector': '9o71lx', 'due': 'x'},
                "DUE must be an ISO date, not 'x'",
            ),
            'a title with a field': (
                {
                    'selector': 'A task with no id',
                    'title': 'A new title [P:3] of the task',
                },
                r"title must hold no field marker '\[P:'",
            ),
            'a title with an id': (
                {
                    'selector': 'A task with no id',
                    'title': 'A new title [ID:zz99zz]',
                },
                r"title must hold no field marker '\[ID:'",
            ),
            'the repeat the task carries, and no other change': (
                {'selector': 'rr01ab', 'repeat': '7d'},
                'nothing to update',
            ),
            'the title the task holds, and no other change': (
                {'selector': 'ef01ab', 'title': 'A task with every field'},
                'nothing to update',
            ),
            'the title the task holds, a trailing space aside': (
                {'selector': 'ef01ab', 'title': 'A task with every field '},
                'nothing to update',
            ),
            'the description the task holds, and no other change': (
                {
                    'selector': 'ef01ab',
                    'description': 'A description line, indented by hand.',
                },
                'nothing to update',
            ),
            'the list the task is in, and no other change': (
                {'selector': '9o71lx', 'list_name': 'a-list'},
                'nothing to update',
            ),
            'an open task with its subtasks': (
                {'selector': '9o71lx', 'with_subtasks': True},
                "'9o71lx' names an open task: --with-subtasks reopens",
            ),
            'a field only the top-level task carries': (
                {'selector': 'A subtask of', 'priority': '5'},
                'P belongs to the top-level task',
            ),
            'a subtask, which moves with its top-level task': (
                {'selector': 'A subtask of it', 'list_name': 'another-list'},
                "'A subtask of it' is a subtask",
            ),
        }
        for name, (inputs, message) in refused.items():
            with t.subTest(name):
                # One source per case: a call that does not refuse writes.
                source = a_fielded_source(t)
                conf: Any = configured({'source_dir': str(source)})

                with t.assertRaisesRegex(ValueError, message):
                    update_item(conf, NOW, **inputs)

        with t.subTest('a list that is not there is refused'):
            source = a_fielded_source(t)
            conf = configured({'source_dir': str(source)})

            with t.assertRaisesRegex(ListError, "no list named 'wrk'"):
                update_item(conf, NOW, selector='9o71lx', list_name='wrk')

    def test_recorded_changes(t) -> None:
        """The event of an update records only what changed."""
        with t.subTest('the list of the task itself is no change'):
            source = a_source(t)
            conf: Any = configured({'source_dir': str(source)})

            update_item(
                conf, NOW, selector='9o71lx', priority='5', list_name='a-list'
            )

            (event,) = Journal(source).events
            delta = list(event['payload']['delta'].items())
            t.assertEqual(delta, [('P', ['4', '5'])])
