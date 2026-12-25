"""Behavioral tests for the author that each write of battodo.lib names."""

from collections.abc import Callable
from functools import partial
from itertools import product
from pathlib import Path
from typing import Any
from unittest import TestCase

from battodo.conf import GlobalConfig
from battodo.lib import (
    RefusalError,
    add_item,
    add_subtask,
    annotate_item,
    backfill_items,
    complete_item,
    create_list,
    update_item,
    update_list,
)
from tests.environment import NOW, configured
from tests.journals import a_list, an_import, write_journal
from tests.sources import held, source_dir

# No task has an add date, so a backfill stamps each open one.
A_LIST = a_list(
    '- [ ] An open task [P:3] [ID:ot01ab]',
    '- [ ] A closed task [P:3] [ID:ct01ab]',
)


class AuthorTests(TestCase):
    """Behavioral tests for the author of each write of battodo.lib."""

    def test_unknown_front_end(t) -> None:
        source = a_source(t)
        before = held(source)
        unknown: tuple[Any, ...] = ('web', '', None)
        writes = writes_of(source_conf(source))
        for (name, write), front_end in product(writes.items(), unknown):
            with t.subTest(name, front_end=front_end):
                with t.assertRaises(RefusalError) as caught:
                    write(front_end=front_end)

                t.assertEqual(
                    str(caught.exception),
                    f'unknown front end {front_end!r}; choose one of cli, tui',
                )
                t.assertEqual(caught.exception.field, 'front_end')
                t.assertEqual(held(source), before)


def a_source(t: TestCase) -> Path:
    """A source that the journal gives, with an open and a closed task."""
    source = source_dir(t)
    write_journal(source, [an_import('a-list', A_LIST)])
    (source / 'a-list.md').write_text(A_LIST, encoding='utf-8')
    complete_item(source_conf(source), NOW, front_end='cli', selector='ct01ab')
    return source


def source_conf(source: Path, **settings: str) -> Any:
    """The configured values of a run on `source`."""
    return configured({'source_dir': str(source), **settings})


def writes_of(conf: GlobalConfig) -> dict[str, Callable[..., object]]:
    """Each write of the door, with every input but its front end.

    Each one changes the source of `a_source`.
    """
    door: Any = conf
    update = partial(update_item, door, NOW)
    return {
        'a new task': partial(
            add_item, door, NOW, list_name='a-list', title='A new task'
        ),
        'a new subtask': partial(
            add_subtask, door, NOW, selector='ot01ab', title='A new step'
        ),
        'an update': partial(update, selector='ot01ab', priority='5'),
        'a reopen': partial(update, selector='ct01ab'),
        'a close': partial(complete_item, door, NOW, selector='ot01ab'),
        'a note': partial(
            annotate_item, door, NOW, selector='ot01ab', text='A note'
        ),
        'a new list': partial(create_list, door, list_name='b-list'),
        'an edit of a list': partial(
            update_list, door, list_name='a-list', title='A new title'
        ),
        'a backfill': partial(backfill_items, door, NOW),
    }
