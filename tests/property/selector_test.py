"""Property tests for the selector rule, driven by Hypothesis.

Each case draws tasks whose titles can quote the id of another task, and
a selector made from one of those ids. The expected answer derives from
the drawn tasks, never from the code under test.
"""

from typing import NamedTuple
from unittest import TestCase

from hypothesis import given
from hypothesis import strategies as st

from battodo.selector import Selector

# Few characters, in both cases, so drawn ids often share a part.
task_ids = st.text('aAbB1', min_size=1, max_size=3)


class SelectorTests(TestCase):
    """Property tests for battodo.selector.Selector."""

    @given(st.data())
    def test_matches(t, data: st.DataObject) -> None:
        carried = data.draw(st.lists(task_ids, min_size=1, max_size=4))
        parts = parts_of(carried)
        some_candidates = candidates_of(carried, parts)
        candidates = data.draw(st.lists(some_candidates))
        text = data.draw(parts)
        expected = named(candidates, text)

        ret = Selector(text).matches(candidates)

        t.assertEqual(ret, expected)


def parts_of(carried: list[str]) -> st.SearchStrategy[str]:
    """One of the ids, the same id in the other case, or its first part."""
    swapped = [task_id.swapcase() for task_id in carried]
    first_parts = [task_id[:1] for task_id in carried]
    return st.sampled_from([*carried, *swapped, *first_parts])


def candidates_of(
    carried: list[str], parts: st.SearchStrategy[str]
) -> st.SearchStrategy['Candidate']:
    """A task with one of the ids or none, whose title can quote a part."""
    return st.builds(
        Candidate,
        st.none() | st.sampled_from(carried),
        st.none() | st.just('') | parts.map('Quotes {} here'.format),
    )


class Candidate(NamedTuple):
    """What a selector reads of a task."""

    task_id: str | None
    title: str | None


def named(candidates: list[Candidate], text: str) -> list[Candidate]:
    """The candidates that carry `text` as their id.

    Without one, the candidates whose title holds `text` in any case.
    """
    carriers = [each for each in candidates if each.task_id == text]
    quoting = [
        each
        for each in candidates
            if text.lower() in (each.title or '').lower()
    ]  # fmt: skip
    return carriers or quoting
