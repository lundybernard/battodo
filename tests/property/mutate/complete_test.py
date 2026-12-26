"""Property tests for `complete_item`."""

from unittest import TestCase

from hypothesis import assume, given
from hypothesis import strategies as st

from battodo.lib import complete_item

from ..strategies import grammar
from ..task_test import Answer
from .completion import completed, scratched
from .inputs import either, logs, near_days, supplied_attributes
from .model import (
    Source,
    configuration,
    foreseen,
    held,
    list_selectors,
    observed,
    placed,
    sought,
    source_lists,
    written,
)
from .reopening import named_open


class CompleteItemTests(TestCase):
    """Property tests for battodo.lib.complete_item."""

    maxDiff = None

    @given(st.data())
    def test_outcome(t, data: st.DataObject) -> None:
        lists = data.draw(source_lists())
        selector = data.draw(list_selectors(lists))
        log = data.draw(logs())
        given = data.draw(supplied_attributes())
        scratch = data.draw(st.booleans())
        day = data.draw(completion_days())
        before = Source(lists, log, [])
        found = named_open(before, selector)
        model = scratched if scratch else completed
        expected = foreseen(model, before, found, given, day)

        with written(before) as directory:
            conf = configuration(directory)
            ret = observed(
                complete_item,
                conf,
                directory,
                selector=selector,
                date=day,
                scratch=scratch,
                attrs=given.text,
                note=given.note,
            )

        t.assertEqual(ret, expected)

    @given(st.data())
    def test_refused_last_subtask(t, data: st.DataObject) -> None:
        """With 'refuse', the close of a subtask takes no line away."""
        lists = data.draw(source_lists())
        below = [
            ancestry[-1].title
            for *_, ancestry in placed(lists)
                if len(ancestry) > 1
                and not ancestry[-1].done
        ]  # fmt: skip
        assume(below)
        selector = data.draw(st.sampled_from(below))
        assume(names_plain_subtask(sought(lists, selector)))
        before = Source(lists, None, [])

        with written(before) as directory:
            conf = configuration(directory)
            observed(
                complete_item,
                conf,
                directory,
                selector=selector,
                last_subtask='refuse',
            )
            ret = held(directory).lists

        t.assertEqual(open_top_level(ret), open_top_level(lists))
        t.assertEqual(titles(ret), titles(lists))


def names_plain_subtask(found: Answer) -> bool:
    """Whether a selector reached a subtask, with no repeat down to it.

    The close of a repeating subtask, or of the last one below it, removes
    the subtasks of that subtask alone.
    """
    if isinstance(found, str):
        return False
    below = found[2][1:]
    return bool(below) and not any(task.repeat for task in below)


def open_top_level(lists: dict[str, str]) -> list[str]:
    """The title of each open top-level task, in file order."""
    return [
        ancestry[0].title
        for *_, ancestry in placed(lists)
            if len(ancestry) == 1
            and not ancestry[0].done
    ]  # fmt: skip


def titles(lists: dict[str, str]) -> list[str]:
    """The title of each task at any depth, in file order."""
    return [ancestry[-1].title for *_, ancestry in placed(lists)]


def completion_days() -> st.SearchStrategy[str | None]:
    """The day a close is for, left off in half the draws.

    One given day in four does not read.
    """
    odd = st.one_of(st.just(''), grammar.titles)
    some_odd = either(near_days(), odd)
    given = either(near_days(), some_odd)
    return either(st.none(), given)
