"""Contract tests for how often a change to a task reads each list."""

from functools import partial
from pathlib import Path
from typing import Any
from unittest import TestCase
from unittest.mock import patch

from battodo.lib import (
    add_item,
    add_subtask,
    annotate_item,
    complete_item,
    update_item,
)
from tests.environment import NOW, configured
from tests.sources import source_dir, write


class ListReadTests(TestCase):
    """Contract tests for the list reads of the battodo.lib task changes."""

    def test_reads(t) -> None:
        """Two reads of each list, and one more of each list it writes.

        The write reads each list, and compares each new text with its
        file. The receipt then reads each list for the task.
        """
        cases = {
            'an add writes its list': (
                partial(add_item, list_name='a-list', title='A new task'),
                3,
                2,
            ),
            'a subtask writes the list of its parent': (
                partial(add_subtask, selector='aa01aa', title='A new task'),
                3,
                2,
            ),
            'a note writes the list of its task': (
                partial(annotate_item, selector='aa01aa', text='A note'),
                3,
                2,
            ),
            'a move writes both lists': (
                partial(update_item, selector='bb02bb', list_name='a-list'),
                3,
                3,
            ),
            'a completion writes the list of its task': (
                partial(complete_item, selector='bb02bb'),
                2,
                3,
            ),
            'a reopen writes the list of its record': (
                partial(update_item, selector='cc03cc'),
                2,
                3,
            ),
        }

        for label, (change, a_list, b_list) in cases.items():
            with t.subTest(label):
                source = source_dir(t)
                conf: Any = configured({'source_dir': str(source)})
                write(source, 'a-list', '- [ ] A task [ID:aa01aa]')
                write(
                    source,
                    'b-list',
                    '- [ ] Another task [ID:bb02bb]',
                    '- [ ] A closed task [ID:cc03cc]',
                )
                complete_item(conf, NOW, front_end='cli', selector='cc03cc')

                with patch.object(
                    Path,
                    'read_text',
                    autospec=True,
                    side_effect=Path.read_text,
                ) as read_text:
                    change(conf, NOW, front_end='cli')

                read = [call.args[0].stem for call in read_text.mock_calls]
                t.assertEqual(read.count('a-list'), a_list)
                t.assertEqual(read.count('b-list'), b_list)
