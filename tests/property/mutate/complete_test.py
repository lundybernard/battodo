"""Property tests for `complete_item`."""

from unittest import TestCase

from hypothesis import given
from hypothesis import strategies as st

from battodo.lib import complete_item

from ..strategies import grammar
from .completion import completed, scratched
from .inputs import either, logs, near_days, supplied_attributes
from .model import (
    Source,
    configuration,
    foreseen,
    list_selectors,
    observed,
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


def completion_days() -> st.SearchStrategy[str | None]:
    """The day a close is for, left off in half the draws.

    One given day in four does not read.
    """
    odd = st.one_of(st.just(''), grammar.titles)
    some_odd = either(near_days(), odd)
    given = either(near_days(), some_odd)
    return either(st.none(), given)
