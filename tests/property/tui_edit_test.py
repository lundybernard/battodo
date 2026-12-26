"""Property tests for a change to a stored task from the terminal UI."""

from dataclasses import fields, replace
from datetime import date
from typing import Any
from unittest import TestCase
from unittest.mock import Mock, sentinel

from hypothesis import example, given
from hypothesis import strategies as st

from battodo.lib import RefusalError
from battodo.supplied import SuppliedEdit
from battodo.tui.edit import Edit
from battodo.tui.form_box import FormBox
from battodo.tui.form_page import EditPage, Field, written_lines

# Few texts, so that two reads of a task share some. One text can be empty.
STORED = st.lists(st.sampled_from(['', 'a', 'b']), min_size=7, max_size=7)
# Random text seldom holds a line that a list reads as another thing, or two
# equal lines.
LINES = st.one_of(
    st.text(),
    st.sampled_from(
        ['', ' ', 'a', ' a', 'a\t', 'a\tb', 'None', 'a\x0cb\u2028c', 'a\rb']
        + ['- [ ] a', '- [x] a', '## a', '<!-- a', '\x1b[2J']
    ),
)
DESCRIPTIONS = st.lists(LINES, max_size=5).map('\n'.join)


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


class DescriptionTests(TestCase):
    """Property tests for the description in the form of an edit."""

    @given(DESCRIPTIONS, DESCRIPTIONS)
    @example('a', ' a\n\n')
    @example('a\tb', 'a\tb')
    def test_filled(t, before: str, typed: str) -> None:
        # A list holds no other description than this.
        stored = '\n'.join(filled_lines(before))
        edit = Edit.of_task('a-list', a_stored(['A task', *[''] * 5, stored]))
        page = EditPage(edit, 'agent', sentinel.write)
        *others, field = page.fields
        texts = {each.name: each.text for each in others}

        ret = page.filled({**texts, 'description': typed}).change

        # Only a new text gets spaces for its tabs.
        new = typed if typed == stored else typed.expandtabs(4)
        lines = filled_lines(new)
        description = ret.given('description')
        supplied = SuppliedEdit({}, None, description, date.min, None)
        try:
            written = supplied.checked_description
        except RefusalError as error:
            t.assertEqual(error.field, 'description')
        else:
            # The word that clears a field clears this one too.
            expected = [] if lines == ['None'] else lines
            is_new = stored != '\n'.join(lines)
            t.assertEqual(written, expected if is_new else None)
            if not field.reduces(typed):
                rows = [line.rstrip() for line in typed.split('\n')]
                t.assertEqual('\n'.join(rows).rstrip('\n'), '\n'.join(lines))

    @given(DESCRIPTIONS, DESCRIPTIONS)
    def test_box(t, before: str, after: str) -> None:
        stored, other = written_lines(before), written_lines(after)
        field = Field('description', 'Description', 'a hint', stored)
        box = FormBox(field, sentinel.receive)

        untouched = box.raw_text
        box.fill(other)
        ret = box.raw_text

        t.assertEqual((untouched, ret), (stored, other))


def filled_lines(text: str) -> list[str]:
    """Each line of `text` that holds more than spaces, with no outer space."""
    return [line.strip() for line in text.split('\n') if line.strip()]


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
