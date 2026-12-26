"""Two lists and a completed log, for the tests of a selector.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from pathlib import Path
from unittest import TestCase

from tests.sources import source_dir

# `work` and `chores` keep their names: a selector reads the lists in path
# order, and `CATEGORY_ORDER` holds the two the other way round.
_WORK = """# Work

## Open

- [ ] A parent task [P:4] [ID:pt01ab]
  - [ ] A nested one of three [LOE:2]
    - [ ] The low one of three
  - [x] A closed step [LOE:1] [ID:cs01ab]
- [ ] Bare [P:2]

## Done
"""

_CHORES = """# Chores

## Open

- [ ] A quote of pt01ab [P:1]
- [ ] A quote of cs01ab [P:2]
- [ ] The top one of three [P:3] [ID:to01ab]

## Done
"""

_COMPLETED = """# Completed Tasks

2026-07-27 | work | DONE | A parent task > A closed step [LOE:1]
"""


def a_selector_source(t: TestCase) -> Path:
    """A source that holds the three files, removed when the test ends."""
    source = source_dir(t)
    (source / 'work.md').write_text(_WORK)
    (source / 'chores.md').write_text(_CHORES)
    (source / 'completed.md').write_text(_COMPLETED)
    return source
