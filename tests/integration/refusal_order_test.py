"""Contract tests for the order of the refusals of battodo.lib.

An input or a configured value can break several rules, and the call names
one of them. Each case lists the rules of a call in the order of their
refusals, and each pair of them is broken in one call.
"""

from collections.abc import Callable, Mapping
from datetime import datetime
from functools import partial
from itertools import combinations_with_replacement
from pathlib import Path
from shutil import copytree, rmtree
from tempfile import TemporaryDirectory
from types import MappingProxyType
from typing import Any, NamedTuple
from unittest import TestCase

from battodo.completed import CompletedError
from battodo.conf import GlobalConfig, ViewConfig
from battodo.journal import Journal
from battodo.lib import (
    add_item,
    annotate_item,
    complete_item,
    get_completed,
    get_history,
    get_item,
    get_view,
    update_item,
)
from battodo.lists import ListError, UninitializedError
from battodo.selector import SelectionError
from battodo.view.selection import SourceError
from tests.environment import TZ
from tests.integration.lists_test import write as write_list
from tests.sources import make_source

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
    """

    rule: str
    inputs: dict[str, str | bool | None]
    text: str
    settings: Mapping[str, str] = MappingProxyType({})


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
TAGS = Refusal(
    'tags',
    {'tags': 'a\nb [P:5]'},
    "TAGS must hold no line break, not 'a\\nb [P:5]'",
)
TAGS_FIELD = Refusal(
    'field in the tags',
    {'tags': 'a [P:5]'},
    "TAGS must hold no field marker '[P:', not 'a [P:5]'",
)
TAGS_BRACKET = Refusal(
    'bracket in the tags',
    {'tags': 'a]b'},
    "TAGS must hold no ']', not 'a]b'",
)
TAG_RULES = (TAGS, TAGS_FIELD, TAGS_BRACKET)
TITLE = Refusal(
    'title',
    {'title': 'A\nB [P:5]'},
    "title must hold no line break, not 'A\\nB [P:5]'",
)
TITLE_FIELD = Refusal(
    'field in the title',
    {'title': 'A [P:5]'},
    "title must hold no field marker '[P:', not 'A [P:5]'",
)
TITLE_RULES = (TITLE, TITLE_FIELD)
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
EMPTY = Refusal(
    'empty selector',
    {'selector': ''},
    "selector '' is empty: name a task by its [ID:] value, or by a part of "
    'its title',
)
TWINS = "'twin' matches 2 open tasks: 'A twin', 'Another twin'"
CLOSED_TWINS = (
    "'closed twin' matches 2 tasks in the journal:\n"
    'ct02aa  2026-08-02  Another closed twin\n'
    'ct01aa  2026-08-01  A closed twin'
)
NO_HOME = Refusal(
    'home',
    {},
    'Could not determine home directory.',
    {'source_dir': '~no-such-user/todo'},
)
FORMAT = Refusal(
    'format',
    {},
    "unknown format 'x'; choose one of text, json",
    {'format': 'x'},
)
SHOW_ALL = Refusal(
    'view.all',
    {},
    "unknown view.all value 'x'; choose one of false, true",
    {'all': 'x'},
)
TOP = Refusal(
    'view.top',
    {},
    'the item count must be a whole number of 1 or more: 0',
    {'top': '0'},
)
WINDOWS = Refusal(
    'view.windows',
    {},
    "a view.windows entry must read <category>=<window>: 'x'",
    {'windows': 'x'},
)
CURVE = Refusal(
    'view.rank_due_curve',
    {},
    "a rank due curve point must read days:factor: 'x'",
    {'rank_due_curve': 'x'},
)


class RefusalOrderTests(TestCase):
    """Contract tests for the first refusal of each call of battodo.lib."""

    maxDiff = None

    def setUp(t) -> None:
        tmp = TemporaryDirectory()
        t.addCleanup(tmp.cleanup)
        t.source = Path(tmp.name) / 'source'
        t.fixture = make_source(Path(tmp.name) / 'fixture')
        (t.fixture / 'a-list.md').write_text(A_LIST, encoding='utf-8')
        (t.fixture / 'b-list.md').write_text(B_LIST, encoding='utf-8')
        # Three more sources: one of a parked list alone, one of a list with
        # no open task, and a new one. The next one lost its lists, and the
        # last directory is no source.
        parked = make_source(t.fixture / 'parked')
        write_list(parked, 'parked-list', '- [ ] A parked task', parked=True)
        no_open_task = make_source(t.fixture / 'no-open-task')
        write_list(no_open_task, 'empty-list')
        make_source(t.fixture / 'new-source')
        no_lists = make_source(t.fixture / 'no-lists')
        close(no_lists, 'cl01aa', 'A finished task', '2026-08-01')
        (t.fixture / 'no-source').mkdir()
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
        call: Callable[..., str],
        refusals: list[Refusal],
        **settings: str,
    ) -> None:
        """Break each rule alone, then with each later one: it refuses.

        Each pair runs on its own copy of the fixture, so a write that
        does not refuse fails its own pairs only. The label of a pair
        replaces the label of an outer `subTest`, so each outer one
        passes `case=`. `settings` are the configured values of every
        pair.
        """
        settings = {'source_dir': str(t.source), **settings}
        for first, later in combinations_with_replacement(refusals, 2):
            with t.subTest(f'{first.rule}, then {later.rule}'):
                rmtree(t.source, ignore_errors=True)
                copytree(t.fixture, t.source)
                before = held(t.source)
                inputs = {**later.inputs, **first.inputs}
                conf = configured(
                    {**settings, **later.settings, **first.settings}
                )

                with t.assertRaises(REFUSED) as caught:
                    call(conf, NOW, **inputs)

                t.assertEqual(str(caught.exception), first.text)
                t.assertEqual(held(t.source), before)

    def test_get_view(t) -> None:
        read = partial(get_view, show_all=False)
        values = [SHOW_ALL, TOP, FORMAT, WINDOWS]
        # The refusals name the resolved path.
        empty = t.source.resolve() / 'no-lists'
        no_source = t.source.resolve() / 'no-source'
        uninitialized = Refusal(
            'directory',
            {},
            f"'{no_source}' is not a btodo source: run btodo init, or "
            'correct source_dir',
            {'source_dir': str(no_source)},
        )
        no_lists = Refusal(
            'lists',
            {},
            f'no todo lists (no file with a "## Open" heading) in: {empty}',
            {'source_dir': str(empty)},
        )

        for form in ('text', 'json'):
            for source in (NO_HOME, uninitialized):
                with t.subTest(case=f'the {form} form, {source.rule}'):
                    t.assert_order(read, [source, *values, CURVE], format=form)

            with t.subTest(case=f'the {form} form, {no_lists.rule}'):
                t.assert_order(read, [*values, no_lists, CURVE], format=form)

        with t.subTest(case='every list is parked'):
            parked = str(t.source / 'parked')
            t.assert_order(read, [CURVE], source_dir=parked)

        with t.subTest(case='every list is shut by its window'):
            # NOW is a Wednesday.
            shut = 'a-list=sat 9-10; b-list=sat 9-10'
            t.assert_order(read, [CURVE], windows=shut)

        with t.subTest(case='no list holds an open task'):
            no_open_task = str(t.source / 'no-open-task')
            t.assert_order(read, [CURVE], source_dir=no_open_task)

        with t.subTest(case='a new source'):
            new_source = str(t.source / 'new-source')
            t.assert_order(read, [CURVE], source_dir=new_source)

    def test_get_item(t) -> None:
        read = partial(get_item, selector='ta01aa')

        for form in ('text', 'json'):
            with t.subTest(case=f'the {form} form'):
                for selector in (MISSING, EMPTY):
                    t.assert_order(
                        read, [NO_HOME, FORMAT, selector, CURVE], format=form
                    )

    def test_get_history(t) -> None:
        read = partial(get_history, selector='cl01aa')
        no_task = Refusal(
            'selector',
            {'selector': 'missing'},
            "no task in the journal matches 'missing'",
        )

        for form in ('text', 'json'):
            with t.subTest(case=f'the {form} form'):
                for selector in (no_task, EMPTY):
                    t.assert_order(
                        read, [NO_HOME, FORMAT, selector], format=form
                    )

    def test_get_completed(t) -> None:
        read = partial(get_completed, period='week')
        period = Refusal(
            'period',
            {'period': 'x'},
            "unknown period 'x'; choose one of today, week, month",
        )
        # No task of the fixture has a line in a completed log.
        no_log = Refusal(
            'log',
            {},
            f'completed log not found: {t.source}/completed.md',
        )

        for form in ('text', 'json'):
            with t.subTest(case=f'the {form} form'):
                t.assert_order(
                    read, [NO_HOME, FORMAT, period, no_log], format=form
                )

    def test_add_item(t) -> None:
        with t.subTest(case='a top-level task'):
            write = partial(add_item, list_name='a-list', title='A new task')
            fields = [PRIORITY, LOE, DUE, REPEAT, *TAG_RULES]

            t.assert_order(
                write,
                [
                    ATTRS,
                    NOTE,
                    t.unknown_list,
                    *fields,
                    *TITLE_RULES,
                    DESCRIPTION,
                ],
            )
            t.assert_order(write, [ATTRS, NOTE, NO_HOME, *fields])

        with t.subTest(case='a subtask'):
            write = partial(
                add_item,
                list_name='a-list',
                title='A step',
                parent='ta01aa',
            )
            fields = [ROOT_PRIORITY, LOE, DUE, REPEAT, *TAG_RULES]
            missing = Refusal('parent', {'parent': 'missing'}, MISSING.text)
            other_list = Refusal(
                'list of the parent',
                {'list_name': 'b-list'},
                "'ta01aa' names a task in a-list.md, not b-list.md",
            )
            last = [*TITLE_RULES, DESCRIPTION]

            for parent in (missing, EMPTY._replace(inputs={'parent': ''})):
                t.assert_order(
                    write,
                    [ATTRS, NOTE, t.unknown_list, *fields, parent, *last],
                )
                t.assert_order(write, [*fields, parent, other_list, *last])
                t.assert_order(write, [ATTRS, NOTE, NO_HOME, *fields, parent])

    def test_update_item(t) -> None:
        with t.subTest(case='an open task'):
            write = partial(update_item, selector='ta01aa')
            fields = [PRIORITY, DUE, REPEAT, *TAG_RULES]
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
            texts = [*TITLE_RULES, DESCRIPTION]

            t.assert_order(
                write,
                [ATTRS, NOTE, with_subtasks, *fields, *texts, t.unknown_list],
            )
            t.assert_order(write, [ATTRS, NOTE, with_subtasks, nothing])
            t.assert_order(
                write, [ATTRS, NOTE, NO_HOME, with_subtasks, *fields]
            )
            t.assert_order(write, [NO_HOME, nothing])
            # The update looks for an open task before it reads the edit.
            t.assert_order(
                write,
                [ATTRS, NOTE, NO_HOME, EMPTY, with_subtasks, *fields, *texts],
            )
            t.assert_order(write, [EMPTY, t.unknown_list])
            t.assert_order(write, [EMPTY, nothing])

        # The task is read at the first input that is compared with it.
        with t.subTest(case='several open tasks'):
            write = partial(update_item, selector='twin')
            by_field = Refusal('selector, field', {'tags': 'x'}, TWINS)
            by_text = Refusal('selector, text', {'description': 'New'}, TWINS)
            by_list = Refusal('selector, list', {'list_name': 'b-list'}, TWINS)

            t.assert_order(
                write,
                [
                    PRIORITY,
                    DUE,
                    REPEAT,
                    *TAG_RULES,
                    by_field,
                    *TITLE_RULES,
                    DESCRIPTION,
                ],
            )
            t.assert_order(
                write, [*TITLE_RULES, DESCRIPTION, by_text, t.unknown_list]
            )
            t.assert_order(write, [t.unknown_list, by_list])

        # A named field refuses the move before the list is looked up.
        with t.subTest(case='an open subtask'):
            write = partial(update_item, selector='su01aa')
            values = [ATTRS, NOTE, DUE, REPEAT, *TAG_RULES]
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
                write,
                [*values, move, ROOT_PRIORITY, *TITLE_RULES, DESCRIPTION],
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
            values = [ATTRS, NOTE, PRIORITY, DUE, REPEAT, *TAG_RULES]
            last = [t.unknown_list, *TITLE_RULES, DESCRIPTION]

            t.assert_order(write, [*values, MISSING, *last])
            t.assert_order(write, [*values, several, *last])

        with t.subTest(case='a closed subtask that its list holds'):
            write = partial(update_item, selector='he01aa')
            values = [ATTRS, NOTE, DUE, REPEAT, *TAG_RULES]
            move = Refusal(
                'list of a subtask',
                {'list_name': 'b-list'},
                "'A held subtask' is a subtask: --list moves a top-level "
                'task, and its subtasks with it',
            )

            t.assert_order(
                write,
                [*values, move, ROOT_PRIORITY, *TITLE_RULES, DESCRIPTION],
            )

        # A named field reads the record before a subtask refuses it.
        with t.subTest(case='a closed subtask that no list holds'):
            write = partial(update_item, selector='lo01aa')
            values = [ATTRS, NOTE, DUE, REPEAT, *TAG_RULES]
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
                "subtask' [ID:we02aa]: remove its repeat first with task "
                'we02aa update --repeat None',
            )
            odd = Refusal('repeat', {'selector': 'od01aa'}, REPEAT.text)
            weekly_and_odd = Refusal(
                'repeating subtask, then repeat',
                {'selector': 'od02aa'},
                "'An odd parent' has a repeating subtask, 'An odd subtask' "
                '[ID:od03aa]: remove its repeat first with task od03aa '
                'update --repeat None',
            )

            for last in (weekly, odd, weekly_and_odd):
                t.assert_order(write, [ATTRS, NOTE, DATE, last])
            for last in (MISSING, EMPTY):
                t.assert_order(write, [ATTRS, NOTE, NO_HOME, DATE, last])

        with t.subTest(case='a scratch'):
            write = partial(complete_item, selector='ta01aa', scratch=True)

            for last in (MISSING, EMPTY):
                t.assert_order(write, [ATTRS, NOTE, DATE, last])

    def test_annotate_item(t) -> None:
        text = Refusal('text', {'text': ''}, NOTE.text)
        nothing = Refusal(
            'nothing named',
            {'text': None},
            'nothing to note: give a note or an attribute',
        )
        write = partial(annotate_item, selector='ta01aa', text='A note')

        for selector in (MISSING, EMPTY):
            t.assert_order(write, [ATTRS, text, NO_HOME, selector])
            t.assert_order(write, [NO_HOME, nothing, selector])


# What a call of battodo.lib raises to refuse. An unknown home directory is
# a RuntimeError of `Path.expanduser`.
REFUSED = (
    CompletedError,
    ListError,
    RuntimeError,
    SelectionError,
    SourceError,
    UninitializedError,
    ValueError,
)


def configured(settings: dict[str, str]) -> GlobalConfig:
    """The configured values of a run: `settings`, over the defaults."""
    top = {'source_dir', 'format'} & settings.keys()
    view = {name: settings[name] for name in settings.keys() - top}
    return GlobalConfig(
        ViewConfig(**view), **{name: settings[name] for name in top}
    )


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
