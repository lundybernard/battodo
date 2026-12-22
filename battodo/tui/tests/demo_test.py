from datetime import date
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, Mock, call, patch

from ..demo import DemoLists

SRC = 'battodo.tui.demo'


class DemoListsTests(TestCase):
    """Unit tests for battodo.tui.demo.DemoLists."""

    def setUp(t) -> None:
        t.directory = MagicMock(spec=Path)
        t.demo = DemoLists(t.directory, date(2026, 8, 5))

    @patch(f'{SRC}.LISTS', {'a': 'due {today}', 'b': 'due {tomorrow}'})
    def test_write(t) -> None:
        with t.subTest('each list, with its days'):
            files = {'a.md': Mock(spec=Path), 'b.md': Mock(spec=Path)}
            t.directory.__truediv__.side_effect = files.__getitem__

            t.demo.write()

            t.assertEqual(
                t.directory.mock_calls,
                [
                    call.mkdir(parents=True),
                    call.__truediv__('a.md'),
                    call.__truediv__('b.md'),
                ],
            )
            files['a.md'].write_text.assert_called_once_with('due 2026-08-05')
            files['b.md'].write_text.assert_called_once_with('due 2026-08-06')

        with t.subTest('writes nothing into a directory that exists'):
            t.directory.reset_mock()
            t.directory.mkdir.side_effect = FileExistsError

            with t.assertRaises(FileExistsError):
                t.demo.write()

            t.directory.__truediv__.assert_not_called()

    def test__days(t) -> None:
        ret = t.demo._days
        t.assertEqual(
            ret,
            {
                'last_week': date(2026, 7, 29),
                'yesterday': date(2026, 8, 4),
                'today': date(2026, 8, 5),
                'tomorrow': date(2026, 8, 6),
                'next_week': date(2026, 8, 12),
            },
        )
