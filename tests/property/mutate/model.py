"""The sources that the writes run on, and the outcomes they give."""

import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from itertools import count
from json import dumps, loads
from operator import itemgetter
from pathlib import Path
from typing import Any, NamedTuple
from unicodedata import category
from unittest.mock import Mock, patch

from hypothesis import strategies as st

from battodo.journal import Journal
from battodo.lib import (
    add_item,
    add_subtask,
    annotate_item,
    backfill_items,
    complete_item,
    update_item,
)
from battodo.lists import ListError
from battodo.parser import TaskNode, TodoDocument
from battodo.present import (
    BackfillReceiptView,
    CloseReceiptView,
    TaskReceiptView,
)
from battodo.refusal import RefusalError
from battodo.selector import SelectionError
from tests.environment import ACTOR, TZ
from tests.sources import temporary_source

from ..filter_model import replaced
from ..item_test import item_selectors
from ..strategies import grammar
from ..task_test import LIST_FILE, Answer, descend, outcome
from .inputs import ATTRIBUTE_KEY, Attributes, either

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
# How a selector that names no open task is refused.
NO_OPEN_TASK = 'no open task matches'
# The presenter of the receipt that each write returns.
VIEWS: dict[Callable[..., Any], Callable[[Any], Any]] = {
    add_item: TaskReceiptView,
    add_subtask: TaskReceiptView,
    annotate_item: TaskReceiptView,
    backfill_items: BackfillReceiptView,
    complete_item: CloseReceiptView,
    update_item: TaskReceiptView,
}


class Source(NamedTuple):
    """What a source directory holds: lists, completed log, events."""

    lists: dict[str, str]
    log: str | None
    events: list[dict[str, Any]]


def source_lists() -> st.SearchStrategy[dict[str, str]]:
    """Two drawn lists. In half the draws one of them is OTHER."""
    texts = grammar.documents.map(itemgetter(0))
    some_empty = either(st.just(OTHER), texts)
    pairs = st.tuples(texts, some_empty)
    return pairs.flatmap(st.permutations).map(
        lambda drawn: {LIST_FILE: drawn[0], OTHER_FILE: drawn[1]}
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


def open_ids(lists: dict[str, str]) -> set[str | None]:
    """The id of each open task of the lists."""
    return {
        ancestry[-1].task_id
        for *_, ancestry in placed(lists)
            if not ancestry[-1].done
    }  # fmt: skip


def foreseen(
    model: Callable[..., 'Outcome'],
    before: Source,
    *args: Any,
) -> Any:
    """The outcome `model` derives, in canonical form.

    A receipt shows each line of the answer through the display filter. A
    refused write answers with the error and leaves `before` as it was.
    """
    try:
        answer, after = model(before, *args)
    except RefusalError as error:
        return canonical(Outcome(refusal(error), before))
    shown = '\n'.join(replaced(line) for line in answer.split('\n'))
    return canonical(Outcome(shown, after))


@contextmanager
def written(before: Source) -> Iterator[Path]:
    """A source directory holding the lists, the log and the events."""
    with temporary_source() as directory:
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
                front_end=event['metadata']['front_end'],
            )
        yield directory


def configuration(directory: Path) -> Mock:
    """A resolved configuration that names `directory` as the source."""
    conf = Mock(spec=['view', 'source_dir', 'actor'])
    conf.view = Mock(spec=[])
    conf.source_dir = str(directory)
    conf.actor = ACTOR
    return conf


def observed(
    write: Callable[..., Any],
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
            answer = VIEWS[write](
                write(conf, NOW, front_end='cli', **inputs)
            ).text
        except RefusalError as error:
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


def attributes(given: Attributes) -> dict[str, str]:
    """The attributes a write carries: each key against its value.

    Raises
    ------
    RefusalError
        A segment holds no `=`, a key is outside the grammar, a value
        is empty or refused as in `refuse_controls`, or a key repeats,
        checked in that order.
    """
    pairs = []
    for segment in given.segments or []:
        key, sign, value = segment.partition('=')
        if not sign:
            raise RefusalError(
                f'attribute must read key=value, not {segment!r}'
            )
        pairs.append((key, value))
    if given.note is not None:
        pairs.append(('note', given.note))
    found: dict[str, str] = {}
    for key, value in pairs:
        if not re.fullmatch(ATTRIBUTE_KEY, key):
            raise RefusalError(
                f'attribute key must be a lowercase identifier, not {key!r}'
            )
        if not value:
            raise RefusalError(f'attribute {key!r} must hold a value')
        refuse_controls(f'attribute {key!r}', value)
        if key in found:
            raise RefusalError(f'attribute {key!r} is given twice')
        found[key] = value
    return found


def refuse_controls(name: str, text: str) -> None:
    """Refuse a text on one line that holds a control character.

    `name` names the text in the refusal.

    Raises
    ------
    RefusalError
        `text` holds a line break, or another control character, checked
        in that order.
    """
    broken = '\n' in text or '\r' in text
    held = 'line break' if broken else control_named(text)
    if held:
        raise RefusalError(f'{name} must hold no {held}, not {text!r}')


def control_named(text: str) -> str:
    """How a refusal names the first control character, empty without one."""
    held = [each for each in text if category(each) == 'Cc']
    if not held:
        return ''
    if held[0] == '\t':
        return 'tab'
    return f'control character U+{ord(held[0]):04X}'


class Outcome(NamedTuple):
    """What a write answers, and what its source holds after it."""

    answer: str
    source: Source


def refusal(error: Exception) -> str:
    """The answer a refused write gives: the error's kind and text."""
    for kind in (SelectionError, ListError):
        if isinstance(error, kind):
            return f'{kind.__name__}: {error}'
    return f'refused: {error}'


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


def new_ids() -> Iterator[str]:
    """New ids in a form no drawn text holds, numbered from one."""
    return (NEW_ID.format(number) for number in count(1))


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
                'metadata': {
                    'actor': 'agent',
                    'front_end': 'cli',
                    'source_file': event.file,
                },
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


def path_of(ancestry: list[TaskNode]) -> str:
    """The `Parent > Child` path of the last task in `ancestry`."""
    return ' > '.join(task.title for task in ancestry)


def recorded(event: dict[str, Any]) -> dict[str, Any]:
    """The event, each field that differs on every run read as None."""
    return {
        name: None if name in VOLATILE else value
        for name, value in event.items()
    }
