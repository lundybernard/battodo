"""Behavioral tests for a blank title, in each write that takes one."""

from collections.abc import Callable
from functools import partial
from itertools import product
from typing import Any
from unittest import TestCase

from battodo.lib import (
    RefusalError,
    add_item,
    add_subtask,
    complete_item,
    create_list,
    update_item,
    update_list,
)
from tests.environment import NOW, configured
from tests.sources import held, source_dir

# The last two are U+00A0 NO-BREAK SPACE and U+3000 IDEOGRAPHIC SPACE.
BLANKS = ('', ' ', '\t ', '\u00a0', '\u3000')


class BlankTitleTests(TestCase):
    """Behavioral tests for the title of each write of battodo.lib."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        conf: Any = configured({'source_dir': str(t.source)})
        create_list(conf, front_end='cli', list_name='a-list')
        for title in ('An open task', 'A closed task'):
            add_item(
                conf, NOW, front_end='cli', list_name='a-list', title=title
            )
        complete_item(conf, NOW, front_end='cli', selector='A closed task')
        t.conf = conf

    def test_refusal(t) -> None:
        update = partial(update_item, t.conf, NOW)
        writes: dict[str, Callable[..., object]] = {
            'a new task': partial(add_item, t.conf, NOW, list_name='a-list'),
            'a new subtask': partial(
                add_subtask, t.conf, NOW, selector='An open task'
            ),
            'an open task': partial(update, selector='An open task'),
            'a closed task': partial(update, selector='A closed task'),
            'a new list': partial(create_list, t.conf, list_name='b-list'),
            'a list': partial(update_list, t.conf, list_name='a-list'),
        }
        before = held(t.source)
        for (name, write), title in product(writes.items(), BLANKS):
            with t.subTest(name, title=title):
                with t.assertRaises(RefusalError) as caught:
                    write(front_end='cli', title=title)

                t.assertEqual(
                    str(caught.exception),
                    f'title must hold text, not {title!r}',
                )
                t.assertEqual(caught.exception.field, 'title')
                t.assertEqual(held(t.source), before)
