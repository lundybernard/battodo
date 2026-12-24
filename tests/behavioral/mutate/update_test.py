"""Behavioral tests for an update, on real files."""

from typing import Any
from unittest import TestCase

from battodo.journal import Journal
from battodo.lib import update_item
from battodo.lists import ListError
from tests.environment import configured
from tests.integration.mutate.samples import NOW, a_fielded_source, a_source
from tests.sources import held


class UpdateItemTests(TestCase):
    """Behavioral tests for battodo.lib.update_item, on an open task."""

    def test_refusals(t) -> None:
        """An update that does not read or fit, or is no change, raises."""
        nothing = (
            'nothing to update: name a field, a title, a description or a list'
        )
        # Each case: the inputs, the message.
        refused: dict[str, tuple[dict[str, Any], str]] = {
            'an update that names nothing': (
                {'selector': '9o71lx'},
                nothing,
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
                (
                    "title must hold no field marker '[P:', "
                    "not 'A new title [P:3] of the task'"
                ),
            ),
            'a title with an id': (
                {
                    'selector': 'A task with no id',
                    'title': 'A new title [ID:zz99zz]',
                },
                (
                    "title must hold no field marker '[ID:', "
                    "not 'A new title [ID:zz99zz]'"
                ),
            ),
            'the repeat the task carries, and no other change': (
                {'selector': 'rr01ab', 'repeat': '7d'},
                nothing,
            ),
            'the title the task holds, and no other change': (
                {'selector': 'ef01ab', 'title': 'A task with every field'},
                nothing,
            ),
            'the title the task holds, a trailing space aside': (
                {'selector': 'ef01ab', 'title': 'A task with every field '},
                nothing,
            ),
            'the description the task holds, and no other change': (
                {
                    'selector': 'ef01ab',
                    'description': 'A description line, indented by hand.',
                },
                nothing,
            ),
            'the list the task is in, and no other change': (
                {'selector': '9o71lx', 'list_name': 'a-list'},
                nothing,
            ),
            'an open task with its subtasks': (
                {'selector': '9o71lx', 'with_subtasks': True},
                (
                    "'9o71lx' names an open task: --with-subtasks reopens a "
                    'closed task and its subtasks'
                ),
            ),
            'a field only the top-level task carries': (
                {'selector': 'A subtask of', 'priority': '5'},
                'P belongs to the top-level task, not to a subtask',
            ),
            'a subtask, which moves with its top-level task': (
                {'selector': 'A subtask of it', 'list_name': 'another-list'},
                (
                    "'A subtask of it' is a subtask: --list moves a top-level "
                    'task, and its subtasks with it'
                ),
            ),
        }
        for name, (inputs, message) in refused.items():
            with t.subTest(name):
                # One source per case: a call that does not refuse writes.
                source = a_fielded_source(t)
                conf: Any = configured({'source_dir': str(source)})
                before = held(source)

                with t.assertRaises(ValueError) as caught:
                    update_item(conf, NOW, **inputs)

                t.assertEqual(str(caught.exception), message)
                t.assertEqual(held(source), before)

        with t.subTest('a list that is not there is refused'):
            source = a_fielded_source(t)
            conf = configured({'source_dir': str(source)})
            before = held(source)

            with t.assertRaises(ListError) as unlisted:
                update_item(conf, NOW, selector='9o71lx', list_name='wrk')

            t.assertEqual(
                str(unlisted.exception),
                f"no list named 'wrk' in {source}; "
                'available: a-fielded-list, a-list, another-list',
            )
            t.assertEqual(held(source), before)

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
