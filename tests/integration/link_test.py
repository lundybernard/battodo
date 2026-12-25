"""Contract tests for a write at a path where a symbolic link stands.

A link can take the place of a file after `TodoSource.refuse_links` ran.
"""

from collections.abc import Callable
from errno import ELOOP
from os import strerror
from pathlib import Path
from unittest import TestCase

from battodo.completed_log import CompletedLog
from battodo.journal import Event, Journal
from battodo.lists import TodoSource
from tests.sources import empty_dir, held, source_dir


class LinkedPathTests(TestCase):
    """Contract tests for each file that btodo appends to or creates."""

    def setUp(t) -> None:
        t.outside = empty_dir(t)
        t.target = t.outside / 'outside.md'

    def test_append(t) -> None:
        source = source_dir(t)
        appends: dict[Path, Callable[[], None]] = {
            Journal(source).path: lambda: append_event(source),
            CompletedLog(source).path: lambda: append_entry(source),
        }
        for path, append in appends.items():
            path.unlink(missing_ok=True)
            path.symlink_to(t.target)
            refusal = OSError(ELOOP, strerror(ELOOP), str(path))
            for name in ('no target', 'a target'):
                if name == 'a target':
                    t.target.write_text('a text outside\n', encoding='utf-8')
                before = held(t.outside)
                with t.subTest(name, path=path.name):
                    with t.assertRaises(OSError) as caught:
                        append()

                    t.assertEqual(str(caught.exception), str(refusal))
                    t.assertEqual(held(t.outside), before)
            t.target.unlink(missing_ok=True)

    def test_initialize(t) -> None:
        for name in ('.journal', '.journal/log.jsonl'):
            with t.subTest(name):
                source = empty_dir(t)
                path = source / name
                path.parent.mkdir(exist_ok=True)
                path.symlink_to(t.target)

                with t.assertRaises(FileExistsError) as caught:
                    TodoSource(source).initialize()

                t.assertEqual(caught.exception.filename, str(path))
                t.assertEqual([*t.outside.iterdir()], [])


def append_event(source: Path) -> None:
    """Append one event to the journal of the source."""
    event = Event('TaskAnnotated', 'task/ta01ab', {'attrs': {}})
    Journal(source).extend([event], actor='agent', source_file='a-list.md')


def append_entry(source: Path) -> None:
    """Append one entry to the completed log of the source."""
    with CompletedLog(source).appended(['an entry']):
        pass
