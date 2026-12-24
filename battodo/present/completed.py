"""Lay a digest of the completed log out as aligned text, or as JSON.

`DigestView` lays out the attributes of a record as `key=value` after
its title. `DigestJsonView` puts an `attrs` object on each entry.
"""

from functools import cached_property
from json import dumps
from typing import Any

from ..completed import Digest, Group, Record
from .table import Page, PageSection

# Layout. Both columns are as wide as their widest value; the titles
# come last, so nothing is ever clipped away from an ancestry.
_COLUMNS = ('DATE', 'TASK')
_ALIGN = ('<', '<')


class DigestView:
    """A digest rendered for a terminal: a header, then a table each."""

    def __init__(self, digest: Digest) -> None:
        self._digest = digest

    @cached_property
    def text(self) -> str:
        return self._page.text

    @property
    def _page(self) -> Page:
        return Page(self._header, _COLUMNS, _ALIGN, self._sections)

    @property
    def _header(self) -> str:
        return (
            f'Completed {self._digest.period}: {self._span} '
            f'— {len(self._digest.records)} done'
        )

    @property
    def _sections(self) -> list[PageSection]:
        return [_GroupView(group).section for group in self._digest.groups]

    @property
    def _span(self) -> str:
        """The days covered: the first and the last, or the one day."""
        if self._digest.start == self._digest.end:
            return self._digest.end.isoformat()
        return f'{self._digest.start} to {self._digest.end}'


class _GroupView:
    """One category's records laid out as a section of the page."""

    def __init__(self, group: Group) -> None:
        self._group = group

    @property
    def section(self) -> PageSection:
        return PageSection(self._group.name, self._rows)

    @property
    def _rows(self) -> list[tuple[str, ...]]:
        """The cells of each record."""
        return [_RecordView(record).cells for record in self._group.records]


class _RecordView:
    """One record of a digest laid out as the cells of a table line."""

    def __init__(self, record: Record) -> None:
        self._record = record

    @property
    def cells(self) -> tuple[str, ...]:
        """The record's two values, in _COLUMNS order."""
        return (self._record.day.isoformat(), self._task)

    @property
    def _task(self) -> str:
        """The title, with the attributes after it."""
        if not self._attributes:
            return self._record.title
        return f'{self._record.title} {self._attributes}'

    @property
    def _attributes(self) -> str:
        """The attributes on one line, in the order logged."""
        return ', '.join(self._pairs)

    @property
    def _pairs(self) -> list[str]:
        """Each attribute as `key=value`."""
        return [f'{key}={value}' for key, value in self._record.attrs.items()]


class DigestJsonView:
    """A digest laid out as JSON, for an agent to read."""

    def __init__(self, digest: Digest) -> None:
        self._digest = digest

    @property
    def json(self) -> str:
        """`_data` as a JSON document, indented for a person to read too.

        The schema is a contract for agents; see `_data` for its shape.
        """
        return dumps(self._data, indent=2)

    @property
    def _data(self) -> dict[str, Any]:
        """The machine-readable form of the digest.

        Shaped as::

            {"period": "week", "start": "2026-07-30",
             "end": "2026-08-05", "total": 6,
             "categories": [{"name": "work", "entries": [
                 {"date": "2026-08-05", "title": "Deck > Chip it",
                  "attrs": {"cost": "45.00"}}]}]}

        `total` counts every record the period holds, which is the sum
        of the entries: a digest abridges nothing.
        """
        return {
            'period': self._digest.period,
            'start': self._digest.start.isoformat(),
            'end': self._digest.end.isoformat(),
            'total': len(self._digest.records),
            'categories': [group.data for group in self._groups],
        }

    @property
    def _groups(self) -> list['_GroupJsonView']:
        """The digest's groups, each laid out as JSON."""
        return [_GroupJsonView(group) for group in self._digest.groups]


class _GroupJsonView:
    """One category's records within a digest, laid out as JSON."""

    def __init__(self, group: Group) -> None:
        self._group = group

    @property
    def data(self) -> dict[str, Any]:
        """The group as `DigestJsonView._data` records it."""
        return {
            'name': self._group.name,
            'entries': [record.data for record in self._records],
        }

    @property
    def _records(self) -> list['_RecordJsonView']:
        """The group's records, each laid out as JSON."""
        return [_RecordJsonView(record) for record in self._group.records]


class _RecordJsonView:
    """One record of a digest laid out as JSON."""

    def __init__(self, record: Record) -> None:
        self._record = record

    @property
    def data(self) -> dict[str, Any]:
        """The record as `_GroupJsonView.data` records it.

        `attrs` is an empty object where the record carries none.
        """
        return {
            'date': self._record.day.isoformat(),
            'title': self._record.title,
            'attrs': self._record.attrs,
        }
