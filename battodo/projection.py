"""The state of each list, as the events of a journal leave it (ADR 0009).

The state comes from events alone. This module reads no list file.
"""

from dataclasses import dataclass, field


@dataclass(eq=False)
class ListState:
    """One list: its name, its top-level tasks, and the lines around them.

    `header` holds the lines before the first task, and `footer` the lines
    after the last one.
    """

    name: str
    header: list[str]
    footer: list[str]
    children: list['TaskState'] = field(default_factory=list)


@dataclass(eq=False)
class TaskState:
    """One task, with its subtasks as `children`, in the order of the list.

    `home` is the task or the list that the task belongs below. A task
    that left its list keeps its `home`.
    """

    title: str
    fields: dict[str, str]
    description: str | None
    done: bool
    home: 'ListState | TaskState'
    children: list['TaskState'] = field(default_factory=list)
