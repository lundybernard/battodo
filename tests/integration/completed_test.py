"""Contract tests for the digest API, against real files.

One test per public name. The source is a real directory holding a real
`completed.md`. This layer asserts return values; interaction checks
stay in the isolation tests beside the code.
"""

from datetime import date
from json import loads
from unittest import TestCase

from battodo.completed import Digest, Record
from battodo.present import DigestJsonView, DigestView
from tests.digests import UTC_MORNING, a_log_source

# Lines as btodo wrote them before a record carried attributes, with
# titles that hold the characters an attribute syntax could claim.
LEGACY_LOG = """\
2026-08-01 | a-list | DONE | A title | its rest [P:4]
2026-08-02 | a-list | DONE | Set x=1, y=2 [LOE:2] [TAGS:a,b]
2026-08-03 | another-list | DONE | A parent > A record {"a_key": "a value"}
2026-08-04 | another-list | DONE | Read [attrs:{"a": "b"} later
2026-08-05 | a-third-list | DONE | Keep [attrs:x] as text [DUE:2026-08-05]
"""


class DigestTests(TestCase):
    """Contract tests for battodo.completed.Digest.records."""

    def test_records(t) -> None:
        source = a_log_source(t, LEGACY_LOG)
        digest = Digest(source, UTC_MORNING, period='week')
        # A line with no attributes reads back as it always has.
        expected = [
            Record(date(2026, 8, 1), 'a-list', 'A title | its rest'),
            Record(date(2026, 8, 2), 'a-list', 'Set x=1, y=2'),
            Record(
                date(2026, 8, 3),
                'another-list',
                'A parent > A record {"a_key": "a value"}',
            ),
            Record(
                date(2026, 8, 4),
                'another-list',
                'Read [attrs:{"a": "b"} later',
            ),
            Record(date(2026, 8, 5), 'a-third-list', 'Keep [attrs:x] as text'),
        ]

        ret = digest.records

        t.assertEqual(ret, expected)


class DigestViewTests(TestCase):
    """Contract tests for battodo.present.DigestView.text."""

    def test_text(t) -> None:
        # The log holds the newest record and the last category first.
        source = a_log_source(
            t,
            '2026-08-05 | second-list | DONE | The newest record [P:4]\n'
            '2026-08-04 | first-list | DONE | A parent > A child '
            '[attrs:{"a-key": "a value"}]\n'
            '2026-07-30 | first-list | DONE | The oldest record [LOE:2]\n',
        )
        digest = Digest(source, UTC_MORNING, period='week')

        ret = DigestView(digest).text

        t.assertEqual(
            ret,
            'Completed week: 2026-07-30 to 2026-08-05 — 3 done\n'
            '\n'
            '── First list ────────────────────────────────\n'
            '  DATE        TASK\n'
            '  2026-07-30  The oldest record\n'
            '  2026-08-04  A parent > A child a-key=a value\n'
            '\n'
            '── Second list ───────────────────────────────\n'
            '  DATE        TASK\n'
            '  2026-08-05  The newest record',
        )


class DigestJsonViewTests(TestCase):
    """Contract tests for battodo.present.DigestJsonView.json."""

    def setUp(t) -> None:
        t.source = a_log_source(t)

    def test_json(t) -> None:
        digest = Digest(t.source, UTC_MORNING, period='week')

        ret = loads(DigestJsonView(digest).json)

        # A title keeps its ancestry and loses its fields.
        t.assertEqual(
            ret['categories'][1]['entries'],
            [
                {
                    'date': '2026-08-04',
                    'title': 'A parent > A record',
                    'attrs': {},
                }
            ],
        )
