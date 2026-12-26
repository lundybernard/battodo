from datetime import date
from unittest import TestCase
from unittest.mock import PropertyMock, patch

from ..rank import (
    DEFAULT_DUE_CURVE,
    RefusalError,
    TaskNode,
    age_score,
    due_factor,
    multiplier,
    parse_curve,
    parse_point,
    rank,
)

TODAY = date(2026, 8, 8)
# The default due-date curve, decoded: days past due, then the factor.
CURVE = [(-30, 0.5), (-7, 1.0), (0, 2.0), (14, 4.0)]


def ranked_task() -> TaskNode:
    """One open top-level task, its fields set per test."""
    return TaskNode(
        raw_index=0,
        indent=0,
        done=False,
        title='A ranked task',
        fields={},
    )


class MultiplierTests(TestCase):
    """Unit tests for battodo.rank.multiplier."""

    def setUp(t) -> None:
        t.tk = ranked_task()

    def test_scale(t) -> None:
        cases = {
            # New 0-5 scale, taken as written.
            None: 1.0,
            '0': 0.0,
            '3': 3.0,
            '5': 5.0,
            # Legacy bump-inflated values, folded on to the scale.
            '6': 1.24,
            '33': 2.32,
            '98': 4.92,
            '125': 5.0,
            # Stored numbers that a float, or int() itself, cannot hold.
            '9' * 310: 5.0,
            '9' * 4301: 5.0,
            '-' + '9' * 310: -999_999_999.0,
            # Hand-edited files: a value that is not a number at all.
            'N': 1.0,
            '': 1.0,
        }

        for value, expected in cases.items():
            with t.subTest(f'P:{value}'):
                t.tk.fields = {} if value is None else {'P': value}
                ret = multiplier(t.tk)
                t.assertAlmostEqual(ret, expected)

    def test_order(t) -> None:
        folded = []
        for priority in (1, 8, 33, 47, 76, 83, 95, 98):
            t.tk.fields = {'P': str(priority)}
            folded.append(multiplier(t.tk))

        with t.subTest('no ordering the live files hold is lost'):
            t.assertEqual(folded, sorted(folded))

        with t.subTest('and no two legacy values fold on to one'):
            distinct = set(folded)
            t.assertEqual(len(distinct), len(folded))


class AgeScoreTests(TestCase):
    """Unit tests for battodo.rank.age_score."""

    def setUp(t) -> None:
        t.tk = ranked_task()

    def test_scale(t) -> None:
        cases = {
            # No ADDED: the whole legacy corpus, and every hand-added item.
            None: 0.0,
            '2026-08-08': 0.0,
            # A single day already counts: waiting starts accruing at
            # once, rather than after some grace period.
            '2026-08-07': 1 / 30,
            '2026-07-24': 0.5,
            '2026-07-09': 1.0,
            # Capped at two months of waiting.
            '2026-06-09': 2.0,
            '2020-01-01': 2.0,
            # Placeholders and clock skew never produce a negative score.
            'YYYY-MM-DD': 0.0,
            '2026-09-01': 0.0,
        }

        for value, expected in cases.items():
            with t.subTest(f'ADDED:{value}'):
                t.tk.fields = {} if value is None else {'ADDED': value}
                ret = age_score(t.tk, TODAY)
                t.assertAlmostEqual(ret, expected)


class DueFactorTests(TestCase):
    """Unit tests for battodo.rank.due_factor."""

    def setUp(t) -> None:
        t.tk = ranked_task()

    def test_scale(t) -> None:
        cases = {
            # No DUE, or one that does not read: the factor is neutral.
            None: 1.0,
            'YYYY-MM-DD': 1.0,
            # A month or more ahead: the floor.
            '2026-09-08': 0.5,
            '2026-09-07': 0.5,
            # Rising over the month before the due date.
            '2026-09-06': 0.5 + 0.5 / 23,
            '2026-08-16': 0.5 + 0.5 * 22 / 23,
            '2026-08-15': 1.0,
            # Rising faster over the week before it.
            '2026-08-14': 1.0 + 1 / 7,
            '2026-08-08': 2.0,
            # Late: still rising, up to the cap two weeks on.
            '2026-08-07': 2.0 + 1 / 7,
            '2026-07-26': 2.0 + 13 / 7,
            '2026-07-25': 4.0,
            '2026-07-24': 4.0,
        }

        for value, expected in cases.items():
            with t.subTest(f'DUE:{value}'):
                t.tk.fields = {} if value is None else {'DUE': value}
                ret = due_factor(t.tk, TODAY, CURVE)
                t.assertAlmostEqual(ret, expected)

    @patch.object(TaskNode, 'earliest_due', new_callable=PropertyMock)
    def test_earliest_due(t, earliest_due: PropertyMock) -> None:
        # The stored date is the floor, and the earliest one is today.
        t.tk.fields = {'DUE': '2026-09-08'}
        earliest_due.return_value = '2026-08-08'

        ret = due_factor(t.tk, TODAY, CURVE)

        t.assertAlmostEqual(ret, 2.0)

    def test_one_point(t) -> None:
        for value in ('2026-09-08', '2026-08-08', '2026-07-24'):
            with t.subTest(f'DUE:{value}'):
                t.tk.fields = {'DUE': value}
                ret = due_factor(t.tk, TODAY, [(0, 1.5)])
                t.assertAlmostEqual(ret, 1.5)

    def test_point(t) -> None:
        # A day on a point reads the factor of that point exactly. These
        # factors do not round clean: 0.2 + (0.9 - 0.2) is not 0.9.
        curve = [(-7, 0.2), (0, 0.9), (14, 0.1)]
        cases = {
            '2026-08-15': 0.2,
            '2026-08-08': 0.9,
            '2026-07-25': 0.1,
        }

        for value, expected in cases.items():
            with t.subTest(f'DUE:{value}'):
                t.tk.fields = {'DUE': value}
                ret = due_factor(t.tk, TODAY, curve)
                t.assertEqual(ret, expected)


class RankTests(TestCase):
    """Unit tests for battodo.rank.rank."""

    def setUp(t) -> None:
        t.tk = ranked_task()

    def test_multiplier(t) -> None:
        # A fresh undated item ranks at its multiplier.
        t.tk.fields = {'P': '3'}
        ret = rank(t.tk, TODAY, CURVE)
        t.assertAlmostEqual(ret, 3.0)

    def test_age(t) -> None:
        ages = {'2026-08-08': 3.0, '2026-07-09': 6.0, '2026-05-10': 9.0}

        for added, expected in ages.items():
            with t.subTest(f'ADDED:{added}'):
                t.tk.fields = {'P': '3', 'ADDED': added}
                ret = rank(t.tk, TODAY, CURVE)
                t.assertAlmostEqual(ret, expected)

    def test_due(t) -> None:
        # The due-date factor multiplies the priority.
        dues = {
            '2026-09-08': 1.0,
            '2026-08-15': 2.0,
            '2026-08-08': 4.0,
            '2026-07-25': 8.0,
        }

        for due, expected in dues.items():
            with t.subTest(f'DUE:{due}'):
                t.tk.fields = {'P': '2', 'DUE': due}
                ret = rank(t.tk, TODAY, CURVE)
                t.assertAlmostEqual(ret, expected)

    def test_curve(t) -> None:
        # The curve the caller gives decides the factor.
        t.tk.fields = {'P': '2', 'DUE': '2026-09-08'}
        ret = rank(t.tk, TODAY, [(0, 3.0)])
        t.assertAlmostEqual(ret, 6.0)

    def test_compound(t) -> None:
        # Age and lateness compound.
        t.tk.fields = {'P': '2', 'ADDED': '2026-07-09', 'DUE': '2026-08-01'}
        ret = rank(t.tk, TODAY, CURVE)
        t.assertAlmostEqual(ret, 12.0)

    def test_parked(t) -> None:
        t.tk.fields = {'P': '0', 'ADDED': '2020-01-01', 'DUE': '2020-01-01'}
        ret = rank(t.tk, TODAY, CURVE)
        t.assertAlmostEqual(ret, 0.0)

    def test_bounded(t) -> None:
        t.tk.fields = {'P': '1', 'ADDED': '2020-01-01', 'DUE': '2020-01-01'}
        worst = rank(t.tk, TODAY, CURVE)

        with t.subTest('age and lateness stop at their caps'):
            t.assertAlmostEqual(worst, 12.0)

        with t.subTest('so the multiplier still rules'):
            t.tk.fields = {'P': '5', 'ADDED': '2026-05-10'}
            ret = rank(t.tk, TODAY, CURVE)
            t.assertLess(worst, ret)


class ParseCurveTests(TestCase):
    """Unit tests for battodo.rank.parse_curve."""

    def test_default(t) -> None:
        ret = parse_curve(DEFAULT_DUE_CURVE)
        t.assertEqual(ret, [(-30, 0.5), (-7, 1.0), (0, 2.0), (14, 4.0)])

    def test_order(t) -> None:
        # Points sort by day, whatever order the value writes them in.
        ret = parse_curve('14:4.0,-30:0.5, 0:2.0 ,-7:1')
        t.assertEqual(ret, [(-30, 0.5), (-7, 1.0), (0, 2.0), (14, 4.0)])

    def test_one_point(t) -> None:
        ret = parse_curve('0:1.5')
        t.assertEqual(ret, [(0, 1.5)])

    def test_zero_factor(t) -> None:
        # A factor of 0 is a factor: it parks a task near its point.
        ret = parse_curve('-30:0, 0:2')
        t.assertEqual(ret, [(-30, 0.0), (0, 2.0)])

    def test_refusal(t) -> None:
        cases = {
            'an empty value': ('', "''"),
            'an empty segment': ('-30:0.5,,0:2.0', "''"),
            'a trailing comma': ('-30:0.5, 0:2.0,', "''"),
            'a point that does not read': ('-30:0.5, -7', "'-7'"),
        }

        for name, (value, segment) in cases.items():
            with t.subTest(name):
                with t.assertRaises(RefusalError) as caught:
                    parse_curve(value)
                t.assertEqual(
                    str(caught.exception),
                    f'a rank due curve point must read days:factor: {segment}',
                )
                t.assertEqual(caught.exception.field, 'view.rank_due_curve')

        # A day named twice has no one factor, so the value is refused.
        with t.subTest('a day named twice'):
            with t.assertRaises(RefusalError) as caught:
                parse_curve('-7:1.0, 0:2.0, 0:3.0')
            t.assertEqual(
                str(caught.exception),
                "a rank due curve names a day twice: '0:3.0'",
            )
            t.assertEqual(caught.exception.field, 'view.rank_due_curve')


class ParsePointTests(TestCase):
    """Unit tests for battodo.rank.parse_point."""

    def test_point(t) -> None:
        with t.subTest('stripped, the day read whole, the factor a float'):
            ret = parse_point(' -7:1 ')
            t.assertEqual(ret, (-7, 1.0))

        with t.subTest('a factor of -0 reads as 0.0'):
            ret = parse_point('0:-0')
            # The two zeros compare equal; only the repr tells them apart.
            t.assertEqual(repr(ret), '(0, 0.0)')

    def test_refusal(t) -> None:
        cases = {
            'no factor': '-7',
            'a factor that is not a number': '0:two',
            'a day that is not whole': '-7.5:1.0',
            'a second colon': '0:1:2',
            'a factor that is not a number at all': '0:nan',
            'a factor without a bound': '14:inf',
            'a factor below zero': '0:-1.0',
        }

        for name, segment in cases.items():
            with t.subTest(name):
                with t.assertRaises(RefusalError) as caught:
                    parse_point(segment)
                t.assertEqual(
                    str(caught.exception),
                    f'a rank due curve point must read days:factor: '
                    f'{segment!r}',
                )
                t.assertEqual(caught.exception.field, 'view.rank_due_curve')
