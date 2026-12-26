"""Behavioral tests for the digest views, against real files."""

from json import loads
from pathlib import Path
from typing import Any
from unittest import TestCase

from battodo.completed import CompletedError, Digest
from battodo.present import DigestJsonView, DigestView
from tests.digests import UTC_MORNING, a_log_source

# One record with attributes, its title holding a separator.
ATTRIBUTED_LOG = """\
2026-08-04 | a-list | DONE | A title | its rest [P:3] \
[attrs:{"b_key": "b value", "a_key": "a value, with a comma"}]
"""


class DigestViewTests(TestCase):
    """Behavioral tests for battodo.present.DigestView.text."""

    def setUp(t) -> None:
        t.source = a_log_source(t)
        t.log = t.source / 'completed.md'

    def test_week_spans_seven_days(t) -> None:
        ret = digest_text(t.source, 'week')
        t.assertIn('Completed week: 2026-07-30 to 2026-08-05 — 3 done', ret)

    def test_today_reads_as_one_day(t) -> None:
        ret = digest_text(t.source, 'today')
        t.assertIn('Completed today: 2026-08-05 — 1 done', ret)

    def test_month_starts_on_its_first_day(t) -> None:
        ret = digest_text(t.source, 'month')
        t.assertIn('Completed month: 2026-08-01 to 2026-08-05 — 2 done', ret)

    def test_category_heads_its_own_table(t) -> None:
        ret = digest_text(t.source, 'week')
        t.assertIn('── Chores ', ret)

    def test_record_shows_its_date_and_ancestry(t) -> None:
        ret = digest_text(t.source, 'week')
        t.assertIn('  2026-08-04  A parent > A record', ret)

    def test_record_shows_its_attributes_after_its_title(t) -> None:
        t.log.write_text(
            '2026-08-04 | a-list | DONE | A title | its rest [P:3] '
            '[attrs:{"b_key": "b value", "a_key": "a value, with a comma"}]',
            encoding='utf-8',
        )

        ret = digest_text(t.source, 'week')

        t.assertIn(
            '  2026-08-04  A title | its rest '
            'b_key=b value, a_key=a value, with a comma',
            ret,
        )

    def test_record_outside_the_period_is_left_out(t) -> None:
        ret = digest_text(t.source, 'week')
        t.assertNotIn('A record before the week', ret)

    def test_scratched_record_is_left_out(t) -> None:
        ret = digest_text(t.source, 'week')
        t.assertNotIn('A scratched record', ret)

    def test_source_without_a_log_is_refused(t) -> None:
        t.log.unlink()

        with t.assertRaises(CompletedError) as caught:
            digest_text(t.source, 'week')

        t.assertEqual(
            str(caught.exception),
            f'completed log not found: {t.source}/completed.md',
        )

    def test_unknown_period_is_refused(t) -> None:
        with t.assertRaises(ValueError) as caught:
            digest_text(t.source, 'fortnight')

        t.assertEqual(
            str(caught.exception),
            "unknown period 'fortnight'; choose one of today, week, month",
        )


def digest_text(source: Path, period: str) -> str:
    """The text digest of `source` for `period`, at the pinned hour."""
    return DigestView(Digest(source, UTC_MORNING, period=period)).text


class DigestJsonViewTests(TestCase):
    """Behavioral tests for battodo.present.DigestJsonView.json."""

    def setUp(t) -> None:
        t.source = a_log_source(t)

    def test_period_carries_its_span(t) -> None:
        ret = digest_data(t.source)

        t.assertEqual(ret['period'], 'week')
        t.assertEqual(ret['start'], '2026-07-30')
        t.assertEqual(ret['end'], '2026-08-05')

    def test_total_is_every_record_the_period_holds(t) -> None:
        ret = digest_data(t.source)
        t.assertEqual(ret['total'], 3)

    def test_categories_come_in_the_view_order(t) -> None:
        ret = digest_data(t.source)
        t.assertEqual(
            [group['name'] for group in ret['categories']],
            ['work', 'chores', 'the-ad-hoc-category'],
        )

    def test_entry_holds_the_attributes_of_its_record(t) -> None:
        source = a_log_source(t, ATTRIBUTED_LOG)

        ret = digest_data(source)

        t.assertEqual(
            ret['categories'][0]['entries'][0]['attrs'],
            {'b_key': 'b value', 'a_key': 'a value, with a comma'},
        )


def digest_data(source: Path) -> dict[str, Any]:
    """The JSON digest of `source` for the week, at the pinned hour."""
    digest = Digest(source, UTC_MORNING, period='week')
    return loads(DigestJsonView(digest).json)
