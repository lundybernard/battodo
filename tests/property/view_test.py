"""Property tests for `battodo.view`, driven by Hypothesis.

Each case writes a generated list file, then asserts what the view
publishes about it. The suite is higher-order: it runs outside the
coverage and mutation gates.

Every expectation is derived from the clock or from the generated
input, never from the code under test, so the assertions state what the
output holds for any list file rather than what it happened to return.
The cases began as the selection slice's oracle and outlived it.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from functools import cached_property
from json import loads
from os import environ
from pathlib import Path
from typing import Any
from unittest import TestCase
from unittest.mock import patch

from hypothesis import example, given, settings
from hypothesis import strategies as st

from battodo.lists import TodoList, TodoSource
from battodo.parser import TaskNode, TodoDocument, parse_date
from battodo.present import SelectionJsonView, View
from battodo.present.selection import RANK_PLACES
from battodo.projection import Projection
from battodo.rank import DEFAULT_DUE_CURVE, multiplier, parse_curve, rank
from battodo.view import TOP_N, Selection
from tests.journals import a_record, an_import
from tests.sources import temporary_source

from .filter_model import replaced
from .rank_test import PARENT_LINES, earliest_due
from .strategies import document, grammar

# Wednesday mid-morning: the work window is open and the chores window
# is shut.
NOW = datetime(2026, 8, 5, 10, 30, tzinfo=UTC)
TODAY = NOW.date()
# The one list a generated source holds. A named category no hour shuts
# keeps a case independent of the clock.
CATEGORY = 'career'
# The curve a view ranks on when the configuration names none.
CURVE = parse_curve(DEFAULT_DUE_CURVE)
# The width the layout probes, through the variable the terminal size
# reads first. Wide enough that the task column never reaches its
# floor, so no line has to overrun the width.
WIDTH = 80
# The mark a task line carries while it is open.
OPEN_MARK = '- [ ] '
# The character a table rules its headings with, as the renderer draws
# it. Held here so a case reads the table as a terminal would.
RULE = '─'
# The start of the line that closes a table holding tasks back.
HELD_BACK = '  …'
# The fields of one published task, in the order they are listed.
TASK_FIELDS = [
    'list',
    'id',
    'title',
    'rank',
    'priority',
    'loe',
    'due',
    'earliest_due',
    'added',
    'repeat',
    'tags',
    'subtasks',
]
# The fields a published task carries verbatim from its line.
STORED_FIELDS = [
    'list',
    'id',
    'title',
    'loe',
    'due',
    'added',
    'repeat',
    'tags',
]
# Where a task with no due date sorts among the due dates of its ties.
NO_DUE = 'zzzz'
# A list file that holds this marker in a comment line is never shown.
PARKED = 'battodo:parked'
# One list file covering the cases the hand-written suites name: an
# open task, a finished one, a recurrence ahead of today, a one-off
# ahead of today, a late recurrence, one due today, and a date the
# parser cannot read. A view shows every open one.
KNOWN_LINES = [
    '- [ ] An open task [P:2]',
    '- [x] A finished task [P:2]',
    '- [ ] A later recurrence [P:2] [DUE:2026-09-01] [REPEAT:7d]',
    '- [ ] A later one-off [P:2] [DUE:2026-09-01]',
    '- [ ] A late recurrence [P:2] [DUE:2026-08-04] [REPEAT:7d]',
    '- [ ] A recurrence due today [P:2] [DUE:2026-08-05] [REPEAT:7d]',
    '- [ ] A placeholder due date [P:2] [DUE:YYYY-MM-DD] [REPEAT:7d]',
]
# More open tasks than a category shows, so every case reaches the
# abridging path and the count of what it holds back.
ABRIDGED_LINES = [
    f'- [ ] Open task {number} [P:{number}]' for number in range(1, 8)
]
# A list file with the marker in one open task's title: a view shows
# both tasks.
MARKED_TASK_LINES = [
    f'- [ ] A title holding {PARKED} [P:2]',
    '- [ ] An unmarked task [P:2]',
]
# The same tasks and a comment line with the marker, so every case
# reaches the parked path: a view shows neither task.
PARKED_LINES = [*MARKED_TASK_LINES, f'<!-- {PARKED} -->']
# The list files every case runs before the generated ones, in the
# order they run.
FIXED_LIST_FILES = [
    KNOWN_LINES,
    ABRIDGED_LINES,
    MARKED_TASK_LINES,
    PARKED_LINES,
    PARENT_LINES,
]

LIST_FILES = st.lists(grammar.task_lines, max_size=8)
# A text of a task that holds the marker, in a comment or outside one.
MARKED_TEXTS = st.builds(
    '{}{}{}'.format,
    grammar.plain_text(max_size=8),
    st.sampled_from([PARKED, f'<!-- {PARKED} -->', f'<!-- {PARKED}: later']),
    grammar.plain_text(max_size=8),
)


def fuzz(test: Callable[..., None]) -> Callable[..., None]:
    """Run `test` on the fixed list files, then on generated ones."""
    test = given(LIST_FILES)(test)
    # Hypothesis runs the last example it receives first.
    for lines in reversed(FIXED_LIST_FILES):
        test = example(lines=lines)(test)
    return settings(deadline=None)(test)


def published(lines: list[str]) -> dict[str, Any]:
    """The document a view of the list file `lines` publishes."""
    with source(lines) as directory:
        selection = Selection(TodoSource(directory), NOW, show_all=False)
        return loads(SelectionJsonView(selection).json)


@contextmanager
def source(lines: list[str]) -> Iterator[Path]:
    """A source directory holding `lines` as its one list file."""
    with temporary_source() as directory:
        path = directory / f'{CATEGORY}.md'
        path.write_text(document(lines), encoding='utf-8')
        yield directory


def shown_tasks(publication: dict[str, Any]) -> list[dict[str, Any]]:
    """Every task `publication` shows, across its categories."""
    return [
        task
        for category in publication['categories']
        for task in category['tasks']
    ]


def open_lines(lines: list[str]) -> int:
    """How many of `lines` are task lines left open, at any depth."""
    return len([line for line in lines if line.lstrip().startswith(OPEN_MARK)])


class WrittenList:
    """The list file a case writes, read and ranked apart from the view.

    The parser reads the lines and the rank module ranks each task on
    the day of NOW, so each member states what a view of the file holds
    from the input and the clock alone.
    """

    def __init__(self, lines: list[str]) -> None:
        self.lines = lines

    @cached_property
    def stored(self) -> list[dict[str, object]]:
        """The fields each shown task carries verbatim from its line."""
        return [
            {
                'list': CATEGORY,
                'id': task.task_id,
                'title': task.title,
                'loe': task.loe,
                'due': task.due,
                'added': task.added,
                'repeat': task.repeat,
                'tags': task.tags,
            }
            for task in self.shown
        ]

    @cached_property
    def subtasks(self) -> list[tuple[str, int]]:
        """Each shown task's title, and how many of its children are open."""
        return [(task.title, open_children(task)) for task in self.shown]

    @cached_property
    def cells(self) -> list[tuple[str, ...]]:
        """The five values a table shows for each task, padding aside."""
        return [
            (
                f'{rank(task, TODAY, CURVE):.1f}',
                f'{multiplier(task):.1f}',
                '' if task.loe is None else str(task.loe),
                f'{replaced(task.title)}{badge(task)}',
                replaced(due_label(task)).strip(),
            )
            for task in self.shown
        ]

    @cached_property
    def shown(self) -> list[TaskNode]:
        """The tasks a view shows, in the order it shows them."""
        return self.ranked[:TOP_N]

    @cached_property
    def ranked(self) -> list[TaskNode]:
        """The held tasks: rank descending, then earliest due, then title."""
        return sorted(
            self.held,
            key=lambda task: (
                -rank(task, TODAY, CURVE),
                earliest_due(task) or NO_DUE,
                task.title,
            ),
        )

    @cached_property
    def held(self) -> list[TaskNode]:
        """The open tasks, or none where the list file is parked."""
        return [] if self.parked else self.open_tasks

    @cached_property
    def parked(self) -> bool:
        """Whether a comment line of the list file holds the marker."""
        return f'<!-- {PARKED} -->' in self.lines

    @cached_property
    def text(self) -> str:
        """The list file the lines make."""
        return document(self.lines)

    @cached_property
    def open_tasks(self) -> list[TaskNode]:
        """The open top-level tasks, whatever their due date."""
        return [
            task
            for task in self.tasks
                if not task.done
        ]  # fmt: skip

    @cached_property
    def tasks(self) -> list[TaskNode]:
        """The top-level tasks of the list file."""
        return TodoDocument(self.text).tasks

    @cached_property
    def note(self) -> list[str]:
        """The lines that close a view of a list file with no open task.

        A parked list file counts its open tasks here.
        """
        return [] if self.open_tasks else ['', 'no items']


def open_children(task: TaskNode) -> int:
    """How many children of `task` are still open, at the next depth."""
    return len([child for child in task.children if not child.done])


def badge(task: TaskNode) -> str:
    """The mark a table gives the open children of `task`, if any."""
    count = open_children(task)
    return f' (+{count})' if count else ''


def due_label(task: TaskNode) -> str:
    """How a table labels the earliest date of `task` on the day of NOW.

    A date that is not that of `task` itself takes a mark.
    """
    text = earliest_due(task)
    mark = '' if text == task.due else ' (+)'
    due = parse_date(text)
    if due is not None and due < TODAY:
        return f'OVERDUE{mark}'
    if due == TODAY:
        return f'TODAY{mark}'
    return f'{text or ""}{mark}'


class RenderedTable:
    """The one table a rendered view of a case holds, read as text.

    The view opens with its header, a blank line, the table's heading
    and its column names. A line per task follows.
    """

    def __init__(self, text: str) -> None:
        self.lines = text.split('\n')

    @cached_property
    def cells(self) -> list[tuple[str, ...]]:
        """The five values each task line shows, padding aside."""
        return [
            tuple(line[span].strip() for span in self.spans)
            for line in self.lines[4:]
            if not line.startswith(HELD_BACK)
        ]

    @cached_property
    def spans(self) -> list[slice]:
        """Where each column runs across a line, read off its names.

        A number aligns right, so its column ends where its name ends.
        Text aligns left, so its column starts where its name starts.
        """
        names = self.lines[3]
        rank_end = names.index('RANK') + len('RANK')
        priority_end = names.index('P', rank_end) + len('P')
        loe_end = names.index('LOE') + len('LOE')
        task_start = names.index('TASK')
        due_start = names.index('DUE')
        return [
            slice(0, rank_end),
            slice(rank_end, priority_end),
            slice(priority_end, loe_end),
            slice(task_start, due_start),
            slice(due_start, None),
        ]


def headings(out: list[str]) -> list[str]:
    """The heading line each table in `out` opens with.

    Every other line of a table is indented, and the header leads the
    whole view, so a heading is the only line below it with text in the
    first column.
    """
    return [line for line in out[1:] if line and not line.startswith(' ')]


class ParkedStateTests(TestCase):
    """Property tests for the parked state of a list.

    No text of a task changes the parked state of its list. The header
    alone decides it here, with or without the comment.
    """

    @given(text=MARKED_TEXTS, parked=st.booleans())
    @settings(deadline=None)
    def test_file(t, text: str, parked: bool) -> None:
        """The file of a source with no import."""
        todo = TodoList(Path(f'{CATEGORY}.md'), marked_list(text, parked))

        ret = todo.parked

        t.assertIs(ret, parked)

    @given(text=MARKED_TEXTS, parked=st.booleans())
    @settings(deadline=None)
    def test_journal(t, text: str, parked: bool) -> None:
        """An import, then an add and an update of a task."""
        texts = {'title': text, 'description': text, 'TAGS': text}
        snapshot = {
            'title': text,
            'description': text,
            'done': False,
            'fields': {'TAGS': text},
            'list': CATEGORY,
        }
        events = [
            an_import(CATEGORY, marked_list(text, parked)),
            a_record('TaskAdded', 'ta02ab', snapshot=snapshot),
            a_record(
                'TaskUpdated',
                'ta01ab',
                snapshot=snapshot,
                delta={name: ['', value] for name, value in texts.items()},
            ),
        ]
        state = Projection(events).lists[CATEGORY]

        ret = state.parked

        t.assertIs(ret, parked)
        # The replay took the add.
        t.assertEqual(len(state.children), 2)


def marked_list(text: str, parked: bool) -> str:
    """A list, parked or not, with `text` in each text of its task.

    A line of a description that starts with a comment is no text of the
    task, so another text stands before `text` there.
    """
    header = [f'<!-- {PARKED} -->', ''] if parked else []
    lines = [
        *header,
        '## Open',
        '',
        f'- [ ] {text} [TAGS:{text}] [ID:ta01ab]',
        f'      A line. {text}',
        f'  - [ ] {text}',
    ]
    return '\n'.join([*lines, ''])


class SelectionJsonViewTests(TestCase):
    """Property tests for battodo.present.SelectionJsonView.json."""

    maxDiff = None

    @fuzz
    def test_document_shape(t, lines: list[str]) -> None:
        ret = published(lines)

        t.assertEqual(list(ret), ['date', 'active', 'categories'])
        t.assertEqual(ret['date'], NOW.date().isoformat())
        distinct = set(ret['active'])
        t.assertEqual(ret['active'], sorted(distinct))

        categories = ret['categories']
        shown = shown_tasks(ret)

        t.assertEqual(
            [list(category) for category in categories],
            [['name', 'hidden', 'tasks']] * len(categories),
        )
        t.assertEqual(
            [category['name'] for category in categories],
            [CATEGORY] * len(categories),
        )
        t.assertEqual(
            [list(task) for task in shown],
            [TASK_FIELDS] * len(shown),
        )

    @fuzz
    def test_category_limits(t, lines: list[str]) -> None:
        ret = published(lines)

        categories = ret['categories']
        shown = shown_tasks(ret)
        hidden = sum(category['hidden'] for category in categories)
        accounted = len(shown) + hidden

        # The case writes one list file, so a view of it publishes one
        # category at most. What that category holds is the whole
        # publication.
        t.assertLessEqual(len(categories), 1)
        # A category with nothing open is left out altogether, and one
        # holding anything back is filled to the limit first.
        t.assertEqual(bool(shown), bool(categories))
        t.assertEqual(len(shown), min(accounted, TOP_N))
        # A category accounts for no more than the case wrote open.
        t.assertLessEqual(accounted, open_lines(lines))

    @fuzz
    def test_task_rank(t, lines: list[str]) -> None:
        ret = published(lines)

        ranks = [task['rank'] for task in shown_tasks(ret)]

        t.assertEqual(ranks, sorted(ranks, reverse=True))
        t.assertEqual(ranks, [round(rank, RANK_PLACES) for rank in ranks])

    @fuzz
    def test_task_fields(t, lines: list[str]) -> None:
        written = WrittenList(lines)

        ret = published(lines)

        stored = [
            {name: task[name] for name in STORED_FIELDS}
            for task in shown_tasks(ret)
        ]

        # The order of the tasks is the topic of another case.
        t.assertEqual(
            sorted(stored, key=repr),
            sorted(written.stored, key=repr),
        )

    @fuzz
    def test_task_order(t, lines: list[str]) -> None:
        written = WrittenList(lines)

        ret = published(lines)

        order = [
            (task['title'], task['earliest_due']) for task in shown_tasks(ret)
        ]

        # Most drawn tasks share a rank, so the earliest due date and the
        # title decide their order.
        t.assertEqual(
            order,
            [(task.title, earliest_due(task)) for task in written.shown],
        )

    @fuzz
    def test_subtask_count(t, lines: list[str]) -> None:
        written = WrittenList(lines)

        ret = published(lines)

        counts = [
            (task['title'], task['subtasks']) for task in shown_tasks(ret)
        ]

        # The order of the tasks is the topic of another case.
        t.assertEqual(sorted(counts), sorted(written.subtasks))

    @fuzz
    def test_task_visibility(t, lines: list[str]) -> None:
        written = WrittenList(lines)

        ret = published(lines)

        shown = shown_tasks(ret)
        hidden = sum(category['hidden'] for category in ret['categories'])

        # Every open task is shown or counted, a recurrence due after
        # today included.
        t.assertEqual(len(shown) + hidden, len(written.held))


class ViewTests(TestCase):
    """Property tests for battodo.present.View.text."""

    maxDiff = None

    @fuzz
    @patch.dict(environ, {'COLUMNS': str(WIDTH)})
    def test_text(t, lines: list[str]) -> None:
        written = WrittenList(lines)
        with source(lines) as directory:
            selection = Selection(TodoSource(directory), NOW, show_all=False)
            publication = loads(SelectionJsonView(selection).json)

            ret = View(selection).text

        out = ret.split('\n')
        active = ', '.join(publication['active'])
        stamp = f'{NOW:%A} {publication["date"]} {NOW:%H:%M}'
        # The header drops its active clause when nothing is active.
        header = f'{stamp} — active: {active}' if active else stamp
        t.assertEqual(out[0], header)

        categories = publication['categories']
        # A table is a blank line, a heading, the column names, a line
        # per task shown, and one more where it holds tasks back.
        spent = sum(
            3 + len(category['tasks']) + bool(category['hidden'])
            for category in categories
        )
        tables, rest = out[: 1 + spent], out[1 + spent :]

        t.assertEqual(
            [heading.strip(f'{RULE} ') for heading in headings(tables)],
            [CATEGORY.capitalize()] * len(categories),
        )
        t.assertEqual(rest, written.note)
        t.assertEqual([line for line in out if len(line) > WIDTH], [])

    @fuzz
    @patch.dict(environ, {'COLUMNS': str(WIDTH)})
    def test_table_cells(t, lines: list[str]) -> None:
        written = WrittenList(lines)
        with source(lines) as directory:
            selection = Selection(TodoSource(directory), NOW, show_all=False)

            ret = View(selection).text

        table = RenderedTable(ret)

        t.assertEqual(table.cells, written.cells)
