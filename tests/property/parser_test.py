"""Property tests for `battodo.parser`, driven by Hypothesis.

Each case generates a todo list from the task-line grammar in
`strategies`, then asserts what the parser reads back from it. The suite
is higher-order: it runs outside the coverage and mutation gates.
"""

from unittest import TestCase

from hypothesis import example, given
from hypothesis import strategies as st

from battodo.parser import TaskNode, TodoDocument

from .strategies import Node, document, grammar


def walk(tasks: list[TaskNode]) -> list[TaskNode]:
    """Every task in the tree, parents before children."""
    found = []
    for task in tasks:
        found.append(task)
        found.extend(walk(task.children))
    return found


def drawn(nodes: list[Node]) -> list[Node]:
    """Every drawn node in the tree, parents before children."""
    found = []
    for node in nodes:
        found.append(node)
        found.extend(drawn(node.children))
    return found


def shape(tasks: list[TaskNode], lines: list[str]) -> list[Node]:
    """The task tree as the node shape the strategies draw."""
    return [
        Node(
            task.raw,
            [lines[index] for index in task.note_indices],
            shape(task.children, lines),
        )
        for task in tasks
    ]


class TodoDocumentTests(TestCase):
    @given(st.text())
    def test_any_text_parses(t, text: str) -> None:
        doc = TodoDocument(text)
        ret = doc.tasks
        t.assertIsInstance(ret, list)

    @given(st.lists(grammar.task_lines, max_size=6))
    def test_every_task_line_is_a_task(t, lines: list[str]) -> None:
        doc = TodoDocument(document(lines))
        ret = walk(doc.tasks)
        t.assertEqual(len(ret), len(lines))

    @example(lines=['- [ ] 0 [LOE::]'])
    @given(st.lists(grammar.task_lines, min_size=1, max_size=6))
    def test_every_field_reads(t, lines: list[str]) -> None:
        doc = TodoDocument(document(lines))

        ret = [
            (task.loe, task.due, task.tags, task.task_id, task.repeat)
            for task in walk(doc.tasks)
        ]

        t.assertEqual(len(ret), len(lines))

    @example(title='Task title [some-tag] more', field_run=' [LOE:2]')
    @given(grammar.bracket_titles, grammar.fields)
    def test_bracketed_text_stays_in_the_title(
        t, title: str, field_run: str
    ) -> None:
        plain = TodoDocument(document([f'- [ ] plain{field_run}']))
        expected = plain.tasks[0].fields
        doc = TodoDocument(document([f'- [ ] {title}{field_run}']))

        ret = doc.tasks[0]

        t.assertEqual(ret.title, title.strip())
        t.assertEqual(ret.fields, expected)

    @given(grammar.documents)
    def test_open_section_reads_back(t, case: tuple[str, list[Node]]) -> None:
        source, expected = case
        doc = TodoDocument(source)

        ret = shape(doc.tasks, doc.lines)

        t.assertEqual(ret, expected)

    @given(grammar.documents)
    def test_description_lines_read_back(
        t, case: tuple[str, list[Node]]
    ) -> None:
        source, nodes = case
        doc = TodoDocument(source)

        ret = [task.description_lines for task in walk(doc.tasks)]

        expected = [
            [note.strip() for note in node.notes] for node in drawn(nodes)
        ]
        t.assertEqual(ret, expected)
