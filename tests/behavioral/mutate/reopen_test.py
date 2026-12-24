"""Behavioral tests for the refusals of a reopen, on real files."""

from typing import Any
from unittest import TestCase

from battodo.journal import Journal
from battodo.lib import update_item
from battodo.lists import ListError
from tests.environment import configured
from tests.integration.mutate.events import a_closed_source, journaled
from tests.integration.mutate.samples import NOW


class ReopenTests(TestCase):
    """Behavioral tests for battodo.lib.update_item, on a closed task."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_closed_source(t)
        t.conf: Any = configured({'source_dir': str(t.source)})

    def test_refusals(t) -> None:
        with t.subTest('a refused value and a missing list: the value first'):
            before = journaled(t.source)

            with t.assertRaisesRegex(ValueError, 'DUE must be an ISO date'):
                update_item(
                    t.conf, NOW, selector='sc01ab', due='x', list_name='wrk'
                )

            # The text is read before the list it goes to.
            t.assertEqual(journaled(t.source), before)

        with t.subTest('a value that does not read is refused'):
            # One source per case: a call that does not refuse writes.
            source = a_closed_source(t)
            conf: Any = configured({'source_dir': str(source)})

            with t.assertRaisesRegex(ValueError, 'DUE must be an ISO date'):
                update_item(conf, NOW, selector='ft01ab', due='x')

        # Each case: the inputs, a pattern of the message.
        refused: dict[str, tuple[dict[str, Any], str]] = {
            'a list for a subtask': (
                {'selector': 'fs02cd', 'list_name': 'a-list'},
                "'Its subtask' is a subtask: --list moves a top-level task",
            ),
            'a field only the top-level task carries, on a subtask': (
                {'selector': 'db03ef', 'priority': '3'},
                'P belongs to the top-level task',
            ),
        }
        for name, (inputs, message) in refused.items():
            with t.subTest(name):
                source = a_closed_source(t)
                conf = configured({'source_dir': str(source)})

                with t.assertRaisesRegex(ValueError, message):
                    update_item(conf, NOW, **inputs)

        with t.subTest('a list that is not there is refused'):
            source = a_closed_source(t)
            conf = configured({'source_dir': str(source)})

            with t.assertRaisesRegex(ListError, "no list named 'wrk'"):
                update_item(conf, NOW, selector='ft01ab', list_name='wrk')

    def test_unreadable_journal(t) -> None:
        """A value that does not read is refused before the journal."""
        Journal(t.source).path.write_text('not a record\n', encoding='utf-8')

        # The journal raises a ValueError too, with a message of its own.
        with t.assertRaises(ValueError) as caught:
            update_item(t.conf, NOW, selector='ft01ab', due='x')

        t.assertEqual(
            str(caught.exception), "DUE must be an ISO date, not 'x'"
        )
