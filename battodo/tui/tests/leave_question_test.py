"""Unit tests for battodo.tui.leave_question."""

from unittest import TestCase
from unittest.mock import Mock, call

from ..leave_question import LeaveQuestion


class LeaveQuestionTests(TestCase):
    """Unit tests for battodo.tui.leave_question.LeaveQuestion."""

    def setUp(t) -> None:
        t.rows = Mock(spec=['is_changed'])
        t.line = Mock(spec=['say', 'restart_count'])
        t.question = LeaveQuestion(rows=t.rows, line=t.line)

    def test_gives_up(t) -> None:
        asks = [call.restart_count(), call.say('the hint')]
        for label, is_changed, asked, expected, action, calls in (
            ('no change', False, '', True, '', []),
            ('a first key', True, '', False, 'leave', asks),
            ('a second key', True, 'leave', True, 'leave', []),
            ('after another action', True, 'quit', False, 'leave', asks),
        ):
            with t.subTest(label):
                t.line.reset_mock()
                t.rows.is_changed = is_changed
                t.question._action = asked

                ret = t.question.gives_up('leave', 'the hint')

                t.assertIs(ret, expected)
                t.assertEqual(t.question._action, action)
                t.assertEqual(t.line.mock_calls, calls)

    def test_asks(t) -> None:
        for asked, expected in (('quit', True), ('leave', False), ('', False)):
            with t.subTest(asked=asked):
                t.question._action = asked

                ret = t.question.asks('quit')

                t.assertIs(ret, expected)

    def test_is_open(t) -> None:
        for asked, expected in (('quit', True), ('', False)):
            with t.subTest(asked=asked):
                t.question._action = asked

                ret = t.question.is_open

                t.assertIs(ret, expected)

    def test_take_back(t) -> None:
        for label, asked, calls in (
            ('a question', 'quit', [call.say('')]),
            ('no question', '', []),
        ):
            with t.subTest(label):
                t.line.reset_mock()
                t.question._action = asked

                t.question.take_back()

                t.assertEqual(t.question._action, '')
                t.assertEqual(t.line.mock_calls, calls)
