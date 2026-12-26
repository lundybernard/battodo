"""The field of a form for several lines: a widget module, as `forms.py` is."""

from textual.widgets import TextArea


class FormBox(TextArea):
    """A text of several lines. It gives each key to `receive` first."""

    @property
    def raw_text(self) -> str:
        """The text as the user typed it, or as the task holds it."""
        raise NotImplementedError

    def fill(self, text: str) -> None:
        """Put a raw text in the box, unless a save of the box gives it."""
        raise NotImplementedError
