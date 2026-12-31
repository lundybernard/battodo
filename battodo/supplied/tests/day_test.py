from datetime import date
from unittest import TestCase
from unittest.mock import MagicMock, PropertyMock, patch, sentinel

from ..day import RefusalError, SuppliedDay

SRC = 'battodo.supplied.day'


class SuppliedDayTests(TestCase):
    """Unit tests for battodo.supplied.SuppliedDay."""

    def setUp(t) -> None:
        t.sd = SuppliedDay('a day', 'a text')

    @patch.object(SuppliedDay, '_parsed', new_callable=PropertyMock)
    def test_checked(t, parsed: PropertyMock) -> None:
        with t.subTest('the day as read'):
            parsed.return_value = date(2026, 7, 20)
            ret = t.sd.checked
            t.assertEqual(ret, date(2026, 7, 20))

        with t.subTest('a text that does not read is refused'):
            parsed.reset_mock()
            parsed.return_value = None

            with t.assertRaises(RefusalError) as caught:
                _ = t.sd.checked

            t.assertEqual(
                str(caught.exception),
                "a day must be an ISO date, not 'a text'",
            )
            t.assertEqual(caught.exception.field, 'date')

        with t.subTest('an empty text is refused, not read as none'):
            t.sd._raw_text = ''

            with t.assertRaises(RefusalError) as empty:
                _ = t.sd.checked

            t.assertEqual(
                str(empty.exception), "a day must be an ISO date, not ''"
            )

        with t.subTest('none where none is supplied'):
            t.sd._raw_text = None
            ret = t.sd.checked
            t.assertIsNone(ret)

    @patch(f'{SRC}.parse_date', autospec=True)
    def test__parsed(t, parse_date: MagicMock) -> None:
        parse_date.return_value = sentinel.day

        ret = t.sd._parsed

        parse_date.assert_called_once_with('a text')
        t.assertIs(ret, sentinel.day)
