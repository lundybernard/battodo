"""Behavioral tests for a write that requires the exact id, on real files."""

from collections.abc import Callable
from functools import partial
from typing import Any
from unittest import TestCase
from unittest.mock import patch

from battodo.lib import add_subtask, annotate_item, complete_item
from battodo.lock import SourceLock
from battodo.selector import SelectionError
from tests.environment import NOW, configured
from tests.sources import held, source_dir, write

A_TASK = '- [ ] A task [P:1] [ID:ta01ab]'
A_FOLLOW_UP = '- [ ] A follow-up of ta01ab [P:2] [ID:fu01ab]'
CLOSED = "no open task has the id 'ta01ab'"
WRITES: dict[str, Callable[..., Any]] = {
    'add': partial(add_subtask, front_end='cli', title='A step'),
    'note': partial(annotate_item, front_end='cli', text='A note'),
    'done': partial(complete_item, front_end='cli'),
    'scratch': partial(complete_item, front_end='cli', scratch=True),
}


class ExactIdTests(TestCase):
    """Behavioral tests for each battodo.lib write that takes `exact_id`."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        t.conf: Any = configured({'source_dir': str(t.source)})

    def assert_refused(t, selector: str, text: str) -> None:
        """Each write refuses, and leaves each file as it was."""
        for name, call in WRITES.items():
            with t.subTest(write=name):
                before = held(t.source)

                with t.assertRaises(SelectionError) as caught:
                    call(t.conf, NOW, selector=selector, exact_id=True)

                t.assertEqual(str(caught.exception), text)
                t.assertEqual(caught.exception.field, 'selector')
                t.assertEqual(held(t.source), before)

    def test_quoted_id(t) -> None:
        """An open task whose title quotes the closed id does not change."""
        write(t.source, 'a-list', A_TASK, A_FOLLOW_UP)
        complete_item(t.conf, NOW, front_end='cli', selector='ta01ab')

        t.assert_refused('ta01ab', CLOSED)

    def test_quoted_id_of_no_task(t) -> None:
        """A list that a source lost can hold the task."""
        write(t.source, 'a-list', A_FOLLOW_UP)
        t.assert_refused('ta01ab', CLOSED)

    def test_part_of_a_title(t) -> None:
        """A task without an id has no selector that the input takes."""
        write(t.source, 'a-list', '- [ ] A task')
        t.assert_refused('A task', "no open task has the id 'A task'")

    def test_id_in_two_lists(t) -> None:
        write(t.source, 'a-list', A_TASK)
        write(t.source, 'b-list', '- [ ] A copy [P:1] [ID:ta01ab]')

        t.assert_refused(
            'ta01ab', "'ta01ab' matches 2 open tasks: 'A task', 'A copy'"
        )

    def test_closed_before_the_lock(t) -> None:
        """A close between the start of the call and its lock is seen."""
        for name, call in WRITES.items():
            with t.subTest(write=name):
                t.assert_close_seen(call)

    def assert_close_seen(t, call: Callable[..., Any]) -> None:
        """`call` refuses a task that closes right before its lock."""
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
            call(t.conf, NOW, selector='ta01ab', exact_id=True)

        t.assertEqual(str(caught.exception), CLOSED)
        t.assertNotEqual(closed, before)
        t.assertEqual(held(t.source), closed)

    def test_open_task(t) -> None:
        """The task with the id changes, and no title that quotes it."""
        tasks = {
            'a top-level task': (A_FOLLOW_UP, A_TASK),
            'a subtask': (
                A_FOLLOW_UP,
                '- [ ] A parent [ID:pa01ab]',
                '  - [ ] A step [ID:ta01ab]',
                '  - [ ] Another step [ID:st02ab]',
            ),
        }
        for case, items in tasks.items():
            for name, call in WRITES.items():
                with t.subTest(case, write=name):
                    source = source_dir(t)
                    conf = configured({'source_dir': str(source)})
                    path = write(source, 'a-list', *items, parked=True)

                    call(conf, NOW, selector='ta01ab', exact_id=True)

                    text = path.read_text(encoding='utf-8')
                    log = (source / '.journal/log.jsonl').read_text('utf-8')
                    t.assertIn(f'{A_FOLLOW_UP}\n', text)
                    t.assertIn('ta01ab', log)
                    t.assertNotIn('fu01ab', log)
