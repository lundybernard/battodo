"""Behavioral tests for a read that requires the exact id, on real files."""

from typing import Any
from unittest import TestCase

from battodo.lib import annotate_item, complete_item, get_history, get_item
from battodo.selector import SelectionError
from tests.environment import NOW, configured
from tests.sources import source_dir, write

A_TASK = '- [ ] A task [P:1] [ID:ta01ab]'
A_FOLLOW_UP = '- [ ] A follow-up of ta01ab and no01id [P:2] [ID:fu01ab]'


class ExactIdReadTests(TestCase):
    """Behavioral tests for battodo.lib.get_item and battodo.lib.get_history.

    Each task has a history, which holds one note.
    """

    def setUp(t) -> None:
        source = source_dir(t)
        conf: Any = configured({'source_dir': str(source)})
        write(source, 'a-list', A_FOLLOW_UP, A_TASK)
        for task_id in ('fu01ab', 'ta01ab'):
            annotate_item(
                conf, NOW, front_end='cli', selector=task_id, text='A note'
            )
        t.conf = conf

    def refusal(t, read: Any, selector: str) -> str:
        """The refusal of a read that requires the exact id."""
        with t.assertRaises(SelectionError) as caught:
            read(t.conf, NOW, selector=selector, exact_id=True)
        t.assertEqual(caught.exception.field, 'selector')
        return str(caught.exception)

    def test_open_task(t) -> None:
        with t.subTest('its item'):
            item = get_item(t.conf, NOW, selector='ta01ab', exact_id=True)
            t.assertEqual(item.node.title, 'A task')

        with t.subTest('its history'):
            history = get_history(
                t.conf, NOW, selector='ta01ab', exact_id=True
            )
            t.assertEqual(history.task_id, 'ta01ab')

    def test_closed_task(t) -> None:
        """A closed task has a history, and no item."""
        complete_item(t.conf, NOW, front_end='cli', selector='ta01ab')

        with t.subTest('its item'):
            ret = t.refusal(get_item, 'ta01ab')
            t.assertEqual(ret, "no open task has the id 'ta01ab'")

        with t.subTest('its history'):
            history = get_history(
                t.conf, NOW, selector='ta01ab', exact_id=True
            )
            t.assertEqual(history.task_id, 'ta01ab')

    def test_part_of_a_title(t) -> None:
        """A part of one title alone, which each read takes by default."""
        with t.subTest('no item'):
            ret = t.refusal(get_item, 'follow-up')
            t.assertEqual(ret, "no open task has the id 'follow-up'")

        with t.subTest('no history'):
            ret = t.refusal(get_history, 'follow-up')
            t.assertEqual(ret, "no task in the journal has the id 'follow-up'")

    def test_quoted_id(t) -> None:
        """The id of no task, which one title quotes."""
        with t.subTest('no item'):
            ret = t.refusal(get_item, 'no01id')
            t.assertEqual(ret, "no open task has the id 'no01id'")

        with t.subTest('no history'):
            ret = t.refusal(get_history, 'no01id')
            t.assertEqual(ret, "no task in the journal has the id 'no01id'")

    def test_empty(t) -> None:
        for read in (get_item, get_history):
            with t.subTest(read=read.__name__):
                ret = t.refusal(read, '')

                t.assertEqual(
                    ret,
                    "selector '' is empty: name a task by its [ID:] value, or "
                    'by a part of its title',
                )
