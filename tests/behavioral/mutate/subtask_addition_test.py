"""Behavioral tests for the refusals of a new subtask, on real files."""

from typing import Any
from unittest import TestCase

from battodo.lib import add_subtask
from battodo.selector import SelectionError
from tests.environment import configured
from tests.integration.mutate.samples import NOW, a_source


class AddSubtaskTests(TestCase):
    """Behavioral tests for battodo.lib.add_subtask."""

    def test_refusals(t) -> None:
        # Each case: the inputs, the error, a pattern of its message.
        refused: dict[str, tuple[dict[str, str], type[Exception], str]] = {
            'a parent no selector reaches': (
                {'selector': 'nothing', 'title': 'A new subtask'},
                SelectionError,
                "no open task matches 'nothing'",
            ),
            'a title with a line break': (
                {'selector': '9o71lx', 'title': 'A new\nsubtask'},
                ValueError,
                'title must hold no line break',
            ),
            'a title with a field': (
                {'selector': '9o71lx', 'title': 'A title [LOE:9] around it'},
                ValueError,
                r"title must hold no field marker '\[LOE:'",
            ),
            'a title with an id': (
                {
                    'selector': '9o71lx',
                    'title': 'A title [ID:tt01aa] around it',
                },
                ValueError,
                r"title must hold no field marker '\[ID:'",
            ),
            'a description line that reads as a heading': (
                {
                    'selector': '9o71lx',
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

                with t.assertRaisesRegex(error, message):
                    add_subtask(conf, NOW, **inputs)
