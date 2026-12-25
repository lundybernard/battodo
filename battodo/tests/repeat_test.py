from datetime import date
from unittest import TestCase

from ..repeat import RepeatError, next_due

# A Saturday, so the weekly cases exercise both directions of the wrap.
SATURDAY = date(2026, 8, 8)


class NextDueTests(TestCase):
    """Unit tests for battodo.repeat.next_due."""

    def test_interval(t) -> None:
        cases = {
            '1d': date(2026, 8, 9),
            '15d': date(2026, 8, 23),
            '1w': date(2026, 8, 15),
            '2w': date(2026, 8, 22),
        }

        for spec, expected in cases.items():
            with t.subTest(spec):
                ret = next_due(spec, SATURDAY)
                t.assertEqual(ret, expected)

    def test_weekday(t) -> None:
        cases = {
            'weekly:sun': date(2026, 8, 9),
            'weekly:fri': date(2026, 8, 14),
            # Completed on its own weekday: a full week out, never today.
            'weekly:sat': date(2026, 8, 15),
            'WEEKLY:SUN': date(2026, 8, 9),
        }

        for spec, expected in cases.items():
            with t.subTest(spec):
                ret = next_due(spec, SATURDAY)
                t.assertEqual(ret, expected)

    def test_day_of_month(t) -> None:
        cases = {
            # Day-of-month still ahead: this month.
            ('monthly:15', SATURDAY): date(2026, 8, 15),
            # Already reached: next month.
            ('monthly:8', SATURDAY): date(2026, 9, 8),
            ('monthly:1', SATURDAY): date(2026, 9, 1),
            # Year boundary.
            ('monthly:1', date(2026, 12, 20)): date(2027, 1, 1),
            # Short month clamps to its last day.
            ('monthly:31', date(2026, 1, 31)): date(2026, 2, 28),
            ('monthly:31', date(2027, 2, 27)): date(2027, 2, 28),
            # Completed on the last day of a short month: next month.
            ('monthly:29', date(2027, 2, 28)): date(2027, 3, 29),
            ('monthly:30', date(2027, 2, 28)): date(2027, 3, 30),
            ('monthly:31', date(2027, 2, 28)): date(2027, 3, 31),
            ('monthly:30', date(2028, 2, 29)): date(2028, 3, 30),
            ('monthly:31', date(2028, 2, 29)): date(2028, 3, 31),
            ('monthly:31', date(2027, 4, 30)): date(2027, 5, 31),
        }

        for (spec, completed), expected in cases.items():
            with t.subTest(f'{spec} on {completed}'):
                ret = next_due(spec, completed)
                t.assertEqual(ret, expected)

    def test_unreadable(t) -> None:
        for spec in ('sometimes', '0d', '3m', 'weekly:caturday', 'monthly:0'):
            with t.subTest(spec):
                with t.assertRaises(RepeatError) as caught:
                    next_due(spec, SATURDAY)

                t.assertEqual(
                    str(caught.exception),
                    f'unrecognised REPEAT value: {spec!r}',
                )
                t.assertEqual(caught.exception.field, 'repeat')

    def test_last_date(t) -> None:
        eve = date(9999, 12, 30)
        cases = {
            ('2912223d', SATURDAY): date(9999, 12, 31),
            ('416031w', SATURDAY): date(9999, 12, 25),
            ('1d', eve): date(9999, 12, 31),
            # The last date is a Friday.
            ('weekly:fri', eve): date(9999, 12, 31),
            ('monthly:31', eve): date(9999, 12, 31),
        }

        for (spec, completed), expected in cases.items():
            with t.subTest(f'{spec} from {completed} fits'):
                ret = next_due(spec, completed)
                t.assertEqual(ret, expected)

    def test_past_the_last_date(t) -> None:
        last = date(9999, 12, 31)
        digits = '9' * 4301
        cases = {
            ('2912224d', SATURDAY): (
                "REPEAT must come due by 9999-12-31, not '2912224d' "
                'from 2026-08-08'
            ),
            ('416032w', SATURDAY): (
                "REPEAT must come due by 9999-12-31, not '416032w' "
                'from 2026-08-08'
            ),
            # The first count is too large for a timedelta, and the second
            # for a C int.
            ('1000000000d', SATURDAY): (
                "REPEAT must come due by 9999-12-31, not '1000000000d' "
                'from 2026-08-08'
            ),
            ('99999999999w', SATURDAY): (
                "REPEAT must come due by 9999-12-31, not '99999999999w' "
                'from 2026-08-08'
            ),
            # More digits than Python converts to an int.
            (f'{digits}d', SATURDAY): (
                f"REPEAT must come due by 9999-12-31, not '{digits}d' "
                'from 2026-08-08'
            ),
            ('1d', last): (
                "REPEAT must come due by 9999-12-31, not '1d' from 9999-12-31"
            ),
            # The value stands as the task holds it.
            ('Weekly:Fri', last): (
                "REPEAT must come due by 9999-12-31, not 'Weekly:Fri' "
                'from 9999-12-31'
            ),
            ('monthly:1', last): (
                "REPEAT must come due by 9999-12-31, not 'monthly:1' "
                'from 9999-12-31'
            ),
        }

        for (spec, completed), refusal in cases.items():
            with t.subTest(f'{spec[:12]} from {completed} is refused'):
                with t.assertRaises(RepeatError) as caught:
                    next_due(spec, completed)
                t.assertEqual(str(caught.exception), refusal)
                t.assertEqual(caught.exception.field, 'repeat')
