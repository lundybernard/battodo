"""Contract tests for the refusal order of each write that takes inputs.

Each case lists the rules of a call in the order of their refusals, and each
pair of them is broken in one call.
"""

from functools import partial
from unittest import TestCase

from battodo.lib import (
    add_item,
    add_subtask,
    annotate_item,
    complete_item,
    update_item,
)

from .refusals import EMPTY, MISSING, NO_HOME, Refusal, source_and_fixture
from .refusals import assert_order as assert_refusal_order

ATTRS = Refusal(
    'attrs',
    {'attrs': 'x'},
    "attribute must read key=value, not 'x'",
    field='attrs',
)
NOTE = Refusal(
    'note',
    {'note': ''},
    "attribute 'note' must hold a value",
    field='note',
)
PRIORITY = Refusal(
    'priority',
    {'priority': 'x'},
    "P must be a whole number, not 'x'",
    field='priority',
)
ROOT_PRIORITY = Refusal(
    'priority of a subtask',
    {'priority': '1'},
    'P belongs to the top-level task, not to a subtask',
    field='priority',
)
LOE = Refusal(
    'loe',
    {'loe': '0'},
    "LOE must be a whole number of 1 or more, not '0'",
    field='loe',
)
DUE = Refusal(
    'due',
    {'due': 'x'},
    "DUE must be an ISO date, not 'x'",
    field='due',
)
REPEAT = Refusal(
    'repeat',
    {'repeat': 'x'},
    "unrecognised REPEAT value: 'x'",
    field='repeat',
)
TAGS = Refusal(
    'tags',
    {'tags': 'a\nb [P:5]'},
    "TAGS must hold no line break, not 'a\\nb [P:5]'",
    field='tags',
)
TAGS_FIELD = Refusal(
    'field in the tags',
    {'tags': 'a [P:5]'},
    "TAGS must hold no field marker '[P:', not 'a [P:5]'",
    field='tags',
)
TAGS_BRACKET = Refusal(
    'bracket in the tags',
    {'tags': 'a]b'},
    "TAGS must hold no ']', not 'a]b'",
    field='tags',
)
TAG_RULES = (TAGS, TAGS_FIELD, TAGS_BRACKET)
TITLE = Refusal(
    'title',
    {'title': 'A\nB [P:5]'},
    "title must hold no line break, not 'A\\nB [P:5]'",
    field='title',
)
TITLE_FIELD = Refusal(
    'field in the title',
    {'title': 'A [P:5]'},
    "title must hold no field marker '[P:', not 'A [P:5]'",
    field='title',
)
TITLE_BLANK = Refusal(
    'blank title',
    {'title': ' '},
    "title must hold text, not ' '",
    field='title',
)
TITLE_RULES = (TITLE, TITLE_FIELD, TITLE_BLANK)
DESCRIPTION = Refusal(
    'description',
    {'description': '## A'},
    "description line '## A' reads as a heading",
    field='description',
)
DATE = Refusal(
    'date',
    {'date': 'x'},
    "completion date must be an ISO date, not 'x'",
    field='date',
)
CHANGE_DATE = Refusal(
    'date of a change',
    {'date': 'x'},
    "change date must be an ISO date, not 'x'",
    field='date',
)
NOTE_DATE = Refusal(
    'date of a note',
    {'date': 'x'},
    "note date must be an ISO date, not 'x'",
    field='date',
)
CLOSED_ID = Refusal(
    'id of a closed task',
    {'selector': 'cl01aa'},
    "no open task has the id 'cl01aa'",
    field='selector',
)
TWINS = "'twin' matches 2 open tasks: 'A twin', 'Another twin'"
CLOSED_TWINS = (
    "'closed twin' matches 2 tasks in the journal:\n"
    'ct02aa  2026-08-02  Another closed twin\n'
    'ct01aa  2026-08-01  A closed twin'
)


class WriteRefusalOrderTests(TestCase):
    """Contract tests for each battodo.lib write that takes inputs."""

    maxDiff = None
    assert_order = assert_refusal_order

    def setUp(t) -> None:
        t.source, t.fixture = source_and_fixture(t)
        t.unknown_list = Refusal(
            'list',
            {'list_name': 'no-list'},
            f"no list named 'no-list' in {t.source}; "
            'available: a-list, b-list',
            field='list_name',
        )

    def test_add_item(t) -> None:
        write = partial(
            add_item, front_end='cli', list_name='a-list', title='A new task'
        )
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

    def test_add_subtask(t) -> None:
        write = partial(
            add_subtask, front_end='cli', selector='ta01aa', title='A step'
        )
        fields = [LOE, DUE, REPEAT, *TAG_RULES]
        last = [*TITLE_RULES, DESCRIPTION]

        for selector in (MISSING, EMPTY, CLOSED_ID):
            t.assert_order(write, [ATTRS, NOTE, *fields, selector, *last])
            t.assert_order(write, [ATTRS, NOTE, NO_HOME, *fields, selector])

    def test_update_item(t) -> None:
        with t.subTest(case='an open task'):
            write = partial(update_item, front_end='cli', selector='ta01aa')
            fields = [PRIORITY, LOE, DUE, REPEAT, *TAG_RULES]
            with_subtasks = Refusal(
                'subtasks of an open task',
                {'with_subtasks': True},
                "'ta01aa' names an open task: only a closed task reopens "
                'with its subtasks',
                field='with_subtasks',
            )
            nothing = Refusal(
                'nothing named',
                {},
                'nothing to update: name a field, a title, a description, '
                'a list or an attribute',
            )
            texts = [*TITLE_RULES, DESCRIPTION]

            t.assert_order(
                write,
                [ATTRS, NOTE, with_subtasks, *fields, *texts, t.unknown_list],
            )
            t.assert_order(write, [ATTRS, NOTE, with_subtasks, nothing])
            t.assert_order(
                write,
                [ATTRS, NOTE, NO_HOME, CHANGE_DATE, with_subtasks, *fields],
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
            write = partial(update_item, front_end='cli', selector='twin')
            by_field = Refusal(
                'selector, field',
                {'tags': 'x'},
                TWINS,
                field='selector',
            )
            by_text = Refusal(
                'selector, text',
                {'description': 'New'},
                TWINS,
                field='selector',
            )
            by_list = Refusal(
                'selector, list',
                {'list_name': 'b-list'},
                TWINS,
                field='selector',
            )

            t.assert_order(
                write,
                [
                    PRIORITY,
                    LOE,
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
            write = partial(update_item, front_end='cli', selector='su01aa')
            values = [ATTRS, NOTE, LOE, DUE, REPEAT, *TAG_RULES]
            move = Refusal(
                'list of a subtask',
                {'list_name': 'b-list', 'tags': 'x'},
                "'A subtask' is a subtask: only a top-level task moves to "
                'another list',
                field='list_name',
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
            write = partial(update_item, front_end='cli', selector='cl01aa')
            several = Refusal(
                'several closed tasks',
                {'selector': 'closed twin'},
                CLOSED_TWINS,
                field='selector',
            )
            values = [ATTRS, NOTE, PRIORITY, LOE, DUE, REPEAT, *TAG_RULES]
            last = [t.unknown_list, *TITLE_RULES, DESCRIPTION]

            t.assert_order(write, [*values, MISSING, *last])
            t.assert_order(write, [*values, several, *last])

        # The check stands before each refusal of the edit.
        with t.subTest(case='a closed task, with the reopen off'):
            write = partial(
                update_item, front_end='cli', selector='cl01aa', reopen=False
            )
            not_open = Refusal(
                'id of no open task',
                {
                    **PRIORITY.inputs,
                    **TITLE.inputs,
                    **t.unknown_list.inputs,
                    'with_subtasks': True,
                },
                "no open task has the id 'cl01aa'",
                field='selector',
            )

            t.assert_order(
                write, [ATTRS, NOTE, NO_HOME, CHANGE_DATE, EMPTY, not_open]
            )

        with t.subTest(case='a closed subtask that its list holds'):
            write = partial(update_item, front_end='cli', selector='he01aa')
            values = [ATTRS, NOTE, LOE, DUE, REPEAT, *TAG_RULES]
            move = Refusal(
                'list of a subtask',
                {'list_name': 'b-list'},
                "'A held subtask' is a subtask: only a top-level task moves "
                'to another list',
                field='list_name',
            )

            t.assert_order(
                write,
                [*values, move, ROOT_PRIORITY, *TITLE_RULES, DESCRIPTION],
            )

        # A named field reads the record before a subtask refuses it.
        with t.subTest(case='a closed subtask that no list holds'):
            write = partial(update_item, front_end='cli', selector='lo01aa')
            values = [ATTRS, NOTE, LOE, DUE, REPEAT, *TAG_RULES]
            move = Refusal(
                'list of a subtask',
                {'list_name': 'b-list'},
                "'A lost subtask' is a subtask: only a top-level task moves "
                'to another list',
                field='list_name',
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
            write = partial(complete_item, front_end='cli', selector='ta01aa')
            weekly = Refusal(
                'repeating subtask',
                {'selector': 'we01aa'},
                "'A weekly parent' has a repeating subtask, 'A weekly "
                "subtask' [ID:we02aa]: remove its repeat first",
            )
            odd = Refusal(
                'repeat',
                {'selector': 'od01aa'},
                REPEAT.text,
                field='repeat',
            )
            weekly_and_odd = Refusal(
                'repeating subtask, then repeat',
                {'selector': 'od02aa'},
                "'An odd parent' has a repeating subtask, 'An odd subtask' "
                '[ID:od03aa]: remove its repeat first',
            )

            for last in (weekly, odd, weekly_and_odd):
                t.assert_order(write, [ATTRS, NOTE, DATE, last])
            for last in (MISSING, EMPTY, CLOSED_ID):
                t.assert_order(write, [ATTRS, NOTE, NO_HOME, DATE, last])

        with t.subTest(case='a scratch'):
            write = partial(
                complete_item, front_end='cli', selector='ta01aa', scratch=True
            )

            for last in (MISSING, EMPTY, CLOSED_ID):
                t.assert_order(write, [ATTRS, NOTE, DATE, last])

    def test_annotate_item(t) -> None:
        text = Refusal(
            'text',
            {'text': ''},
            NOTE.text,
            field='text',
        )
        nothing = Refusal(
            'nothing named',
            {'text': None},
            'nothing to note: give a note or an attribute',
        )
        write = partial(
            annotate_item, front_end='cli', selector='ta01aa', text='A note'
        )

        for selector in (MISSING, EMPTY, CLOSED_ID):
            t.assert_order(write, [ATTRS, text, NO_HOME, NOTE_DATE, selector])
            t.assert_order(write, [NO_HOME, nothing, selector])
