"""Property tests for `update_item`."""

from pathlib import Path
from typing import Any
from unittest import TestCase

from hypothesis import given
from hypothesis import strategies as st

from battodo.lib import update_item
from battodo.parser import TaskNode, TodoDocument
from battodo.refusal import RefusalError
from battodo.selector import SelectionError

from ..task_test import LIST_FILE, Answer
from .completion import on_day, supplied_day
from .fields import (
    CLEARABLE_FIELDS,
    UPDATE_OPTIONS,
    changed,
    checked_title,
    describe,
    list_file,
    refuse_root_fields,
    supplied,
    unheld,
    updated_lines,
)
from .inputs import (
    Attributes,
    change_days,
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
    NO_OPEN_TASK,
    OTHER_FILE,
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
    open_ids,
    path_of,
    reached,
    snapshot,
    sought,
    source_lists,
    written,
)
from .reopening import (
    closed_selectors,
    closed_sources,
    closes,
    recorded_task,
    reopened,
)


class UpdateItemTests(TestCase):
    """Property tests for battodo.lib.update_item."""

    maxDiff = None

    @given(st.data())
    def test_outcome(t, data: st.DataObject) -> None:
        lists = data.draw(source_lists())
        selector = data.draw(list_selectors(lists))
        found = sought(lists, selector)
        drawn_inputs = data.draw(update_inputs())
        held = held_inputs(found)
        named = data.draw(with_held(drawn_inputs, held))
        optional_names = st.one_of(st.none(), list_names())
        list_name = data.draw(optional_names)
        mostly_false = either(st.just(False), st.booleans())
        with_subtasks = data.draw(mostly_false)
        reopen = data.draw(st.booleans())
        unnamed = Attributes(None, None)
        some_attributes = either(st.just(unnamed), supplied_attributes())
        given = data.draw(some_attributes)
        day = data.draw(change_days())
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
            reopen,
            day,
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
                reopen=reopen,
                date=day,
            )

        t.assertEqual(ret, expected)

    @given(st.data())
    def test_update_alone(t, data: st.DataObject) -> None:
        lists = data.draw(source_lists())
        selector = data.draw(list_selectors(lists))
        found = sought(lists, selector)
        title = data.draw(whole_titles())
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
    def test_attributes_alone(t, data: st.DataObject) -> None:
        lists = data.draw(source_lists())
        selector = data.draw(list_selectors(lists))
        found = sought(lists, selector)
        given = data.draw(supplied_attributes())
        day = data.draw(change_days())
        before = Source(lists, None, [])
        expected = foreseen(
            updated,
            before,
            found,
            None,
            {},
            None,
            given,
            None,
            selector,
            False,
            True,
            day,
        )

        with written(before) as directory:
            conf = configuration(directory)
            ret = observed(
                update_item,
                conf,
                directory,
                selector=selector,
                attrs=given.text,
                note=given.note,
                date=day,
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
        every_close = closes(before)
        closed = data.draw(st.sampled_from(every_close))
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
    def test_reopen_off(t, data: st.DataObject) -> None:
        before = data.draw(closed_sources())
        every_close = closes(before)
        closed = data.draw(st.sampled_from(every_close))
        selector = data.draw(closed_selectors(closed))
        title = data.draw(whole_titles())
        expected = foreseen(
            updated,
            before,
            sought(before.lists, selector),
            title,
            {},
            None,
            Attributes(None, None),
            None,
            selector,
            False,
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
                reopen=False,
            )

        t.assertEqual(ret, expected)

    @given(st.data())
    def test_reopen(t, data: st.DataObject) -> None:
        before = data.draw(closed_sources())
        every_close = closes(before)
        closed = data.draw(st.sampled_from(every_close))
        selector = data.draw(closed_selectors(closed))
        some_inputs = either(st.just({}), update_inputs())
        drawn_inputs = data.draw(some_inputs)
        held = held_inputs(recorded_task(closed))
        named = data.draw(with_held(drawn_inputs, held))
        optional_names = either(st.none(), list_names())
        list_name = data.draw(optional_names)
        with_subtasks = data.draw(st.booleans())
        unnamed = Attributes(None, None)
        some_attributes = either(st.just(unnamed), supplied_attributes())
        given = data.draw(some_attributes)
        day = data.draw(change_days())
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
            True,
            day,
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
                date=day,
            )

        t.assertEqual(ret, expected)


def update_inputs() -> st.SearchStrategy[dict[str, str]]:
    """The options, the title and the description an update names.

    Each is left off or given a drawn value.
    """
    optional_titles = st.one_of(st.none(), supplied_titles())
    titled_options = st.builds(
        titled,
        supplied_options(UPDATE_OPTIONS),
        optional_titles,
    )
    return st.builds(described, titled_options, supplied_descriptions())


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
    kept = {**named, **held}
    drawn = {
        name: either(st.just(value), st.just(kept[name]))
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


def target_names(found: Answer) -> st.SearchStrategy[str]:
    """The list a move names: three draws in four, not the task's own."""
    names = [Path(OTHER_FILE).stem, Path(LIST_FILE).stem]
    if not isinstance(found, str) and found[0] == OTHER_FILE:
        names.reverse()
    return either(st.just(names[0]), st.sampled_from(names))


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
    reopen: bool = True,
    day: str | None = None,
) -> 'Outcome':
    """The task with the named fields and title written over its own.

    A description named replaces its description lines, and an empty
    one clears them. An effort, a due date, a repeat or tags of None clear
    the field. A field value, a title or a description that the task holds
    is no change, and so is a clear of a field it does not carry. An
    update with no change records its attributes, and refuses without
    them. A task with no id is given one.
    The event carries the attributes and the day given. A top-level task
    bound for another list takes its whole block there, last in the open
    section. An open task refuses the subtasks of a reopen. With `reopen`
    False, only the id of an open task names one.
    """
    attrs = attributes(given)
    on = supplied_day('change date', day)
    fields = supplied(options, UPDATE_OPTIONS)
    if not selector.strip():
        # The update refuses a blank selector before it reads the edit.
        reached(found)
    if not reopen and selector not in open_ids(before.lists):
        raise SelectionError(f'no open task has the id {selector!r}')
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
            day,
        )
    if with_subtasks:
        raise RefusalError(
            f'{selector!r} names an open task: only a closed task reopens '
            'with its subtasks'
        )
    # The lines below drop each held value, so this reads the named inputs
    # first.
    unnamed = not fields and {title, description, list_name} == {None}
    # Each named input is read, then the task, to tell whether the input
    # changes it.
    values = changed(fields)
    if values:
        *_, ancestry = reached_task(found, list_name, fields)
        values = unheld(values, ancestry[-1])
    if title is not None:
        title = checked_title(title)
        *_, ancestry = reached_task(found, list_name, fields)
        title = None if title == ancestry[-1].title else title
    lines = updated_lines(description)
    if lines is not None:
        *_, ancestry = reached_task(found, list_name, fields)
        held = ancestry[-1].description_lines
        lines = None if lines == held else lines
    # The list counts only where it moves the task.
    target = None if list_name is None else list_file(before, list_name)
    moves = target is not None and target != reached(found)[0]
    changes = values or moves or (title, lines) != (None, None)
    if not changes and not attrs:
        if unnamed:
            raise RefusalError(
                'nothing to update: name a field, a title, a description, '
                'a list or an attribute'
            )
        raise RefusalError(
            'nothing to update: the task already holds each given value'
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
    if on:
        payload['date'] = on.isoformat()
    event = Appended('TaskUpdated', f'task/{task_id}', payload, name)
    after = Source(lists, before.log, journal(before, [event]))
    line = on_day(on, entry)
    return Outcome(f'{line}\n{SOURCE}/{name}', after)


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
    RefusalError
        A subtask is given a list or a field only the top-level task
        carries.
    """
    file, text, ancestry = reached(found)
    node = ancestry[-1]
    if len(ancestry) > 1:
        if list_name is not None:
            raise RefusalError(
                f'{node.title!r} is a subtask: only a top-level task moves '
                'to another list'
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
