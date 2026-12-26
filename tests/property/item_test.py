"""Property tests for the item read, driven by Hypothesis.

Each case writes a list file drawn from the schema grammar, then
asserts what `ItemJsonView.json` publishes and what `ItemView.text`
renders for the task a selector names, or the error text when the
selector names no open task or several. The expected answer derives
from the drawn file and the clock, never from the code under test. The
cases began as the item slice's oracle and outlived it.
"""

from json import dumps
from pathlib import Path
from typing import Any
from unittest import TestCase

from hypothesis import given
from hypothesis import strategies as st

from battodo.item import Item
from battodo.parser import TaskNode, TodoDocument
from battodo.present import ItemJsonView, ItemView
from battodo.present.selection import RANK_PLACES
from battodo.rank import DEFAULT_DUE_CURVE, multiplier, parse_curve, rank
from battodo.selector import SelectionError

from .filter_model import replaced
from .rank_test import earliest_due
from .strategies import TODAY, Node, grammar
from .task_test import Answer, a_task, descend, outcome, selectors, source

# The indent the text form lays each level out with.
INDENT = '  '
# The curve an item ranks on when the configuration names none.
CURVE = parse_curve(DEFAULT_DUE_CURVE)


class ItemJsonViewTests(TestCase):
    """Property tests for battodo.present.ItemJsonView.json."""

    maxDiff = None

    @given(grammar.documents, st.data())
    def test_json(
        t,
        drawn: tuple[str, list[Node]],
        data: st.DataObject,
    ) -> None:
        text, _ = drawn
        ancestries = descend(TodoDocument(text).tasks, [])
        selector = data.draw(item_selectors(ancestries))
        expected = published(outcome(text, ancestries, selector))

        with source(text) as directory:
            ret = document(directory, selector)

        t.assertEqual(ret, expected)


class ItemViewTests(TestCase):
    """Property tests for battodo.present.ItemView.text."""

    maxDiff = None

    @given(grammar.documents, st.data())
    def test_text(
        t,
        drawn: tuple[str, list[Node]],
        data: st.DataObject,
    ) -> None:
        text, _ = drawn
        ancestries = descend(TodoDocument(text).tasks, [])
        selector = data.draw(item_selectors(ancestries))
        expected = rendered(outcome(text, ancestries, selector))

        with source(text) as directory:
            ret = rendering(directory, selector)

        t.assertEqual(ret, expected)


def item_selectors(
    ancestries: list[list[TaskNode]],
) -> st.SearchStrategy[str]:
    """An open task's title or id, or any selector the task suite draws.

    Half the draws name an open task, so most cases read an item.
    """
    names = [
        name
        for ancestry in ancestries
            if not ancestry[-1].done
        for name in (ancestry[-1].title, ancestry[-1].task_id)
            if name is not None
    ]  # fmt: skip
    if not names:
        return selectors(ancestries)
    return st.one_of(st.sampled_from(names), selectors(ancestries))


def published(found: Answer) -> str:
    """The document the item publishes, or the error text."""
    if isinstance(found, str):
        return found
    name, _, ancestry = found
    document = record(
        Path(name).stem,
        ancestry[-1],
    )
    return dumps(document, indent=2)


def record(name: str, task: TaskNode) -> dict[str, Any]:
    """The task in list `name`: its fields, its rank, its children."""
    return {
        'list': name,
        'id': task.task_id,
        'title': task.title,
        'done': task.done,
        'rank': round(rank(task, TODAY, CURVE), RANK_PLACES),
        'priority': multiplier(task),
        'loe': task.loe,
        'due': task.due,
        'earliest_due': earliest_due(task),
        'added': task.added,
        'repeat': task.repeat,
        'tags': task.tags,
        'description': '\n'.join(task.description_lines) or None,
        'subtasks': [child_record(child) for child in task.children],
    }


def child_record(task: TaskNode) -> dict[str, Any]:
    """One child and its own children. A child carries no rank."""
    return {
        'id': task.task_id,
        'title': task.title,
        'done': task.done,
        'loe': task.loe,
        'due': task.due,
        'earliest_due': earliest_due(task),
        'repeat': task.repeat,
        'tags': task.tags,
        'description': '\n'.join(task.description_lines) or None,
        'subtasks': [child_record(child) for child in task.children],
    }


def document(directory: Path, selector: str) -> str:
    """The document the item publishes, or the error text."""
    try:
        task = a_task(directory, selector, TODAY)
        return ItemJsonView(Item(task)).json
    except SelectionError as error:
        return str(error)


def rendered(found: Answer) -> str:
    """The item as a terminal shows it, or the error text.

    The title leads. A labelled row follows per value, the values in
    one column. The children close it, one line each.
    """
    if isinstance(found, str):
        return found
    name, _, ancestry = found
    task = ancestry[-1]
    rows = labelled(Path(name).stem, task)
    width = max(len(label) for label, _ in rows)
    lines = [task.title]
    lines.extend(
        f'{INDENT}{label:<{width}}{INDENT}{value}' for label, value in rows
    )
    if task.children:
        lines.append(f'{INDENT}subtasks')
        lines.extend(outline(task.children, 2))
    return '\n'.join(replaced(line) for line in lines)


def labelled(name: str, task: TaskNode) -> list[tuple[str, str]]:
    """The rows of the text form. An absent field has none.

    An absent id reads as a dash. The rank reads as a view row shows
    it, rounded once to one decimal place. Each description line
    closes them with a row, and only the first carries a label.
    """
    rows = [
        ('list', name),
        ('id', task.task_id or '-'),
        ('rank', f'{rank(task, TODAY, CURVE):.1f}'),
        ('P', f'{multiplier(task):.1f}'),
    ]
    stored = (('LOE', task.loe), ('DUE', task.due), ('REPEAT', task.repeat))
    rows.extend(
        (label, str(value))
        for label, value in stored
            if value is not None
    )  # fmt: skip
    if task.tags:
        rows.append(('TAGS', ', '.join(task.tags)))
    if task.added is not None:
        rows.append(('ADDED', task.added))
    labels = ['description'] + [''] * len(task.description_lines)
    rows.extend(zip(labels, task.description_lines))
    return rows


def outline(tasks: list[TaskNode], depth: int) -> list[str]:
    """Each child in schema markup, its own children one indent deeper."""
    lines = []
    for task in tasks:
        mark = 'x' if task.done else ' '
        fields = ''.join(
            f' [{name}:{value}]'
            for name, value in (
                ('LOE', task.loe),
                ('DUE', task.due),
                ('REPEAT', task.repeat),
                ('TAGS', ','.join(task.tags) or None),
                ('ID', task.task_id),
            )
            if value is not None
        )
        lines.append(f'{INDENT * depth}[{mark}] {task.title}{fields}')
        lines.extend(outline(task.children, depth + 1))
    return lines


def rendering(directory: Path, selector: str) -> str:
    """The item as its view renders it, or the error text."""
    try:
        task = a_task(directory, selector, TODAY)
        return ItemView(Item(task)).text
    except SelectionError as error:
        return str(error)
