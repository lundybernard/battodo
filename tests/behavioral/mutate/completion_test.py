"""Behavioral tests for the refusals of a completion, on real files."""

from typing import Any
from unittest import TestCase

from battodo.lib import complete_item
from battodo.repeat import RepeatError
from tests.environment import configured
from tests.samples import TODAY_MORNING, a_source, a_stepped_source
from tests.sources import held


class CompleteItemTests(TestCase):
    """Behavioral tests for battodo.lib.complete_item."""

    maxDiff = None

    def test_refusals(t) -> None:
        # Each case: the selector, the message.
        refused = {
            'a task that a repeating subtask holds open': (
                'ch01ab',
                (
                    "'A chore' has a repeating subtask, 'A repeating step' "
                    '[ID:rs01ab]: remove its repeat first with task rs01ab '
                    'update --repeat None'
                ),
            ),
            'and one that a deeper repeating subtask holds': (
                'cd01ab',
                (
                    "'A chore with a deep step' has a repeating subtask, "
                    "'A repeating step below' [ID:rb01ab]: remove its repeat "
                    'first with task rb01ab update --repeat None'
                ),
            ),
            'a subtask that a repeating subtask holds open': (
                'pa01ab',
                (
                    "'A plain step above' has a repeating subtask, "
                    "'A repeating step below' [ID:rb01ab]: remove its repeat "
                    'first with task rb01ab update --repeat None'
                ),
            ),
        }
        for name, (selector, message) in refused.items():
            with t.subTest(name):
                # One source per case: a call that does not refuse writes.
                source = a_stepped_source(t)
                conf: Any = configured({'source_dir': str(source)})
                before = held(source)

                with t.assertRaises(ValueError) as caught:
                    complete_item(conf, TODAY_MORNING, selector=selector)

                t.assertEqual(str(caught.exception), message)
                t.assertEqual(held(source), before)

        with t.subTest('a recurring task, and a subtask with no id'):
            source = a_stepped_source(t)
            conf = configured({'source_dir': str(source)})
            listed = source / 'a-list.md'
            listed.write_text(
                '## Open\n- [ ] A recurring chore [REPEAT:7d]\n'
                '  - [ ] A hand-written repeating step [REPEAT:3d]\n',
                encoding='utf-8',
            )
            before = held(source)

            with t.assertRaises(ValueError) as caught:
                complete_item(
                    conf, TODAY_MORNING, selector='A recurring chore'
                )

            t.assertEqual(
                str(caught.exception),
                "'A recurring chore' has a repeating subtask, "
                "'A hand-written repeating step': remove its repeat first "
                "with task 'A hand-written repeating step' update "
                '--repeat None',
            )
            t.assertEqual(held(source), before)

        with t.subTest('a repeat that does not read is refused'):
            source = a_source(t)
            conf = configured({'source_dir': str(source)})
            odd = source / 'a-list.md'
            odd.write_text('## Open\n- [ ] An odd one [REPEAT:often]\n')
            before = held(source)

            with t.assertRaises(RepeatError) as unread:
                complete_item(conf, TODAY_MORNING, selector='An odd one')

            t.assertEqual(
                str(unread.exception), "unrecognised REPEAT value: 'often'"
            )
            t.assertEqual(held(source), before)
