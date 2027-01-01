"""Property tests for the values that a caller supplies."""

from unittest import TestCase

from hypothesis import given
from hypothesis import strategies as st

from battodo.refusal import RefusalError
from battodo.supplied import SuppliedAttributes, SuppliedDescription
from battodo.supplied.text import LineText

from .mutate.inputs import ATTRIBUTE_KEY, attribute_values

PLAIN = st.text(st.characters(exclude_categories=['Cc']))
CONTROL = st.characters(categories=['Cc'])


class LineTextTests(TestCase):
    """Property tests for battodo.supplied.text.LineText."""

    @given(PLAIN)
    def test_plain_text(t, text: str) -> None:
        ret = LineText('a name', text, 'a_field').checked
        t.assertEqual(ret, text)

    @given(PLAIN, CONTROL, PLAIN)
    def test_control_character(
        t, before: str, control: str, after: str
    ) -> None:
        text = LineText('a name', f'{before}{control}{after}', 'a_field')

        with t.assertRaises(RefusalError) as caught:
            _ = text.checked

        # The refusal goes to a terminal.
        t.assertTrue(str(caught.exception).isprintable())


class SuppliedDescriptionTests(TestCase):
    """Property tests for battodo.supplied.SuppliedDescription."""

    @given(PLAIN, CONTROL.filter(lambda control: control != '\n'), PLAIN)
    def test_control_character(
        t, before: str, control: str, after: str
    ) -> None:
        line = f'{before}{control}{after}'
        description = SuppliedDescription(f'A line.\n{line}\nA line.')

        with t.assertRaises(RefusalError) as caught:
            _ = description.lines

        t.assertTrue(str(caught.exception).isprintable())


class SuppliedAttributesTests(TestCase):
    """Property tests for battodo.supplied.SuppliedAttributes."""

    maxDiff = None

    @given(st.data())
    def test_checked(t, data: st.DataObject) -> None:
        attrs = data.draw(attribute_maps())
        optional_notes = st.one_of(st.none(), attribute_values())
        note = data.draw(optional_notes)
        text = ', '.join(f'{key}={value}' for key, value in attrs.items())
        expected = attrs if note is None else {**attrs, 'note': note}
        in_order = [*expected.items()]

        ret = SuppliedAttributes(text or None, note).checked

        # Every value comes back whole, in the order given.
        t.assertEqual([*ret.items()], in_order)


def attribute_maps() -> st.SearchStrategy[dict[str, str]]:
    """Up to four attributes, none of them keyed `note`."""
    keys = st.from_regex(ATTRIBUTE_KEY, fullmatch=True).filter(
        lambda key: key != 'note'
    )
    return st.dictionaries(keys, attribute_values(), max_size=4)
