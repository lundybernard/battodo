"""Who writes a journal record, and through which front end."""

import re
from dataclasses import dataclass
from os import geteuid  # noqa: F401
from pwd import getpwuid  # noqa: F401
from typing import Literal

from batconf import Configuration

from .refusal import RefusalError

FrontEnd = Literal['cli', 'tui']
# Every front end, in the order in which a refusal lists them.
_FRONT_ENDS: tuple[FrontEnd, ...] = ('cli', 'tui')

# Whom every journal event names as its actor.
ACTOR = 'agent'

_NAME_RE = re.compile(r'[A-Za-z0-9_][A-Za-z0-9._@+-]{0,63}')
# A name holds no `:`, so no name reads as an account without one. The
# largest user id has 10 digits.
_NAMELESS_RE = re.compile(r'uid:[0-9]{1,10}')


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
        if not _NAMELESS_RE.fullmatch(self.actor):
            _refuse_unfit(self.actor)
        if self.front_end not in _FRONT_ENDS:
            raise RefusalError(
                f'unknown front end {self.front_end!r}; '
                f'choose one of {", ".join(_FRONT_ENDS)}',
                field='front_end',
            )

    @classmethod
    def from_config(cls, conf: Configuration, front_end: FrontEnd) -> 'Author':
        """The author of a write, from a resolved configuration.

        Raises
        ------
        RefusalError
            `front_end` is unknown.
        """
        return cls(ACTOR, front_end)


def _refuse_unfit(name: str) -> None:
    """Refuse a name that no record can hold, and never repair it."""
    if not _NAME_RE.fullmatch(name):
        raise RefusalError(
            'actor must hold 1 to 64 ASCII letters, digits or ._@+-, '
            f'and not start with one of .@+-: {name!r}',
            field='actor',
        )
