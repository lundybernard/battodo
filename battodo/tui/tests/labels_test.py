from unittest import TestCase
from unittest.mock import patch

from ..labels import LABEL_WIDTH, LABELS, mark


class LabelsTests(TestCase):
    """Unit tests for battodo.tui.labels.LABELS."""

    def test_width(t) -> None:
        for name, label in LABELS.items():
            with t.subTest(name):
                # The gap holds the ` !` of a refused field.
                t.assertLessEqual(len(f'{label} !'), LABEL_WIDTH)


class MarkTests(TestCase):
    """Unit tests for battodo.tui.labels.mark."""

    @patch.dict(LABELS, {'a_field': 'A label'})
    def test_width(t) -> None:
        ret = mark('a_field')
        t.assertEqual(ret, 'A label      ')
