"""The expected outcome of a reopen, and the sources it runs on."""

from json import dumps, loads
from pathlib import Path
from typing import Any

from hypothesis import assume
from hypothesis import strategies as st

from battodo.parser import OPEN_HEADING, TaskNode, TodoDocument
from battodo.refusal import RefusalError
from battodo.selector import SelectionError

from ..filter_model import replaced
from ..task_test import Answer, descend
from .completion import completed, on_day, scratched, supplied_day
from .fields import (
    DESCRIPTION_INDENT,
    INDENT,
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
from .inputs import Attributes, either, near_days
from .model import (
    NEW_ID,
    NO_OPEN_TASK,
    SOURCE,
    Appended,
    Outcome,
    Source,
    attributes,
    journal,
    new_ids,
    open_ids,
    path_of,
    placed,
    sought,
    source_lists,
    state,
)

# How the ids that each close of a reopen case draws start.
CLOSED_ID = 'closed{}['
# A title that closed tasks share up to the number.
TWIN = 'twin {}'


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
    optional_days = either(st.none(), near_days())
    either_model = st.sampled_from([completed, scratched])
    close_models = either(st.just(completed), either_model)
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
        day = draw(optional_days)
        close = draw(close_models)
        try:
            after = close(before, named, unnamed, day).source
        except RefusalError:
            after = scratched(before, named, unnamed, day).source
        # Each close, and the reopen after it, draws new ids of its own.
        old_id = CLOSED_ID.format(number)
        renamed = dumps(after).replace(NEW_ID.partition('{')[0], old_id)
        before = Source(*loads(renamed))
    assume(closes(before))
    return before


@st.composite
def quoted_ids(draw: st.DrawFn) -> tuple[Source, str]:
    """A source after its closes, and the id of one of the recorded tasks.

    The task is closed, or left its list open with its parent, or is open
    again under the id. The title of an open task quotes the id, where a
    task is still open.
    """
    before = draw(closed_sources())
    task_id = draw(st.sampled_from(recorded_ids(before)))
    places = open_places(before.lists)
    if not places:
        return before, task_id
    place = draw(st.sampled_from(places))
    file, text, ancestry = placed(before.lists)[place]
    doc = TodoDocument(text)
    doc.set_title(ancestry[-1].raw_index, f'A follow-up of {task_id}')
    lists = {**before.lists, file: doc.text}
    return before._replace(lists=lists), task_id


def named_open(before: Source, selector: str) -> Answer:
    """The one open task that a write but an update names, or the error.

    A recorded or checked-off id that no open task has matches no title.
    """
    done_ids = {
        ancestry[-1].task_id
        for *_, ancestry in placed(before.lists)
            if ancestry[-1].done
    }  # fmt: skip
    known_ids = done_ids.union(recorded_ids(before))
    # A blank selector is refused as an empty one, also where it is an id.
    if selector.strip() and selector in known_ids - open_ids(before.lists):
        return f'no open task has the id {selector!r}'
    return sought(before.lists, selector)


def recorded_ids(before: Source) -> list[str]:
    """The id of each task that an event records, in journal order."""
    streams = dict.fromkeys(event['stream_id'] for event in before.events)
    return [stream.removeprefix('task/') for stream in streams]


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
    task_id = closed_id(closed)
    title = closed['payload']['snapshot']['title']
    shared, *_ = TWIN.partition(' ')
    start = title[: len(shared)]
    return st.one_of(
        st.just(task_id),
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
    day: str | None = None,
) -> 'Outcome':
    """The closed task open again, and each closed task above it.

    The task takes the named fields, title and description. With its
    subtasks, each closed subtask below it opens too. A task with no id
    takes a new one. Each task opens on a TaskUpdated of its own,
    outermost first, then the subtasks in file order. The event of the
    named task carries the changes and the attributes. Every event
    carries the day given.
    """
    attrs = attributes(given)
    on = supplied_day('change date', day)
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
            raise RefusalError(
                f'{subtask_title!r} is a subtask: only a top-level task '
                'moves to another list'
            )
        refuse_root_fields(fields)
    left, file, doc = restored(before, closed, list_name)
    if title is not None:
        title = checked_title(title)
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
    if title == node.title:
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
        if on:
            payload['date'] = on.isoformat()
        events.append(
            Appended('TaskUpdated', f'task/{opened_id}', payload, file)
        )
    lists = {**before.lists, file: doc.text}
    after = Source(lists, before.log, journal(before, events))
    line = on_day(on, doc.lines[node.raw_index])
    return Outcome(f'{line}\n{SOURCE}/{file}', after)


def named_close(before: Source, selector: str) -> dict[str, Any]:
    """The close of the one closed task the selector names.

    An id narrows out the title matches.

    Raises
    ------
    SelectionError
        No closed task matches.
    RefusalError
        Several match. The refusal names each, the last day first, as a
        terminal shows it.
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
            key=lambda each: (each['payload']['date'], each['seq']),
            reverse=True,
        )
        lines = [
            f'{closed_id(each)}  {each["payload"]["date"]}'
            f'  {each["payload"]["snapshot"]["title"]}'
            for each in newest
        ]
        shown = '\n'.join(replaced(line) for line in lines)
        raise RefusalError(
            f'{selector!r} matches {len(named)} tasks in the journal:\n{shown}'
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
    RefusalError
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
    RefusalError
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
        raise RefusalError(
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
