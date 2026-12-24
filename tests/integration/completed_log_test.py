"""Contract tests for the completed log, against a real file."""

from unittest import TestCase

from battodo.completed_log import CompletedLog
from tests.integration.lists_test import source_dir


class CompletedLogTests(TestCase):
    """Contract tests for battodo.completed_log.CompletedLog."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        t.cl = CompletedLog(t.source)
        t.path = t.source / 'completed.md'

    def test_append(t) -> None:
        with t.subTest('a log not there yet is created to hold them'):
            t.cl.append(['a record', 'another record'])
            ret = t.path.read_text(encoding='utf-8')
            t.assertEqual(ret, 'a record\nanother record\n')

        with t.subTest('a log that ends mid-line gains a newline first'):
            t.path.write_text('# A log', encoding='utf-8')

            t.cl.append(['a record'])

            ret = t.path.read_text(encoding='utf-8')
            t.assertEqual(ret, '# A log\na record\n')

        with t.subTest('no record leaves an absent log absent'):
            t.path.unlink()
            t.cl.append([])
            t.assertFalse(t.path.exists())
