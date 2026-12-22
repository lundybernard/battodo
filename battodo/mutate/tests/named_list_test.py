from unittest import TestCase
from unittest.mock import MagicMock, patch

from ...tests.samples import ANOTHER_PATH, LIST_PATH, SOURCE
from ..named_list import ListError, NamedList

SRC = 'battodo.mutate.named_list'


class NamedListTests(TestCase):
    """Unit tests for battodo.mutate.named_list.NamedList."""

    def setUp(t) -> None:
        t.nl = NamedList(SOURCE, 'a-list')

    def test_path(t) -> None:
        t.nl.lists = [ANOTHER_PATH, LIST_PATH]

        with t.subTest('the discovered list whose stem is the name'):
            ret = t.nl.path
            t.assertEqual(ret, LIST_PATH)

        with t.subTest('a name no list carries is refused'):
            t.nl.name = 'a-missing-list'

            with t.assertRaises(ListError) as caught:
                _ = t.nl.path

            t.assertEqual(
                str(caught.exception),
                "no list named 'a-missing-list' in /a-source; "
                'available: another-list, a-list',
            )

    @patch(f'{SRC}.discover_lists', autospec=True)
    def test_lists(t, discover_lists: MagicMock) -> None:
        # Two reads: discovery reads every list in the source.
        ret = t.nl.lists
        t.assertIs(ret, discover_lists.return_value)

        again = t.nl.lists
        t.assertIs(again, ret)
        discover_lists.assert_called_once_with(SOURCE)
