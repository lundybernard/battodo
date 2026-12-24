"""The journal records that the tests write, and the lists they replay to.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

import json
from pathlib import Path
from typing import Any

from battodo.list_text import ListText
from battodo.parser import TodoDocument
from battodo.projection import Projection

# The envelope of a record that a test writes by hand. A test can replace
# a part of it.
ENVELOPE = {
    'seq': 1,
    'event_id': 'ffff-1',
    'stream_id': 'task/aa11aa',
    'stream_seq': 1,
    'type': 'TaskUpdated',
    'schema_version': 1,
    'occurred_at': '2026-08-05T17:30:00.123456+00:00',
    'recorded_at': '2026-08-05T17:30:00.123456+00:00',
    'metadata': {'actor': 'agent', 'source_file': 'a-list.md'},
    'payload': {},
}
# The task lines of the list that a replay starts from.
PARENT = '- [ ] A parent [DUE:2026-10-02] [REPEAT:7d] [ID:parent]'
CHILD = '  - [ ] A child [ID:child1]'
TASK = '- [ ] A task [P:3] [ID:atask1]'


def write_journal(source: Path, records: list[dict[str, Any]]) -> None:
    """Write the journal of `source` as one JSON line for each record."""
    path = source / '.journal' / 'log.jsonl'
    path.parent.mkdir(exist_ok=True)
    path.write_text(''.join(json.dumps(record) + '\n' for record in records))


def an_import(name: str, text: str, **envelope: Any) -> dict[str, Any]:
    """The import record of a list whose tasks all have ids."""
    doc = TodoDocument(text)
    owned = set().union(*(task.block for task in doc.tasks))
    snapshot = {
        'name': name,
        'header': doc.lines[: min(owned)],
        'footer': doc.lines[max(owned) + 1 :],
        'children': [task.snapshot for task in doc.tasks],
    }
    return {
        'event_id': f'import-{name}',
        'stream_id': f'list/{name}',
        'type': 'ListImported',
        'occurred_at': '2026-10-01T00:00:00+00:00',
        'payload': {'snapshot': snapshot},
        **envelope,
    }


def a_list(*lines: str) -> str:
    """The text of a list that holds `lines` between header and footer."""
    return '\n'.join(['## Open', '', *lines, '', '## Done', ''])


def a_record(kind: str, stream: str, **payload: Any) -> dict[str, Any]:
    """One record on the stream of a task, one day after the import."""
    return {
        'event_id': f'{kind}-{stream}',
        'stream_id': f'task/{stream}',
        'type': kind,
        'occurred_at': '2026-10-02T08:30:00.000001+00:00',
        'payload': payload,
    }


def replayed(events: list[dict[str, Any]]) -> dict[str, str]:
    """The text that the replay of `events` gives for each list."""
    return {
        name: ListText(state).text
        for name, state in Projection(events).lists.items()
    }
