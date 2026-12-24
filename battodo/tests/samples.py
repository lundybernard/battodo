"""The dates, paths, tasks and parser names that unit tests share."""

from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, Mock

from ..parser import OPEN_HEADING, TaskNode  # noqa: F401

TODAY = date(2026, 8, 8)
# A completion day the user gives, earlier than TODAY.
GIVEN_DAY = date(2026, 8, 1)
# The source directory, the list a task lives in, and another list.
SOURCE = Path('/a-source')
LIST_PATH = SOURCE / 'a-list.md'
ANOTHER_PATH = SOURCE / 'another-list.md'


def named_task(*ancestry: TaskNode) -> Mock:
    """The task a selector names, the last of `ancestry`, in a list."""
    task = Mock(
        spec=['source', 'path', 'doc', 'ancestry', 'node', 'today', 'selector']
    )
    task.source = a_source()
    task.path = LIST_PATH
    task.doc = Mock(spec=['text'])
    task.doc.text = 'the list as read'
    task.ancestry = list(ancestry)
    task.node = ancestry[-1]
    task.today = TODAY
    task.selector = 'a selector'
    return task


def a_source() -> Mock:
    """The source at SOURCE. Every name finds the list at ANOTHER_PATH."""
    source = Mock(spec=['path', 'named', 'draw_task_id'], path=SOURCE)
    source.named.return_value = Mock(spec=['path'], path=ANOTHER_PATH)
    return source


def ancestry_of(*tasks: TaskNode, path: str = 'a path') -> MagicMock:
    """The ancestry of the last of `tasks`, outermost first."""
    members = ['tasks', 'node', 'nested', 'nested_path', 'path']
    ancestry = MagicMock(spec=members)
    ancestry.tasks = list(tasks)
    ancestry.node = tasks[-1]
    ancestry.nested = len(tasks) > 1
    ancestry.nested_path = path if ancestry.nested else None
    ancestry.path = path
    return ancestry


def parent_node() -> TaskNode:
    """A top-level task with an id, a note and a subtask."""
    return TaskNode(
        raw_index=1,
        indent=0,
        done=False,
        title='A task',
        fields={'P': '4', 'LOE': '8', 'ID': '9o71lx'},
        children=[child_node()],
        note_indices=[2],
    )


def child_node() -> TaskNode:
    """An open subtask with no id."""
    return TaskNode(
        raw_index=3,
        indent=2,
        done=False,
        title='A subtask of it',
        fields={'LOE': '2'},
    )


def done_child_node() -> TaskNode:
    """A subtask already done."""
    return TaskNode(
        raw_index=4,
        indent=2,
        done=True,
        title='A finished subtask',
        fields={'LOE': '1'},
    )


def grandchild_node() -> TaskNode:
    """A task one level below a subtask."""
    return TaskNode(
        raw_index=5,
        indent=4,
        done=False,
        title='A task below the subtask',
        fields={'LOE': '1'},
    )


def bare_node() -> TaskNode:
    """A top-level task with no id and no add date."""
    return TaskNode(
        raw_index=1,
        indent=0,
        done=False,
        title='A task with no id',
        fields={'P': '2'},
    )
