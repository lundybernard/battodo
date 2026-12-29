from unittest import TestCase

from ..form_page import _HINTS
from ..form_table import FORMS, OUTCOMES
from ..labels import HEADINGS, LABELS


class FormsTests(TestCase):
    """Contract tests for battodo.tui.form_table.FORMS."""

    def test_lines(t) -> None:
        ret = {name for names in FORMS.values() for name in names}
        # A form draws each line by its label and its hint.
        t.assertLessEqual(ret, LABELS.keys() & _HINTS.keys())

    def test_headings(t) -> None:
        ret = FORMS.keys()
        t.assertLessEqual(ret, HEADINGS.keys())


class OutcomesTests(TestCase):
    """Contract tests for battodo.tui.form_table.OUTCOMES."""

    def test_rows(t) -> None:
        ret = OUTCOMES.keys()
        # The keys of a task page open the form at these rows.
        t.assertLessEqual({'done', 'scratched'}, ret)
