from datetime import date
from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch, sentinel

from ..completed import (
    Digest,
    DigestJsonView,
    DigestView,
    Group,
    PageSection,
    Record,
    _GroupJsonView,
    _GroupView,
    _RecordJsonView,
    _RecordView,
)

SRC = 'battodo.present.completed'
TODAY = date(2026, 8, 5)


class DigestViewTests(TestCase):
    """Unit tests for battodo.present.completed.DigestView."""

    def setUp(t) -> None:
        t.records = [
            Record(date(2026, 7, 30), 'work', 'A record of the week'),
            Record(
                date(2026, 8, 2),
                'unlisted',
                'A record of another category',
            ),
        ]
        t.digest = Mock(spec=Digest)
        t.digest.period = 'week'
        t.digest.start = date(2026, 7, 30)
        t.digest.end = TODAY
        t.digest.records = t.records
        t.digest.groups = [
            Group('work', t.records[:1]),
            Group('unlisted', t.records[1:]),
        ]

        t.v = DigestView(t.digest)

    def test_span(t) -> None:
        with t.subTest('the first day and the last'):
            ret = t.v._span
            t.assertEqual(ret, '2026-07-30 to 2026-08-05')

        with t.subTest('a single day reads as one date'):
            t.digest.start = TODAY
            ret = t.v._span
            t.assertEqual(ret, '2026-08-05')

    def test_header(t) -> None:
        ret = t.v._header

        t.assertEqual(
            ret,
            'Completed week: 2026-07-30 to 2026-08-05 — 2 done',
        )

    @patch.object(DigestView, '_page', new_callable=PropertyMock)
    def test_text(t, page: PropertyMock) -> None:
        ret = t.v.text
        t.assertIs(ret, page.return_value.text)

    @patch(f'{SRC}.Page', autospec=True)
    @patch.object(DigestView, '_sections', new_callable=PropertyMock)
    @patch.object(DigestView, '_header', new_callable=PropertyMock)
    def test_page(
        t,
        header: PropertyMock,
        sections: PropertyMock,
        page: MagicMock,
    ) -> None:
        ret = t.v._page

        page.assert_called_once_with(
            header.return_value,
            ('DATE', 'TASK'),
            ('<', '<'),
            sections.return_value,
        )
        t.assertIs(ret, page.return_value)

    @patch(f'{SRC}._GroupView', autospec=True)
    def test_sections(t, group_view: MagicMock) -> None:
        ret = t.v._sections

        # One per group, in the digest's order.
        t.assertEqual(ret, [group_view.return_value.section] * 2)
        t.assertEqual(
            group_view.call_args_list,
            [call(group) for group in t.digest.groups],
        )


class GroupViewTests(TestCase):
    """Unit tests for battodo.present.completed._GroupView."""

    def setUp(t) -> None:
        t.group = Mock(spec=Group)
        t.group.name = 'a-category'
        t.gv = _GroupView(t.group)

    @patch.object(_GroupView, '_rows', new_callable=PropertyMock)
    def test_section(t, rows: PropertyMock) -> None:
        ret = t.gv.section
        t.assertEqual(ret, PageSection('a-category', rows.return_value))

    @patch(f'{SRC}._RecordView', autospec=True)
    def test_rows(t, record_view: MagicMock) -> None:
        first = Mock(spec=Record)
        second = Mock(spec=Record)
        t.group.records = [first, second]

        ret = t.gv._rows

        # The cells of each record, in the group's order.
        t.assertEqual(ret, [record_view.return_value.cells] * 2)
        t.assertEqual(
            record_view.call_args_list,
            [call(first), call(second)],
        )


class RecordViewTests(TestCase):
    """Unit tests for battodo.present.completed._RecordView."""

    def setUp(t) -> None:
        t.record = Record(date(2026, 8, 4), 'chores', 'A parent > A record')
        t.rv = _RecordView(t.record)

    @patch.object(_RecordView, '_task', new_callable=PropertyMock)
    def test_cells(t, task: PropertyMock) -> None:
        task.return_value = 'A task cell'
        ret = t.rv.cells
        t.assertEqual(ret, ('2026-08-04', 'A task cell'))

    @patch.object(_RecordView, '_attributes', new_callable=PropertyMock)
    def test_task(t, attributes: PropertyMock) -> None:
        with t.subTest('the title alone'):
            attributes.return_value = ''
            ret = t.rv._task
            t.assertEqual(ret, 'A parent > A record')

        with t.subTest('the attributes follow the title'):
            attributes.reset_mock()
            attributes.return_value = 'b_key=b value'
            ret = t.rv._task
            t.assertEqual(ret, 'A parent > A record b_key=b value')

    @patch.object(_RecordView, '_pairs', new_callable=PropertyMock)
    def test_attributes(t, pairs: PropertyMock) -> None:
        with t.subTest('none'):
            pairs.return_value = []
            ret = t.rv._attributes
            t.assertEqual(ret, '')

        with t.subTest('each after the last'):
            pairs.reset_mock()
            pairs.return_value = ['a-key=a-value', 'b_key=b value']
            ret = t.rv._attributes
            t.assertEqual(ret, 'a-key=a-value, b_key=b value')

    def test_pairs(t) -> None:
        with t.subTest('none'):
            ret = t.rv._pairs
            t.assertEqual(ret, [])

        with t.subTest('each as key=value, in the order logged'):
            t.rv._record = Record(
                date(2026, 8, 4),
                'chores',
                'A parent > A record',
                {'place': 'Main St, Suite 4', 'a_number': '4.50'},
            )

            ret = t.rv._pairs

            t.assertEqual(ret, ['place=Main St, Suite 4', 'a_number=4.50'])

    def test_record(t) -> None:
        ret = t.rv._record
        t.assertIs(ret, t.record)


class DigestJsonViewTests(TestCase):
    """Unit tests for battodo.present.completed.DigestJsonView."""

    def setUp(t) -> None:
        t.digest = Mock(spec=Digest)
        t.digest.period = 'week'
        t.digest.start = date(2026, 7, 30)
        t.digest.end = TODAY
        t.digest.records = [sentinel.record] * 3
        t.djv = DigestJsonView(t.digest)

    @patch(f'{SRC}.dumps', autospec=True)
    @patch.object(DigestJsonView, '_data', new_callable=PropertyMock)
    def test_json(t, data: PropertyMock, dumps: MagicMock) -> None:
        ret = t.djv.json
        # Serialized, indented for a person to read too.
        dumps.assert_called_once_with(data.return_value, indent=2)
        t.assertIs(ret, dumps.return_value)

    @patch.object(DigestJsonView, '_groups', new_callable=PropertyMock)
    def test_data(t, groups: PropertyMock) -> None:
        group = Mock(spec=_GroupJsonView)
        group.data = {'name': 'work'}
        groups.return_value = [group]

        ret = t.djv._data

        # A digest abridges nothing: the total counts every record.
        t.assertEqual(
            ret,
            {
                'period': 'week',
                'start': '2026-07-30',
                'end': '2026-08-05',
                'total': 3,
                'categories': [{'name': 'work'}],
            },
        )

    @patch(f'{SRC}._GroupJsonView', autospec=True)
    def test_groups(t, group_json_view: MagicMock) -> None:
        first = Mock(spec=Group)
        second = Mock(spec=Group)
        t.digest.groups = [first, second]

        ret = t.djv._groups

        # One per group, in the digest's order.
        t.assertEqual(ret, [group_json_view.return_value] * 2)
        t.assertEqual(
            group_json_view.call_args_list,
            [call(first), call(second)],
        )


class GroupJsonViewTests(TestCase):
    """Unit tests for battodo.present.completed._GroupJsonView."""

    def setUp(t) -> None:
        t.group = Mock(spec=Group)
        t.group.name = 'side-quests'
        t.gjv = _GroupJsonView(t.group)

    @patch.object(_GroupJsonView, '_records', new_callable=PropertyMock)
    def test_data(t, records: PropertyMock) -> None:
        record = Mock(spec=_RecordJsonView)
        record.data = {'title': 'A record'}
        records.return_value = [record]

        ret = t.gjv.data

        t.assertEqual(
            ret,
            {'name': 'side-quests', 'entries': [{'title': 'A record'}]},
        )

    @patch(f'{SRC}._RecordJsonView', autospec=True)
    def test_records(t, record_json_view: MagicMock) -> None:
        first = Mock(spec=Record)
        second = Mock(spec=Record)
        t.group.records = [first, second]

        ret = t.gjv._records

        # One per record, in the group's order.
        t.assertEqual(ret, [record_json_view.return_value] * 2)
        t.assertEqual(
            record_json_view.call_args_list,
            [call(first), call(second)],
        )


class RecordJsonViewTests(TestCase):
    """Unit tests for battodo.present.completed._RecordJsonView."""

    def setUp(t) -> None:
        t.record = Record(date(2026, 8, 4), 'chores', 'A parent > A record')
        t.rjv = _RecordJsonView(t.record)

    def test_data(t) -> None:
        with t.subTest('a record without attributes holds an empty map'):
            ret = t.rjv.data
            t.assertEqual(
                ret,
                {
                    'date': '2026-08-04',
                    'title': 'A parent > A record',
                    'attrs': {},
                },
            )

        with t.subTest('and one with them holds each'):
            t.rjv._record = Record(
                date(2026, 8, 4),
                'chores',
                'A parent > A record',
                {'a_number': '4.50'},
            )

            ret = t.rjv.data

            t.assertEqual(ret['attrs'], {'a_number': '4.50'})
