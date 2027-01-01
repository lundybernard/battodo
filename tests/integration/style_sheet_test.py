"""Contract test for the style sheet of the terminal UI.

An install holds each file that the terminal UI needs, also without the extra
`tui`. The test reads files, because that install cannot import Textual.
"""

from unittest import TestCase

from tests.integration.textual_import_test import ROOT


class StyleSheetTests(TestCase):
    """Contract test for battodo/tui/tui.tcss."""

    def test_file(t) -> None:
        ret = (ROOT / 'tui' / 'tui.tcss').is_file()
        t.assertTrue(ret)

    def test_only_sheet(t) -> None:
        # A style beside the code of a widget hides from a reader of the sheet.
        ret = {
            path.name
            for path in (ROOT / 'tui').glob('*.py')
                if 'DEFAULT_CSS' in path.read_text(encoding='utf-8')
        }  # fmt: skip
        t.assertEqual(ret, set())
