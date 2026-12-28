from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from ..text import error_text, shortened

SRC = 'battodo.tui.text'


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


class NoSource(Exception):
    """Stands in for the error of a directory that is no source."""

    path = Path('/a-{directory}')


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

    @patch.dict(f'{SRC}.HEADINGS', {'no_source': 'no source at {path}'})
    @patch(f'{SRC}.UninitializedError', NoSource)
    def test_no_source(t) -> None:
        ret = error_text(NoSource())
        t.assertEqual(ret, 'no source at /a-{directory}')
