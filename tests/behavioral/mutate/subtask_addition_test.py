"""Behavioral tests for the refusals of a new subtask, on real files."""

from typing import Any
from unittest import TestCase

from battodo.lib import add_subtask
from battodo.selector import SelectionError
from tests.environment import configured
from tests.samples import TODAY_MORNING, a_source
from tests.sources import held


class AddSubtaskTests(TestCase):
    """Behavioral tests for battodo.lib.add_subtask."""

    def test_refusals(t) -> None:
        # Each case: the inputs, the error, the message.
        refused: dict[str, tuple[dict[str, str], type[Exception], str]] = {
            'a parent no selector reaches': (
                {'selector': 'nothing', 'title': 'A new subtask'},
                SelectionError,
                "no open task matches 'nothing'",
            ),
            'a title with a line break': (
                {'selector': 'ta01ab', 'title': 'A new\nsubtask'},
                ValueError,
                "title must hold no line break, not 'A new\\nsubtask'",
            ),
            'a title with a field': (
                {'selector': 'ta01ab', 'title': 'A title [LOE:9] around it'},
                ValueError,
                (
                    "title must hold no field marker '[LOE:', "
                    "not 'A title [LOE:9] around it'"
                ),
            ),
            'a title with an id': (
                {
                    'selector': 'ta01ab',
                    'title': 'A title [ID:tt01aa] around it',
                },
                ValueError,
                (
                    "title must hold no field marker '[ID:', "
                    "not 'A title [ID:tt01aa] around it'"
                ),
            ),
            'a description line that reads as a heading': (
                {
                    'selector': 'ta01ab',
                    'title': 'A new subtask',
                    'description': '## A heading',
                },
                ValueError,
                "description line '## A heading' reads as a heading",
            ),
        }
        for name, (inputs, error, message) in refused.items():
            with t.subTest(name):
                # One source per case: a call that does not refuse writes.
                source = a_source(t)
                conf: Any = configured({'source_dir': str(source)})
                before = held(source)

                with t.assertRaises(error) as caught:
                    add_subtask(conf, TODAY_MORNING, front_end='cli', **inputs)

                t.assertEqual(str(caught.exception), message)
                t.assertEqual(held(source), before)
