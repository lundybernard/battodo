"""Read one item: the values of the one task that a selector names.

`Item` holds the values of one item. It is built on the `Task` a
selector names, so a selector reaches the same task in every command.
It lays nothing out: each form of an item reads it through its
attributes.
"""

from datetime import datetime
from functools import cached_property

from batconf import Configuration

from .parser import TaskNode
from .rank import DEFAULT_DUE_CURVE, Curve, multiplier, parse_curve, rank
from .task import Task


class Item:
    """One open task: its list, its fields, its children.

    Built on the `Task` a selector names, and ranked on the day that
    task carries.
    """

    def __init__(
        self,
        task: Task,
        rank_due_curve: str = DEFAULT_DUE_CURVE,
    ) -> None:
        self._task = task
        self._raw_curve = rank_due_curve

    @classmethod
    def from_config(
        cls,
        conf: Configuration,
        now: datetime,
        *,
        selector: str,
    ) -> 'Item':
        """Build the item `selector` names from a resolved configuration.

        The local day of the clock decides the rank.
        """
        task = Task.from_config(conf, now, selector=selector)
        return cls(task, conf.view.rank_due_curve)

    def require_id(self) -> None:
        """Refuse a selector that is not the id of an open task.

        Raises
        ------
        SelectionError
            The selector is empty, or no open task has it as its id.
        """
        self._task.selection.require_id()

    @property
    def category(self) -> str:
        """The name of the list: its file's name without the extension."""
        return self._task.path.stem

    @property
    def node(self) -> TaskNode:
        """The task as the parser reads it."""
        return self._task.node

    @property
    def rank(self) -> float:
        """The task's rank on the day the task carries."""
        return rank(self.node, self._task.today, self._curve)

    @cached_property
    def _curve(self) -> Curve:
        """The due-date curve the task is ranked on.

        Raises
        ------
        RefusalError
            The configured curve does not decode.
        """
        return parse_curve(self._raw_curve)

    @property
    def priority(self) -> float:
        """The task's stored priority, as a multiplier."""
        return multiplier(self.node)

    @property
    def subtasks(self) -> list[TaskNode]:
        """The task's children, done ones included, in file order."""
        return self.node.children
