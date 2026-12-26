"""The base class of every refusal.

A refusal is an input, a configuration item, or a state of the source that
btodo declines, and nothing changed. An error of the disk stays an OSError.
"""

from pathlib import Path


class RefusalError(ValueError):
    """btodo declines what the caller asks for.

    Parameters
    ----------
    message : str
        The reason. It names no option and no command of a front end.
    field : str or None
        The keyword of `battodo.lib`, such as `due`, or the configuration
        item, such as `view.top`. None where no single one is at fault.
    """

    def __init__(self, message: str, *, field: str | None = None) -> None:
        super().__init__(message)
        self.field = field


class UninitializedError(RefusalError):
    """The configured directory holds no history file, so it is no source.

    The path can be wrong, so btodo creates nothing there on its own.

    Parameters
    ----------
    path : Path
        The directory, resolved.
    """

    def __init__(self, path: Path) -> None:
        super().__init__(
            f"'{path}' is not a btodo source: initialize it, or correct "
            'source_dir',
            field='source_dir',
        )
        self.path = path


class RepeatingSubtaskError(RefusalError):
    """An open subtask repeats, so its task cannot complete.

    Parameters
    ----------
    title : str or None
        The title of the task.
    subtask : str
        The subtask as a message names it: its title in quotes, and its
        id where it has one.
    selector : str
        The id of the subtask, or its title in quotes without one.
    """

    def __init__(self, title: str | None, subtask: str, selector: str) -> None:
        super().__init__(
            f'{title!r} has a repeating subtask, {subtask}: remove its repeat '
            'first'
        )
        self.title = title
        self.subtask = subtask
        self.selector = selector


class LastSubtaskError(RefusalError):
    """The close of a subtask also completes its top-level task.

    Only a caller that asks for this refusal gets it.

    Parameters
    ----------
    title : str or None
        The title of the top-level task.
    task_id : str or None
        The id of that task, or None where its line holds none.
    repeats : bool
        Whether that task repeats. It then opens again with its next due
        date and without its subtasks.
    subtask_count : int
        The count of the subtasks below that task, at any depth, open and
        closed.
    """

    def __init__(
        self,
        title: str | None,
        task_id: str | None,
        *,
        repeats: bool,
        subtask_count: int,
    ) -> None:
        super().__init__(
            f'the close of this subtask also completes {title!r}',
            field='selector',
        )
        self.title = title
        self.task_id = task_id
        self.repeats = repeats
        self.subtask_count = subtask_count


class NestedMoveError(RefusalError):
    """A subtask is given a list, and it moves only with its task.

    Parameters
    ----------
    title : str or None
        The title of the subtask.
    """

    def __init__(self, title: str | None) -> None:
        super().__init__(
            f'{title!r} is a subtask: only a top-level task moves to another '
            'list',
            field='list_name',
        )
        self.title = title


class OpenTaskError(RefusalError):
    """An open task is given a reopen of its subtasks.

    Parameters
    ----------
    selector : str
        What names the task.
    """

    def __init__(self, selector: str) -> None:
        super().__init__(
            f'{selector!r} names an open task: only a closed task reopens '
            'with its subtasks',
            field='with_subtasks',
        )
        self.selector = selector
