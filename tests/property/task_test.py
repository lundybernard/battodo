"""Property tests for the task a selector names, driven by Hypothesis.

Each case writes a list file drawn from the schema grammar, then
asserts what `Task` holds for a selector: the list, the document and
the ancestry, or the error text when the selector names no open task
or several. The expected answer derives from the drawn file, never
from the code under test.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from hypothesis import given
from hypothesis import strategies as st

from battodo.lists import TodoSource
from battodo.parser import TaskNode, TodoDocument
from battodo.selector import SelectionError
from battodo.task import Task
from tests.environment import TZ

from .strategies import Node, grammar

# The one list a generated source holds.
LIST_FILE = 'a-list.md'
# A day no selection reads.
TODAY = date(2026, 8, 5)

Answer = tuple[str, str, list[TaskNode]] | str


class TaskTests(TestCase):
    """Property tests for battodo.task.Task."""

    @given(grammar.documents, st.data())
    def test_selection(
        t,
        drawn: tuple[str, list[Node]],
        data: st.DataObject,
    ) -> None:
        text, _ = drawn
        ancestries = descend(TodoDocument(text).tasks, [])
        selector = data.draw(selectors(ancestries))
        expected = outcome(text, ancestries, selector)

        with source(text) as directory:
            task = a_task(directory, selector, TODAY)
            ret = answer(task)

        t.assertEqual(ret, expected)


def a_task(directory: Path, selector: str, today: date) -> Task:
    """The task `selector` names in `directory`, on the day `today`."""
    return Task(TodoSource(directory), selector, today, TZ)


def descend(
    tasks: list[TaskNode],
    ancestry: list[TaskNode],
) -> list[list[TaskNode]]:
    """Every task at any depth, each with its ancestry, parents first."""
    found = []
    for task in tasks:
        found.append([*ancestry, task])
        found.extend(descend(task.children, [*ancestry, task]))
    return found


def selectors(ancestries: list[list[TaskNode]]) -> st.SearchStrategy[str]:
    """A drawn task's title or id, or a title no task need carry.

    An id can be blank, and every command refuses a blank selector.
    """
    tasks = [ancestry[-1] for ancestry in ancestries]
    names = [
        name
        for task in tasks
        for name in (task.title, task.task_id)
            if name is not None
    ]  # fmt: skip
    if not names:
        return grammar.titles
    return st.one_of(grammar.titles, st.sampled_from(names))


def outcome(
    text: str,
    ancestries: list[list[TaskNode]],
    selector: str,
) -> Answer:
    """What the task holds for the selector, or the error text.

    Every command refuses a blank selector, also where an `[ID:]`
    equals it. An `[ID:]` match narrows out the title matches.
    """
    if not selector.strip():
        return (
            f'selector {selector!r} is empty: name a task by its [ID:] '
            'value, or by a part of its title'
        )
    found = [
        ancestry
        for ancestry in ancestries
            if not ancestry[-1].done
            and (
                ancestry[-1].task_id == selector
                or selector.lower() in ancestry[-1].title.lower()
            )
    ]  # fmt: skip
    by_id = [
        ancestry
        for ancestry in found
            if ancestry[-1].task_id == selector
    ]  # fmt: skip
    named = by_id or found
    if not named:
        return f'no open task matches {selector!r}'
    if len(named) > 1:
        titles = ', '.join(repr(ancestry[-1].title) for ancestry in named)
        return f'{selector!r} matches {len(named)} open tasks: {titles}'
    return LIST_FILE, text, named[0]


@contextmanager
def source(text: str) -> Iterator[Path]:
    """A source directory holding `text` as its one list file."""
    with TemporaryDirectory() as tmp:
        directory = Path(tmp)
        (directory / LIST_FILE).write_text(text, encoding='utf-8')
        yield directory


def answer(task: Task) -> Answer:
    """What the task holds, or the error text."""
    try:
        return task.path.name, task.doc.text, task.ancestry
    except SelectionError as error:
        return str(error)
