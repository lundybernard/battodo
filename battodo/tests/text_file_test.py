from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock

from ..text_file import RefusalError, read_utf8


class ReadUtf8Tests(TestCase):
    """Unit tests for battodo.text_file.read_utf8."""

    def setUp(t) -> None:
        t.path = Mock(spec=Path)

    def test_text(t) -> None:
        t.path.read_text.return_value = 'the text'

        ret = read_utf8(t.path)

        t.assertEqual(ret, 'the text')
        t.path.read_text.assert_called_once_with(encoding='utf-8')

    def test_undecodable(t) -> None:
        t.path.read_text.side_effect = UnicodeDecodeError(
            'utf-8', b'\xff', 0, 1, 'a reason'
        )

        with t.assertRaises(RefusalError) as caught:
            read_utf8(t.path)

        t.assertEqual(
            str(caught.exception),
            "'utf-8' codec can't decode byte 0xff in position 0: a reason",
        )
        t.assertIsNone(caught.exception.field)
