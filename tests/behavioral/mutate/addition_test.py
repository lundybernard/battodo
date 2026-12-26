"""Behavioral tests for the refusals of a new task, on real files."""

from typing import Any
from unittest import TestCase

from battodo.lib import add_item
from battodo.lists import ListError
from tests.environment import configured
from tests.samples import TODAY_MORNING, a_source
from tests.sources import held


class AddItemTests(TestCase):
    """Behavioral tests for battodo.lib.add_item."""

    maxDiff = None

    def test_refusals(t) -> None:
        with t.subTest('a name no list carries'):
            # One source per case: a call that does not refuse writes.
            source = a_source(t)
            conf: Any = configured({'source_dir': str(source)})
            before = held(source)

            with t.assertRaises(ListError) as unlisted:
                add_item(
                    conf,
                    TODAY_MORNING,
                    front_end='cli',
                    list_name='a-missing-list',
                    title='X',
                )

            t.assertEqual(
                str(unlisted.exception),
                f"no list named 'a-missing-list' in {source}; "
                'available: a-list, another-list',
            )
            t.assertEqual(held(source), before)

        with t.subTest('a description with a blank line is refused'):
            source = a_source(t)
            conf = configured({'source_dir': str(source)})
            before = held(source)

            with t.assertRaises(ValueError) as caught:
                add_item(
                    conf,
                    TODAY_MORNING,
                    front_end='cli',
                    list_name='a-list',
                    title='A new task',
                    description='A line.\n\nA line.',
                )

            t.assertEqual(
                str(caught.exception),
                "description line '' is blank",
            )
            t.assertEqual(held(source), before)

        refused = {
            'a priority that is not a number': (
                {'priority': 'high'},
                "P must be a whole number, not 'high'",
            ),
            'a level of effort under the bound': (
                {'loe': '0'},
                "LOE must be a whole number of 1 or more, not '0'",
            ),
            'a due date that does not read': (
                {'due': 'someday'},
                "DUE must be an ISO date, not 'someday'",
            ),
            'a recurrence the scheduler cannot read': (
                {'repeat': 'often'},
                "unrecognised REPEAT value: 'often'",
            ),
        }
        for name, (field, message) in refused.items():
            with t.subTest(name):
                source = a_source(t)
                conf = configured({'source_dir': str(source)})
                before = held(source)

                with t.assertRaises(ValueError) as caught:
                    add_item(
                        conf,
                        TODAY_MORNING,
                        front_end='cli',
                        list_name='a-list',
                        title='X',
                        **field,
                    )

                t.assertEqual(str(caught.exception), message)
                t.assertEqual(held(source), before)

        broken = {
            'a title with a line feed': (
                'A new\ntask',
                "title must hold no line break, not 'A new\\ntask'",
            ),
            'a title with a carriage return': (
                'A new\rtask',
                "title must hold no line break, not 'A new\\rtask'",
            ),
            'a title with a field': (
                'A title [P:9]',
                "title must hold no field marker '[P:', not 'A title [P:9]'",
            ),
            'a title with an id': (
                'A title [ID:x]',
                "title must hold no field marker '[ID:', not 'A title [ID:x]'",
            ),
        }
        for name, (title, message) in broken.items():
            with t.subTest(name):
                source = a_source(t)
                conf = configured({'source_dir': str(source)})
                before = held(source)

                with t.assertRaises(ValueError) as caught:
                    add_item(
                        conf,
                        TODAY_MORNING,
                        front_end='cli',
                        list_name='a-list',
                        title=title,
                    )

                t.assertEqual(str(caught.exception), message)
                t.assertEqual(held(source), before)
