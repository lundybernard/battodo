from unittest import TestCase

from ..parser import TaskLine


class TaskLineTests(TestCase):
    """Unit tests for battodo.parser.TaskLine."""

    def setUp(t) -> None:
        t.tl = TaskLine(index=7, raw='  - [x] A done subtask [LOE:2] [P:1]')

    def test_checkbox(t) -> None:
        with t.subTest('the checkbox match of the task line'):
            ret = t.tl._checkbox
            t.assertEqual(
                ret.groups(), ('  ', 'x', 'A done subtask [LOE:2] [P:1]')
            )

        with t.subTest('a line that is not a task line is refused'):
            t.tl.raw = '      A note line.'

            with t.assertRaises(ValueError) as caught:
                _ = t.tl._checkbox

            t.assertEqual(
                str(caught.exception),
                "not a task line: '      A note line.'",
            )

    def test_indent(t) -> None:
        ret = t.tl.indent
        t.assertEqual(ret, 2)

    def test_done(t) -> None:
        cases = {
            'a lowercase x is done': ('- [x] A task', True),
            'an uppercase X is done': ('- [X] A task', True),
            'an empty box is open': ('- [ ] A task', False),
        }

        for name, (raw, expected) in cases.items():
            with t.subTest(name):
                t.tl.raw = raw
                ret = t.tl.done
                t.assertIs(ret, expected)

    def test_body(t) -> None:
        ret = t.tl._body
        t.assertEqual(ret, 'A done subtask [LOE:2] [P:1]')

    def test_title(t) -> None:
        ret = t.tl.title
        t.assertEqual(ret, 'A done subtask')

    def test_fields(t) -> None:
        ret = t.tl.fields
        t.assertEqual(ret, {'LOE': '2', 'P': '1'})
