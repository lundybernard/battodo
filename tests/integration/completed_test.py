"""Contract tests for the digest API, against real files.

One test per public name, one subtest per code path. The source is a
real directory holding a real `completed.md`. This layer asserts return
values; interaction checks stay in the isolation tests beside the code.
"""

from datetime import UTC, date, datetime
from json import loads
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from battodo.completed import (
    CompletedError,
    Digest,
    DigestJsonView,
    DigestView,
    Record,
)

# Wednesday. The week reaches back to 2026-07-30, the month to
# 2026-08-01.
NOW = datetime(2026, 8, 5, 10, 30, tzinfo=UTC)
LOG = """\
# Completed Tasks

<!-- YYYY-MM-DD | CATEGORY | DONE | TITLE [P:N] -->
2026-07-29 | work | DONE | Land the parser rewrite [P:4]
2026-08-05 | work | DONE | Update the log [P:25] [TAGS:worklog]
2026-07-31 | van | DONE | Rebuild the galley shelf [LOE:2]
2026-08-04 | work | SCRATCHED | Rewrite the formula again
2026-08-04 | chores | DONE | Deck > Chip the brush pile [LOE:2]
"""

# Lines as btodo wrote them before a record carried attributes, with
# titles that hold the characters an attribute syntax could claim.
LEGACY_LOG = """\
2026-08-01 | work | DONE | Ship it | today [P:4]
2026-08-02 | work | DONE | Set x=1, y=2 [LOE:2] [TAGS:a,b]
2026-08-03 | chores | DONE | Deck > Price {"cost": "45.00"}
2026-08-04 | chores | DONE | Read [attrs:{"a": "b"} later
2026-08-05 | van | DONE | Keep [attrs:x] as text [DUE:2026-08-05]
"""

# One record with attributes, its title holding a separator.
ATTRIBUTED_LOG = """\
2026-08-04 | chores | DONE | Renew it | online [P:3] \
[attrs:{"confirmation": "A1B2C3", "place": "Main St, Suite 4"}]
"""


def source_dir(t: TestCase, log: str = LOG) -> Path:
    """A source directory holding `log`, removed when the test ends."""
    tmp = TemporaryDirectory()
    t.addCleanup(tmp.cleanup)
    source = Path(tmp.name)
    (source / 'completed.md').write_text(log, encoding='utf-8')
    return source


class DigestTests(TestCase):
    """Contract tests for battodo.completed.Digest.records."""

    def test_records(t) -> None:
        source = source_dir(t, LEGACY_LOG)
        digest = Digest(source, NOW, period='week')

        ret = digest.records

        # A line with no attributes reads back as it always has.
        t.assertEqual(
            ret,
            [
                Record(date(2026, 8, 1), 'work', 'Ship it | today'),
                Record(date(2026, 8, 2), 'work', 'Set x=1, y=2'),
                Record(
                    date(2026, 8, 3),
                    'chores',
                    'Deck > Price {"cost": "45.00"}',
                ),
                Record(
                    date(2026, 8, 4),
                    'chores',
                    'Read [attrs:{"a": "b"} later',
                ),
                Record(date(2026, 8, 5), 'van', 'Keep [attrs:x] as text'),
            ],
        )


class RenderedDigestTests(TestCase):
    """Contract tests for battodo.completed.DigestView.text."""

    def setUp(t) -> None:
        t.source = source_dir(t)

    def rendered(t, source: Path, period: str) -> str:
        """The digest `source` renders for `period`, at the pinned hour."""
        return DigestView(Digest(source, NOW, period=period)).text

    def test_text(t) -> None:
        digest = t.rendered(t.source, 'week')

        with t.subTest('the period, its span, and how much it holds'):
            t.assertIn(
                'Completed week: 2026-07-30 to 2026-08-05 — 3 done',
                digest,
            )

        with t.subTest('each category heads its own table'):
            t.assertIn('── Chores ', digest)

        with t.subTest('a record shows its date and its ancestry'):
            t.assertIn('  2026-08-04  Deck > Chip the brush pile', digest)

        with t.subTest('a record outside the period is left out'):
            t.assertNotIn('Land the parser rewrite', digest)

        with t.subTest('and so is an abandoned one'):
            t.assertNotIn('Rewrite the formula again', digest)

        with t.subTest('a record shows its attributes after its title'):
            attributed = t.rendered(source_dir(t, ATTRIBUTED_LOG), 'week')
            t.assertIn(
                '  2026-08-04  Renew it | online '
                'confirmation=A1B2C3, place=Main St, Suite 4',
                attributed,
            )

        with t.subTest('a shorter period reads as one day'):
            today = t.rendered(t.source, 'today')
            t.assertIn('Completed today: 2026-08-05 — 1 done', today)

        with t.subTest('and the month reaches back to its first day'):
            month = t.rendered(t.source, 'month')

            t.assertIn(
                'Completed month: 2026-08-01 to 2026-08-05 — 2 done',
                month,
            )

        with (
            t.subTest('a source with no log is an error'),
            TemporaryDirectory() as bare,
        ):
            with t.assertRaises(CompletedError) as caught:
                t.rendered(Path(bare), 'week')
            t.assertEqual(
                str(caught.exception),
                f'completed log not found: {bare}/completed.md',
            )

        with t.subTest('so is a period with no definition'):
            with t.assertRaises(ValueError) as unknown:
                t.rendered(t.source, 'fortnight')
            t.assertEqual(
                str(unknown.exception),
                "unknown period 'fortnight'; choose one of today, week, month",
            )


class DigestJsonViewTests(TestCase):
    """Contract tests for battodo.completed.DigestJsonView.json."""

    def setUp(t) -> None:
        t.source = source_dir(t)

    def test_json(t) -> None:
        digest = Digest(t.source, NOW, period='week')
        data = loads(DigestJsonView(digest).json)

        with t.subTest('the period and its span'):
            t.assertEqual(data['period'], 'week')
            t.assertEqual(data['start'], '2026-07-30')
            t.assertEqual(data['end'], '2026-08-05')

        with t.subTest('the count is every record the period holds'):
            t.assertEqual(data['total'], 3)

        with t.subTest('grouped by category, in the view order'):
            t.assertEqual(
                [group['name'] for group in data['categories']],
                ['work', 'chores', 'van'],
            )

        with t.subTest('a title keeps its ancestry and loses its fields'):
            t.assertEqual(
                data['categories'][1]['entries'],
                [
                    {
                        'date': '2026-08-04',
                        'title': 'Deck > Chip the brush pile',
                        'attrs': {},
                    }
                ],
            )

        with t.subTest('an entry holds the attributes of its record'):
            source = source_dir(t, ATTRIBUTED_LOG)
            attributed = Digest(source, NOW, period='week')

            found = loads(DigestJsonView(attributed).json)

            t.assertEqual(
                found['categories'][0]['entries'][0]['attrs'],
                {'confirmation': 'A1B2C3', 'place': 'Main St, Suite 4'},
            )
