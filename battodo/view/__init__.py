"""Decide which open todo items matter right now.

`selection` decides which lists and which of their tasks a view holds,
and builds one row per task. `schedule` decides which categories are
active.

The names read outside the package are re-exported here, so
`battodo.view` stays the one import path.
"""

from .selection import TOP_N, Category, Row, Selection
