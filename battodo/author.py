"""Who writes a journal record, and through which front end."""

from dataclasses import dataclass
from typing import Literal

from .refusal import RefusalError  # noqa: F401

FrontEnd = Literal['cli', 'tui']
# Every front end, in the order in which a refusal lists them.
_FRONT_ENDS: tuple[FrontEnd, ...] = ('cli', 'tui')


@dataclass(frozen=True)
class Author:
    """The writer of a record and its front end, as the record names them.

    `actor` is a name, or `uid:<number>` for an account without a name
    that a record can hold. A name holds 1 to 64 characters: ASCII
    letters, digits and `._@+-`, the first one a letter, a digit or `_`.
    """

    actor: str
    front_end: FrontEnd

    def __post_init__(self) -> None:
        """Refuse a name or a front end that no record can hold.

        Raises
        ------
        RefusalError
            `actor` or `front_end` has another form.
        """
        raise NotImplementedError
