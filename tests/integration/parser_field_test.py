"""Contract tests for the fields of a task line that carry an odd value.

A person types the line by hand, so a field can be empty or hold text
that its reader does not take. The read never raises.
"""

from unittest import TestCase

from battodo.parser import TaskNode, TodoDocument


def task(fields: str) -> TaskNode:
    """The one task of a list, whose line ends with `fields`."""
    (found,) = TodoDocument(f'## Open\n\n- [ ] A task {fields}\n').tasks
    return found


class TaskNodeTests(TestCase):
    """Contract tests for battodo.parser.TaskNode, by its task line."""

    def test_loe(t) -> None:
        cases = {
            'an empty field reads as absent': ('[LOE:]', None),
            'a zero reads as zero': ('[LOE:0]', 0),
            'text that is no whole number reads as absent': ('[LOE:2h]', None),
        }

        for name, (fields, expected) in cases.items():
            with t.subTest(name):
                ret = task(fields).loe
                t.assertEqual(ret, expected)

    def test_tags(t) -> None:
        cases = {
            'an empty field gives no tag': ('[TAGS:]', []),
            'an empty entry is dropped': ('[TAGS:,a,,b,]', ['a', 'b']),
        }

        for name, (fields, expected) in cases.items():
            with t.subTest(name):
                ret = task(fields).tags
                t.assertEqual(ret, expected)
