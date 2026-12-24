"""Contract tests for the completed log, against a real file."""

from collections.abc import Iterator
from unittest import TestCase
from unittest.mock import MagicMock

from battodo.completed_log import CompletedLog
from tests.sources import source_dir


class CompletedLogTests(TestCase):
    """Contract tests for battodo.completed_log.CompletedLog."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        t.cl = CompletedLog(t.source)
        t.path = t.source / 'completed.md'

    def test_appended(t) -> None:
        with t.subTest('a log not there yet is created to hold them'):
            with t.cl.appended(['a record', 'another record']):
                ret = t.path.read_text(encoding='utf-8')

            t.assertEqual(ret, 'a record\nanother record\n')

        with t.subTest('a log that ends mid-line gains a newline first'):
            t.path.write_text('# A log', encoding='utf-8')

            with t.cl.appended(['a record']):
                ret = t.path.read_text(encoding='utf-8')

            t.assertEqual(ret, '# A log\na record\n')

        with t.subTest('a record that joins the log during an append stays'):
            t.path.write_text('# A log\n', encoding='utf-8')

            def interrupted() -> Iterator[str]:
                with CompletedLog(t.source).appended(['another record']):
                    yield 'a record'

            entries = MagicMock(spec=list)
            entries.__len__.return_value = 1
            entries.__iter__.side_effect = interrupted

            with t.cl.appended(entries):
                ret = t.path.read_text(encoding='utf-8')

            t.assertEqual(ret, '# A log\nanother record\na record\n')
