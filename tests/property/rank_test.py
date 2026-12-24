"""Property tests for `battodo.rank`, driven by Hypothesis.

Each case ranks one task with a drawn due date. The expected factor
derives from the drawn date and the curve, never from the code under
test. `test_subtasks` instead compares each task of a drawn list with a
task that holds the earliest date alone.
"""

from datetime import date, timedelta
from unittest import TestCase

from hypothesis import example, given
from hypothesis import strategies as st

from battodo.parser import TaskNode, TodoDocument, parse_date
from battodo.rank import (
    DEFAULT_DUE_CURVE,
    Curve,
    due_factor,
    parse_curve,
    rank,
)

from .parser_test import walk
from .strategies import NEARBY, TODAY, Node, grammar

# The curve a task ranks on when the configuration names none.
CURVE = parse_curve(DEFAULT_DUE_CURVE)
# The days a drawn curve puts its points on.
CURVE_DAYS = st.integers(min_value=-400, max_value=400)
# The factors a drawn curve takes.
CURVE_FACTORS = st.floats(min_value=0, max_value=10)
# The two values of `P` that a case compares.
_PRIORITY_PAIRS = st.lists(
    st.integers(min_value=1, max_value=5), min_size=2, max_size=2
)
# Parents whose earliest date is that of an open subtask, that of a task
# below a closed one, and their own. A closed subtask holds an earlier one.
PARENT_LINES = [
    '- [ ] A parent with no date',
    '  - [ ] A dated step [DUE:2026-08-05]',
    '- [ ] A parent due later [DUE:2026-09-01]',
    '  - [x] A closed step [DUE:2026-08-01]',
    '    - [ ] A step below it [DUE:2026-08-04]',
    '- [ ] A parent due first [DUE:2026-08-04]',
    '  - [ ] A later step [DUE:2026-08-20]',
]


class DueFactorTests(TestCase):
    """Property tests for battodo.rank.due_factor."""

    @given(st.dates(min_value=TODAY - NEARBY, max_value=TODAY + NEARBY))
    @example(due=TODAY + timedelta(days=30))
    @example(due=TODAY + timedelta(days=7))
    @example(due=TODAY)
    @example(due=TODAY - timedelta(days=14))
    def test_default_curve(t, due: date) -> None:
        task = dated_task(due.isoformat())

        ret = due_factor(task, TODAY, CURVE)

        t.assertAlmostEqual(ret, default_factor((TODAY - due).days))

    @given(grammar.field_values)
    @example(value='')
    @example(value='2000-01-01')
    @example(value='2999-01-01')
    def test_bounds(t, value: str) -> None:
        task = dated_task(value)

        ret = due_factor(task, TODAY, CURVE)

        t.assertGreaterEqual(ret, 0.5)
        t.assertLessEqual(ret, 4.0)

    @given(st.data())
    def test_order(t, data: st.DataObject) -> None:
        curve = data.draw(rising_curves())
        pair = data.draw(st.lists(CURVE_DAYS, min_size=2, max_size=2))
        earlier, later = sorted(pair)
        before, after = task_past_due(earlier), task_past_due(later)

        ret = due_factor(before, TODAY, curve), due_factor(after, TODAY, curve)

        # The later a task runs against its due date, the higher it
        # stands on a curve whose factors do not fall.
        t.assertLessEqual(*ret)

    @given(grammar.documents)
    @example(drawn=('## Open\n' + '\n'.join(PARENT_LINES), []))
    def test_subtasks(t, drawn: tuple[str, list[Node]]) -> None:
        text, _ = drawn
        tasks = TodoDocument(text).tasks
        alone = [dated_task(earliest_due(task) or '') for task in tasks]

        ret = [due_factor(task, TODAY, CURVE) for task in tasks]
        expected = [due_factor(task, TODAY, CURVE) for task in alone]

        # A parent takes the factor of a lone task with its earliest date.
        t.assertEqual(ret, expected)


class RankTests(TestCase):
    """Property tests for battodo.rank.rank."""

    @given(_PRIORITY_PAIRS, grammar.field_values, grammar.field_values)
    @example(priorities=[1, 5], due='2999-01-01', added='2000-01-01')
    @example(priorities=[2, 3], due='YYYY-MM-DD', added='')
    def test_priority(t, priorities: list[int], due: str, added: str) -> None:
        low, high = sorted(priorities)
        lesser = prioritized_task(low, due, added)
        greater = prioritized_task(high, due, added)

        ret = rank(lesser, TODAY, CURVE), rank(greater, TODAY, CURVE)

        # Every other field held, a higher P never ranks lower.
        t.assertLessEqual(*ret)


def earliest_due(task: TaskNode) -> str | None:
    """The earliest date that `task` and its open subtasks hold.

    The stored `DUE` of `task` where no date can be read. The sort is
    stable, so the text of `task` leads the texts of the same date.
    """
    steps = [step for step in walk(task.children) if not step.done]
    dated = [
        (parsed, holder.due)
        for holder in (task, *steps)
            if (parsed := parse_date(holder.due)) is not None
    ]  # fmt: skip
    dated.sort(key=lambda pair: pair[0])
    return dated[0][1] if dated else task.due


def prioritized_task(priority: int, due: str, added: str) -> TaskNode:
    """One open top-level task with a `P`, a `DUE` and an `ADDED`."""
    return TaskNode(
        raw_index=0,
        indent=0,
        done=False,
        title='A ranked task',
        fields={'P': str(priority), 'DUE': due, 'ADDED': added},
    )


def dated_task(due: str) -> TaskNode:
    """One open top-level task whose only field is `due`."""
    return TaskNode(
        raw_index=0,
        indent=0,
        done=False,
        title='A dated task',
        fields={'DUE': due},
    )


def task_past_due(days: int) -> TaskNode:
    """A task whose due date falls `days` before TODAY."""
    due = TODAY - timedelta(days=days)
    return dated_task(due.isoformat())


def default_factor(days: int) -> float:
    """The default curve as ADR 0026 tabulates it, at `days` past due."""
    if days <= -30:
        return 0.5
    if days <= -7:
        return 0.5 + 0.5 * (days + 30) / 23
    if days <= 0:
        return 1.0 + (days + 7) / 7
    if days <= 14:
        return 2.0 + 2.0 * days / 14
    return 4.0


@st.composite
def rising_curves(draw: st.DrawFn) -> Curve:
    """A curve whose factors do not fall as its days rise."""
    drawn_days = draw(st.lists(CURVE_DAYS, min_size=1, unique=True))
    days = sorted(drawn_days)
    count = len(days)
    drawn = draw(st.lists(CURVE_FACTORS, min_size=count, max_size=count))
    factors = sorted(drawn)
    return list(zip(days, factors, strict=True))
