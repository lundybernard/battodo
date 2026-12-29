"""The edits of an open form, for an undo and a redo. It imports no Textual."""

from collections.abc import Mapping
from dataclasses import dataclass


class Steps:
    """The edits of one form: an undo takes the last one, a redo repeats it.

    The form tells each move of the focus. One edit of one field, from its
    start to its end, is one step.
    """

    def __init__(self) -> None:
        # The field of the open edit, or None on a line.
        self._name: str | None = None
        # The texts at the last move: an open edit started with them.
        self._texts: Mapping[str, str] = {}
        self._done: list[Step] = []
        self._undone: list[Step] = []

    def move(self, name: str | None, texts: Mapping[str, str]) -> None:
        """End the open edit, and start the one of another field.

        Parameters
        ----------
        name : str or None
            The field that has the focus now, or None for a line. A move to
            the field of the open edit changes nothing.
        texts : Mapping[str, str]
            The text of each field as the user typed it, by its name.
        """
        if name == self._name:
            return
        if self._name is not None:
            before, after = self._texts[self._name], texts[self._name]
            self._keep(Step(self._name, before, after))
        self._name, self._texts = name, texts

    def _keep(self, step: 'Step') -> None:
        """Keep an edit that changed its text. No redo is left after it."""
        if step.before != step.after:
            self._done.append(step)
            self._undone.clear()

    def undo(self) -> 'Step | None':
        """Take the last edit, and keep it for a redo.

        Returns
        -------
        Step or None
            The edit, or None if none is left.
        """
        return _pass_on(self._done, self._undone)

    def redo(self) -> 'Step | None':
        """Take the edit of the last undo, and keep it for an undo.

        Returns
        -------
        Step or None
            The edit, or None if none is left.
        """
        return _pass_on(self._undone, self._done)


@dataclass(frozen=True)
class Step:
    """One edit of one field.

    Parameters
    ----------
    name : str
        The name of the field.
    before, after : str
        The text at the start and at the end of the edit, as the user typed it.
    """

    name: str
    before: str
    after: str


def _pass_on(source: list[Step], target: list[Step]) -> Step | None:
    """Move the last step of `source`, if it has one, to `target`."""
    if not source:
        return None
    target.append(source.pop())
    return target[-1]
