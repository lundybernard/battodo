from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, PropertyMock, call, patch, sentinel

from ..completed_log import CompletedLog
from .samples import SOURCE

SRC = 'battodo.completed_log'


class CompletedLogTests(TestCase):
    """Unit tests for battodo.completed_log.CompletedLog."""

    def setUp(t) -> None:
        t.cl = CompletedLog(SOURCE)

    def test_path(t) -> None:
        ret = t.cl.path
        t.assertEqual(ret, SOURCE / 'completed.md')

    @patch(f'{SRC}.read_utf8', autospec=True)
    @patch.object(CompletedLog, 'path', new_callable=PropertyMock)
    def test_lead(t, path: PropertyMock, read_utf8: MagicMock) -> None:
        log = MagicMock(spec=Path)
        log.exists.return_value = True
        path.return_value = log

        cases = {
            'a log that ends on a newline': ('# A log\n', ''),
            'an empty log': ('', ''),
            'a log that ends mid-line gains a newline': ('# A log', '\n'),
        }
        for name, (text, expected) in cases.items():
            with t.subTest(name):
                read_utf8.reset_mock()
                read_utf8.return_value = text

                ret = t.cl.lead

                t.assertEqual(ret, expected)
                read_utf8.assert_called_once_with(log)

        with t.subTest('a log that is not there yet'):
            log.exists.return_value = False
            read_utf8.reset_mock()

            ret = t.cl.lead

            t.assertEqual(ret, '')
            read_utf8.assert_not_called()

    @patch('battodo.completed_log.write_all', autospec=True)
    @patch('battodo.completed_log.append_to', autospec=True)
    @patch.object(CompletedLog, 'lead', '\n')
    def test_appended(t, append_to: MagicMock, write_all: MagicMock) -> None:
        opened = append_to.return_value
        opened.__enter__.return_value = sentinel.handle
        opened.__exit__.return_value = None

        with t.subTest('the entries, after the lead, before the block'):
            with t.cl.appended(['a record', 'another record']):
                before_block = [*write_all.mock_calls]
                opened.__exit__.assert_not_called()

            text = '\na record\nanother record\n'
            t.assertEqual(before_block, [call(sentinel.handle, text)])
            append_to.assert_called_once_with(SOURCE / 'completed.md')

        with t.subTest('no entry: the block runs, and the log stays closed'):
            append_to.reset_mock()
            ran = []

            with t.cl.appended([]):
                ran.append('the block')

            t.assertEqual(ran, ['the block'])
            append_to.assert_not_called()
