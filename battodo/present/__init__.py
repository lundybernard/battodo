"""The presenters: each lays one domain object out as text or as JSON.

A presenter reads its object through the attributes of that object. It
imports no UI module, so every UI can share it. Each presenter module
takes the name of the domain module that it reads, and `table` lays out
the text tables.

The package re-exports the names of its modules that production code
outside it reads.
"""

from .completed import DigestJsonView, DigestView
from .history import HistoryJsonView, HistoryView
from .item import ItemJsonView, ItemView
from .receipt import (
    BackfillReceiptView,
    CloseReceiptView,
    ListCreationView,
    ListUpdateView,
    SourceReceiptView,
    TaskReceiptView,
)
from .selection import SelectionJsonView, View
