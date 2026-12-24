"""Contract tests for the replay: events in, the text of each list out.

A source here starts from import records that `an_import` builds by hand.
"""

from datetime import datetime
from operator import itemgetter
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest import TestCase

from battodo.conf import GlobalConfig, ViewConfig
from battodo.journal import Journal
from battodo.lib import add_item, annotate_item, complete_item, update_item
from battodo.list_text import ListText
from battodo.parser import TodoDocument
from battodo.projection import Projection
from tests.environment import TZ

ALPHA = (
    '# Alpha\n'
    '\n'
    '<!-- a comment -->\n'
    '## Open\n'
    '\n'
    '- [ ] One [P:3] [LOE:1] [ID:one111]\n'
    '      its description\n'
    '  - [ ] One a [LOE:1] [ID:onea11]\n'
    '    - [ ] One a deep [LOE:2] [ID:deep11]\n'
    '    - [ ] One a deeper [REPEAT:2d] [DUE:2026-08-03] [ID:deep22]\n'
    '  - [x] One b [ID:oneb11]\n'
    '- [ ] Two [P:1] [DUE:2026-08-01] [REPEAT:7d] [ID:two111]\n'
    '  - [ ] Two a [ID:twoa11]\n'
    '  - [ ] Two b [ID:twob11]\n'
    '- [ ] Three [TAGS:x,y] [ID:three1]\n'
    '\n'
    '## Notes\n'
    '\n'
    'free text\n'
)
BETA = (
    '# Beta\n'
    '\n'
    '## Open\n'
    '\n'
    '- [ ] Four [ID:four11]\n'
    '  - [ ] Four a [REPEAT:3d] [DUE:2026-08-02] [ID:foura1]\n'
    '    - [ ] Four a deep [ID:foura2]\n'
    '\n'
    '## Done\n'
)


def an_import(name: str, text: str, **envelope: Any) -> dict[str, Any]:
    """The import record of a list whose tasks all have ids.

    The one place of these tests that knows the shape of the record.
    """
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


def replayed(events: list[dict[str, Any]]) -> dict[str, str]:
    """The text that the replay of `events` gives for each list."""
    return {
        name: ListText(state).text
        for name, state in Projection(events).lists.items()
    }


# Each write: what it shows, the function of `lib`, and its inputs.
WRITES: list[tuple[str, Any, dict[str, Any]]] = [
    (
        'add with a description',
        add_item,
        {
            'list_name': 'alpha',
            'title': 'Five',
            'priority': '2',
            'description': 'x\ny',
        },
    ),
    (
        'add below a top-level task',
        add_item,
        {
            'list_name': 'alpha',
            'title': 'One c',
            'parent': 'one111',
            'loe': '1',
        },
    ),
    (
        'add below a subtask',
        add_item,
        {'list_name': 'alpha', 'title': 'Two a deep', 'parent': 'twoa11'},
    ),
    (
        'change a title',
        update_item,
        {'selector': 'onea11', 'title': 'One renamed'},
    ),
    (
        'change a description',
        update_item,
        {'selector': 'one111', 'description': 'q\nr'},
    ),
    (
        'clear a description',
        update_item,
        {'selector': 'one111', 'description': ''},
    ),
    (
        'change one field and add another',
        update_item,
        {'selector': 'three1', 'tags': 'k', 'due': '2026-09-09'},
    ),
    ('clear a field', update_item, {'selector': 'three1', 'tags': 'None'}),
    (
        'set a cleared field again',
        update_item,
        {'selector': 'three1', 'tags': 'k,l'},
    ),
    (
        'move to another list',
        update_item,
        {'selector': 'three1', 'list_name': 'beta'},
    ),
    ('note', annotate_item, {'selector': 'four11', 'text': 'a note'}),
    ('complete a subtask', complete_item, {'selector': 'deep11'}),
    (
        'complete a repeat at the third level',
        complete_item,
        {'selector': 'deep22'},
    ),
    ('clear a repeat', update_item, {'selector': 'deep22', 'repeat': 'None'}),
    (
        'complete a subtask above an open one',
        complete_item,
        {'selector': 'onea11'},
    ),
    (
        'complete a repeat at the second level, above an open subtask',
        complete_item,
        {'selector': 'foura1'},
    ),
    (
        'complete a repeat at the top level',
        complete_item,
        {'selector': 'two111'},
    ),
    (
        'scratch a subtask',
        complete_item,
        {'selector': 'One c', 'scratch': True},
    ),
    (
        'complete the last open subtask, and each task above it',
        complete_item,
        {'selector': 'deep22'},
    ),
    ('reopen a top-level task', update_item, {'selector': 'one111'}),
    (
        'reopen a subtask of an open task, and the task between',
        update_item,
        {'selector': 'deep11'},
    ),
    (
        'scratch a top-level task',
        complete_item,
        {'selector': 'one111', 'scratch': True},
    ),
    (
        'reopen a task with its subtasks',
        update_item,
        {'selector': 'one111', 'with_subtasks': True},
    ),
    (
        'complete a top-level task above open subtasks',
        complete_item,
        {'selector': 'one111'},
    ),
    (
        'reopen a task whose subtasks closed with it',
        update_item,
        {'selector': 'one111'},
    ),
    (
        'complete a top-level task above closed subtasks',
        complete_item,
        {'selector': 'one111'},
    ),
    ('complete a task', complete_item, {'selector': 'Five'}),
    (
        'scratch the last task of a list',
        complete_item,
        {'selector': 'two111', 'scratch': True},
    ),
    (
        'add to an emptied list',
        add_item,
        {'list_name': 'alpha', 'title': 'Six', 'repeat': '2d'},
    ),
    (
        'clear a repeat at the second level',
        update_item,
        {'selector': 'foura1', 'repeat': 'None'},
    ),
    (
        'complete the only subtask, and the task above it',
        complete_item,
        {'selector': 'foura1'},
    ),
    (
        'reopen a subtask of a closed task, and that task',
        update_item,
        {'selector': 'foura1'},
    ),
    ('complete a moved task', complete_item, {'selector': 'three1'}),
    (
        'reopen a task in another list, with a new title',
        update_item,
        {'selector': 'three1', 'list_name': 'alpha', 'title': 'Seven'},
    ),
]


class WrittenListsTests(TestCase):
    """Integration tests for battodo.projection.Projection.lists.

    Each list file, as `battodo.lib` writes it, is the expected text.
    """

    def setUp(t) -> None:
        t.source = written_source(t)

    def test_lists(t) -> None:
        for name, write, inputs in WRITES:
            with t.subTest(f'the replay gives the files after: {name}'):
                write_once(t.source, write, inputs)

                ret = replayed(recorded(t.source))

                t.assertEqual(ret, files(t.source))


def written_source(t: TestCase) -> Path:
    """A source with the lists `alpha` and `beta`, and no journal yet."""
    tmp = TemporaryDirectory()
    t.addCleanup(tmp.cleanup)
    source = Path(tmp.name)
    (source / 'alpha.md').write_text(ALPHA)
    (source / 'beta.md').write_text(BETA)
    return source


def write_once(source: Path, write: Any, inputs: dict[str, Any]) -> None:
    """Run one function of `lib` on the source, at a fixed clock."""
    view = ViewConfig(source_dir=str(source))
    conf = GlobalConfig(view, format='text')
    now = datetime(2026, 8, 1, 12, tzinfo=TZ)
    write(conf, now, **inputs)


def recorded(source: Path) -> list[dict[str, Any]]:
    """The import of each list, then each event of the journal."""
    imports = [an_import('alpha', ALPHA), an_import('beta', BETA)]
    return [*imports, *Journal(source).events]


def files(source: Path) -> dict[str, str]:
    """The text of each list file, by the name of the list."""
    return {
        name: (source / f'{name}.md').read_text() for name in ('alpha', 'beta')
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


PARENT = '- [ ] A parent [DUE:2026-10-02] [REPEAT:7d] [ID:parent]'
CHILD = '  - [ ] A child [ID:child1]'
TASK = '- [ ] A task [P:3] [ID:atask1]'
# The state of `A task` in an old snapshot: no description, no children.
TASK_SNAPSHOT = {
    'title': 'A task',
    'done': False,
    'fields': {'P': '3', 'ID': 'atask1'},
    'list': 'a-list',
}


class OldRecordTests(TestCase):
    """Integration tests for battodo.projection.Projection.lists.

    Each case replays one shape of record that an older btodo wrote.
    """

    def test_lists(t) -> None:
        imported = an_import('a-list', a_list(PARENT, CHILD, TASK))
        closed = {**TASK_SNAPSHOT, 'done': True}
        cases: dict[str, tuple[dict[str, Any], str]] = {
            'a close without its day and its ancestry': (
                a_record(
                    'TaskCompleted',
                    'atask1',
                    delta={'done': [False, True]},
                    snapshot=TASK_SNAPSHOT,
                ),
                a_list(PARENT, CHILD),
            ),
            'a record with a place and with empty hash keys': (
                {
                    **a_record(
                        'TaskUpdated',
                        'atask1',
                        delta={'P': ['3', '1']},
                        snapshot=TASK_SNAPSHOT,
                    ),
                    'seq': 1,
                    'stream_seq': 9,
                    'prev_hash': None,
                    'hash': None,
                },
                a_list(PARENT, CHILD, '- [ ] A task [P:1] [ID:atask1]'),
            ),
            'a completion with a new due date keeps the task open': (
                a_record(
                    'TaskCompleted',
                    'parent',
                    delta={
                        'done': [False, True],
                        'DUE': ['2026-10-02', '2026-10-09'],
                        'ADDED': [None, '2026-10-02'],
                    },
                ),
                a_list(
                    '- [ ] A parent [DUE:2026-10-09] [REPEAT:7d] [ID:parent] '
                    '[ADDED:2026-10-02]',
                    TASK,
                ),
            ),
            'a scratch': (
                a_record(
                    'TaskScratched', 'atask1', delta={'removed': [False, True]}
                ),
                a_list(PARENT, CHILD),
            ),
            'the close of a child on the stream of its parent': (
                a_record(
                    'TaskCompleted',
                    'parent',
                    delta={'done': [False, True]},
                    checklist_item=True,
                ),
                a_list(PARENT, CHILD, TASK),
            ),
            'a note': (
                a_record('TaskAnnotated', 'atask1', snapshot=TASK_SNAPSHOT),
                a_list(PARENT, CHILD, TASK),
            ),
            'a bump': (
                a_record(
                    'TaskBumped',
                    'atask1',
                    delta={'BUMPED': [None, '2026-10-02']},
                    snapshot=TASK_SNAPSHOT,
                ),
                a_list(PARENT, CHILD, TASK),
            ),
            'a backfill of a task that the import holds': (
                a_record(
                    'TaskAdded',
                    'atask1',
                    delta={'ADDED': [None, '2026-10-02']},
                    snapshot=TASK_SNAPSHOT,
                    backfilled=True,
                ),
                a_list(PARENT, CHILD, f'{TASK} [ADDED:2026-10-02]'),
            ),
            'a backfill of a task that had no id': (
                a_record(
                    'TaskAdded',
                    'newid1',
                    delta={'ADDED': [None, '2026-10-02']},
                    snapshot={
                        'title': 'A late task',
                        'done': False,
                        'fields': {'P': '1'},
                        'list': 'a-list',
                    },
                    backfilled=True,
                ),
                a_list(
                    PARENT,
                    CHILD,
                    TASK,
                    '- [ ] A late task [P:1] [ADDED:2026-10-02] [ID:newid1]',
                ),
            ),
            'an id for a task that had an empty one': (
                a_record(
                    'TaskUpdated',
                    'newid1',
                    delta={'ID': ['', 'newid1']},
                    snapshot={
                        'title': 'A late task',
                        'done': False,
                        'fields': {'ID': '', 'P': '1'},
                        'list': 'a-list',
                    },
                ),
                a_list(
                    PARENT, CHILD, TASK, '- [ ] A late task [ID:newid1] [P:1]'
                ),
            ),
            'the reopen of a task that closed before the import': (
                a_record(
                    'TaskUpdated',
                    'oldid1',
                    delta={'done': [True, False]},
                    snapshot={
                        **closed,
                        'title': 'An old task',
                        'fields': {'BUMPED': '2026-08-13', 'ID': 'oldid1'},
                    },
                ),
                a_list(
                    PARENT,
                    CHILD,
                    TASK,
                    '- [ ] An old task [BUMPED:2026-08-13] [ID:oldid1]',
                ),
            ),
            'a change of a task that closed before the import': (
                a_record(
                    'TaskUpdated',
                    'oldid1',
                    delta={'P': ['3', '1']},
                    snapshot=closed,
                ),
                a_list(PARENT, CHILD, TASK),
            ),
            'a snapshot without a list': (
                a_record(
                    'TaskUpdated',
                    'oldid1',
                    delta={'done': [True, False]},
                    snapshot={'title': 'Old', 'done': True, 'fields': {}},
                ),
                a_list(PARENT, CHILD, TASK),
            ),
            'a new due date of a task that no add holds': (
                a_record(
                    'TaskCompleted',
                    'lostid',
                    delta={
                        'done': [False, True],
                        'DUE': ['2026-10-02', '2026-10-09'],
                    },
                    snapshot={
                        'title': 'A lost task',
                        'done': False,
                        'fields': {'DUE': '2026-10-02', 'ID': 'lostid'},
                        'list': 'a-list',
                    },
                ),
                a_list(
                    PARENT,
                    CHILD,
                    TASK,
                    '- [ ] A lost task [DUE:2026-10-09] [ID:lostid]',
                ),
            ),
            'an event from before the import': (
                {
                    **a_record(
                        'TaskCompleted',
                        'atask1',
                        delta={'done': [False, True]},
                        snapshot=TASK_SNAPSHOT,
                    ),
                    'occurred_at': '2026-09-30T23:59:59.999999+00:00',
                },
                a_list(PARENT, CHILD, TASK),
            ),
            'a second import of the list': (
                an_import(
                    'a-list',
                    a_list(TASK),
                    occurred_at='2026-10-02T00:00:00+00:00',
                ),
                a_list(TASK),
            ),
        }
        for name, (record, expected) in cases.items():
            with t.subTest(
                f'the replay gives the expected list after: {name}'
            ):
                ret = replayed([imported, record])
                t.assertEqual(ret, {'a-list': expected})


class UnidentifiedSubtaskTests(TestCase):
    """Integration tests for battodo.projection.Projection.lists.

    A reopen shows a subtask twice where its parent closed while the
    subtask had no id. The snapshot of the parent then holds no id for it,
    so the record of the subtask does not find it.
    """

    def test_lists(t) -> None:
        child = {'title': 'A step', 'done': True, 'fields': {}}
        parent = {
            'title': 'An old task',
            'done': True,
            'fields': {'ID': 'oldid1'},
            'children': [child],
            'list': 'a-list',
        }
        events = [
            an_import('a-list', a_list(TASK)),
            a_record(
                'TaskUpdated',
                'oldid1',
                delta={'done': [True, False]},
                snapshot=parent,
            ),
            a_record(
                'TaskUpdated',
                'stepid',
                delta={'ID': [None, 'stepid'], 'done': [True, False]},
                snapshot={**child, 'list': 'a-list'},
                ancestry='An old task > A step',
            ),
        ]

        ret = replayed(events)

        t.assertEqual(
            ret,
            {
                'a-list': a_list(
                    TASK,
                    '- [ ] An old task [ID:oldid1]',
                    '  - [x] A step',
                    '- [ ] A step [ID:stepid]',
                )
            },
        )


class LateRecordTests(TestCase):
    """Integration tests for battodo.projection.Projection.lists.

    In each case a record is late, lost, or made twice by two hosts.
    """

    def test_lists(t) -> None:
        imported = an_import('a-list', a_list(PARENT, CHILD, TASK))
        done = {'done': [False, True]}
        opened = {'done': [True, False]}
        due = {**done, 'DUE': ['2026-10-02', '2026-10-09']}
        late_due = {**done, 'DUE': ['2026-10-02', '2026-10-12']}
        added = {'title': 'A step', 'done': False, 'fields': {'ID': 'step11'}}
        other = {'title': 'Other', 'done': False, 'fields': {'ID': 'other1'}}
        lost = {
            'title': 'Lost',
            'done': False,
            'fields': {'ID': 'lostid'},
            'list': 'a-list',
        }
        step_added = a_record(
            'TaskAdded',
            'step11',
            delta={'ID': [None, 'step11']},
            snapshot={**added, 'list': 'a-list'},
            parent='lostid',
        )
        retitled = a_record(
            'TaskUpdated',
            'lostid',
            delta={'title': ['Lost', 'Found']},
            snapshot={**lost, 'children': [added, other]},
        )
        found = [
            '- [ ] Found [ID:lostid]',
            '  - [ ] A step [ID:step11]',
            '  - [ ] Other [ID:other1]',
        ]
        cases: dict[str, tuple[list[dict[str, Any]], str]] = {
            'the second completion has no effect': (
                [
                    a_record('TaskCompleted', 'atask1', delta=done),
                    a_record('TaskCompleted', 'atask1', delta=done),
                ],
                a_list(PARENT, CHILD),
            ),
            'a scratch after a completion has no effect': (
                [
                    a_record('TaskCompleted', 'child1', delta=done),
                    a_record('TaskScratched', 'child1', delta=done),
                ],
                a_list(PARENT, '  - [x] A child [ID:child1]', TASK),
            ),
            'the first new due date counts': (
                [
                    a_record('TaskCompleted', 'parent', delta=due),
                    a_record('TaskCompleted', 'parent', delta=late_due),
                ],
                a_list(
                    '- [ ] A parent [DUE:2026-10-09] [REPEAT:7d] [ID:parent]',
                    TASK,
                ),
            ),
            'the later microsecond counts, not the greater id': (
                [
                    {
                        **a_record(
                            'TaskUpdated', 'atask1', delta={'P': ['3', '1']}
                        ),
                        'occurred_at': '2026-10-02T08:30:00.000002+00:00',
                    },
                    a_record('TaskUpdated', 'atask1', delta={'P': ['3', '2']}),
                ],
                a_list(PARENT, CHILD, '- [ ] A task [P:1] [ID:atask1]'),
            ),
            'a change of a closed task changes no list': (
                [
                    a_record('TaskScratched', 'atask1', delta=done),
                    a_record('TaskUpdated', 'atask1', delta={'P': ['3', '1']}),
                ],
                a_list(PARENT, CHILD),
            ),
            'a subtask of a closed parent comes back with the parent': (
                [
                    a_record('TaskCompleted', 'atask1', delta=done),
                    a_record(
                        'TaskAdded',
                        'step11',
                        delta={'ID': [None, 'step11']},
                        snapshot={**added, 'list': 'a-list'},
                        parent='atask1',
                    ),
                    a_record('TaskUpdated', 'atask1', delta=opened),
                ],
                a_list(PARENT, CHILD, TASK, '  - [ ] A step [ID:step11]'),
            ),
            'a subtask of an unknown parent goes to the top level': (
                [
                    a_record(
                        'TaskAdded',
                        'step11',
                        delta={'ID': [None, 'step11']},
                        snapshot={**added, 'list': 'a-list'},
                        parent='gone11',
                    ),
                ],
                a_list(PARENT, CHILD, TASK, '- [ ] A step [ID:step11]'),
            ),
            'a subtask goes below its parent, whose add is lost': (
                [step_added, retitled],
                a_list(PARENT, CHILD, TASK, *found),
            ),
            'a subtask closes, and then its parent, whose add is lost': (
                [
                    step_added,
                    retitled,
                    a_record('TaskCompleted', 'step11', delta=done),
                    a_record('TaskCompleted', 'lostid', delta=done),
                ],
                a_list(PARENT, CHILD, TASK),
            ),
            'a subtask goes below its parent, whose add is late': (
                [
                    {
                        **a_record(
                            'TaskAdded',
                            'lostid',
                            delta={'ID': [None, 'lostid']},
                            snapshot=lost,
                        ),
                        'occurred_at': '2026-10-02T08:30:00.000002+00:00',
                    },
                    step_added,
                    retitled,
                ],
                a_list(PARENT, CHILD, TASK, *found),
            ),
            'a subtask that reopens before its parent goes below it': (
                [
                    a_record(
                        'TaskUpdated',
                        'step11',
                        delta=opened,
                        snapshot={**added, 'done': True, 'list': 'a-list'},
                    ),
                    a_record(
                        'TaskUpdated',
                        'lostid',
                        delta=opened,
                        snapshot={
                            **lost,
                            'done': True,
                            'children': [{**added, 'done': True}],
                        },
                    ),
                ],
                a_list(
                    PARENT,
                    CHILD,
                    TASK,
                    '- [ ] Lost [ID:lostid]',
                    '  - [ ] A step [ID:step11]',
                ),
            ),
        }
        for name, (records, expected) in cases.items():
            with t.subTest(name):
                # The ids of the events keep the order of the case.
                events = [
                    {**record, 'event_id': f'event-{place}'}
                    for place, record in enumerate(records)
                ]
                ret = replayed([imported, *events])
                t.assertEqual(ret, {'a-list': expected})


class ShuffledJournalTests(TestCase):
    """Integration tests for battodo.projection.Projection.lists.

    The records of one journal, in several orders.
    """

    def setUp(t) -> None:
        source = written_source(t)
        for _, write, inputs in WRITES:
            write_once(source, write, inputs)
        t.events = recorded(source)
        t.files = files(source)

    def test_lists(t) -> None:
        middle = len(t.events) // 2
        orders = {
            'the last record first': t.events[::-1],
            'the second half first': [*t.events[middle:], *t.events[:middle]],
            'every other record first': [*t.events[1::2], *t.events[::2]],
            'by stream': sorted(t.events, key=itemgetter('stream_id')),
            'by the random id of the event': sorted(
                t.events, key=itemgetter('event_id')
            ),
        }
        for name, events in orders.items():
            with t.subTest(f'the lists of the journal in order, from: {name}'):
                ret = replayed(events)
                t.assertEqual(ret, t.files)
