from datetime import UTC, date, datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch, sentinel

from ..completed import (
    CompletedError,
    Digest,
    Record,
    RefusalError,
    read_attributes,
    read_record,
    split_attributes,
)

SRC = 'battodo.completed'
TODAY = date(2026, 8, 5)
NOW = datetime(2026, 8, 5, 10, 30, tzinfo=UTC)
# Two records of one category, one of another, one outside every
# period, and one abandoned. The dates are out of order on purpose.
LOG = """\
# Completed Tasks
2026-06-14 | unlisted | DONE | Outside every period [P:7]
2026-08-05 | work | DONE | Completed today
2026-07-30 | work | DONE | Oldest in the week
2026-08-02 | unlisted | DONE | In the other category
2026-08-03 | work | SCRATCHED | Abandoned, not completed
"""


class DigestTests(TestCase):
    """Unit tests for battodo.completed.Digest."""

    def setUp(t) -> None:
        t.log = MagicMock(spec=Path)
        t.log.is_file.return_value = True
        t.directory = MagicMock(spec=Path)
        t.directory.expanduser.return_value.__truediv__.return_value = t.log

        t.d = Digest(t.directory, NOW, period='week')

    def test_today(t) -> None:
        ret = t.d._today
        t.assertEqual(ret, TODAY)

    def test_start(t) -> None:
        cases = {
            'today is the day itself': ('today', TODAY),
            'the week reaches back seven days, today included': (
                'week',
                date(2026, 7, 30),
            ),
            'and the month to its first day': ('month', date(2026, 8, 1)),
        }

        for name, (period, expected) in cases.items():
            with t.subTest(name):
                digest = Digest(t.directory, NOW, period=period)
                ret = digest.start
                t.assertEqual(ret, expected)

        with t.subTest('a period with no definition is an error'):
            with t.assertRaises(RefusalError) as caught:
                _ = Digest(t.directory, NOW, period='fortnight').start

            t.assertEqual(
                str(caught.exception),
                "unknown period 'fortnight'; choose one of today, week, month",
            )
            t.assertEqual(caught.exception.field, 'period')

    def test_end(t) -> None:
        ret = t.d.end
        t.assertEqual(ret, TODAY)

    def test_log(t) -> None:
        ret = t.d._log
        # The log sits beside the lists.
        t.directory.expanduser.return_value.__truediv__.assert_called_with(
            'completed.md'
        )
        t.assertIs(ret, t.log)

    def test_path(t) -> None:
        with t.subTest('the log, where it is there'):
            ret = t.d._path
            t.assertIs(ret, t.log)

        with t.subTest('a source with no log is an error, not an empty day'):
            t.log.is_file.return_value = False
            t.log.configure_mock(
                **{'__str__.return_value': 'a-source-dir/completed.md'}
            )

            with t.assertRaises(CompletedError) as caught:
                _ = Digest(t.directory, NOW, period='week')._path

            t.assertEqual(
                str(caught.exception),
                'completed log not found: a-source-dir/completed.md',
            )
            t.assertEqual(caught.exception.field, 'source_dir')

    @patch(f'{SRC}.read_utf8', autospec=True)
    def test_text(t, read_utf8: MagicMock) -> None:
        read_utf8.return_value = LOG

        ret = t.d._text

        t.assertEqual(ret, LOG)
        read_utf8.assert_called_once_with(t.log)

    def test_records(t) -> None:
        late = Record(TODAY, 'work', 'A late record')
        early = Record(date(2026, 7, 30), 'work', 'An early record')
        early_too = Record(date(2026, 7, 30), 'work', 'A second early record')
        t.d._logged = [late, early, early_too]

        ret = t.d.records

        # Oldest first, and one day's records in the order of the log.
        t.assertEqual(ret, [early, early_too, late])

    @patch(f'{SRC}.read_utf8', autospec=True)
    def test_logged(t, read_utf8: MagicMock) -> None:
        read_utf8.return_value = LOG

        with t.subTest('the DONE records of the period, as the log runs'):
            ret = t.d._logged

            t.assertEqual(
                [found.title for found in ret],
                [
                    'Completed today',
                    'Oldest in the week',
                    'In the other category',
                ],
            )
            read_utf8.assert_called_once_with(t.log)

        with t.subTest('a shorter period holds fewer of them'):
            read_utf8.reset_mock()
            digest = Digest(t.directory, NOW, period='today')

            ret = digest._logged

            t.assertEqual(
                [found.title for found in ret],
                ['Completed today'],
            )
            read_utf8.assert_called_once_with(t.log)

        with t.subTest('a line ends at a line feed, and nowhere else'):
            # The list parser splits at line feeds alone, so a title
            # may hold any other line break. The title shows it as the
            # space it collapses to.
            read_utf8.reset_mock()
            read_utf8.return_value = (
                '2026-08-05 | work | DONE | A line\u2028break\n'
                '2026-08-05 | work | DONE | A next\x85line\n'
            )
            digest = Digest(t.directory, NOW, period='today')

            ret = digest._logged

            t.assertEqual(
                [found.title for found in ret],
                ['A line break', 'A next line'],
            )
            read_utf8.assert_called_once_with(t.log)

    def test_groups(t) -> None:
        first = Record(TODAY, 'work', 'A record')
        other = Record(TODAY, 'unlisted', 'A record of another category')
        last = Record(TODAY, 'work', 'Another record')
        t.d.records = [first, other, last]
        t.d._categories = ['work', 'unlisted']
        expected = [('work', [first, last]), ('unlisted', [other])]

        ret = t.d.groups

        # One group per category, each holding its own records.
        t.assertEqual(
            [(group.name, group.records) for group in ret],
            expected,
        )

    @patch(f'{SRC}.category_order', autospec=True)
    def test_categories(t, category_order: MagicMock) -> None:
        category_order.side_effect = ['work', 'chores', 'van'].index
        t.d.records = [
            Record(TODAY, 'van', 'A record'),
            Record(TODAY, 'chores', 'A record of another category'),
            Record(TODAY, 'work', 'A record of the first category'),
            Record(TODAY, 'van', 'Another record'),
        ]

        ret = t.d._categories

        t.assertEqual(ret, ['work', 'chores', 'van'])


class DigestFromConfigTests(TestCase):
    """Unit tests for battodo.completed.Digest.from_config.

    The decode from configuration values to what a digest takes.
    """

    @patch(f'{SRC}.TodoSource', autospec=True)
    def test_from_config(t, todo_source: MagicMock) -> None:
        source = Mock(spec=['path'], path=Path('a-source-dir'))
        todo_source.from_config.return_value = source

        digest = Digest.from_config(sentinel.conf, NOW, period='month')

        with t.subTest('the directory is the one of the source'):
            t.assertEqual(digest._directory, Path('a-source-dir'))
            todo_source.from_config.assert_called_once_with(sentinel.conf)

        with t.subTest('the clock is the one it was given'):
            t.assertEqual(digest._now, NOW)

        with t.subTest('and the period is the one given'):
            t.assertEqual(digest.period, 'month')


class ReadRecordTests(TestCase):
    """Unit tests for battodo.completed.read_record."""

    def test_record(t) -> None:
        expected = Record(date(2026, 8, 4), 'chores', 'A completed task')
        ret = read_record('2026-08-04 | chores | DONE | A completed task')
        t.assertEqual(ret, expected)

    def test_title(t) -> None:
        titles = {
            'the title keeps its ancestry, and loses its fields': (
                '2026-08-04 | work | DONE | A parent > A record [LOE:2] [P:4]',
                'A parent > A record',
            ),
            'a field inside a title leaves no gap behind': (
                '2026-08-04 | work | DONE | A split [P:4] title',
                'A split title',
            ),
            'a separator inside a title is part of the title': (
                '2026-08-04 | work | DONE | A title | its rest',
                'A title | its rest',
            ),
        }

        for name, (line, title) in titles.items():
            with t.subTest(name):
                expected = Record(date(2026, 8, 4), 'work', title)
                ret = read_record(line)
                t.assertEqual(ret, expected)

    def test_skipped(t) -> None:
        skipped = {
            'an abandoned task is no completion': (
                '2026-08-04 | work | SCRATCHED | A scratched record'
            ),
            'a comment carries no date': (
                '<!-- YYYY-MM-DD | CATEGORY | DONE | TITLE -->'
            ),
            'a heading is not a record': '# Completed Tasks',
            'a blank line holds nothing': '',
            'and neither does prose': 'this line is not a record',
        }

        for name, line in skipped.items():
            with t.subTest(name):
                ret = read_record(line)
                t.assertIsNone(ret)

    def test_attributes(t) -> None:
        line = (
            '2026-08-04 | work | DONE | A parent > A record [LOE:2] '
            '[attrs:{"a_key": "a value"}]'
        )
        expected = Record(
            date(2026, 8, 4),
            'work',
            'A parent > A record',
            {'a_key': 'a value'},
        )

        ret = read_record(line)

        t.assertEqual(ret, expected)


class SplitAttributesTests(TestCase):
    """Unit tests for battodo.completed.split_attributes."""

    def test_block(t) -> None:
        cases = {
            'the block after the fields leaves the text': (
                'A title | its rest, x=1 [P:4] [attrs:{"a_key": "a value"}]',
                ('A title | its rest, x=1 [P:4] ', {'a_key': 'a value'}),
            ),
            'a value may hold the mark and a bracket': (
                'A title [attrs:{"note": "[attrs:{} ]"}]',
                ('A title ', {'note': '[attrs:{} ]'}),
            ),
            'a mark in the text before the block stays text': (
                'Read [attrs:{"a": "b"} later [attrs:{"a_key": "4"}]',
                ('Read [attrs:{"a": "b"} later ', {'a_key': '4'}),
            ),
        }

        for name, (text, expected) in cases.items():
            with t.subTest(name):
                ret = split_attributes(text)
                t.assertEqual(ret, expected)

    def test_text(t) -> None:
        cases = {
            'a text with no mark': 'A title [P:4]',
            'a mark that opens no block': 'Keep [attrs:x] as text',
            'a block that is not the end of the text': (
                'Read [attrs:{"a": "b"}] later'
            ),
        }

        for name, text in cases.items():
            with t.subTest(name):
                ret = split_attributes(text)
                t.assertEqual(ret, (text, {}))


class ReadAttributesTests(TestCase):
    """Unit tests for battodo.completed.read_attributes."""

    def test_attributes(t) -> None:
        ret = read_attributes('{"a_key": "a value", "note": "A note]"}]')
        t.assertEqual(ret, {'a_key': 'a value', 'note': 'A note]'})

    def test_unread(t) -> None:
        cases = {
            'no closing bracket': '{"a_key": "a value"}',
            'no JSON before it': '{a_key=a value}]',
            'JSON that is not an object': '["a_key"]]',
            'a value that is not text': '{"a_key": 45}]',
        }

        for name, block in cases.items():
            with t.subTest(name):
                ret = read_attributes(block)
                t.assertIsNone(ret)
