"""Behavioral tests for the author that each write of battodo.lib names."""

from collections.abc import Callable
from functools import partial
from itertools import product
from os import environ, geteuid
from pathlib import Path
from typing import Any
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch

from battodo.conf import GlobalConfig
from battodo.journal import Journal
from battodo.lib import (
    RefusalError,
    add_item,
    add_subtask,
    annotate_item,
    backfill_items,
    complete_item,
    create_list,
    get_history,
    get_view,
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

    def test_front_end(t) -> None:
        for front_end in ('cli', 'tui'):
            source = a_source(t)
            for name, write in writes_of(source_conf(source)).items():
                with t.subTest(name, front_end=front_end):
                    known = len(Journal(source).events)

                    write(front_end=front_end)

                    named = [
                        event['metadata'].get('front_end')
                        for event in Journal(source).events[known:]
                    ]
                    t.assertTrue(named)
                    t.assertEqual(set(named), {front_end})

    def test_configured(t) -> None:
        source = a_source(t)
        writes = writes_of(source_conf(source, actor='a-writer'))
        for name, write in writes.items():
            with t.subTest(name):
                known = len(Journal(source).events)

                write(front_end='cli')

                actors = [
                    event['metadata']['actor']
                    for event in Journal(source).events[known:]
                ]
                t.assertTrue(actors)
                t.assertEqual(set(actors), {'a-writer'})

    def test_refused(t) -> None:
        source = a_source(t)
        before = held(source)
        conf = source_conf(source, actor='a writer')
        for name, write in writes_of(conf).items():
            with t.subTest(name):
                with t.assertRaises(RefusalError) as caught:
                    write(front_end='cli')

                t.assertEqual(
                    str(caught.exception),
                    'actor must hold 1 to 64 ASCII letters, digits or '
                    "._@+-, and not start with one of .@+-: 'a writer'",
                )
                t.assertEqual(caught.exception.field, 'actor')
                t.assertEqual(held(source), before)

        with t.subTest('a read does not check it'):
            view = get_view(conf, NOW, show_all=True)
            history = get_history(conf, NOW, selector='ct01ab')

            t.assertEqual(len(view.categories), 1)
            t.assertEqual(history.title, 'A closed task')

    @patch('battodo.lib.SourceLock.__enter__', autospec=True)
    @patch('battodo.author.getpwuid', autospec=True)
    def test_account(t, getpwuid: MagicMock, enter: MagicMock) -> None:
        steps: list[object] = []

        def lookup(uid: int) -> Mock:
            steps.append(uid)
            return Mock(spec=['pw_name'], pw_name='an-account')

        getpwuid.side_effect = lookup
        enter.side_effect = lambda lock: steps.append('lock')
        others = ('LOGNAME', 'USER', 'LNAME', 'USERNAME', 'SUDO_USER')
        t.enterContext(patch.dict(environ, dict.fromkeys(others, 'another')))
        source = a_source(t)
        # An empty value is no name.
        for name, write in writes_of(source_conf(source, actor='')).items():
            with t.subTest(name):
                steps.clear()

                write(front_end='cli')

                # One lookup, and it does not hold the lock.
                t.assertEqual(steps, [geteuid(), 'lock'])
                record = Journal(source).events[-1]
                t.assertEqual(record['metadata']['actor'], 'an-account')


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

    In this order, each one changes the source of `a_source`.
    """
    door: Any = conf
    update = partial(update_item, door, NOW)
    return {
        'a backfill': partial(backfill_items, door, NOW),
        'a new task': partial(
            add_item, door, NOW, list_name='a-list', title='A new task'
        ),
        'an update': partial(update, selector='ot01ab', priority='5'),
        'a note': partial(
            annotate_item, door, NOW, selector='ot01ab', text='A note'
        ),
        'a close': partial(complete_item, door, NOW, selector='ot01ab'),
        'a reopen': partial(update, selector='ct01ab'),
        'a new subtask': partial(
            add_subtask, door, NOW, selector='ct01ab', title='A new step'
        ),
        'a new list': partial(create_list, door, list_name='b-list'),
        'an edit of a list': partial(
            update_list, door, list_name='a-list', title='A new title'
        ),
    }
