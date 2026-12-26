"""Behavioral tests for the event that an update records, on real files."""

from typing import Any
from unittest import TestCase

from battodo.journal import Journal
from battodo.lib import update_item
from tests.environment import configured
from tests.samples import (
    TODAY_MORNING,
    a_fielded_source,
    a_source,
)


class UpdateRecordTests(TestCase):
    """Behavioral tests for battodo.lib.update_item, on an open task.

    Each case reads the event that the update records.
    """

    maxDiff = None

    def test_recorded_changes(t) -> None:
        """The event of an update records only what changed."""
        with t.subTest('the list of the task itself is no change'):
            source = a_source(t)
            conf: Any = configured({'source_dir': str(source)})

            update_item(
                conf,
                TODAY_MORNING,
                front_end='cli',
                selector='ta01ab',
                priority='5',
                list_name='a-list',
            )

            (event,) = Journal(source).events
            delta = list(event['payload']['delta'].items())
            t.assertEqual(delta, [('P', ['4', '5'])])

        with t.subTest('a cleared repeat, against null'):
            source = a_source(t)
            conf = configured({'source_dir': str(source)})

            update_item(
                conf,
                TODAY_MORNING,
                front_end='cli',
                selector='rr01ab',
                repeat='None',
            )

            (event,) = Journal(source).events
            t.assertEqual(event['payload']['delta'], {'REPEAT': ['7d', None]})

        with t.subTest('a value the task holds stays out'):
            source = a_fielded_source(t)
            conf = configured({'source_dir': str(source)})

            update_item(
                conf,
                TODAY_MORNING,
                front_end='cli',
                selector='ef01ab',
                title='A task with every field',
                priority='2',
                due='20260901',
                tags='another-tag',
                description='A description line, indented by hand.',
            )

            (event,) = Journal(source).events
            t.assertEqual(
                event['payload']['delta'], {'TAGS': ['a-tag', 'another-tag']}
            )

    def test_recorded_ancestry(t) -> None:
        """The event of a subtask names each task above it."""
        with t.subTest('a subtask records where it sits'):
            source = a_source(t)
            conf: Any = configured({'source_dir': str(source)})

            update_item(
                conf,
                TODAY_MORNING,
                front_end='cli',
                selector='A subtask of it',
                due='2026-09-01',
            )

            (event,) = Journal(source).events
            t.assertEqual(
                event['payload']['ancestry'], 'A task > A subtask of it'
            )

    def test_recorded_attributes(t) -> None:
        """The event of an update holds the attributes that the call gives."""
        with t.subTest('the attributes, where any are given'):
            source = a_source(t)
            conf: Any = configured({'source_dir': str(source)})

            update_item(
                conf,
                TODAY_MORNING,
                front_end='cli',
                selector='ta01ab',
                priority='5',
                attrs='a_number=4.50',
            )

            (event,) = Journal(source).events
            t.assertEqual(event['payload']['attrs'], {'a_number': '4.50'})
