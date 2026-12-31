"""The expected outcome of a completion and of a scratch."""

from datetime import date
from json import dumps
from pathlib import Path
from typing import Any

from battodo.parser import TaskNode, TodoDocument, parse_date
from battodo.refusal import RefusalError
from battodo.repeat import next_due

from ..strategies import TODAY
from ..task_test import Answer
from .fields import SCHEMA_FIELDS
from .inputs import Attributes
from .model import (
    Appended,
    Outcome,
    Source,
    attributes,
    journal,
    new_ids,
    path_of,
    reached,
    snapshot,
    state,
)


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
        payload['date'] = on.isoformat()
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
    payload['date'] = on.isoformat()
    event = Appended('TaskScratched', f'task/{task_id}', payload, file)
    lists = {**before.lists, file: doc.text}
    log = appended(before.log, [entry])
    after = Source(lists, log, journal(before, [event]))
    return Outcome(entry, after)


def closing_day(day: str | None) -> date:
    """The day a close is for: the day given, or TODAY.

    Raises
    ------
    RefusalError
        `day` is not an ISO date.
    """
    return supplied_day('completion date', day) or TODAY


def supplied_day(name: str, day: str | None) -> date | None:
    """The day given, or None. `name` is what a refusal calls it.

    Raises
    ------
    RefusalError
        `day` is not an ISO date.
    """
    if day is None:
        return None
    read = parse_date(day)
    if read is None:
        raise RefusalError(f'{name} must be an ISO date, not {day!r}')
    return read


def on_day(day: date | None, line: str) -> str:
    """The line that a write prints, with the day given in front."""
    return line if day is None else f'{day} | {line}'


def refuse_repeating_subtask(task: TaskNode) -> None:
    """Refuse the completion of a task with an open repeating subtask.

    Raises
    ------
    RefusalError
        An open subtask below `task` repeats. The message names the
        first in file order, by its id where it has one.
    """
    below = repeating_below(task)
    if not below:
        return
    first = below[0]
    if first.fields.get('ID'):
        named = f'{first.title!r} [ID:{first.fields["ID"]}]'
    else:
        named = repr(first.title)
    raise RefusalError(
        f'{task.title!r} has a repeating subtask, {named}: remove its '
        'repeat first'
    )


def repeating_below(task: TaskNode) -> list[TaskNode]:
    """The open tasks below `task` with a non-empty repeat, in file order."""
    found = []
    for child in task.children:
        if child.fields.get('REPEAT') and not child.done:
            found.append(child)
        found.extend(repeating_below(child))
    return found


def id_stamp(task: TaskNode, task_id: str, file: str) -> 'Appended':
    """The `TaskUpdated` that records `task_id` given to `task`."""
    stamp = {
        'delta': {'ID': [None, task_id]},
        'snapshot': snapshot(task, file),
    }
    return Appended('TaskUpdated', f'task/{task_id}', stamp, file)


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
