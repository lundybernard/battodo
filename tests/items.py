"""A list of three tasks, and the read of one item, for the item tests.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from pathlib import Path
from unittest import TestCase

from battodo.item import Item
from battodo.lists import TodoSource
from battodo.task import Task
from tests.environment import NOW
from tests.sources import source_dir

# The rank of the first task comes out whole: at NOW it is one month old
# and one week from due, so it ranks 4 x 1.0 for the due date x 2.0 for age.
_A_LIST = """# A list

## Open

- [ ] A parent task [P:4] [LOE:8] [DUE:2026-08-12] [TAGS:b-tag,a-tag] \
[ADDED:2026-07-06] [ID:pt01ab]
      A description of the task.
      Its second line.
  - [ ] An open subtask [LOE:2]
  - [ ] The fieldless subtask
  - [x] A closed subtask [LOE:1]
- [ ] Undated task [P:2]
- [ ] Soon task [P:1] [DUE:2026-08-09] [ADDED:2026-07-25]

## Done
"""


def a_three_task_source(t: TestCase) -> Path:
    """A source directory holding the list, removed when the test ends."""
    source = source_dir(t)
    (source / 'a-list.md').write_text(_A_LIST, encoding='utf-8')
    return source


def read(source: Path, selector: str) -> Item:
    """The item `selector` names in `source`, ranked on the day of NOW."""
    task = Task(
        TodoSource(source),
        selector,
        NOW.date(),
        NOW.tzinfo,
    )
    return Item(task)
