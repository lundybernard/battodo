"""Behavioral tests for the refusals of a reopen, on real files."""

from typing import Any
from unittest import TestCase

from battodo.journal import Journal
from battodo.lib import update_item
from battodo.lists import ListError
from battodo.selector import SelectionError
from tests.environment import configured
from tests.events import a_closed_source, journal_events
from tests.samples import TODAY_MORNING
from tests.sources import held


class ReopenRefusalTests(TestCase):
    """Behavioral tests for battodo.lib.update_item, on a closed task.

    Each call raises an error, and no file changes.
    """

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_closed_source(t)
        t.conf: Any = configured({'source_dir': str(t.source)})

    def test_refusals(t) -> None:
        with t.subTest('a refused value and a missing list: the value first'):
            before = held(t.source)

            with t.assertRaises(ValueError) as caught:
                update_item(
                    t.conf,
                    TODAY_MORNING,
                    front_end='cli',
                    selector='sc01ab',
                    due='x',
                    list_name='no-list',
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
                update_item(
                    conf,
                    TODAY_MORNING,
                    front_end='cli',
                    selector='ft01ab',
                    due='x',
                )

            t.assertEqual(
                str(caught.exception), "DUE must be an ISO date, not 'x'"
            )
            t.assertEqual(held(source), before)

        # Each case: the inputs, the message.
        refused: dict[str, tuple[dict[str, Any], str]] = {
            'a list for a subtask': (
                {'selector': 'fs02cd', 'list_name': 'a-list'},
                (
                    "'Its subtask' is a subtask: only a top-level task moves "
                    'to another list'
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
                    update_item(conf, TODAY_MORNING, front_end='cli', **inputs)

                t.assertEqual(str(caught.exception), message)
                t.assertEqual(held(source), before)

        with t.subTest('a list that is not there is refused'):
            source = a_closed_source(t)
            conf = configured({'source_dir': str(source)})
            before = held(source)

            with t.assertRaises(ListError) as unlisted:
                update_item(
                    conf,
                    TODAY_MORNING,
                    front_end='cli',
                    selector='ft01ab',
                    list_name='no-list',
                )

            t.assertEqual(
                str(unlisted.exception),
                f"no list named 'no-list' in {source}; "
                'available: a-held-list, a-list, another-list',
            )
            t.assertEqual(held(source), before)

    def test_unreadable_journal(t) -> None:
        """A value that does not read is refused before the journal."""
        Journal(t.source).path.write_text('not a record\n', encoding='utf-8')
        before = held(t.source)

        # The journal raises a ValueError too, with a message of its own.
        with t.assertRaises(ValueError) as caught:
            update_item(
                t.conf,
                TODAY_MORNING,
                front_end='cli',
                selector='ft01ab',
                due='x',
            )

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
                    update_item(
                        conf, TODAY_MORNING, front_end='cli', selector=selector
                    )

                t.assertEqual(str(caught.exception), message)
                t.assertEqual(held(source), before)

    def test_lost_line(t) -> None:
        """The refusal of a closed subtask whose line is lost names its
        parent.
        """
        with t.subTest('a subtask whose line no list and no record holds'):
            before = held(t.source)

            with t.assertRaises(ValueError) as caught:
                update_item(
                    t.conf, TODAY_MORNING, front_end='cli', selector='ls01ab'
                )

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
                update_item(
                    conf, TODAY_MORNING, front_end='cli', selector='ls02ab'
                )

            t.assertEqual(
                str(caught.exception),
                "'A lost step' is a subtask of 'A task > A subtask', and "
                'no list and no record of a closed task holds its line',
            )
            t.assertEqual(held(source), before)
