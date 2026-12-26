"""Behavioral tests for the close of a last subtask, on real files."""

from functools import partial
from pathlib import Path
from typing import Any
from unittest import TestCase

from battodo.journal import Journal
from battodo.lib import LastSubtaskError, complete_item
from tests.environment import NOW, configured
from tests.sources import held, source_dir

PLAIN = """## Open
- [ ] A task [ID:ta01ab]
  - [x] A closed step [ID:cl01ab]
  - [ ] An open step [ID:op01ab]
"""
REPEATING = """## Open
- [ ] A chore [DUE:2026-08-05] [REPEAT:7d] [ID:ch01ab]
  - [x] A closed step [ID:cl01ab]
  - [ ] An open step [ID:op01ab]
"""
GROUPED = """## Open
- [ ] A task [ID:ta01ab]
  - [ ] A group [ID:gr01ab]
    - [ ] An open step [ID:op01ab]
"""
NO_ID = """## Open
- [ ] A task
  - [ ] An open step [ID:op01ab]
"""
TWO_OPEN = """## Open
- [ ] A task [ID:ta01ab]
  - [ ] A first step [ID:fi01ab]
  - [ ] An open step [ID:op01ab]
"""
OPEN_BESIDE_GROUP = """## Open
- [ ] A task [ID:ta01ab]
  - [ ] A group [ID:gr01ab]
    - [ ] An open step [ID:op01ab]
  - [ ] Another step [ID:an01ab]
"""
REPEATING_STEP = """## Open
- [ ] A task [ID:ta01ab]
  - [ ] An open step [DUE:2026-08-05] [REPEAT:7d] [ID:op01ab]
"""


class CompleteItemTests(TestCase):
    """Behavioral tests for battodo.lib.complete_item, on `last_subtask`."""

    def test_refused(t) -> None:
        # Each case: the list, then what the refusal says of the top-level
        # task: its title, its id, whether it repeats, its subtasks.
        cases = {
            'a plain task': (PLAIN, ('A task', 'ta01ab', False, 2)),
            'a repeating task': (REPEATING, ('A chore', 'ch01ab', True, 2)),
            'through a group': (GROUPED, ('A task', 'ta01ab', False, 2)),
            'a task with no id': (NO_ID, ('A task', None, False, 1)),
        }
        for name, (text, expected) in cases.items():
            with t.subTest(name):
                source = source_of(t, text)
                close = closing(source, 'op01ab')
                before = held(source)

                with t.assertRaises(LastSubtaskError) as caught:
                    close(last_subtask='refuse')

                error = caught.exception
                said = (
                    error.title,
                    error.task_id,
                    error.repeats,
                    error.subtask_count,
                )
                t.assertEqual(said, expected)
                t.assertEqual(error.field, 'selector')
                t.assertEqual(held(source), before)

    def test_written(t) -> None:
        # Each case: the list, the selector, whether the close is a scratch.
        cases = {
            'an open sibling': (TWO_OPEN, 'op01ab', False),
            'a group that closes': (OPEN_BESIDE_GROUP, 'op01ab', False),
            'a repeating subtask': (REPEATING_STEP, 'op01ab', False),
            'the top-level task itself': (PLAIN, 'ta01ab', False),
            'a scratch of the last subtask': (PLAIN, 'op01ab', True),
        }
        for name, (text, selector, scratch) in cases.items():
            with t.subTest(name):
                finished, refusing = source_of(t, text), source_of(t, text)
                closing(finished, selector)(scratch=scratch)

                closing(refusing, selector)(
                    scratch=scratch, last_subtask='refuse'
                )

                ret = list_text(refusing)
                t.assertNotEqual(ret, text)
                t.assertEqual(ret, list_text(finished))
                t.assertEqual(recorded(refusing), recorded(finished))
                t.assertEqual(log_text(refusing), log_text(finished))

    def test_race(t) -> None:
        """A sibling that closes after the caller read the list counts."""
        source = source_of(t, TWO_OPEN)
        close = closing(source, 'op01ab')
        closing(source, 'fi01ab')()
        before = held(source)

        # Two cycles: the second one shows that the refusal left the
        # subtask open to a caller that finishes the task.
        with t.assertRaises(LastSubtaskError) as caught:
            close(last_subtask='refuse')

        t.assertEqual(
            str(caught.exception),
            "the close of this subtask also completes 'A task'",
        )
        t.assertEqual(held(source), before)

        ret = close(last_subtask='finish')

        t.assertEqual(
            '\n'.join(ret.entries),
            '2026-08-05 | a-list | DONE | A task > An open step\n'
            '2026-08-05 | a-list | DONE | A task',
        )
        t.assertEqual(list_text(source), '## Open\n')


def source_of(t: TestCase, text: str) -> Path:
    """A source with one list, `a-list`, that holds `text`."""
    source = source_dir(t)
    (source / 'a-list.md').write_text(text, encoding='utf-8')
    return source


def closing(source: Path, selector: str) -> partial[Any]:
    """The close of the task that `selector` names in `source`."""
    conf: Any = configured({'source_dir': str(source)})
    return partial(
        complete_item, conf, NOW, front_end='tui', selector=selector
    )


def list_text(source: Path) -> str:
    """The text of the list `a-list`."""
    return (source / 'a-list.md').read_text(encoding='utf-8')


def recorded(source: Path) -> list[dict[str, Any]]:
    """Each event of the journal, without its own id and its times."""
    varying = ('event_id', 'occurred_at', 'recorded_at')
    return [
        {key: event[key] for key in event.keys() - varying}
        for event in Journal(source).events
    ]


def log_text(source: Path) -> str:
    """The text of the completed log."""
    return (source / 'completed.md').read_text(encoding='utf-8')
