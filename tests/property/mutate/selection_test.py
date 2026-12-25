"""Property tests for the task that a write names by an id."""

from collections.abc import Callable
from typing import Any
from unittest import TestCase

from hypothesis import assume, given
from hypothesis import strategies as st

from battodo.lib import add_subtask, annotate_item, complete_item

from .model import (
    Outcome,
    canonical,
    configuration,
    observed,
    open_ids,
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
        assume(task_id not in open_ids(before.lists))
        write, inputs = data.draw(st.sampled_from(WRITES))
        refusal = f'SelectionError: no open task has the id {task_id!r}'
        expected = canonical(Outcome(refusal, before))

        with written(before) as directory:
            conf = configuration(directory)
            ret = observed(write, conf, directory, selector=task_id, **inputs)

        t.assertEqual(ret, expected)
