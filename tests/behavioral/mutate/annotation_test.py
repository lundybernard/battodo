"""Behavioral tests for the refusals of a note, on real files."""

from typing import Any
from unittest import TestCase

from battodo.lib import annotate_item
from battodo.selector import SelectionError
from tests.environment import configured
from tests.integration.mutate.samples import NOW, a_source


class AnnotateItemTests(TestCase):
    """Behavioral tests for battodo.lib.annotate_item."""

    def setUp(t) -> None:
        source = a_source(t)
        t.conf: Any = configured({'source_dir': str(source)})

    def test_refusals(t) -> None:
        # Each case: the inputs, the error, the message.
        refused: dict[str, tuple[dict[str, str], type[Exception], str]] = {
            'a note that carries nothing, before the selector': (
                {'selector': 'nothing'},
                ValueError,
                'nothing to note: give a note or an attribute',
            ),
            'a selector that names no open task': (
                {'selector': 'nothing', 'text': 'Waiting on the vendor'},
                SelectionError,
                "no open task matches 'nothing'",
            ),
        }
        for name, (inputs, error, message) in refused.items():
            with t.subTest(name):
                with t.assertRaises(error) as caught:
                    annotate_item(t.conf, NOW, **inputs)

                t.assertEqual(str(caught.exception), message)
