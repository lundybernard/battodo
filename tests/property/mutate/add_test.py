"""Property tests for `add_item`."""

from pathlib import Path
from typing import Any
from unittest import TestCase

from hypothesis import given
from hypothesis import strategies as st

from battodo.lib import add_item
from battodo.parser import OPEN_HEADING, TodoDocument

from ..strategies import TODAY
from ..task_test import LIST_FILE, Answer
from .fields import (
    INDENT,
    SCHEMA_FIELDS,
    checked,
    describe,
    description_lines,
    list_file,
    refuse_field,
    refuse_root_fields,
    supplied,
)
from .inputs import (
    Attributes,
    described,
    either,
    list_names,
    supplied_attributes,
    supplied_descriptions,
    supplied_options,
    supplied_titles,
    whole_titles,
)
from .model import (
    SOURCE,
    Appended,
    Outcome,
    Source,
    attributes,
    configuration,
    foreseen,
    journal,
    list_selectors,
    new_ids,
    observed,
    reached,
    snapshot,
    sought,
    source_lists,
    written,
)

# The options a write reads, by the field each supplies, in the order
# the write passes them on.
ADD_OPTIONS = {
    'P': 'priority',
    'LOE': 'loe',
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
        title = data.draw(whole_titles())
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
    index = doc.append_open(f'- [ ] {title.strip()}')
    doc.set_fields(index, fields)
    describe(doc, index, '', lines)
    entry = doc.lines[index]
    payload = addition(block(doc, index, lines), fields, attrs, name)
    event = Appended('TaskAdded', f'task/{fields["ID"]}', payload, name)
    lists = {**before.lists, name: doc.text}
    after = Source(lists, before.log, journal(before, [event]))
    return Outcome(f'{entry}\n{SOURCE}/{name}', after)


def block(doc: TodoDocument, index: int, lines: list[str]) -> str:
    """The task line at `index` and the description lines under it."""
    return '\n'.join(doc.lines[index : index + 1 + len(lines)])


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
    doc.insert(index, f'{indent}- [ ] {title.strip()}')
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


def ordered(fields: dict[str, str]) -> dict[str, str]:
    """The fields SCHEMA.md names, in its order."""
    return {
        field: fields[field]
        for field in SCHEMA_FIELDS
            if field in fields
    }  # fmt: skip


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
