"""Property tests for SuppliedAttributes."""

from unittest import TestCase

from hypothesis import given
from hypothesis import strategies as st

from battodo.supplied import SuppliedAttributes

from .mutate.inputs import ATTRIBUTE_KEY, attribute_values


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
