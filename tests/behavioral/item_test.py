"""Behavioral tests for the refusals of an item, on real list files."""

from typing import Any
from unittest import TestCase

from battodo.lib import get_item
from battodo.selector import SelectionError
from tests.environment import NOW, configured
from tests.selections import a_selector_source


class GetItemTests(TestCase):
    """Behavioral tests for battodo.lib.get_item."""

    def setUp(t) -> None:
        t.dir = a_selector_source(t)

    def test_refusals(t) -> None:
        conf: Any = configured({'source_dir': str(t.dir)})
        # Each case: the selector, the message.
        refused = {
            'nothing open matches': (
                'A closed step',
                "no open task matches 'A closed step'",
            ),
            'more than one does': (
                'one of',
                (
                    "'one of' matches 3 open tasks: 'The top one of three', "
                    "'A nested one of three', 'The low one of three'"
                ),
            ),
        }
        for name, (selector, message) in refused.items():
            with t.subTest(name):
                with t.assertRaises(SelectionError) as caught:
                    get_item(conf, NOW, selector=selector)

                t.assertEqual(str(caught.exception), message)
