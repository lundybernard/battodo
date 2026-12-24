"""Property tests for the list writes, driven by Hypothesis.

Each case writes a source drawn from the schema grammar, runs one write
entry point of `battodo.lib` on it, and asserts the answer and what the
source holds after the write: the list files, the completed log and the
journal. The expected outcome derives from the drawn source and the
clock, never from the code under test. The cases began as the mutate
slice's oracle and outlived it.

A new task id is random, so each case draws new ids from a stand-in,
and the two outcomes compare up to a renaming of the new ids.
"""

import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date, datetime
from functools import cache
from itertools import count
from json import dumps, loads
from operator import itemgetter
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, NamedTuple
from unittest import TestCase
from unittest.mock import Mock, patch

from hypothesis import assume, given
from hypothesis import strategies as st

from battodo.journal import Journal
from battodo.lib import (
    add_item,
    annotate_item,
    backfill_items,
    complete_item,
    update_item,
)
from battodo.lists import ListError
from battodo.parser import (
    CHECKBOX_RE,
    OPEN_HEADING,
    TaskNode,
    TodoDocument,
    parse_date,
)
from battodo.repeat import next_due
from battodo.selector import SelectionError
from battodo.supplied import SuppliedAttributes
from tests.environment import TZ

from .item_test import item_selectors
from .strategies import NEARBY, OTHER_MARKS, TODAY, grammar
from .task_test import LIST_FILE, Answer, descend, outcome

# The clock every write runs at. Its day is TODAY.
NOW = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)
# A second list, and the text of a list that holds no task.
OTHER_FILE = 'b-list.md'
OTHER = '# Another list\n\n## Open\n'
LOG_FILE = 'completed.md'
# Stands in for the source directory, which an answer may name.
SOURCE = '<source>'
# A new id as the stand-in draws it. No drawn text holds one: at most
# four characters of a title come before its bracket, and a drawn field
# value is shorter.
NEW_ID = 'fresh[{:04}'
NEW_ID_RE = re.compile(r'fresh\[\d{4,}')
# The event fields that differ on every run.
VOLATILE = frozenset({'event_id', 'occurred_at', 'recorded_at'})
# How the ids that each close of a reopen case draws start.
CLOSED_ID = 'closed{}['
# A title that closed tasks share up to the number.
TWIN = 'twin {}'
# How a selector that names no open task is refused.
NO_OPEN_TASK = 'no open task matches'
# The errors a write refuses with, before it writes anything.
REFUSALS = (ListError, SelectionError, ValueError)
# The options a write reads, by the field each supplies, in the order
# the write passes them on.
ADD_OPTIONS = {
    'P': 'priority',
    'LOE': 'loe',
    'DUE': 'due',
    'REPEAT': 'repeat',
    'TAGS': 'tags',
}
UPDATE_OPTIONS = {
    'P': 'priority',
    'DUE': 'due',
    'REPEAT': 'repeat',
    'TAGS': 'tags',
}
SUBTASK_OPTIONS = {
    'LOE': 'loe',
    'DUE': 'due',
    'REPEAT': 'repeat',
    'TAGS': 'tags',
}
# SCHEMA.md's field order, which an add and a log entry write in.
SCHEMA_FIELDS = ('P', 'LOE', 'DUE', 'REPEAT', 'TAGS')
# The fields an update clears with `None` (ADR 0028).
CLEARABLE_FIELDS = ('DUE', 'REPEAT', 'TAGS')
# The fields only a top-level task carries.
ROOT_FIELDS = ('P',)
# The indent each level of the schema adds.
INDENT = '  '
# How far a description line indents past its task line.
DESCRIPTION_INDENT = ' ' * 6
# Description lines the parser reads back as something else.
REFUSED_LINES = (
    '',
    '   ',
    '- [ ] A task line',
    '  - [x] A done task line',
    '## A heading',
    '<!-- A comment -->',
    'A line\rbroken',
)
# What a supplied text holds where it breaks its task line.
LINE_BREAKERS = ('\n', '\r', '\r\n')
# How each known field starts. The name keeps each apart from `NEW_ID`.
FIELD_MARKERS = (
    '[P:',
    '[LOE:',
    '[DUE:',
    '[BUMPED:',
    '[ADDED:',
    '[REPEAT:',
    '[TAGS:',
    '[ID:',
)
# An attribute key, and the comma-then-key that ends a segment.
ATTRIBUTE_KEY = r'[a-z][a-z0-9_]*'
SEPARATOR_RE = re.compile(rf',[ \t]*{ATTRIBUTE_KEY}=')


class AddItemTests(TestCase):
    """Property tests for battodo.lib.add_item."""

    maxDiff = None

    @given(st.data())
    def test_task(t, data: st.DataObject) -> None:
        lists = data.draw(source_lists())
        list_name = data.draw(list_names())
        title = data.draw(supplied_titles())
        options = data.draw(supplied_options(ADD_OPTIONS))
        description = data.draw(supplied_descriptions())
        named = described(options, description)
        given = data.draw(supplied_attributes())
        before = Source(lists, None, [])
        expected = foreseen(
            added,
            before,
            list_name,
            title,
            options,
            description,
            given,
        )

        with written(before) as directory:
            conf = configuration(directory)
            ret = observed(
                add_item,
                conf,
                directory,
                list_name=list_name,
                title=title,
                **named,
                attrs=given.text,
                note=given.note,
            )

        t.assertEqual(ret, expected)

    @given(st.data())
    def test_subtask(t, data: st.DataObject) -> None:
        lists = data.draw(source_lists())
        parent = data.draw(list_selectors(lists))
        found = sought(lists, parent)
        list_name = data.draw(parent_list_names(found))
        title = data.draw(supplied_titles())
        some_options = either(st.just({}), subtask_options())
        options = data.draw(some_options)
        description = data.draw(supplied_descriptions())
        named = described(options, description)
        unnamed = Attributes(None, None)
        given = data.draw(either(st.just(unnamed), supplied_attributes()))
        before = Source(lists, None, [])
        expected = foreseen(
            added_below,
            before,
            found,
            parent,
            list_name,
            title,
            options,
            description,
            given,
        )

        with written(before) as directory:
            conf = configuration(directory)
            ret = observed(
                add_item,
                conf,
                directory,
                list_name=list_name,
                title=title,
                parent=parent,
                **named,
                attrs=given.text,
                note=given.note,
            )

        t.assertEqual(ret, expected)

    @given(st.data())
    def test_subtask_alone(t, data: st.DataObject) -> None:
        lists = data.draw(source_lists())
        parent = data.draw(list_selectors(lists))
        found = sought(lists, parent)
        list_name = data.draw(parent_list_names(found))
        title = data.draw(grammar.titles)
        before = Source(lists, None, [])
        expected = foreseen(
            added_below,
            before,
            found,
            parent,
            list_name,
            title,
            {},
            None,
            Attributes(None, None),
        )

        with written(before) as directory:
            conf = configuration(directory)
            ret = observed(
                add_item,
                conf,
                directory,
                list_name=list_name,
                title=title,
                parent=parent,
            )

        t.assertEqual(ret, expected)


class UpdateItemTests(TestCase):
    """Property tests for battodo.lib.update_item."""

    maxDiff = None

    @given(st.data())
    def test_outcome(t, data: st.DataObject) -> None:
        lists = data.draw(source_lists())
        selector = data.draw(list_selectors(lists))
        found = sought(lists, selector)
        drawn_inputs = data.draw(update_inputs())
        named = data.draw(with_held(drawn_inputs, held_inputs(found)))
        list_name = data.draw(st.one_of(st.none(), list_names()))
        with_subtasks = data.draw(either(st.just(False), st.booleans()))
        unnamed = Attributes(None, None)
        given = data.draw(either(st.just(unnamed), supplied_attributes()))
        before = Source(lists, None, [])
        expected = foreseen(
            updated,
            before,
            found,
            named.get('title'),
            options_of(named),
            named.get('description'),
            given,
            list_name,
            selector,
            with_subtasks,
        )

        with written(before) as directory:
            conf = configuration(directory)
            ret = observed(
                update_item,
                conf,
                directory,
                selector=selector,
                **named,
                attrs=given.text,
                note=given.note,
                list_name=list_name,
                with_subtasks=with_subtasks,
            )

        t.assertEqual(ret, expected)

    @given(st.data())
    def test_update_alone(t, data: st.DataObject) -> None:
        lists = data.draw(source_lists())
        selector = data.draw(list_selectors(lists))
        found = sought(lists, selector)
        title = data.draw(grammar.titles)
        before = Source(lists, None, [])
        expected = foreseen(
            updated,
            before,
            found,
            title,
            {},
            None,
            Attributes(None, None),
            None,
            selector,
            False,
        )

        with written(before) as directory:
            conf = configuration(directory)
            ret = observed(
                update_item,
                conf,
                directory,
                selector=selector,
                title=title,
            )

        t.assertEqual(ret, expected)

    @given(st.data())
    def test_move(t, data: st.DataObject) -> None:
        lists = data.draw(source_lists())
        selector = data.draw(list_selectors(lists))
        before = Source(lists, None, [])
        found = sought(lists, selector)
        list_name = data.draw(target_names(found))
        unnamed = Attributes(None, None)
        expected = foreseen(
            updated,
            before,
            found,
            None,
            {},
            None,
            unnamed,
            list_name,
            selector,
            False,
        )

        with written(before) as directory:
            conf = configuration(directory)
            ret = observed(
                update_item,
                conf,
                directory,
                selector=selector,
                list_name=list_name,
            )

        t.assertEqual(ret, expected)

    @given(st.data())
    def test_reopen_alone(t, data: st.DataObject) -> None:
        before = data.draw(closed_sources())
        closed = data.draw(st.sampled_from(closes(before)))
        selector = data.draw(closed_selectors(closed))
        with_subtasks = data.draw(st.booleans())
        expected = foreseen(
            updated,
            before,
            sought(before.lists, selector),
            None,
            {},
            None,
            Attributes(None, None),
            None,
            selector,
            with_subtasks,
        )

        with written(before) as directory:
            conf = configuration(directory)
            ret = observed(
                update_item,
                conf,
                directory,
                selector=selector,
                with_subtasks=with_subtasks,
            )

        t.assertEqual(ret, expected)

    @given(st.data())
    def test_reopen(t, data: st.DataObject) -> None:
        before = data.draw(closed_sources())
        closed = data.draw(st.sampled_from(closes(before)))
        selector = data.draw(closed_selectors(closed))
        some_inputs = either(st.just({}), update_inputs())
        drawn_inputs = data.draw(some_inputs)
        held = held_inputs(recorded_task(closed))
        named = data.draw(with_held(drawn_inputs, held))
        list_name = data.draw(either(st.none(), list_names()))
        with_subtasks = data.draw(st.booleans())
        unnamed = Attributes(None, None)
        given = data.draw(either(st.just(unnamed), supplied_attributes()))
        expected = foreseen(
            updated,
            before,
            sought(before.lists, selector),
            named.get('title'),
            options_of(named),
            named.get('description'),
            given,
            list_name,
            selector,
            with_subtasks,
        )

        with written(before) as directory:
            conf = configuration(directory)
            ret = observed(
                update_item,
                conf,
                directory,
                selector=selector,
                **named,
                attrs=given.text,
                note=given.note,
                list_name=list_name,
                with_subtasks=with_subtasks,
            )

        t.assertEqual(ret, expected)


class CompleteItemTests(TestCase):
    """Property tests for battodo.lib.complete_item."""

    maxDiff = None

    @given(st.data())
    def test_outcome(t, data: st.DataObject) -> None:
        lists = data.draw(source_lists())
        selector = data.draw(list_selectors(lists))
        log = data.draw(logs())
        given = data.draw(supplied_attributes())
        scratch = data.draw(st.booleans())
        day = data.draw(completion_days())
        before = Source(lists, log, [])
        found = sought(lists, selector)
        model = scratched if scratch else completed
        expected = foreseen(model, before, found, given, day)

        with written(before) as directory:
            conf = configuration(directory)
            ret = observed(
                complete_item,
                conf,
                directory,
                selector=selector,
                date=day,
                scratch=scratch,
                attrs=given.text,
                note=given.note,
            )

        t.assertEqual(ret, expected)


class AnnotateItemTests(TestCase):
    """Property tests for battodo.lib.annotate_item."""

    maxDiff = None

    @given(st.data())
    def test_outcome(t, data: st.DataObject) -> None:
        lists = data.draw(source_lists())
        selector = data.draw(list_selectors(lists))
        log = data.draw(logs())
        given = data.draw(note_inputs())
        before = Source(lists, log, [])
        found = sought(lists, selector)
        expected = foreseen(annotated, before, found, given)

        with written(before) as directory:
            conf = configuration(directory)
            ret = observed(
                annotate_item,
                conf,
                directory,
                selector=selector,
                text=given.note,
                attrs=given.text,
            )

        t.assertEqual(ret, expected)


class BackfillItemsTests(TestCase):
    """Property tests for battodo.lib.backfill_items."""

    maxDiff = None

    @given(st.data())
    def test_outcome(t, data: st.DataObject) -> None:
        lists = data.draw(source_lists())
        before = Source(lists, None, [])
        expected = foreseen(backfilled, before)

        with written(before) as directory:
            conf = configuration(directory)
            ret = observed(backfill_items, conf, directory)

        t.assertEqual(ret, expected)


class SuppliedAttributesTests(TestCase):
    """Property tests for battodo.supplied.SuppliedAttributes."""

    maxDiff = None

    @given(st.data())
    def test_checked(t, data: st.DataObject) -> None:
        attrs = data.draw(attribute_maps())
        note = data.draw(st.one_of(st.none(), attribute_values()))
        text = ', '.join(f'{key}={value}' for key, value in attrs.items())
        expected = attrs if note is None else {**attrs, 'note': note}

        ret = SuppliedAttributes(text or None, note).checked

        # Every value comes back whole, in the order given.
        t.assertEqual(list(ret.items()), list(expected.items()))


def list_names() -> st.SearchStrategy[str]:
    """A list the source holds, or a name no list need carry."""
    return st.one_of(st.sampled_from(['a-list', 'b-list']), grammar.titles)


def supplied_titles() -> st.SearchStrategy[str]:
    """A title a caller supplies.

    One draw in four holds one of `breakers`.
    """
    broken = st.tuples(
        grammar.titles,
        breakers(),
        grammar.titles,
    ).map(''.join)
    return either(grammar.titles, either(grammar.titles, broken))


def breakers() -> st.SearchStrategy[str]:
    """Text that changes how a task line reads back."""
    return st.one_of(
        st.sampled_from(LINE_BREAKERS),
        st.sampled_from(FIELD_MARKERS),
        # A title that holds one reads back whole.
        st.just(']'),
    )


def attribute_maps() -> st.SearchStrategy[dict[str, str]]:
    """Up to four attributes, none of them keyed `note`."""
    keys = st.from_regex(ATTRIBUTE_KEY, fullmatch=True).filter(
        lambda key: key != 'note'
    )
    return st.dictionaries(keys, attribute_values(), max_size=4)


def attribute_values() -> st.SearchStrategy[str]:
    """A value on one line, rich in commas, `=` and spaces.

    A comma followed by a key and `=` ends a segment by design, so no
    value holds one.
    """
    text = st.text(
        st.characters(codec='utf-8', exclude_characters='\n\r'),
        max_size=4,
    )
    pieces = st.one_of(st.sampled_from([',', '=', ', ', ' Suite 4']), text)
    values = st.lists(pieces, min_size=1, max_size=4).map(''.join)
    return values.filter(lambda value: value and separated(value))


def separated(text: str) -> bool:
    """Whether `text` holds no comma-then-key, so it stays one segment."""
    return SEPARATOR_RE.search(text) is None


# Cached: the strategy is a deep tree, and a draw is cheap only once it
# is built.
@cache
def supplied_attributes() -> st.SearchStrategy['Attributes']:
    """The attribute inputs of a write, each left off or given.

    One first segment in four, and one note in four, does not read.
    """
    first = either(
        attribute_segments(),
        either(attribute_segments(), odd_first_segments()),
    )
    segments = st.tuples(
        first,
        st.lists(attribute_segments(), max_size=2),
    ).map(lambda drawn: [drawn[0], *drawn[1]])
    notes = either(
        attribute_values(), either(attribute_values(), odd_values())
    )
    return st.builds(
        Attributes,
        st.one_of(st.none(), segments),
        st.one_of(st.none(), notes),
    )


def note_inputs() -> st.SearchStrategy['Attributes']:
    """The TEXT and `--attrs` of a note.

    Half the draws give a readable TEXT alone, so most notes reach the
    task; the rest are any attribute inputs, none at all among them.
    """
    alone = st.builds(Attributes, st.none(), attribute_values())
    return either(supplied_attributes(), alone)


def attribute_segments() -> st.SearchStrategy[str]:
    """A `key=value` segment with a key of the grammar.

    The keys repeat often, `note` among them, and one value in eight
    does not read.
    """
    keys = either(
        st.from_regex(ATTRIBUTE_KEY, fullmatch=True),
        st.sampled_from(['cost', 'note']),
    )
    odd = either(attribute_values(), odd_values())
    values = either(attribute_values(), either(attribute_values(), odd))
    return st.builds('{}={}'.format, keys, values).filter(separated)


def odd_first_segments() -> st.SearchStrategy[str]:
    """A first segment that does not read: no `=`, or an odd key.

    Only the first segment can hold one: the split takes a later
    segment from its own key.
    """
    text = st.text(
        st.characters(codec='utf-8', exclude_characters='='),
        max_size=6,
    )
    odd_keys = text.filter(lambda key: not re.fullmatch(ATTRIBUTE_KEY, key))
    keyed = st.builds('{}={}'.format, odd_keys, attribute_values())
    return st.one_of(text, keyed).filter(separated)


def odd_values() -> st.SearchStrategy[str]:
    """A value that does not read: empty, or broken across lines.

    Some breaks follow a comma and lead a key, which does not split.
    """
    breaks = ['\n', '\r', '\r\n', ',\ncost=', ',\r\nnote=']
    broken = st.tuples(
        attribute_values(),
        st.sampled_from(breaks),
        attribute_values(),
    ).map(''.join)
    return st.one_of(st.just(''), broken.filter(separated))


def supplied_options(
    table: dict[str, str],
) -> st.SearchStrategy[dict[str, str]]:
    """Each option `table` names, left off or given a drawn value.

    Half the options are left off.
    """
    drawn = {
        option: either(st.none(), option_values(field))
        for field, option in table.items()
    }
    return st.fixed_dictionaries(drawn).map(given_options)


def update_inputs() -> st.SearchStrategy[dict[str, str]]:
    """The options, the title and the description an update names.

    Each is left off or given a drawn value.
    """
    return st.builds(
        described,
        st.builds(
            titled,
            supplied_options(UPDATE_OPTIONS),
            st.one_of(st.none(), supplied_titles()),
        ),
        supplied_descriptions(),
    )


def titled(options: dict[str, str], title: str | None) -> dict[str, str]:
    """The options, and the title where one is supplied."""
    if title is None:
        return options
    return {**options, 'title': title}


def with_held(
    named: dict[str, str],
    held: dict[str, str],
) -> st.SearchStrategy[dict[str, str]]:
    """The named inputs, each the one the task holds in half the draws.

    An input the task holds is no change.
    """
    drawn = {
        name: either(st.just(value), st.just(held.get(name, value)))
        for name, value in named.items()
    }
    return st.fixed_dictionaries(drawn)


def held_inputs(found: Answer | TaskNode) -> dict[str, str]:
    """The inputs an update names to leave the task as it is.

    A field the task does not carry is held by no option, except a
    clearable one, which a clear leaves as it is. A task with no
    description holds the empty one. A selector that reached no task
    holds only the clears.
    """
    if isinstance(found, str):
        return {UPDATE_OPTIONS[field]: 'None' for field in CLEARABLE_FIELDS}
    task = found if isinstance(found, TaskNode) else found[2][-1]
    held = {
        option: task.fields[field]
        for field, option in UPDATE_OPTIONS.items()
            if field in task.fields
    }  # fmt: skip
    cleared = {
        UPDATE_OPTIONS[field]: task.fields.get(field) or 'None'
        for field in CLEARABLE_FIELDS
    }
    return {
        **held,
        **cleared,
        'title': task.title,
        'description': task.description or '',
    }


def options_of(named: dict[str, str]) -> dict[str, str]:
    """The options among the named inputs, without title or description."""
    return {
        name: value
        for name, value in named.items()
            if name in UPDATE_OPTIONS.values()
    }  # fmt: skip


def supplied_descriptions() -> st.SearchStrategy[str | None]:
    """A description a caller supplies, or None for none supplied.

    Half the draws supply none. The rest are empty or `None`, which an
    update reads as a clear, or one to three lines; one draw in four of
    those holds a line the parser reads back as something else.
    """
    lines = st.lists(description_texts(), min_size=1, max_size=3)
    refused = st.tuples(lines, st.sampled_from(REFUSED_LINES), st.data())
    given = either(
        either(lines, lines),
        refused.map(with_refused_line),
    ).map('\n'.join)
    return either(st.none(), either(st.sampled_from(['', 'None']), given))


def description_texts() -> st.SearchStrategy[str]:
    """One description line as a caller types it, indent and all."""
    return st.builds(
        str.__add__,
        st.sampled_from(['', ' ', '    ']),
        grammar.titles.filter(
            lambda text: not text.strip().startswith(OTHER_MARKS)
        ),
    )


def with_refused_line(
    drawn: tuple[list[str], str, st.DataObject],
) -> list[str]:
    """The lines with the refused line at a drawn place among them."""
    lines, refused, data = drawn
    place = data.draw(st.integers(min_value=0, max_value=len(lines)))
    return [*lines[:place], refused, *lines[place:]]


def described(
    options: dict[str, str],
    description: str | None,
) -> dict[str, str]:
    """The options, and the description where one is supplied."""
    if description is None:
        return options
    return {**options, 'description': description}


class Source(NamedTuple):
    """What a source directory holds: lists, completed log, events."""

    lists: dict[str, str]
    log: str | None
    events: list[dict[str, Any]]


def source_lists() -> st.SearchStrategy[dict[str, str]]:
    """Two drawn lists. In half the draws one of them is OTHER."""
    texts = grammar.documents.map(itemgetter(0))
    pairs = st.tuples(texts, either(st.just(OTHER), texts))
    return pairs.flatmap(st.permutations).map(
        lambda drawn: dict(zip((LIST_FILE, OTHER_FILE), drawn))
    )


def list_selectors(lists: dict[str, str]) -> st.SearchStrategy[str]:
    """A selector the item suite draws, over the tasks of every list."""
    return item_selectors([ancestry for *_, ancestry in placed(lists)])


def placed(lists: dict[str, str]) -> list[tuple[str, str, list[TaskNode]]]:
    """Every task of the lists: its file, the text there, its ancestry."""
    return [
        (file, text, ancestry)
        for file, text in sorted(lists.items())
        for ancestry in descend(TodoDocument(text).tasks, [])
    ]


def sought(lists: dict[str, str], selector: str) -> Answer:
    """The one open task the selector names in the lists, or the error."""
    tasks = placed(lists)
    found = outcome('', [ancestry for *_, ancestry in tasks], selector)
    if isinstance(found, str):
        return found
    return next(task for task in tasks if task[2] is found[2])


def foreseen(
    model: Callable[..., 'Outcome'],
    before: Source,
    *args: Any,
) -> Any:
    """The outcome `model` derives, in canonical form.

    A refused write answers with the error and leaves `before` as it
    was.
    """
    try:
        found = model(before, *args)
    except REFUSALS as error:
        found = Outcome(refusal(error), before)
    return canonical(found)


def added(
    before: Source,
    list_name: str,
    title: str,
    options: dict[str, str],
    description: str | None,
    given: 'Attributes',
) -> 'Outcome':
    """A new top-level task, last in the open section of its list.

    It carries the supplied fields in SCHEMA.md order, then its add
    date and a new id. Its description lines follow it. Its event
    carries the attributes.
    """
    attrs = attributes(given)
    name = list_file(before, list_name)
    values = checked(supplied(options, ADD_OPTIONS))
    refuse_field('title', title)
    lines = description_lines(description or '')
    fields = {
        **ordered(values),
        'ADDED': TODAY.isoformat(),
        'ID': next(new_ids()),
    }
    doc = TodoDocument(before.lists[name])
    index = doc.append_open(f'- [ ] {title}')
    doc.set_fields(index, fields)
    describe(doc, index, '', lines)
    entry = doc.lines[index]
    payload = addition(block(doc, index, lines), fields, attrs, name)
    event = Appended('TaskAdded', f'task/{fields["ID"]}', payload, name)
    lists = {**before.lists, name: doc.text}
    after = Source(lists, before.log, journal(before, [event]))
    return Outcome(f'{entry}\n{SOURCE}/{name}', after)


@contextmanager
def written(before: Source) -> Iterator[Path]:
    """A source directory holding the lists, the log and the events."""
    with TemporaryDirectory() as tmp:
        directory = Path(tmp)
        for name, text in before.lists.items():
            (directory / name).write_text(text, encoding='utf-8')
        if before.log is not None:
            (directory / LOG_FILE).write_text(before.log, encoding='utf-8')
        journal = Journal(directory)
        for event in before.events:
            journal.append(
                event['type'],
                event['stream_id'],
                event['payload'],
                actor=event['metadata']['actor'],
                source_file=event['metadata']['source_file'],
            )
        yield directory


def configuration(directory: Path) -> Mock:
    """A resolved configuration that names `directory` as the source."""
    conf = Mock(spec=['view'])
    conf.view = Mock(spec=['source_dir'])
    conf.view.source_dir = str(directory)
    return conf


def observed(
    write: Callable[..., str],
    conf: Mock,
    directory: Path,
    **inputs: str | bool | None,
) -> Any:
    """What `write` answers and leaves in `directory`, canonical.

    `inputs` are the command inputs `write` takes beside `conf`.
    """
    with patch('battodo.lists.new_task_id', autospec=True) as new_task_id:
        new_task_id.side_effect = drawn_ids(held(directory))
        try:
            answer = write(conf, NOW, **inputs)
        except REFUSALS as error:
            answer = refusal(error)
    named = answer.replace(str(directory), SOURCE)
    after = held(directory)
    return canonical(Outcome(named, after))


def drawn_ids(before: Source) -> Iterator[str]:
    """Each of `new_ids`, and before each one every id in use by then.

    Those are the ids that `before` holds and the new ids drawn so far. A
    write skips them, so the ids that it takes are those of `new_ids`.
    """
    used = [
        ancestry[-1].task_id
        for *_, ancestry in placed(before.lists)
            if ancestry[-1].task_id
    ]  # fmt: skip
    used.extend(
        event['stream_id'].removeprefix('task/') for event in before.events
    )
    for new_id in new_ids():
        yield from (*used, new_id)
        used.append(new_id)


def target_names(found: Answer) -> st.SearchStrategy[str]:
    """The list a move names: three draws in four, not the task's own."""
    names = [Path(OTHER_FILE).stem, Path(LIST_FILE).stem]
    if not isinstance(found, str) and found[0] == OTHER_FILE:
        names.reverse()
    return either(st.just(names[0]), st.sampled_from(names))


def parent_list_names(found: Answer) -> st.SearchStrategy[str]:
    """Most draws name the list that holds the parent."""
    file = LIST_FILE if isinstance(found, str) else found[0]
    return either(st.just(Path(file).stem), list_names())


def subtask_options() -> st.SearchStrategy[dict[str, str]]:
    """The options of a subtask add.

    One draw in four may offer a field only a top-level task carries.
    """
    child = supplied_options(SUBTASK_OPTIONS)
    return either(child, either(child, supplied_options(ADD_OPTIONS)))


def added_below(
    before: Source,
    found: Answer,
    parent: str,
    list_name: str,
    title: str,
    options: dict[str, str],
    description: str | None,
    given: 'Attributes',
) -> 'Outcome':
    """A new subtask, last in its parent's block, one level deeper.

    It carries the supplied fields in SCHEMA.md order, then a new id,
    and its description lines follow it. A parent with no id is stamped
    first, on an event of its own. The event of the subtask carries the
    attributes.
    """
    attrs = attributes(given)
    name = list_file(before, list_name)
    fields = supplied(options, ADD_OPTIONS)
    refuse_root_fields(fields)
    values = checked(fields)
    file, text, ancestry = reached(found)
    if name != file:
        raise ValueError(f'{parent!r} names a task in {file}, not {name}')
    node = ancestry[-1]
    refuse_field('title', title)
    lines = description_lines(description or '')
    new = new_ids()
    stamped = not node.task_id
    parent_id = node.task_id or next(new)
    child_fields = {**ordered(values), 'ID': next(new)}
    doc = TodoDocument(text)
    if stamped:
        doc.set_field(node.raw_index, 'ID', parent_id)
    index = max(node.block) + 1
    indent = ' ' * (node.indent + len(INDENT))
    doc.insert(index, f'{indent}- [ ] {title}')
    doc.set_fields(index, child_fields)
    describe(doc, index, indent, lines)
    entry = doc.lines[index]
    events = []
    if stamped:
        stamp = {
            'delta': {'ID': [None, parent_id]},
            'snapshot': snapshot(node, file),
        }
        events.append(
            Appended('TaskUpdated', f'task/{parent_id}', stamp, file)
        )
    added_block = block(doc, index, lines)
    added_payload = addition(added_block, child_fields, attrs, file)
    child = {**added_payload, 'parent': parent_id}
    child_stream = f'task/{child_fields["ID"]}'
    events.append(Appended('TaskAdded', child_stream, child, file))
    lists = {**before.lists, file: doc.text}
    after = Source(lists, before.log, journal(before, events))
    return Outcome(f'{entry}\n{SOURCE}/{file}', after)


def updated(
    before: Source,
    found: Answer,
    title: str | None,
    options: dict[str, str],
    description: str | None,
    given: 'Attributes',
    list_name: str | None,
    selector: str,
    with_subtasks: bool,
) -> 'Outcome':
    """The task with the named fields and title written over its own.

    A description named replaces its description lines, and an empty
    one clears them. A due date, a repeat or tags of None clear the
    field. A field value, a title or a description that the task holds
    is no change, and so is a clear of a field it does not carry. A task
    with no id is given one.
    The event carries the attributes. A top-level task bound for another
    list takes its whole block there, last in the open section. An open
    task refuses the subtasks of a reopen.
    """
    attrs = attributes(given)
    fields = supplied(options, UPDATE_OPTIONS)
    if not selector.strip():
        # The update refuses a blank selector before it reads the edit.
        reached(found)
    if isinstance(found, str) and found.startswith(NO_OPEN_TASK):
        # No open task answers, so the update reopens a closed one.
        return reopened(
            before,
            selector,
            title,
            options,
            description,
            given,
            list_name,
            with_subtasks,
        )
    if with_subtasks:
        raise ValueError(
            f'{selector!r} names an open task: --with-subtasks reopens a '
            'closed task and its subtasks'
        )
    # Each named input is read, then the task, to tell whether the input
    # changes it.
    values = changed(fields)
    if values:
        *_, ancestry = reached_task(found, list_name, fields)
        values = unheld(values, ancestry[-1])
    if title is not None:
        refuse_field('title', title)
        *_, ancestry = reached_task(found, list_name, fields)
        title = None if title.strip() == ancestry[-1].title else title
    lines = updated_lines(description)
    if lines is not None:
        *_, ancestry = reached_task(found, list_name, fields)
        held = ancestry[-1].description_lines
        lines = None if lines == held else lines
    # The list counts only where it moves the task.
    target = None if list_name is None else list_file(before, list_name)
    moves = target is not None and target != reached(found)[0]
    if not values and title is None and lines is None and not moves:
        raise ValueError(
            'nothing to update: name a field, a title, a description or a list'
        )
    file, text, ancestry = reached_task(found, list_name, fields)
    node = ancestry[-1]
    nested = len(ancestry) > 1
    name = target or file
    task_id = node.task_id or next(new_ids())
    written_fields = dict(values)
    if not node.task_id:
        written_fields['ID'] = task_id
    doc = TodoDocument(text)
    doc.set_fields(node.raw_index, written_fields)
    if title is not None:
        doc.set_title(node.raw_index, title)
    if lines is not None:
        doc.drop(set(node.note_indices))
        indent = ' ' * node.indent
        describe(doc, node.raw_index, indent, lines)
    entry = doc.lines[node.raw_index]
    lists = {**before.lists, file: doc.text}
    if name != file:
        joined = before.lists[name]
        lists.update(moved(doc, node.raw_index, file, joined, name))
    delta = {
        field: [node.fields.get(field), value]
        for field, value in written_fields.items()
    }
    if title is not None:
        delta['title'] = [node.title, title]
    if lines is not None:
        before_text = '\n'.join(node.description_lines) or None
        delta['description'] = [before_text, '\n'.join(lines) or None]
    if name != file:
        delta['list'] = [Path(file).stem, Path(name).stem]
    payload: dict[str, Any] = {
        'delta': delta,
        'snapshot': snapshot(node, file),
    }
    if nested:
        payload['ancestry'] = path_of(ancestry)
    if attrs:
        payload['attrs'] = attrs
    event = Appended('TaskUpdated', f'task/{task_id}', payload, name)
    after = Source(lists, before.log, journal(before, [event]))
    return Outcome(f'{entry}\n{SOURCE}/{name}', after)


def unheld(
    values: dict[str, str | None],
    task: TaskNode,
) -> dict[str, str | None]:
    """The values that change `task`.

    A value the task holds is no change, and so is a clear of a field it
    does not carry or carries empty.
    """
    return {
        field: value
        for field, value in values.items()
            if value != task.fields.get(field)
            and (value is not None or task.fields.get(field))
    }  # fmt: skip


def reached_task(
    found: Answer,
    list_name: str | None,
    fields: dict[str, str],
) -> tuple[str, str, list[TaskNode]]:
    """The file, its text and the ancestry of the task an update writes.

    Raises
    ------
    SelectionError
        The selector reached no open task, or several.
    ValueError
        A subtask is given a list or a field only the top-level task
        carries.
    """
    file, text, ancestry = reached(found)
    node = ancestry[-1]
    if len(ancestry) > 1:
        if list_name is not None:
            raise ValueError(
                f'{node.title!r} is a subtask: --list moves a top-level '
                'task, and its subtasks with it'
            )
        refuse_root_fields(fields)
    return file, text, ancestry


def moved(
    doc: TodoDocument,
    index: int,
    file: str,
    target: str,
    name: str,
) -> dict[str, str]:
    """The list `file` the task at `index` leaves, and `name`, which it joins.

    Each line of its block goes in the order of the file, last in the
    open section of `target`.
    """
    (task,) = [
        each
        for each in TodoDocument(doc.text).tasks
            if each.raw_index == index
    ]  # fmt: skip
    block = [doc.lines[line] for line in sorted(task.block)]
    left = TodoDocument(doc.text)
    left.drop(task.block)
    joined = TodoDocument(target)
    end = joined.open_end
    for offset, line in enumerate(block):
        joined.insert(end + offset, line)
    return {file: left.text, name: joined.text}


@st.composite
def closed_sources(draw: st.DrawFn) -> Source:
    """A source after one to four closes, at any depth, on drawn days.

    A close is a completion, or a scratch where the task refuses one or
    in one draw of four. At least one close closes its task: a repeat
    leaves its task open. Half the closed tasks share a part of their
    titles.
    """
    lists = draw(source_lists())
    before = Source(lists, None, [])
    unnamed = Attributes(None, None)
    close_count = draw(st.integers(min_value=1, max_value=4))
    for number in range(close_count):
        places = open_places(before.lists)
        if not places:
            break
        place = draw(st.sampled_from(places))
        file, text, ancestry = placed(before.lists)[place]
        if draw(st.booleans()):
            doc = TodoDocument(text)
            doc.set_title(ancestry[-1].raw_index, TWIN.format(number))
            before = before._replace(lists={**before.lists, file: doc.text})
        named = placed(before.lists)[place]
        day = draw(either(st.none(), near_days()))
        close = draw(
            either(st.just(completed), st.sampled_from([completed, scratched]))
        )
        try:
            after = close(before, named, unnamed, day).source
        except ValueError:
            after = scratched(before, named, unnamed, day).source
        # Each close, and the reopen after it, draws new ids of its own.
        old_id = CLOSED_ID.format(number)
        renamed = dumps(after).replace(NEW_ID.partition('{')[0], old_id)
        before = Source(*loads(renamed))
    assume(closes(before))
    return before


def open_places(lists: dict[str, str]) -> list[int]:
    """The place of each open task among the tasks of the lists."""
    return [
        place
        for place, (*_, ancestry) in enumerate(placed(lists))
            if not ancestry[-1].done
    ]  # fmt: skip


def closes(before: Source) -> list[dict[str, Any]]:
    """The close of each closed task, in the order the streams began.

    The last event of a stream closes its task: a scratch, or a
    completion that gives no new due date.
    """
    last = {event['stream_id']: event for event in before.events}
    return [
        event
        for event in last.values()
            if event['type'] == 'TaskScratched'
            or event['type'] == 'TaskCompleted'
            and 'DUE' not in event['payload']['delta']
    ]  # fmt: skip


def closed_selectors(closed: dict[str, Any]) -> st.SearchStrategy[str]:
    """The id of a closed task, its title, or the start of the title.

    The start of a shared title often names several tasks.
    """
    title = closed['payload']['snapshot']['title']
    shared, *_ = TWIN.partition(' ')
    start = title[: len(shared)]
    return st.one_of(
        st.just(closed_id(closed)),
        st.just(title),
        st.just(start),
    )


def closed_id(closed: dict[str, Any]) -> str:
    """The id of the task that the event closes."""
    return closed['stream_id'].removeprefix('task/')


def recorded_task(closed: dict[str, Any]) -> TaskNode:
    """The closed task as a list holds its recorded lines."""
    lines = recorded_lines(closed['payload']['snapshot'], 0)
    return TodoDocument('\n'.join([OPEN_HEADING, *lines])).tasks[0]


def reopened(
    before: Source,
    selector: str,
    title: str | None,
    options: dict[str, str],
    description: str | None,
    given: 'Attributes',
    list_name: str | None,
    with_subtasks: bool,
) -> 'Outcome':
    """The closed task open again, and each closed task above it.

    The task takes the named fields, title and description. With its
    subtasks, each closed subtask below it opens too. A task with no id
    takes a new one. Each task opens on a TaskUpdated of its own,
    outermost first, then the subtasks in file order. The event of the
    named task carries the changes and the attributes.
    """
    attrs = attributes(given)
    fields = supplied(options, UPDATE_OPTIONS)
    values = changed(fields)
    closed = named_close(before, selector)
    if fields:
        # A named field is compared with the task before a subtask
        # refuses its list or its field.
        restored(before, closed, list_name)
    if nested(closed):
        if list_name is not None:
            subtask_title = closed['payload']['snapshot']['title']
            raise ValueError(
                f'{subtask_title!r} is a subtask: --list moves a top-level '
                'task, and its subtasks with it'
            )
        refuse_root_fields(fields)
    left, file, doc = restored(before, closed, list_name)
    if title is not None:
        refuse_field('title', title)
    lines = updated_lines(description)
    chains = descend(TodoDocument(doc.text).tasks, [])
    task_id = closed_id(closed)
    # Two tasks can carry one id: the shallowest answers.
    chain = min(
        (each for each in chains if each[-1].task_id == task_id),
        key=len,
    )
    node = chain[-1]
    opened = [
        chain[: depth + 1]
        for depth, task in enumerate(chain)
            if task.done
    ]  # fmt: skip
    if with_subtasks:
        below = descend(node.children, chain)
        opened.extend(each for each in below if each[-1].done)
    new = new_ids()
    ids = [each[-1].task_id or next(new) for each in opened]
    for each, opened_id in zip(opened, ids):
        doc.mark_open(each[-1].raw_index)
        if not each[-1].task_id:
            doc.set_field(each[-1].raw_index, 'ID', opened_id)
    values = unheld(values, node)
    if title is not None and title.strip() == node.title:
        title = None
    if lines == node.description_lines:
        lines = None
    doc.set_fields(node.raw_index, values)
    if title is not None:
        doc.set_title(node.raw_index, title)
    if lines is not None:
        doc.drop(set(node.note_indices))
        describe(doc, node.raw_index, ' ' * node.indent, lines)
    changes: dict[str, Any] = {
        field: [node.fields.get(field), value]
        for field, value in values.items()
    }
    if title is not None:
        changes['title'] = [node.title, title]
    if lines is not None:
        before_text = '\n'.join(node.description_lines) or None
        changes['description'] = [before_text, '\n'.join(lines) or None]
    if left != Path(file).stem:
        changes['list'] = [left, Path(file).stem]
    events = []
    for each, opened_id in zip(opened, ids):
        task = each[-1]
        delta = dict(changes) if task is node else {}
        if not task.task_id:
            delta['ID'] = [None, opened_id]
        delta['done'] = [True, False]
        payload: dict[str, Any] = {
            'delta': delta,
            'snapshot': {**state(task), 'list': left},
        }
        if len(each) > 1:
            payload['ancestry'] = path_of(each)
        if attrs and task is node:
            payload['attrs'] = attrs
        events.append(
            Appended('TaskUpdated', f'task/{opened_id}', payload, file)
        )
    lists = {**before.lists, file: doc.text}
    after = Source(lists, before.log, journal(before, events))
    return Outcome(f'{doc.lines[node.raw_index]}\n{SOURCE}/{file}', after)


def named_close(before: Source, selector: str) -> dict[str, Any]:
    """The close of the one closed task the selector names.

    An id narrows out the title matches.

    Raises
    ------
    SelectionError
        No closed task matches.
    ValueError
        Several match. The refusal names each, the last day first.
    """
    found = closes(before)
    by_id = [each for each in found if closed_id(each) == selector]
    named = by_id or [
        each
        for each in found
            if selector.lower() in each['payload']['snapshot']['title'].lower()
    ]  # fmt: skip
    if not named:
        raise SelectionError(f'{NO_OPEN_TASK} {selector!r}')
    if len(named) > 1:
        newest = sorted(
            named,
            key=lambda each: (each['payload']['completed_on'], each['seq']),
            reverse=True,
        )
        lines = ''.join(
            f'\n{closed_id(each)}  {each["payload"]["completed_on"]}'
            f'  {each["payload"]["snapshot"]["title"]}'
            for each in newest
        )
        raise ValueError(
            f'{selector!r} matches {len(named)} tasks in the journal:{lines}'
        )
    return named[0]


def nested(closed: dict[str, Any]) -> bool:
    """Whether the closed task is a subtask: its path holds a parent."""
    payload = closed['payload']
    return payload['ancestry'] != payload['snapshot']['title']


def restored(
    before: Source,
    closed: dict[str, Any],
    list_name: str | None,
) -> tuple[str, str, TodoDocument]:
    """The list the task left, the file it opens in, and the text there.

    A list that still holds the line of a subtask stays as it is.
    Otherwise the record of the top-level task goes last in the open
    section of the named list, or of its own.

    Raises
    ------
    ListError
        No list carries the name.
    ValueError
        No list and no record holds the line of a subtask.
    """
    task_id = closed_id(closed)
    if nested(closed):
        for file, text, ancestry in placed(before.lists):
            if ancestry[-1].done and ancestry[-1].task_id == task_id:
                return Path(file).stem, file, TodoDocument(text)
    if list_name is not None:
        list_file(before, list_name)
    record = recording(before, closed)
    snapshot = record['payload']['snapshot']
    file = list_file(before, list_name or snapshot['list'])
    fields = dict(snapshot['fields'])
    if not fields.get('ID'):
        fields['ID'] = closed_id(record)
    doc = TodoDocument(before.lists[file])
    end = doc.open_end
    block = recorded_lines({**snapshot, 'fields': fields}, 0)
    for offset, line in enumerate(block):
        doc.insert(end + offset, line)
    return snapshot['list'], file, doc


def recording(before: Source, closed: dict[str, Any]) -> dict[str, Any]:
    """The last close of a top-level task whose snapshot holds the task.

    Raises
    ------
    ValueError
        No snapshot holds the id of a subtask.
    """
    if not nested(closed):
        return closed
    task_id = closed_id(closed)
    found = [
        each
        for each in closes(before)
            if not nested(each)
            and task_id in snapshot_ids(each['payload']['snapshot'])
    ]  # fmt: skip
    if not found:
        title = closed['payload']['snapshot']['title']
        parent = closed['payload']['ancestry'].removesuffix(f' > {title}')
        raise ValueError(
            f'{title!r} is a subtask of {parent!r}, and no list and no '
            'record of a closed task holds its line'
        )
    return found[-1]


def snapshot_ids(snapshot: dict[str, Any]) -> list[str]:
    """The id of a recorded task and of each task below it."""
    ids = [snapshot['fields'].get('ID')]
    for child in snapshot.get('children', []):
        ids.extend(snapshot_ids(child))
    return ids


def recorded_lines(snapshot: dict[str, Any], depth: int) -> list[str]:
    """The lines of a recorded task, checked off, `depth` levels down.

    Its description lines follow it, then each child one level deeper.
    """
    indent = INDENT * depth
    fields = ''.join(
        f' [{field}:{value}]' for field, value in snapshot['fields'].items()
    )
    lines = [f'{indent}- [x] {snapshot["title"]}{fields}']
    if 'description' in snapshot:
        lines.extend(
            f'{indent}{DESCRIPTION_INDENT}{line}'
            for line in snapshot['description'].split('\n')
        )
    for child in snapshot.get('children', []):
        lines.extend(recorded_lines(child, depth + 1))
    return lines


def completion_days() -> st.SearchStrategy[str | None]:
    """The day a close is for, left off in half the draws.

    One given day in four does not read.
    """
    odd = st.one_of(st.just(''), grammar.titles)
    some_odd = either(near_days(), odd)
    given = either(near_days(), some_odd)
    return either(st.none(), given)


def near_days() -> st.SearchStrategy[str]:
    """A date near TODAY, in ISO form."""
    return st.dates(
        min_value=TODAY - NEARBY,
        max_value=TODAY + NEARBY,
    ).map(str)


def logs() -> st.SearchStrategy[str | None]:
    """A completed log as a write finds it.

    Absent, empty, or a heading with or without its newline.
    """
    heading = '# Completed Tasks'
    return st.sampled_from([None, '', f'{heading}\n', heading])


def completed(
    before: Source,
    found: Answer,
    given: 'Attributes',
    day: str | None,
) -> 'Outcome':
    """The task checked off, logged and journaled, per SCHEMA.md.

    Completing the last open child completes its parent. The last task
    finished, where it repeats, stays with a new due date, and only its
    children go; a top-level one also takes the completion day as its
    `[ADDED:]`. A finished top-level task that does not repeat loses its
    block. A task with an open repeating subtask is refused. The
    attributes go on the event of the named task. Each closed task that
    keeps its line and gains an id is stamped first, on an event of its
    own. The event of a parent holds each subtask that closed with it
    under its id.
    """
    attrs = attributes(given)
    on = closing_day(day)
    file, text, ancestry = reached(found)
    refuse_repeating_subtask(ancestry[-1])
    ancestries = cascade(ancestry)
    root = ancestry[0]
    root_done = len(ancestries[-1]) == 1
    last = ancestries[-1][-1]
    recurrence = last if last.repeat else None
    rescheduled = next_due(last.repeat or '', on) if recurrence else None
    ids = stream_ids(ancestries)
    closed = {each[-1].raw_index: each[-1] for each in ancestries}
    stamped: list[int] = []
    doc = TodoDocument(text)
    if recurrence is not None and rescheduled is not None:
        index = recurrence.raw_index
        doc.set_field(index, 'DUE', rescheduled.isoformat())
        if recurrence is root:
            doc.set_field(index, 'ADDED', on.isoformat())
        doc.set_field(index, 'ID', ids[index])
        stamped.append(index)
        doc.drop(recurrence.block - {index, *recurrence.note_indices})
    elif root_done:
        doc.drop(root.block)
    else:
        for index, task_id in ids.items():
            doc.set_field(index, 'ID', task_id)
            stamped.append(index)
        for each in ancestries:
            doc.mark_done(each[-1].raw_index)
    entries = [
        log_entry(on, each, file, 'DONE', attrs if each is ancestry else None)
        for each in ancestries
    ]
    events = [
        id_stamp(closed[index], ids[index], file)
        for index in stamped
            if not closed[index].task_id
    ]  # fmt: skip
    for each in ancestries:
        node = each[-1]
        delta: dict[str, Any] = {'done': [False, True]}
        if node is recurrence and rescheduled is not None:
            delta['DUE'] = [node.due, rescheduled.isoformat()]
            if node is root:
                delta['ADDED'] = [node.added, on.isoformat()]
        payload: dict[str, Any] = {
            'delta': delta,
            'snapshot': {**closed_state(node, ids), 'list': Path(file).stem},
            'ancestry': path_of(each),
        }
        if attrs and each is ancestry:
            payload['attrs'] = attrs
        payload['completed_on'] = on.isoformat()
        stream = ids[node.raw_index]
        events.append(
            Appended('TaskCompleted', f'task/{stream}', payload, file)
        )
    lists = {**before.lists, file: doc.text}
    log = appended(before.log, entries)
    after = Source(lists, log, journal(before, events))
    return Outcome('\n'.join(entries), after)


def scratched(
    before: Source,
    found: Answer,
    given: 'Attributes',
    day: str | None,
) -> 'Outcome':
    """The task's whole block dropped, logged and journaled.

    Nothing cascades. The event lands on the stream of the task, and a
    task with no id takes a new one there. The event carries the
    attributes and the day of the scratch.
    """
    attrs = attributes(given)
    on = closing_day(day)
    file, text, ancestry = reached(found)
    node = ancestry[-1]
    task_id = node.task_id or next(new_ids())
    doc = TodoDocument(text)
    doc.drop(node.block)
    entry = log_entry(on, ancestry, file, 'SCRATCHED', attrs)
    payload: dict[str, Any] = {
        'delta': {'removed': [False, True]},
        'snapshot': snapshot(node, file),
        'ancestry': path_of(ancestry),
    }
    if attrs:
        payload['attrs'] = attrs
    payload['completed_on'] = on.isoformat()
    event = Appended('TaskScratched', f'task/{task_id}', payload, file)
    lists = {**before.lists, file: doc.text}
    log = appended(before.log, [entry])
    return Outcome(entry, Source(lists, log, journal(before, [event])))


def annotated(
    before: Source,
    found: Answer,
    given: 'Attributes',
) -> 'Outcome':
    """The note on the stream of the task, which changes nothing in it.

    A note that carries nothing is refused before the task is read. A
    task with no id is stamped first, on an event of its own.
    """
    attrs = attributes(given)
    if not attrs:
        raise ValueError('nothing to note: give a note or an attribute')
    file, text, ancestry = reached(found)
    node = ancestry[-1]
    task_id = node.task_id or next(new_ids())
    doc = TodoDocument(text)
    events = []
    if not node.task_id:
        doc.set_field(node.raw_index, 'ID', task_id)
        stamp = {
            'delta': {'ID': [None, task_id]},
            'snapshot': snapshot(node, file),
        }
        events.append(Appended('TaskUpdated', f'task/{task_id}', stamp, file))
    payload: dict[str, Any] = {'snapshot': snapshot(node, file)}
    if len(ancestry) > 1:
        payload['ancestry'] = path_of(ancestry)
    payload['attrs'] = attrs
    events.append(Appended('TaskAnnotated', f'task/{task_id}', payload, file))
    entry = doc.lines[node.raw_index]
    lists = {**before.lists, file: doc.text}
    after = Source(lists, before.log, journal(before, events))
    return Outcome(f'{entry}\n{SOURCE}/{file}', after)


def backfilled(before: Source) -> 'Outcome':
    """Every open top-level task with no add date, stamped with TODAY.

    A task whose due date does not read is left alone. A list with
    nothing to stamp is not written.
    """
    new = new_ids()
    lists = dict(before.lists)
    stamped: dict[str, list[str]] = {}
    events = []
    for name in sorted(before.lists):
        doc = TodoDocument(before.lists[name])
        titles = []
        for task in doc.tasks:
            if not undated(task):
                continue
            task_id = task.task_id or next(new)
            doc.set_field(task.raw_index, 'ADDED', TODAY.isoformat())
            if not task.task_id:
                doc.set_field(task.raw_index, 'ID', task_id)
            titles.append(task.title)
            payload = {
                'delta': {'ADDED': [None, TODAY.isoformat()]},
                'snapshot': snapshot(task, name),
                'backfilled': True,
            }
            events.append(
                Appended('TaskAdded', f'task/{task_id}', payload, name)
            )
        if titles:
            lists[name] = doc.text
            stamped[name] = titles
    answer = '\n'.join(
        f'{name}: stamped {len(titles)}' for name, titles in stamped.items()
    )
    after = Source(lists, before.log, journal(before, events))
    return Outcome(answer or 'nothing to backfill', after)


def either(
    first: st.SearchStrategy[Any],
    second: st.SearchStrategy[Any],
) -> st.SearchStrategy[Any]:
    """A draw from `first` or from `second`, half the draws each."""
    return st.booleans().flatmap(lambda picked: first if picked else second)


def option_values(field: str) -> st.SearchStrategy[str]:
    """A value given for `field`.

    Three draws in four read as the field; the rest are any field value
    of the grammar, or a readable one that ends in one of `breakers`.
    Half the readable `DUE`, `REPEAT` and `TAGS` draws are `None`, which
    an update reads as a clear. An add refuses it as a `DUE` or a
    `REPEAT`, and writes it as tags.
    """
    readable = {
        'P': st.integers(min_value=0, max_value=130).map(str),
        'LOE': st.integers(min_value=1).map(str),
        'DUE': either(near_days(), st.just('None')),
        'REPEAT': either(grammar.repeats, st.just('None')),
        'TAGS': either(grammar.field_values, st.just('None')),
    }
    reads = readable[field]
    broken = st.tuples(reads, breakers()).map(''.join)
    odd = either(grammar.field_values, broken)
    return either(reads, either(reads, odd))


def given_options(options: dict[str, str | None]) -> dict[str, str]:
    """The options a value was given for."""
    return {
        option: value
        for option, value in options.items()
            if value is not None
    }  # fmt: skip


class Attributes(NamedTuple):
    """The attribute inputs of a write, the segments not yet joined."""

    segments: list[str] | None
    note: str | None

    @property
    def text(self) -> str | None:
        """The `attrs` input: the segments joined, or None."""
        if self.segments is None:
            return None
        return ', '.join(self.segments)


def attributes(given: Attributes) -> dict[str, str]:
    """The attributes a write carries: each key against its value.

    Raises
    ------
    ValueError
        A segment holds no `=`, a key is outside the grammar, a value
        is empty or broken across lines, or a key repeats, checked in
        that order.
    """
    pairs = []
    for segment in given.segments or []:
        key, sign, value = segment.partition('=')
        if not sign:
            raise ValueError(f'attribute must read key=value, not {segment!r}')
        pairs.append((key, value))
    if given.note is not None:
        pairs.append(('note', given.note))
    found: dict[str, str] = {}
    for key, value in pairs:
        if not re.fullmatch(ATTRIBUTE_KEY, key):
            raise ValueError(
                f'attribute key must be a lowercase identifier, not {key!r}'
            )
        if not value:
            raise ValueError(f'attribute {key!r} must hold a value')
        if '\n' in value or '\r' in value:
            raise ValueError(
                f'attribute {key!r} must hold no line break, not {value!r}'
            )
        if key in found:
            raise ValueError(f'attribute {key!r} is given twice')
        found[key] = value
    return found


def closing_day(day: str | None) -> date:
    """The day a close is for: the day given, or TODAY.

    Raises
    ------
    ValueError
        `day` is not an ISO date.
    """
    if day is None:
        return TODAY
    read = parse_date(day)
    if read is None:
        raise ValueError(f'completion date must be an ISO date, not {day!r}')
    return read


def refuse_repeating_subtask(task: TaskNode) -> None:
    """Refuse the completion of a task with an open repeating subtask.

    Raises
    ------
    ValueError
        An open subtask below `task` repeats. The message names the
        first in file order, by its id where it has one.
    """
    below = repeating_below(task)
    if not below:
        return
    first = below[0]
    if first.fields.get('ID'):
        named = f'{first.title!r} [ID:{first.fields["ID"]}]'
        selector = first.fields['ID']
    else:
        named = selector = repr(first.title)
    raise ValueError(
        f'{task.title!r} has a repeating subtask, {named}: remove its '
        f'repeat first with update {selector} --repeat None'
    )


def repeating_below(task: TaskNode) -> list[TaskNode]:
    """The open tasks below `task` with a non-empty repeat, in file order."""
    found = []
    for child in task.children:
        if child.fields.get('REPEAT') and not child.done:
            found.append(child)
        found.extend(repeating_below(child))
    return found


class Outcome(NamedTuple):
    """What a write answers, and what its source holds after it."""

    answer: str
    source: Source


def refusal(error: Exception) -> str:
    """The answer a refused write gives: the error's type and text."""
    return f'{type(error).__name__}: {error}'


def canonical(found: Outcome) -> Any:
    """`found` as JSON data, its new ids renumbered in order of use.

    An object becomes the list of its pairs, so two outcomes are equal
    only where their keys stand in one order.
    """
    text = dumps(found)
    order: dict[str, int] = {}

    def renumbered(new_id: re.Match[str]) -> str:
        number = order.setdefault(new_id.group(), len(order) + 1)
        return NEW_ID.format(number)

    renamed = NEW_ID_RE.sub(renumbered, text)
    return loads(renamed, object_pairs_hook=list)


def list_file(before: Source, list_name: str) -> str:
    """The file of the list `list_name` names.

    Raises
    ------
    ListError
        No list in the source carries that name.
    """
    name = f'{list_name}.md'
    if name not in before.lists:
        stems = ', '.join(Path(file).stem for file in sorted(before.lists))
        raise ListError(
            f'no list named {list_name!r} in {SOURCE}; available: {stems}'
        )
    return name


def checked(fields: dict[str, str]) -> dict[str, str]:
    """The fields as written: each readable, a due date in ISO form.

    Raises
    ------
    ValueError
        A `P`, `LOE`, `DUE`, `REPEAT` or `TAGS` does not read, checked
        in that order.
    """
    values = dict(fields)
    priority = fields.get('P')
    if priority is not None and not priority.isdecimal():
        raise ValueError(f'P must be a whole number, not {priority!r}')
    loe = fields.get('LOE')
    if loe is not None and not (loe.isdecimal() and int(loe) >= 1):
        raise ValueError(
            f'LOE must be a whole number of 1 or more, not {loe!r}'
        )
    due = fields.get('DUE')
    if due is not None:
        day = parse_date(due)
        if day is None:
            raise ValueError(f'DUE must be an ISO date, not {due!r}')
        values['DUE'] = day.isoformat()
    if 'REPEAT' in fields:
        next_due(fields['REPEAT'], TODAY)
        refuse_broken_line('REPEAT', fields['REPEAT'])
    if 'TAGS' in fields:
        refuse_field('TAGS', fields['TAGS'])
        if ']' in fields['TAGS']:
            raise ValueError(f"TAGS must hold no ']', not {fields['TAGS']!r}")
    return values


def changed(fields: dict[str, str]) -> dict[str, str | None]:
    """The fields as an update writes them: a clear of None is None.

    Raises
    ------
    ValueError
        A field does not read, as in `checked`. A `DUE`, `REPEAT` or
        `TAGS` of None is not read.
    """
    cleared = [
        name
        for name, value in fields.items()
            if value == 'None' and name in CLEARABLE_FIELDS
    ]  # fmt: skip
    kept = {
        name: value
        for name, value in fields.items()
            if name not in cleared
    }  # fmt: skip
    values: dict[str, str | None] = {**checked(kept)}
    for name in cleared:
        values[name] = None
    return values


def supplied(options: dict[str, str], table: dict[str, str]) -> dict[str, str]:
    """The fields the supplied options carry, in the order of `table`."""
    return {
        field: options[option]
        for field, option in table.items()
            if option in options
    }  # fmt: skip


def refuse_broken_line(name: str, text: str) -> None:
    """Refuse a text that would break its task line.

    `name` names the text in the refusal.

    Raises
    ------
    ValueError
        `text` holds a line feed or a carriage return.
    """
    if '\n' in text or '\r' in text:
        raise ValueError(f'{name} must hold no line break, not {text!r}')


def refuse_field(name: str, text: str) -> None:
    """Refuse a text that would add a field to its task line.

    `name` names the text in the refusal.

    Raises
    ------
    ValueError
        `text` breaks its task line, or holds one of `FIELD_MARKERS`,
        checked in that order. The refusal names the first marker.
    """
    refuse_broken_line(name, text)
    held = [marker for marker in FIELD_MARKERS if marker in text]
    if held:
        first = min(held, key=text.index)
        raise ValueError(
            f'{name} must hold no field marker {first!r}, not {text!r}'
        )


def updated_lines(description: str | None) -> list[str] | None:
    """The description lines an update writes, or None for no change.

    A description of `None` clears, as an empty one does.
    """
    if description is None:
        return None
    return description_lines('' if description == 'None' else description)


def description_lines(description: str) -> list[str]:
    """The lines of a supplied description, each stripped.

    An empty description holds none.

    Raises
    ------
    ValueError
        A line is blank, reads as a task line, a heading or a comment,
        or holds a carriage return.
    """
    if not description:
        return []
    lines = description.split('\n')
    for line in lines:
        text = line.strip()
        reason = (
            'is blank' if not text
            else 'reads as a task line' if CHECKBOX_RE.match(text)
            else 'reads as a heading' if text.startswith('## ')
            else 'reads as a comment' if text.startswith('<!--')
            else 'holds a carriage return' if '\r' in line
            else None
        )  # fmt: skip
        if reason is not None:
            raise ValueError(f'description line {line!r} {reason}')
    return [line.strip() for line in lines]


def describe(
    doc: TodoDocument,
    index: int,
    indent: str,
    lines: list[str],
) -> None:
    """Insert `lines` under the task line at `index`, which `indent` leads."""
    for offset, line in enumerate(lines, start=1):
        doc.insert(index + offset, f'{indent}{DESCRIPTION_INDENT}{line}')


def block(doc: TodoDocument, index: int, lines: list[str]) -> str:
    """The task line at `index` and the description lines under it."""
    return '\n'.join(doc.lines[index : index + 1 + len(lines)])


def ordered(fields: dict[str, str]) -> dict[str, str]:
    """The fields SCHEMA.md names, in its order."""
    return {
        field: fields[field]
        for field in SCHEMA_FIELDS
            if field in fields
    }  # fmt: skip


def id_stamp(task: TaskNode, task_id: str, file: str) -> 'Appended':
    """The `TaskUpdated` that records `task_id` given to `task`."""
    stamp = {
        'delta': {'ID': [None, task_id]},
        'snapshot': snapshot(task, file),
    }
    return Appended('TaskUpdated', f'task/{task_id}', stamp, file)


def new_ids() -> Iterator[str]:
    """New ids in a form no drawn text holds, numbered from one."""
    return (NEW_ID.format(number) for number in count(1))


def addition(
    written: str,
    fields: dict[str, str],
    attrs: dict[str, str],
    file: str,
) -> dict[str, Any]:
    """The payload of a new task in `file`: each field against nothing.

    The snapshot is the task line and its description lines as the
    parser reads them back. The attributes go in where any are given.
    """
    task = TodoDocument(f'{OPEN_HEADING}\n{written}').tasks[0]
    payload = {
        'delta': {field: [None, value] for field, value in fields.items()},
        'snapshot': snapshot(task, file),
    }
    if attrs:
        payload['attrs'] = attrs
    return payload


class Appended(NamedTuple):
    """One event a write appends: its type, stream, payload and file."""

    type: str
    stream: str
    payload: dict[str, Any]
    file: str


def journal(before: Source, new: list[Appended]) -> list[dict[str, Any]]:
    """The journal with the new events after its own, numbered from one.

    Each event also counts its place in its own stream.
    """
    events = list(before.events)
    for seq, event in enumerate(new, start=len(events) + 1):
        prior = [
            found
            for found in events
                if found['stream_id'] == event.stream
        ]  # fmt: skip
        events.append(
            {
                'seq': seq,
                'event_id': None,
                'stream_id': event.stream,
                'stream_seq': len(prior) + 1,
                'type': event.type,
                'schema_version': 1,
                'occurred_at': None,
                'recorded_at': None,
                'metadata': {'actor': 'agent', 'source_file': event.file},
                'payload': event.payload,
            }
        )
    return events


def held(directory: Path) -> Source:
    """What `directory` holds: its lists, its log, its journal events."""
    lists = {
        path.name: path.read_text(encoding='utf-8')
        for path in sorted(directory.glob('*.md'))
            if path.name != LOG_FILE
    }  # fmt: skip
    log_path = directory / LOG_FILE
    log = log_path.read_text(encoding='utf-8') if log_path.exists() else None
    events = [recorded(event) for event in Journal(directory).events]
    return Source(lists, log, events)


def refuse_root_fields(fields: dict[str, str]) -> None:
    """Refuse a field only a top-level task carries.

    Raises
    ------
    ValueError
        `fields` names one.
    """
    for field in ROOT_FIELDS:
        if field in fields:
            raise ValueError(
                f'{field} belongs to the top-level task, not to a subtask'
            )


def reached(found: Answer) -> tuple[str, str, list[TaskNode]]:
    """The file, its text and the ancestry of the task a selector reached.

    Raises
    ------
    SelectionError
        The selector reached no open task, or several.
    """
    if isinstance(found, str):
        raise SelectionError(found)
    return found


def snapshot(task: TaskNode, file: str) -> dict[str, Any]:
    """The task as `file` states it before the write, and its list.

    The list is the stem of `file`.
    """
    return {**state(task), 'list': Path(file).stem}


def state(task: TaskNode) -> dict[str, Any]:
    """The task and every task below it, as the file states them.

    Its description lines join into its description, absent when it
    has none. Its children nest in it, absent when it has none.
    """
    found: dict[str, Any] = {
        'title': task.title,
        'done': task.done,
        'fields': task.fields,
    }
    if task.description_lines:
        found['description'] = '\n'.join(task.description_lines)
    if task.children:
        found['children'] = [state(child) for child in task.children]
    return found


def closed_state(task: TaskNode, ids: dict[int, str]) -> dict[str, Any]:
    """The task as its close records it: as the file states it, plus `ids`.

    Each task below it that the close finishes takes its id of `ids`, by
    its line. The task itself takes none, because its stream names it.
    """
    found = state(task)
    for child, below in zip(task.children, found.get('children', [])):
        below.update(closed_state(child, ids))
        if child.raw_index in ids:
            below['fields'] = {**child.fields, 'ID': ids[child.raw_index]}
    return found


def path_of(ancestry: list[TaskNode]) -> str:
    """The `Parent > Child` path of the last task in `ancestry`."""
    return ' > '.join(task.title for task in ancestry)


def cascade(ancestry: list[TaskNode]) -> list[list[TaskNode]]:
    """The target's ancestry, then each one its completion finishes.

    A parent finishes when no other child of it is open. A repeating
    child stays open, so it finishes no parent. Deepest first.
    """
    found = [ancestry]
    for depth in range(len(ancestry) - 2, -1, -1):
        parent, child = ancestry[depth], ancestry[depth + 1]
        if child.repeat:
            break
        open_siblings = [
            sibling
            for sibling in parent.children
                if not sibling.done and sibling is not child
        ]  # fmt: skip
        if open_siblings:
            break
        found.append(ancestry[: depth + 1])
    return found


def stream_ids(ancestries: list[list[TaskNode]]) -> dict[int, str]:
    """The id of the last task of each ancestry, by its line.

    A task with no id takes a new one.
    """
    new = new_ids()
    return {
        ancestry[-1].raw_index: ancestry[-1].task_id or next(new)
        for ancestry in ancestries
    }


def log_entry(
    on: date,
    ancestry: list[TaskNode],
    file: str,
    status: str,
    attrs: dict[str, str] | None,
) -> str:
    """One completed-log record: the day, list, status, path, fields.

    The attributes follow as a JSON object in a block of their own.
    """
    task = ancestry[-1]
    fields = ''.join(
        f' [{field}:{task.fields[field]}]'
        for field in SCHEMA_FIELDS
            if field in task.fields
    )  # fmt: skip
    block = f' [attrs:{dumps(attrs)}]' if attrs else ''
    category = Path(file).stem
    path = path_of(ancestry)
    return f'{on} | {category} | {status} | {path}{fields}{block}'


def appended(log: str | None, entries: list[str]) -> str | None:
    """The completed log with `entries` after it.

    A log that ends mid-line gains a newline first. With no entries the
    log is left alone, absent or not.
    """
    if not entries:
        return log
    existing = log or ''
    lead = '\n' if existing and not existing.endswith('\n') else ''
    joined = '\n'.join(entries)
    return f'{existing}{lead}{joined}\n'


def undated(task: TaskNode) -> bool:
    """An open top-level task with no add date, whose due date reads."""
    if task.done or task.indent or task.added:
        return False
    due = task.fields.get('DUE')
    return due is None or parse_date(due) is not None


def recorded(event: dict[str, Any]) -> dict[str, Any]:
    """The event, each field that differs on every run read as None."""
    return {
        name: None if name in VOLATILE else value
        for name, value in event.items()
    }
