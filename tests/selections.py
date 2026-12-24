"""Two lists and a completed log, for the tests of a selector.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from pathlib import Path
from unittest import TestCase

from tests.sources import source_dir

_WORK = """# Work

## Open

- [ ] Deck rebuild [P:4] [ID:9o71lx]
  - [ ] Chip the brush [LOE:2]
    - [ ] Sand the rails
  - [x] Pack tools [LOE:1] [ID:pck001]
- [ ] Bare [P:2]

## Done
"""

_CHORES = """# Chores

## Open

- [ ] Chase invoice 9o71lx [P:1]
- [ ] Follow up on pck001 [P:2]
- [ ] Water the plants [P:3] [ID:wtr001]

## Done
"""

_COMPLETED = """# Completed Tasks

2026-07-27 | work | DONE | Deck rebuild > Pack tools [LOE:1]
"""


def a_selector_source(t: TestCase) -> Path:
    """A source that holds the three files, removed when the test ends."""
    source = source_dir(t)
    (source / 'work.md').write_text(_WORK)
    (source / 'chores.md').write_text(_CHORES)
    (source / 'completed.md').write_text(_COMPLETED)
    return source
