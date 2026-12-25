"""CLI tests for the `metadata` of a record, which decides nothing.

Two sources hold the same lists and the same journal, apart from the
`metadata` of each record. Every command then gives the same answer on
both, and leaves the same files.
"""

from datetime import datetime
from pathlib import Path
from typing import Any
from unittest import TestCase
from unittest.mock import patch

from battodo.journal import Journal
from tests.environment import CLOCK, SOURCE_VAR, TZ
from tests.import_script import files
from tests.journals import a_list, an_import, write_journal
from tests.sources import source_dir

from .cli_runner import run_cli

FROZEN = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)
A_LIST = a_list(
    '- [ ] An open task [P:3] [ID:ot01ab]',
    '- [ ] A closed task [P:3] [ID:ct01ab]',
)
# These give the journal its records before the comparison.
EARLIER = [
    ['task', 'ot01ab', 'note', 'A note'],
    ['task', 'ct01ab', 'done'],
]
READS = [
    ['view'],
    ['view', '--format', 'json'],
    ['task', 'ot01ab', 'show'],
    ['task', 'ot01ab', 'show', '--format', 'json'],
    ['task', 'ot01ab', 'history'],
    ['task', 'ct01ab', 'history', '--format', 'json'],
    ['completed'],
    ['completed', '--format', 'json'],
]
# In this order, each one changes the source.
WRITES = [
    ['backfill'],
    ['list', 'a-list', 'add', 'A new task'],
    ['task', 'ot01ab', 'update', '-p', '5'],
    ['task', 'ot01ab', 'note', 'Another note'],
    ['task', 'ot01ab', 'done', '--scratch'],
    ['task', 'ct01ab', 'update'],
    ['task', 'ct01ab', 'add', 'A new step'],
    ['list', 'b-list', 'create'],
    ['list', 'a-list', 'update', '--title', 'A new title'],
]


class RecordMetadataTests(TestCase):
    """CLI tests for each command, on records that differ in `metadata`."""

    maxDiff = None

    def setUp(t) -> None:
        clock = t.enterContext(patch(CLOCK, autospec=True))
        clock.now.return_value = FROZEN
        new_task_id = patch('battodo.lists.new_task_id', autospec=True)
        t.new_task_id = t.enterContext(new_task_id)

    def test_metadata(t) -> None:
        # A source whose records hold the metadata of this version.
        imported = [an_import('a-list', A_LIST)]
        seeded = a_source(t, imported, {'a-list': A_LIST})
        for args in EARLIER:
            run(seeded, args)
        records = Journal(seeded).events
        texts = files(seeded)
        expected = t.answers(records, texts)

        others: dict[str, dict[str, Any]] = {
            'an unknown front end': {
                'metadata': {'actor': 'a-writer', 'front_end': 'web'}
            },
            'a text': {'metadata': 'a text'},
            'a null': {'metadata': None},
            'no metadata': {},
        }
        for name, metadata in others.items():
            with t.subTest(name):
                changed = [
                    without(record, 'metadata') | metadata
                    for record in records
                ]  # fmt: skip

                ret = t.answers(changed, texts)

                t.assertEqual(ret, expected)

        with t.subTest('each write adds a record, and no command fails'):
            codes = {code for _, (*_, code), *_ in expected}
            counts = [len(added) for *_, added in expected[len(READS) - 1 :]]
            t.assertEqual(len(records), 1 + len(EARLIER))
            t.assertEqual(codes, {0})
            t.assertEqual(counts, sorted(set(counts)))

    def answers(
        t, records: list[dict[str, Any]], texts: dict[str, str]
    ) -> list[tuple[Any, ...]]:
        """What each command prints on the source, and what it leaves."""
        t.new_task_id.side_effect = ['nt01ab', 'ns01ab', 'nl01ab']
        source = a_source(t, records, texts)
        known = len(records)
        return [
            (
                args,
                run(source, args),
                files(source),
                new_records(source, known),
            )
            for args in READS + WRITES
        ]


def a_source(
    t: TestCase, records: list[dict[str, Any]], texts: dict[str, str]
) -> Path:
    """A source with these records, and with each text in its file."""
    source = source_dir(t)
    write_journal(source, records)
    for name, text in texts.items():
        (source / f'{name}.md').write_text(text, encoding='utf-8')
    return source


def run(source: Path, args: list[str]) -> tuple[str, str, Any]:
    """Run one command, with the path of the source masked."""
    out, err, code = run_cli(args, {SOURCE_VAR: str(source)})
    return (
        out.replace(str(source), '<source>'),
        err.replace(str(source), '<source>'),
        code,
    )


def new_records(source: Path, known: int) -> list[dict[str, Any]]:
    """Each record after the first `known`, with its metadata.

    A record leaves out the values that differ from run to run.
    """
    varying = ('event_id', 'occurred_at', 'recorded_at')
    records = Journal(source).events[known:]
    return [without(record, *varying) for record in records]


def without(record: dict[str, Any], *keys: str) -> dict[str, Any]:
    """The record without these keys."""
    return {key: record[key] for key in record.keys() - {*keys}}
