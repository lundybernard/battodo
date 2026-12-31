"""Property tests for the task that a write names by an id."""

from collections.abc import Callable
from typing import Any
from unittest import TestCase

from hypothesis import assume, example, given
from hypothesis import strategies as st

from battodo.lib import add_subtask, annotate_item, complete_item

from .completion import completed
from .inputs import Attributes
from .model import (
    OTHER,
    OTHER_FILE,
    Outcome,
    Source,
    canonical,
    configuration,
    list_selectors,
    observed,
    open_ids,
    placed,
    source_lists,
    written,
)
from .reopening import named_open, quoted_ids

# Each write that takes a selector and reopens no task, with its inputs.
WRITES: list[tuple[Callable[..., Any], dict[str, Any]]] = [
    (add_subtask, {'title': 'A step'}),
    (annotate_item, {'text': 'A note'}),
    (complete_item, {}),
    (complete_item, {'scratch': True}),
]
# The one task of this list has one space as its id.
BLANK_ID_LISTS = {OTHER_FILE: f'{OTHER}- [ ] A task [ID: ]\n'}
BLANK_ID_SOURCE = completed(
    Source(BLANK_ID_LISTS, None, []),
    placed(BLANK_ID_LISTS)[0],
    Attributes(None, None),
    None,
).source


class NamedTaskTests(TestCase):
    """Property tests for the selector of each battodo.lib write."""

    maxDiff = None

    @given(drawn=quoted_ids(), call=st.sampled_from(WRITES))
    @example(drawn=(BLANK_ID_SOURCE, ' '), call=WRITES[0])
    def test_closed_id(
        t,
        drawn: tuple[Source, str],
        call: tuple[Callable[..., Any], dict[str, Any]],
    ) -> None:
        """A recorded id that no open task has refuses, also in a title.

        A blank id refuses as an empty selector.
        """
        before, task_id = drawn
        assume(task_id not in open_ids(before.lists))
        write, inputs = call
        refusal = f'SelectionError: {named_open(before, task_id)}'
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
