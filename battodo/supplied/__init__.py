"""The values a caller supplies to a write, read before any write.

Each class reads one supplied input and refuses a value that does not
read: the fields, title, description and list an update names, a title,
a description, the fields of a task, and the attributes of an event. A
write object reads them before it writes anything, so a refusal leaves
the source as it was.
"""

from datetime import date

from .attributes import SuppliedAttributes
from .description import SuppliedDescription
from .fields import SuppliedFields
from .text import SuppliedTitle

# The clear token: the value an update names to clear what an option
# writes (ADR 0028). A word of the CLI, not a credential.
CLEAR_TOKEN = 'None'  # noqa: S105
# The fields the clear token clears. Any other field reads it as a value.
CLEARABLE_FIELDS = ('DUE', 'REPEAT', 'TAGS')


class SuppliedEdit:
    """The fields, the title, the description and the list an update names.

    Each value is read before any write. The clear token is decoded here
    alone.
    """

    def __init__(
        self,
        fields: dict[str, str],
        title: str | None,
        description: str | None,
        today: date,
        list_name: str | None,
    ) -> None:
        self._raw_fields = fields
        self._raw_title = title
        self._raw_description = description
        self._today = today
        self.list_name = list_name

    @property
    def changed(self) -> dict[str, str | None]:
        """The named fields, read, a cleared one None.

        A cleared field is not read.

        Raises
        ------
        ValueError
            A supplied value is refused.
        """
        return {**self._supplied.checked, **dict.fromkeys(self._cleared)}

    @property
    def _cleared(self) -> list[str]:
        """The named fields that the clear token clears, in order."""
        return [
            name
            for name, value in self._raw_fields.items()
                if value == CLEAR_TOKEN and name in CLEARABLE_FIELDS
        ]  # fmt: skip

    @property
    def _supplied(self) -> 'SuppliedFields':
        """The named fields to read against the day of the update."""
        return SuppliedFields(self._uncleared, self._today)

    @property
    def _uncleared(self) -> dict[str, str]:
        """The named fields without the cleared ones, which are not read."""
        return {
            name: value
            for name, value in self._raw_fields.items()
                if name not in self._cleared
        }  # fmt: skip

    @property
    def checked_title(self) -> str | None:
        """The named title, read, or None where none is named.

        Raises
        ------
        ValueError
            The title is refused.
        """
        if self._raw_title is None:
            return None
        return SuppliedTitle(self._raw_title).checked

    @property
    def checked_description(self) -> list[str] | None:
        """The lines of the named description, or None where none is named.

        An empty description, or the clear token, holds no line, so it
        clears the description.

        Raises
        ------
        ValueError
            A description line is refused.
        """
        if self._description_text is None:
            return None
        return SuppliedDescription(self._description_text).lines

    @property
    def _description_text(self) -> str | None:
        """The named description, the clear token read as an empty one."""
        if self._raw_description == CLEAR_TOKEN:
            return ''
        return self._raw_description

    def refuse_nested(self, title: str | None) -> None:
        """Refuse a list, or a field the top-level task owns, on a subtask.

        Parameters
        ----------
        title : str | None
            The title of the subtask, as the refusal of a list names it.

        Raises
        ------
        ValueError
            A list or such a field is named, checked in that order.
        """
        if self.list_name is not None:
            raise ValueError(
                f'{title!r} is a subtask: --list moves a top-level task, '
                'and its subtasks with it'
            )
        self._supplied.refuse_root_fields()
