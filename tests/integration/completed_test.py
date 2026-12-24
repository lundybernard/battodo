"""Contract tests for the digest API, against real files.

One test per public name, one subtest per code path. The source is a
real directory holding a real `completed.md`. This layer asserts return
values; interaction checks stay in the isolation tests beside the code.
"""

from datetime import date
from json import loads
from unittest import TestCase

from battodo.completed import Digest, Record
from battodo.present import DigestJsonView
from tests.digests import NOW, a_source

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


class DigestTests(TestCase):
    """Contract tests for battodo.completed.Digest.records."""

    def test_records(t) -> None:
        source = a_source(t, LEGACY_LOG)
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


class DigestJsonViewTests(TestCase):
    """Contract tests for battodo.present.DigestJsonView.json."""

    def setUp(t) -> None:
        t.source = a_source(t)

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
            source = a_source(t, ATTRIBUTED_LOG)
            attributed = Digest(source, NOW, period='week')

            found = loads(DigestJsonView(attributed).json)

            t.assertEqual(
                found['categories'][0]['entries'][0]['attrs'],
                {'confirmation': 'A1B2C3', 'place': 'Main St, Suite 4'},
            )
