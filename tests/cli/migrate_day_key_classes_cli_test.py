"""Tests for the classes of `scripts/migrate_day_key.py`, one at a time."""

from json import dumps
from runpy import run_path
from unittest import TestCase

from tests.journals import ENVELOPE

from .migrate_day_key_cli_test import FORM, GOOD, LOG, MOVED, SCRIPT, a_line


class JournalLineTests(TestCase):
    """Tests for `JournalLine` in the script."""

    def setUp(t) -> None:
        t.JournalLine = run_path(str(SCRIPT))['JournalLine']

    def test_text(t) -> None:
        no_object = dumps(ENVELOPE | {'payload': ['completed_on']})
        cases = {
            'a line that changes': (GOOD, MOVED),
            'a line with no line end': (GOOD[:-1], MOVED[:-1]),
            'a line with no old key': (MOVED, MOVED),
            'a blank line': ('\n', '\n'),
            'a cut line': (GOOD[:60], GOOD[:60]),
            'a payload that is no object': (no_object, no_object),
        }
        for name, (old, expected) in cases.items():
            with t.subTest(name):
                ret = t.JournalLine(7, old).text

                t.assertEqual(ret, expected)

    def test_changes(t) -> None:
        cases = {
            'a plain date': (GOOD, True),
            'no old key': (MOVED, False),
            'a value that is no date': (a_line(completed_on='soon'), False),
            'both keys': (a_line(completed_on='2026-08-01', date=''), False),
            'a cut line': (GOOD[:60], False),
        }
        for name, (line, expected) in cases.items():
            with t.subTest(name):
                ret = t.JournalLine(7, line).changes

                t.assertEqual(ret, expected)

    def test_report(t) -> None:
        for name, line in {
            'a line that changes': GOOD,
            'a line with no old key': MOVED,
            'a blank line': ' \n',
        }.items():
            with t.subTest(f'{name}: none'):
                ret = t.JournalLine(7, line).report

                t.assertIsNone(ret)

        with t.subTest('a line that holds no record'):
            ret = t.JournalLine(7, GOOD[:60]).report

            t.assertEqual(
                ret, f'{LOG}:7: stays as it is: the line holds no record'
            )

    def test_check(t) -> None:
        for name, line in {
            'the form of btodo': GOOD,
            'no line end': GOOD[:-1],
            'another form, and no change': MOVED.replace('": ', '":'),
        }.items():
            with t.subTest(f'allows {name}'):
                ret = t.JournalLine(7, line).check()

                t.assertIsNone(ret)

        with t.subTest('refuses another form'):
            line = t.JournalLine(7, f' {GOOD}')

            with t.assertRaises(ValueError) as caught:
                line.check()

            t.assertEqual(str(caught.exception), f'{LOG}:7: {FORM}')
