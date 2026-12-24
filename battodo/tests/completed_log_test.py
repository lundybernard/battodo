from io import TextIOWrapper
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, PropertyMock, patch

from ..completed_log import CompletedLog
from .samples import SOURCE


class CompletedLogTests(TestCase):
    """Unit tests for battodo.completed_log.CompletedLog."""

    def setUp(t) -> None:
        t.cl = CompletedLog(SOURCE)

    def test_path(t) -> None:
        ret = t.cl.path
        t.assertEqual(ret, SOURCE / 'completed.md')

    @patch.object(CompletedLog, 'path', new_callable=PropertyMock)
    def test_lead(t, path: PropertyMock) -> None:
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
                log.read_text.return_value = text
                ret = t.cl.lead
                t.assertEqual(ret, expected)

        with t.subTest('a log that is not there yet'):
            log.exists.return_value = False
            log.read_text.reset_mock()

            ret = t.cl.lead

            t.assertEqual(ret, '')
            log.read_text.assert_not_called()

    @patch.object(CompletedLog, 'lead', new_callable=PropertyMock)
    @patch.object(CompletedLog, 'path', new_callable=PropertyMock)
    def test_append(t, path: PropertyMock, lead: PropertyMock) -> None:
        log = MagicMock(spec=Path)
        handle = MagicMock(spec=TextIOWrapper)
        log.open.return_value.__enter__.return_value = handle
        path.return_value = log
        lead.return_value = '\n'

        with t.subTest('the entries, after the lead, one per line'):
            t.cl.append(['a record', 'another record'])

            log.open.assert_called_once_with('a', encoding='utf-8')
            handle.write.assert_called_once_with(
                '\na record\nanother record\n'
            )

        with t.subTest('no entry: the log is not opened'):
            log.open.reset_mock()
            t.cl.append([])
            log.open.assert_not_called()
