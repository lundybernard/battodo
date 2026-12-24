"""Contract tests for the order of the refusals of each write of battodo.lib.

An input can break several rules, and the write names one of them. Each
case lists the rules of a write in the order of their refusals, and each
pair of them is broken in one call.
"""

from collections.abc import Callable
from datetime import datetime
from functools import partial
from itertools import combinations_with_replacement
from pathlib import Path
from shutil import copytree, rmtree
from tempfile import TemporaryDirectory
from typing import Any, NamedTuple
from unittest import TestCase
from unittest.mock import Mock

from battodo.journal import Journal
from battodo.lib import add_item, annotate_item, complete_item, update_item
from battodo.mutate import ListError
from battodo.selector import SelectionError
from tests.environment import TZ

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
    """One rule: the inputs that break it, and the text that refuses them."""

    rule: str
    inputs: dict[str, str | bool | None]
    text: str


ATTRS = Refusal(
    'attrs', {'attrs': 'x'}, "attribute must read key=value, not 'x'"
)
NOTE = Refusal('note', {'note': ''}, "attribute 'note' must hold a value")
PRIORITY = Refusal(
    'priority', {'priority': 'x'}, "P must be a whole number, not 'x'"
)
ROOT_PRIORITY = Refusal(
    'priority of a subtask',
    {'priority': '1'},
    'P belongs to the top-level task, not to a subtask',
)
LOE = Refusal(
    'loe', {'loe': '0'}, "LOE must be a whole number of 1 or more, not '0'"
)
DUE = Refusal('due', {'due': 'x'}, "DUE must be an ISO date, not 'x'")
REPEAT = Refusal('repeat', {'repeat': 'x'}, "unrecognised REPEAT value: 'x'")
TITLE = Refusal(
    'title', {'title': 'A\nB'}, "title must hold no line break, not 'A\\nB'"
)
DESCRIPTION = Refusal(
    'description',
    {'description': '## A'},
    "description line '## A' reads as a heading",
)
DATE = Refusal(
    'date', {'date': 'x'}, "completion date must be an ISO date, not 'x'"
)
MISSING = Refusal(
    'selector', {'selector': 'missing'}, "no open task matches 'missing'"
)
TWINS = "'twin' matches 2 open tasks: 'A twin', 'Another twin'"
CLOSED_TWINS = (
    "'closed twin' matches 2 tasks in the journal:\n"
    'ct02aa  2026-08-02  Another closed twin\n'
    'ct01aa  2026-08-01  A closed twin'
)


class RefusalOrderTests(TestCase):
    """Contract tests for the first refusal of each write of battodo.lib."""

    maxDiff = None

    def setUp(t) -> None:
        tmp = TemporaryDirectory()
        t.addCleanup(tmp.cleanup)
        t.source = Path(tmp.name) / 'source'
        t.fixture = Path(tmp.name) / 'fixture'
        t.fixture.mkdir()
        (t.fixture / 'a-list.md').write_text(A_LIST, encoding='utf-8')
        (t.fixture / 'b-list.md').write_text(B_LIST, encoding='utf-8')
        close(t.fixture, 'cl01aa', 'A finished task', '2026-08-01')
        close(t.fixture, 'ct01aa', 'A closed twin', '2026-08-01')
        close(t.fixture, 'ct02aa', 'Another closed twin', '2026-08-02')
        close(t.fixture, 'he01aa', 'A held subtask', '2026-08-01', 'A parent')
        close(t.fixture, 'lo01aa', 'A lost subtask', '2026-08-01', 'A parent')
        add_below(t.fixture, 'lo02aa', 'A lost step', 'pa01aa')
        close(t.fixture, 'lo02aa', 'A lost step', '2026-08-01', 'A parent')
        t.unknown_list = Refusal(
            'list',
            {'list_name': 'no-list'},
            f"no list named 'no-list' in {t.source}; "
            'available: a-list, b-list',
        )

    def assert_order(
        t,
        write: Callable[..., str],
        refusals: list[Refusal],
    ) -> None:
        """Break each rule alone, then with each later one: it refuses.

        Each pair writes to its own copy of the fixture, so a write that
        does not refuse fails its own pairs only. The label of a pair
        replaces the label of an outer `subTest`, so each outer one
        passes `case=`.
        """
        conf = Mock(spec=['view'])
        conf.view = Mock(spec=['source_dir'], source_dir=str(t.source))
        for first, later in combinations_with_replacement(refusals, 2):
            with t.subTest(f'{first.rule}, then {later.rule}'):
                rmtree(t.source, ignore_errors=True)
                copytree(t.fixture, t.source)
                before = held(t.source)

                with t.assertRaises(
                    (ListError, SelectionError, ValueError)
                ) as caught:
                    write(conf, NOW, **{**later.inputs, **first.inputs})

                t.assertEqual(str(caught.exception), first.text)
                t.assertEqual(held(t.source), before)

    def test_add_item(t) -> None:
        with t.subTest(case='a top-level task'):
            write = partial(add_item, list_name='a-list', title='A new task')
            fields = [PRIORITY, LOE, DUE, REPEAT]

            t.assert_order(
                write,
                [ATTRS, NOTE, t.unknown_list, *fields, TITLE, DESCRIPTION],
            )

        with t.subTest(case='a subtask'):
            write = partial(
                add_item,
                list_name='a-list',
                title='A step',
                parent='ta01aa',
            )
            fields = [ROOT_PRIORITY, LOE, DUE, REPEAT]
            missing = Refusal('parent', {'parent': 'missing'}, MISSING.text)
            other_list = Refusal(
                'list of the parent',
                {'list_name': 'b-list'},
                "'ta01aa' names a task in a-list.md, not b-list.md",
            )
            last = [TITLE, DESCRIPTION]

            t.assert_order(
                write, [ATTRS, NOTE, t.unknown_list, *fields, missing, *last]
            )
            t.assert_order(write, [*fields, missing, other_list, *last])

    def test_update_item(t) -> None:
        with t.subTest(case='an open task'):
            write = partial(update_item, selector='ta01aa')
            fields = [PRIORITY, DUE, REPEAT]
            with_subtasks = Refusal(
                'subtasks of an open task',
                {'with_subtasks': True},
                "'ta01aa' names an open task: --with-subtasks reopens a "
                'closed task and its subtasks',
            )
            nothing = Refusal(
                'nothing named',
                {},
                'nothing to update: name a field, a title, a description or '
                'a list',
            )
            texts = [TITLE, DESCRIPTION]

            t.assert_order(
                write,
                [ATTRS, NOTE, with_subtasks, *fields, *texts, t.unknown_list],
            )
            t.assert_order(write, [ATTRS, NOTE, with_subtasks, nothing])

        # The task is read at the first input that is compared with it.
        with t.subTest(case='several open tasks'):
            write = partial(update_item, selector='twin')
            by_field = Refusal('selector, field', {'tags': 'x'}, TWINS)
            by_text = Refusal('selector, text', {'description': 'New'}, TWINS)
            by_list = Refusal('selector, list', {'list_name': 'b-list'}, TWINS)

            t.assert_order(
                write,
                [PRIORITY, DUE, REPEAT, by_field, TITLE, DESCRIPTION],
            )
            t.assert_order(
                write, [TITLE, DESCRIPTION, by_text, t.unknown_list]
            )
            t.assert_order(write, [t.unknown_list, by_list])

        # A named field refuses the move before the list is looked up.
        with t.subTest(case='an open subtask'):
            write = partial(update_item, selector='su01aa')
            values = [ATTRS, NOTE, DUE, REPEAT]
            move = Refusal(
                'list of a subtask',
                {'list_name': 'b-list', 'tags': 'x'},
                "'A subtask' is a subtask: --list moves a top-level task, "
                'and its subtasks with it',
            )
            move_alone = move._replace(inputs={'list_name': 'b-list'})
            unknown_too = move._replace(
                rule='list of a subtask, unknown',
                inputs={'list_name': 'no-list', 'tags': 'x'},
            )

            t.assert_order(
                write, [*values, move, ROOT_PRIORITY, TITLE, DESCRIPTION]
            )
            t.assert_order(write, [t.unknown_list, move_alone])
            t.assert_order(write, [unknown_too])

        with t.subTest(case='a closed task'):
            write = partial(update_item, selector='cl01aa')
            several = Refusal(
                'several closed tasks',
                {'selector': 'closed twin'},
                CLOSED_TWINS,
            )
            values = [ATTRS, NOTE, PRIORITY, DUE, REPEAT]
            last = [t.unknown_list, TITLE, DESCRIPTION]

            t.assert_order(write, [*values, MISSING, *last])
            t.assert_order(write, [*values, several, *last])

        with t.subTest(case='a closed subtask that its list holds'):
            write = partial(update_item, selector='he01aa')
            values = [ATTRS, NOTE, DUE, REPEAT]
            move = Refusal(
                'list of a subtask',
                {'list_name': 'b-list'},
                "'A held subtask' is a subtask: --list moves a top-level "
                'task, and its subtasks with it',
            )

            t.assert_order(
                write, [*values, move, ROOT_PRIORITY, TITLE, DESCRIPTION]
            )

        # A named field reads the record before a subtask refuses it.
        with t.subTest(case='a closed subtask that no list holds'):
            write = partial(update_item, selector='lo01aa')
            values = [ATTRS, NOTE, DUE, REPEAT]
            move = Refusal(
                'list of a subtask',
                {'list_name': 'b-list'},
                "'A lost subtask' is a subtask: --list moves a top-level "
                'task, and its subtasks with it',
            )
            no_record = Refusal(
                'no record',
                {**TITLE.inputs, **DESCRIPTION.inputs},
                "'A lost subtask' is a subtask of 'A parent', and no list "
                'and no record of a closed task holds its line',
            )
            moved_too = no_record._replace(
                inputs={**no_record.inputs, **move.inputs}
            )
            by_id = Refusal(
                'no record, parent named by id',
                {'selector': 'lo02aa'},
                "'A lost step' is a subtask of [ID:pa01aa], and no list "
                'and no record of a closed task holds its line',
            )

            t.assert_order(write, [move, no_record])
            t.assert_order(
                partial(write, tags='x'),
                [*values, t.unknown_list, moved_too],
            )
            t.assert_order(write, [by_id])

    def test_complete_item(t) -> None:
        with t.subTest(case='a completion'):
            write = partial(complete_item, selector='ta01aa')
            weekly = Refusal(
                'repeating subtask',
                {'selector': 'we01aa'},
                "'A weekly parent' has a repeating subtask, 'A weekly "
                "subtask' [ID:we02aa]: remove its repeat first with update "
                'we02aa --repeat None',
            )
            odd = Refusal('repeat', {'selector': 'od01aa'}, REPEAT.text)
            weekly_and_odd = Refusal(
                'repeating subtask, then repeat',
                {'selector': 'od02aa'},
                "'An odd parent' has a repeating subtask, 'An odd subtask' "
                '[ID:od03aa]: remove its repeat first with update od03aa '
                '--repeat None',
            )

            for last in (MISSING, weekly, odd, weekly_and_odd):
                t.assert_order(write, [ATTRS, NOTE, DATE, last])

        with t.subTest(case='a scratch'):
            write = partial(complete_item, selector='ta01aa', scratch=True)

            t.assert_order(write, [ATTRS, NOTE, DATE, MISSING])

    def test_annotate_item(t) -> None:
        text = Refusal('text', {'text': ''}, NOTE.text)
        nothing = Refusal(
            'nothing named',
            {'text': None},
            'nothing to note: give a note or an attribute',
        )
        write = partial(annotate_item, selector='ta01aa', text='A note')

        t.assert_order(write, [ATTRS, text, MISSING])
        t.assert_order(write, [nothing, MISSING])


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


def held(source: Path) -> dict[str, bytes]:
    """Every file of the source, by its path."""
    return {
        str(path): path.read_bytes()
        for path in sorted(source.rglob('*'))
            if path.is_file()
    }  # fmt: skip
