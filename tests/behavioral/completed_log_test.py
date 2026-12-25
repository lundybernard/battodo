"""Behavioral tests for the completed log, through a write."""

from typing import Any
from unittest import TestCase

from battodo.lib import annotate_item, complete_item
from tests.environment import NOW, configured
from tests.sources import source_dir, write


class AnnotateItemTests(TestCase):
    """Behavioral tests for battodo.lib.annotate_item, on the completed log."""

    def test_completed_log(t) -> None:
        with t.subTest('no record leaves an absent log absent'):
            source = source_dir(t)
            write(source, 'a-list', '- [ ] A task [ID:ta01ab]')
            conf: Any = configured({'source_dir': str(source)})

            annotate_item(
                conf, NOW, front_end='cli', selector='ta01ab', text='A note'
            )

            t.assertFalse((source / 'completed.md').exists())


class CompleteItemTests(TestCase):
    """Behavioral tests for battodo.lib.complete_item, on the completed log."""

    def test_completed_log(t) -> None:
        with t.subTest('a log that ends mid-line gains a newline first'):
            source = source_dir(t)
            write(source, 'a-list', '- [ ] A task [ID:ta01ab]')
            log = source / 'completed.md'
            log.write_text('# A log', encoding='utf-8')
            conf: Any = configured({'source_dir': str(source)})

            complete_item(conf, NOW, front_end='cli', selector='ta01ab')

            t.assertEqual(
                log.read_text(encoding='utf-8'),
                '# A log\n2026-08-05 | a-list | DONE | A task\n',
            )
