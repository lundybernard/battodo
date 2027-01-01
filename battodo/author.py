"""Who writes a journal record, and through which front end."""

import re
from dataclasses import dataclass
from logging import getLogger
from os import geteuid
from pwd import getpwuid
from typing import Literal

from batconf import Configuration

from .refusal import RefusalError

log = getLogger(__name__)

FrontEnd = Literal['cli', 'tui']
# Every front end, in the order in which a refusal lists them.
_FRONT_ENDS: tuple[FrontEnd, ...] = ('cli', 'tui')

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
        """The author of a write: the configured name, else the account.

        Parameters
        ----------
        conf : Configuration
            The resolved configuration. Only the actor is read.
        front_end : FrontEnd
            The front end that writes.

        Raises
        ------
        RefusalError
            The configured name or `front_end` has another form.
        """
        # batconf raises AttributeError for an item with an empty default.
        configured = getattr(conf, 'actor', None)
        if configured:
            _refuse_unfit(configured)
        author = cls(configured or _account_name(), front_end)
        kind = 'configured actor' if configured else 'account'
        log.debug('a record of this write names the %s %s', kind, author.actor)
        return author


def known_actor(value: object) -> str | None:
    """The actor that a record names, or None for a value no record can hold.

    The two readers never refuse, because any program can write the journal
    (ADR 0038).
    """
    if not isinstance(value, str):
        return None
    if _NAMELESS_RE.fullmatch(value) or _NAME_RE.fullmatch(value):
        return value
    return None


def known_front_end(value: object) -> str | None:
    """The front end that a record names: `unknown` for another one than ours.

    None for a value that is no text, or an empty one.
    """
    if not isinstance(value, str) or not value:
        return None
    return value if value in _FRONT_ENDS else 'unknown'


def _refuse_unfit(name: str) -> None:
    """Refuse a name that no record can hold, and never repair it."""
    if not _NAME_RE.fullmatch(name):
        raise RefusalError(
            'actor must hold 1 to 64 ASCII letters, digits or ._@+-, '
            f'and not start with one of .@+-: {name!r}',
            field='actor',
        )


def _account_name() -> str:
    """The name of the account that runs the process.

    `uid:<number>` when the user database has no name for the account, or
    one that no record can hold.
    """
    uid = geteuid()
    try:
        name = getpwuid(uid).pw_name
    except KeyError:
        name = ''
    return name if _NAME_RE.fullmatch(name) else f'uid:{uid}'
