"""Property tests for the ranking of every priority, driven by Hypothesis.

A write takes a priority of a bounded length. A stored one can have any
length, because a record can be older than the bound.
"""

from math import isfinite
from unittest import TestCase

from hypothesis import example, given
from hypothesis import strategies as st

from battodo.parser import TaskNode
from battodo.rank import DEFAULT_DUE_CURVE, parse_curve, rank
from battodo.refusal import RefusalError
from battodo.supplied import SuppliedFields

from .strategies import TODAY

CURVE = parse_curve(DEFAULT_DUE_CURVE)
# A block of digits, and how many times a number repeats it. The longest
# number passes the 4300 digits that `int` reads.
BLOCKS = st.text('0123456789', min_size=1, max_size=5)
COUNTS = st.integers(min_value=1, max_value=1000)
WHOLE_NUMBERS = st.builds(str.__mul__, BLOCKS, COUNTS)
SIGNED_NUMBERS = st.builds(
    str.__add__, st.sampled_from(['', '-', '+']), WHOLE_NUMBERS
)


class PriorityTests(TestCase):
    """Property tests for battodo.rank.rank, over every priority."""

    @given(st.one_of(st.text('0123456789', max_size=12), WHOLE_NUMBERS))
    @example(value='999999999')
    @example(value='1000000000')
    def test_accepted(t, value: str) -> None:
        try:
            accepted = SuppliedFields({'P': value}, TODAY).checked
        except RefusalError as error:
            t.assertEqual(error.field, 'priority')
            return

        ret = rank(task(accepted['P']), TODAY, CURVE)

        # With no date, the rank is the multiplier alone.
        t.assertGreaterEqual(ret, 0)
        t.assertLessEqual(ret, 5)

    @given(SIGNED_NUMBERS)
    @example(value='9' * 310)
    @example(value='-' + '9' * 310)
    @example(value='9' * 5000)
    @example(value='-' + '9' * 5000)
    def test_stored(t, value: str) -> None:
        ret = rank(task(value), TODAY, CURVE)

        # A rank that is infinite or no number has no place in an order.
        t.assertTrue(isfinite(ret))
        t.assertLessEqual(ret, 5)

    @given(st.integers(min_value=10, max_value=99999).map(str), COUNTS)
    @example(block='9999', count=1075)
    def test_longer(t, block: str, count: int) -> None:
        shorter = block * count
        lesser, greater = task(shorter), task(shorter + block)

        ret = rank(lesser, TODAY, CURVE), rank(greater, TODAY, CURVE)

        # Past the 0-5 scale, a higher number never ranks lower.
        t.assertLessEqual(*ret)


def task(priority: str) -> TaskNode:
    """One open top-level task whose only field is `P`."""
    return TaskNode(
        raw_index=0,
        indent=0,
        done=False,
        title='A ranked task',
        fields={'P': priority},
    )
