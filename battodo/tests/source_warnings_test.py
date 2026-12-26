from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch, sentinel

from ..source_warnings import get_journal_warning, get_list_warnings

SRC = 'battodo.source_warnings'


class GetJournalWarningTests(TestCase):
    """Unit tests for battodo.source_warnings.get_journal_warning."""

    def setUp(t):
        patcher = patch(f'{SRC}.TodoSource', autospec=True)
        t.TodoSource = patcher.start()
        t.addCleanup(patcher.stop)
        t.journal = Mock(spec=['path', 'unreadable'], path=Path('a-journal'))
        t.TodoSource.from_config.return_value = Mock(
            spec=['journal'], journal=t.journal
        )

    def test_unreadable_lines(t):
        t.journal.unreadable = '2, 5'

        ret = get_journal_warning(sentinel.conf, call='get_history')

        t.assertEqual(
            ret, 'warning: a-journal: skipped each unreadable line: 2, 5'
        )
        t.TodoSource.from_config.assert_called_once_with(sentinel.conf)

    def test_whole_journal(t):
        t.journal.unreadable = ''
        ret = get_journal_warning(sentinel.conf, call='get_history')
        t.assertIsNone(ret)

    def test_other_call(t):
        ret = get_journal_warning(sentinel.conf, call='get_view')

        t.assertIsNone(ret)
        t.TodoSource.from_config.assert_not_called()


class GetListWarningsTests(TestCase):
    """Unit tests for battodo.source_warnings.get_list_warnings."""

    def setUp(t):
        for target in ('SourceReplay', 'TodoSource', '_journal_warning'):
            patcher = patch(f'{SRC}.{target}', autospec=True)
            setattr(t, target, patcher.start())
            t.addCleanup(patcher.stop)
        t.source = Mock(
            spec=['journal', 'imported'],
            journal=sentinel.journal,
            imported=True,
        )
        t.TodoSource.from_config.return_value = t.source
        t.SourceReplay.return_value.warnings = ['a list warning']
        t._journal_warning.return_value = 'a journal warning'

    def test_write(t):
        """`get_journal_warning` gives a write its journal warning."""
        ret = get_list_warnings(sentinel.conf, call='add_item')

        t.assertEqual(ret, ['a list warning'])
        t.TodoSource.from_config.assert_called_once_with(sentinel.conf)
        t.SourceReplay.assert_called_once_with(t.source)

    def test_unreadable_lines(t):
        ret = get_list_warnings(sentinel.conf, call='get_view')

        t.assertEqual(ret, ['a journal warning', 'a list warning'])
        # One source: both kinds of warning come from the same read.
        t.TodoSource.from_config.assert_called_once_with(sentinel.conf)
        t._journal_warning.assert_called_once_with(sentinel.journal)

    def test_whole_journal(t):
        t._journal_warning.return_value = None
        ret = get_list_warnings(sentinel.conf, call='get_view')
        t.assertEqual(ret, ['a list warning'])

    def test_no_import(t):
        t.source.imported = False
        t.SourceReplay.return_value.warnings = []

        ret = get_list_warnings(sentinel.conf, call='get_view')

        t.assertEqual(ret, [])

    def test_other_call(t):
        ret = get_list_warnings(sentinel.conf, call='get_history')

        t.assertEqual(ret, [])
        t.TodoSource.from_config.assert_not_called()
