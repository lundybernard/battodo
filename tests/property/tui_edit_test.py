"""Property tests for a change to a stored task from the terminal UI."""

from dataclasses import fields, replace
from typing import Any
from unittest import TestCase
from unittest.mock import Mock

from hypothesis import given
from hypothesis import strategies as st

from battodo.tui.edit import Edit

# Few texts, so that two reads of a task share some. One text can be empty.
STORED = st.lists(st.sampled_from(['', 'a', 'b']), min_size=7, max_size=7)


class EditTests(TestCase):
    """Property tests for battodo.tui.edit.Edit."""

    @given(STORED, STORED, STORED)
    def test_over(
        t, before: list[str], typed: list[str], after: list[str]
    ) -> None:
        unchanged = Edit.of_task('a-list', a_stored(before))
        names = [field.name for field in fields(unchanged.stored)]
        texts: dict[str, Any] = dict(zip(names, typed))
        edit = replace(unchanged, **texts)

        ret = edit.over('a-list', a_stored(after))

        for name, old, own, new in zip(names, before, typed, after):
            with t.subTest(name):
                written = ret.given(name, empty='')
                # A write changes a field only to what the user typed.
                t.assertEqual(
                    new if written is None else written,
                    own if own != old else new,
                )
                t.assertIn(written, (None, own))


def a_stored(texts: list[str]) -> Mock:
    """A stored task with a text for each field that a form changes."""
    title, *rest, description = texts
    values = dict(zip(('DUE', 'P', 'TAGS', 'LOE', 'REPEAT'), rest))
    return Mock(
        spec=['task_id', 'title', 'fields', 'description'],
        task_id='ab12cd',
        title=title,
        fields=values,
        description=description or None,
    )
