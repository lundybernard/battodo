"""Behavioral tests for an update that must not reopen, on real files."""

from typing import Any
from unittest import TestCase
from unittest.mock import patch

from battodo.lib import complete_item, update_item
from battodo.lock import SourceLock
from battodo.selector import SelectionError
from tests.environment import NOW, configured
from tests.sources import held, source_dir, write

A_TASK = '- [ ] A task [P:1] [ID:ta01ab]'
A_FOLLOW_UP = '- [ ] A follow-up of ta01ab [P:2] [ID:fu01ab]'
CLOSED = "no open task has the id 'ta01ab'"


class ReopenOffTests(TestCase):
    """Behavioral tests for battodo.lib.update_item, with the reopen off."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        t.conf: Any = configured({'source_dir': str(t.source)})

    def refusal(t, selector: str) -> str:
        """The refusal of an update, which leaves each file as it was."""
        before = held(t.source)

        with t.assertRaises(SelectionError) as caught:
            update_item(
                t.conf,
                NOW,
                front_end='cli',
                selector=selector,
                title='A new title',
                reopen=False,
            )

        t.assertEqual(caught.exception.field, 'selector')
        t.assertEqual(held(t.source), before)
        return str(caught.exception)

    def test_closed_task(t) -> None:
        write(t.source, 'a-list', A_TASK)
        complete_item(t.conf, NOW, front_end='cli', selector='ta01ab')

        ret = t.refusal('ta01ab')

        t.assertEqual(ret, CLOSED)

    def test_quoted_id(t) -> None:
        """An open task whose title quotes the closed id does not change."""
        write(t.source, 'a-list', A_TASK, A_FOLLOW_UP)
        complete_item(t.conf, NOW, front_end='cli', selector='ta01ab')

        ret = t.refusal('ta01ab')

        t.assertEqual(ret, CLOSED)

    def test_part_of_a_title(t) -> None:
        """A part of the title of an open task is no id."""
        write(t.source, 'a-list', A_TASK)

        ret = t.refusal('A task')

        t.assertEqual(ret, "no open task has the id 'A task'")

    def test_id_in_two_lists(t) -> None:
        write(t.source, 'a-list', A_TASK)
        write(t.source, 'b-list', '- [ ] A copy [P:1] [ID:ta01ab]')

        ret = t.refusal('ta01ab')

        t.assertEqual(ret, "'ta01ab' matches 2 open tasks: 'A task', 'A copy'")

    def test_closed_before_the_lock(t) -> None:
        """A close between the start of the call and its lock is seen."""
        write(t.source, 'a-list', A_TASK, A_FOLLOW_UP)
        before = held(t.source)
        new_lock = SourceLock.from_config
        closed: dict[str, bytes] = {}

        def close_first(conf: Any) -> SourceLock:
            from_config.side_effect = new_lock
            complete_item(conf, NOW, front_end='cli', selector='ta01ab')
            closed.update(held(t.source))
            return new_lock(conf)

        with (
            patch.object(
                SourceLock, 'from_config', autospec=True
            ) as from_config,
            t.assertRaises(SelectionError) as caught,
        ):
            from_config.side_effect = close_first
            update_item(
                t.conf,
                NOW,
                front_end='cli',
                selector='ta01ab',
                title='A new title',
                reopen=False,
            )

        t.assertEqual(str(caught.exception), CLOSED)
        t.assertNotEqual(closed, before)
        t.assertEqual(held(t.source), closed)

    def test_open_task(t) -> None:
        """The task with the id changes, and no title that quotes it."""
        path = write(t.source, 'a-list', A_FOLLOW_UP, A_TASK)

        ret = update_item(
            t.conf,
            NOW,
            front_end='cli',
            selector='ta01ab',
            title='A new title',
            reopen=False,
        )

        line = '- [ ] A new title [P:1] [ID:ta01ab]'
        t.assertEqual(ret.entries, (line,))
        t.assertEqual(
            path.read_text(encoding='utf-8'),
            f'# a-list\n\n## Open\n\n{A_FOLLOW_UP}\n{line}\n',
        )
