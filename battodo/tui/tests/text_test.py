from unittest import TestCase

from ..text import error_text, shortened


class ShortenedTests(TestCase):
    """Unit tests for battodo.tui.text.shortened."""

    def test_length(t) -> None:
        for label, text, expected in (
            ('a text at the limit', 'abcd', 'abcd'),
            ('a text above it', 'abcde', 'ab…de'),
        ):
            with t.subTest(label):
                ret = shortened(text, 4)
                t.assertEqual(ret, expected)


class ErrorTextTests(TestCase):
    """Unit tests for battodo.tui.text.error_text."""

    def test_reason(t) -> None:
        for error, expected in (
            (OSError('why'), 'why'),
            (KeyError(), 'KeyError'),
        ):
            with t.subTest(expected):
                ret = error_text(error)
                t.assertEqual(ret, expected)
