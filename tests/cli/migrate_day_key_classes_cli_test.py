"""Tests for the classes of `scripts/migrate_day_key.py`, one at a time."""

from json import dumps
from runpy import run_path
from unittest import TestCase

from tests.journals import ENVELOPE

from .migrate_day_key_cli_test import (
    DIFFERS,
    FORM,
    GOOD,
    LOG,
    MOVED,
    SCRIPT,
    a_line,
)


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


class RevisionTests(TestCase):
    """Tests for `Revision` in the script."""

    def setUp(t) -> None:
        t.Revision = run_path(str(SCRIPT))['Revision']

    def test_check(t) -> None:
        with t.subTest('allows the new name of the key'):
            cut = GOOD[:60]

            ret = t.Revision([GOOD, cut, MOVED], [MOVED, cut, MOVED]).check()

            t.assertIsNone(ret)

        day = '2026-08-01'
        note = {'note': 'completed_on'}
        refused = {
            'another day': a_line(date='2026-08-02', attrs=note),
            'no day': a_line(attrs=note),
            'another value': a_line(date=day, attrs={'note': 'date'}),
            'a lost value': a_line(date=day),
            'another envelope': MOVED.replace('"seq": 1', '"seq": 2'),
            'a cut line': MOVED[:60],
            'a day that is a number': a_line(date=5, attrs=note),
        }
        for name, line in refused.items():
            with t.subTest(f'refuses {name}'):
                revision = t.Revision([MOVED, GOOD], [MOVED, line])

                with t.assertRaises(ValueError) as caught:
                    revision.check()

                t.assertEqual(str(caught.exception), f'{LOG}:2: {DIFFERS}')

        both = {'completed_on': day, 'date': day}
        no_payload = GOOD[: GOOD.index(', "payload"')]
        # What another program makes of a line that the script leaves.
        left = {
            'a lost old key beside a date': (a_line(**both), a_line(date=day)),
            'the day in another form': (GOOD, MOVED.replace(day, '20260801')),
            'the two days in the place of each other': (
                a_line(completed_on=day, date='2026-08-02'),
                a_line(date=day, completed_on='2026-08-02'),
            ),
            'a new key for a day that does not read': (
                a_line(completed_on='soon'),
                a_line(date='soon'),
            ),
            'a record with no payload': (
                f'{no_payload}}}',
                f'{no_payload} }}',
            ),
            'a payload that is no object': (
                f'{no_payload}, "payload": 5}}',
                f'{no_payload}, "payload": 6}}',
            ),
        }
        for name, (old, new) in left.items():
            with t.subTest(f'refuses {name}'):
                revision = t.Revision([old], [new])

                with t.assertRaises(ValueError) as caught:
                    revision.check()

                t.assertEqual(str(caught.exception), f'{LOG}:1: {DIFFERS}')

        for name, lines in {'lost': [], 'new': [MOVED, MOVED]}.items():
            with t.subTest(f'refuses a {name} line'):
                revision = t.Revision([GOOD], lines)

                with t.assertRaises(ValueError) as caught:
                    revision.check()

                t.assertEqual(
                    str(caught.exception),
                    f'1 lines, and {len(lines)} after the write',
                )
