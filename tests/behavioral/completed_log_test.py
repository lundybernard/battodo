"""Behavioral tests for the completed log, through a write."""

from typing import Any
from unittest import TestCase

from battodo.lib import annotate_item
from tests.environment import NOW, configured
from tests.sources import source_dir, write


class AnnotateItemTests(TestCase):
    """Behavioral tests for battodo.lib.annotate_item, on the completed log."""

    def test_completed_log(t) -> None:
        with t.subTest('no record leaves an absent log absent'):
            source = source_dir(t)
            write(source, 'a-list', '- [ ] A task [ID:ta01ab]')
            conf: Any = configured({'source_dir': str(source)})

            annotate_item(conf, NOW, selector='ta01ab', text='A note')

            t.assertFalse((source / 'completed.md').exists())
