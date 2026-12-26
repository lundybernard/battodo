"""The completed log that the digest tests read, and the clock they pin.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from datetime import UTC, datetime
from pathlib import Path
from unittest import TestCase

from tests.sources import source_dir

# Wednesday. The week reaches back to 2026-07-30, the month to
# 2026-08-01.
UTC_MORNING = datetime(2026, 8, 5, 10, 30, tzinfo=UTC)
# `work` and `chores` keep their names: `CATEGORY_ORDER` holds the two,
# and a test reads its order. By name, `the-ad-hoc-category` sorts between
# the two, so that a sort by name shows.
_LOG = """\
# Completed Tasks

<!-- YYYY-MM-DD | CATEGORY | DONE | TITLE [P:N] -->
2026-07-29 | work | DONE | A record before the week [P:4]
2026-08-05 | work | DONE | A record of today [P:25] [TAGS:a-tag]
2026-07-31 | the-ad-hoc-category | DONE | A record before the month [LOE:2]
2026-08-04 | work | SCRATCHED | A scratched record
2026-08-04 | chores | DONE | A parent > A record [LOE:2]
"""


def a_log_source(t: TestCase, log: str = _LOG) -> Path:
    """A source directory holding `log`, removed when the test ends."""
    source = source_dir(t)
    (source / 'completed.md').write_text(log, encoding='utf-8')
    return source
