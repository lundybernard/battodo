"""Property tests for the task that a write names by an id."""

from collections.abc import Callable
from typing import Any
from unittest import TestCase

from hypothesis import assume, given
from hypothesis import strategies as st

from battodo.lib import add_subtask, annotate_item, complete_item

from .model import (
    Outcome,
    Source,
    canonical,
    configuration,
    list_selectors,
    observed,
    open_ids,
    source_lists,
    written,
)
from .reopening import quoted_ids

# Each write that takes a selector and reopens no task, with its inputs.
WRITES: list[tuple[Callable[..., Any], dict[str, Any]]] = [
    (add_subtask, {'title': 'A step'}),
    (annotate_item, {'text': 'A note'}),
    (complete_item, {}),
    (complete_item, {'scratch': True}),
]


class NamedTaskTests(TestCase):
    """Property tests for the selector of each battodo.lib write."""

    maxDiff = None

    @given(st.data())
    def test_closed_id(t, data: st.DataObject) -> None:
        """A recorded id that no open task has refuses, also in a title."""
        before, task_id = data.draw(quoted_ids())
        # A blank selector is refused as an empty one, also where it is an id.
        assume(task_id.strip())
        assume(task_id not in open_ids(before.lists))
        write, inputs = data.draw(st.sampled_from(WRITES))
        refusal = f'SelectionError: no open task has the id {task_id!r}'
        expected = canonical(Outcome(refusal, before))

        with written(before) as directory:
            conf = configuration(directory)
            ret = observed(write, conf, directory, selector=task_id, **inputs)

        t.assertEqual(ret, expected)

    @given(st.data())
    def test_exact_id(t, data: st.DataObject) -> None:
        """An id of an open task writes as without the input."""
        lists = data.draw(source_lists())
        selector = data.draw(list_selectors(lists))
        assume(selector.strip())
        before = Source(lists, None, [])
        write, inputs = data.draw(st.sampled_from(WRITES))
        refusal = f'SelectionError: no open task has the id {selector!r}'
        expected = canonical(Outcome(refusal, before))
        if selector in open_ids(lists):
            expected = outcome(write, before, selector=selector, **inputs)

        ret = outcome(
            write, before, selector=selector, exact_id=True, **inputs
        )

        t.assertEqual(ret, expected)


def outcome(write: Callable[..., Any], before: Source, **inputs: Any) -> Any:
    """What `write` answers and leaves of `before`, canonical."""
    with written(before) as directory:
        return observed(write, configuration(directory), directory, **inputs)
