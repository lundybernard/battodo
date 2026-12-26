"""The shared rules, fixture, and check of the refusal order tests.

An input or a configured value can break several rules, and the call names
one of them.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

import re
from collections.abc import Callable, Mapping
from datetime import datetime
from itertools import combinations_with_replacement
from pathlib import Path
from shutil import copytree, rmtree
from tempfile import TemporaryDirectory
from types import MappingProxyType
from typing import Any, NamedTuple
from unittest import TestCase

from battodo.journal import Journal
from battodo.lib import RefusalError
from tests.environment import TZ, configured
from tests.sources import held, make_source
from tests.sources import write as write_list

NOW = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)
A_LIST = """\
# A list

## Open

- [ ] A task [P:1] [ID:ta01aa]
  - [ ] A subtask [LOE:1] [ID:su01aa]
- [ ] A twin [P:2] [ID:tw01aa]
- [ ] Another twin [P:3] [ID:tw02aa]
- [ ] A weekly parent [ID:we01aa]
  - [ ] A weekly subtask [REPEAT:1w] [ID:we02aa]
- [ ] An odd repeat [REPEAT:x] [ID:od01aa]
- [ ] An odd parent [REPEAT:x] [ID:od02aa]
  - [ ] An odd subtask [REPEAT:1w] [ID:od03aa]
- [ ] An open parent [ID:op01aa]
  - [x] A held subtask [ID:he01aa]
"""
B_LIST = '# B list\n\n## Open\n'


class Refusal(NamedTuple):
    """One rule: what breaks it, and the text that refuses it.

    The inputs of the call break it, or the configured values do.
    `field` is the input or the configuration item that the refusal
    names.
    """

    rule: str
    inputs: dict[str, str | bool | None]
    text: str
    settings: Mapping[str, str] = MappingProxyType({})
    field: str | None = None


MISSING = Refusal(
    'selector',
    {'selector': 'missing'},
    "no open task matches 'missing'",
    field='selector',
)
EMPTY = Refusal(
    'empty selector',
    {'selector': ''},
    "selector '' is empty: name a task by its [ID:] value, or by a part of "
    'its title',
    field='selector',
)
NO_HOME = Refusal(
    'home',
    {},
    'Could not determine home directory.',
    {'source_dir': '~no-such-user/todo'},
    field='source_dir',
)
# An option or a command of the CLI, which only the CLI names.
CLI_WORDS = re.compile(
    r'--[a-z]|\bthe command\b'
    r'|\bbtodo (view|task|list|backfill|completed|init|skill)\b'
    r'|\btask \S+ (show|history|update|done|note|add)\b'
)
# What a call of battodo.lib raises to refuse.
REFUSED = RefusalError


def source_and_fixture(t: TestCase) -> tuple[Path, Path]:
    """The path a call runs on, and the source that each run copies there."""
    tmp = TemporaryDirectory()
    t.addCleanup(tmp.cleanup)
    fixture = make_source(Path(tmp.name) / 'fixture')
    (fixture / 'a-list.md').write_text(A_LIST, encoding='utf-8')
    (fixture / 'b-list.md').write_text(B_LIST, encoding='utf-8')
    # Three more sources: one of a parked list alone, one of a list with
    # no open task, and a new one. The next one lost its lists, and the
    # last directory is no source.
    parked = make_source(fixture / 'parked')
    write_list(parked, 'parked-list', '- [ ] A parked task', parked=True)
    no_open_task = make_source(fixture / 'no-open-task')
    write_list(no_open_task, 'empty-list')
    make_source(fixture / 'new-source')
    no_lists = make_source(fixture / 'no-lists')
    close(no_lists, 'cl01aa', 'A finished task', '2026-08-01')
    (fixture / 'no-source').mkdir()
    close(fixture, 'cl01aa', 'A finished task', '2026-08-01')
    close(fixture, 'ct01aa', 'A closed twin', '2026-08-01')
    close(fixture, 'ct02aa', 'Another closed twin', '2026-08-02')
    close(fixture, 'he01aa', 'A held subtask', '2026-08-01', 'A parent')
    close(fixture, 'lo01aa', 'A lost subtask', '2026-08-01', 'A parent')
    add_below(fixture, 'lo02aa', 'A lost step', 'pa01aa')
    close(fixture, 'lo02aa', 'A lost step', '2026-08-01', 'A parent')
    return Path(tmp.name) / 'source', fixture


# A test class binds this function as its method. Its `setUp` sets
# `t.source` and `t.fixture`.
def assert_order(
    t,
    call: Callable[..., object],
    refusals: list[Refusal],
    **settings: str,
) -> None:
    """Break each rule alone, then with each later one: it refuses.

    Each pair runs on its own copy of the fixture, so a write that
    does not refuse fails its own pairs only. The label of a pair
    replaces the label of an outer `subTest`, so each outer one
    passes `case=`. `settings` are the configured values of every
    pair. The refusal holds the field of the first rule, and no word
    of the CLI.
    """
    settings = {'source_dir': str(t.source), **settings}
    for first, later in combinations_with_replacement(refusals, 2):
        with t.subTest(f'{first.rule}, then {later.rule}'):
            rmtree(t.source, ignore_errors=True)
            copytree(t.fixture, t.source)
            before = held(t.source)
            inputs = {**later.inputs, **first.inputs}
            conf = configured({**settings, **later.settings, **first.settings})

            with t.assertRaises(REFUSED) as caught:
                call(conf, NOW, **inputs)

            t.assertEqual(str(caught.exception), first.text)
            t.assertEqual(caught.exception.field, first.field)
            t.assertNotRegex(str(caught.exception), CLI_WORDS)
            t.assertEqual(held(t.source), before)


def close(
    source: Path,
    task_id: str,
    title: str,
    day: str,
    parent: str | None = None,
) -> None:
    """Record the completion of a task, a subtask where a parent is named."""
    payload = {
        'delta': {'done': [False, True]},
        'snapshot': snapshot(task_id, title),
        'ancestry': title if parent is None else f'{parent} > {title}',
        'completed_on': day,
    }
    record(source, 'TaskCompleted', task_id, payload)


def add_below(source: Path, task_id: str, title: str, parent_id: str) -> None:
    """Record the add of a subtask, which names its parent by id."""
    payload = {
        'delta': {'ID': [None, task_id]},
        'snapshot': snapshot(task_id, title),
        'parent': parent_id,
    }
    record(source, 'TaskAdded', task_id, payload)


def snapshot(task_id: str, title: str) -> dict[str, Any]:
    """The open task of a-list that an event records."""
    return {
        'title': title,
        'done': False,
        'fields': {'ID': task_id},
        'list': 'a-list',
    }


def record(
    source: Path,
    event_type: str,
    task_id: str,
    payload: dict[str, Any],
) -> None:
    """Append an event of a task of a-list to the journal."""
    Journal(source).append(
        event_type,
        f'task/{task_id}',
        payload,
        actor='agent',
        source_file='a-list.md',
    )
