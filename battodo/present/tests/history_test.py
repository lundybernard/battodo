from datetime import date
from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch, sentinel

from ..history import (
    HistoryJsonView,
    HistoryView,
    _HistoryEntryJsonView,
    _HistoryEntryView,
)

SRC = 'battodo.present.history'


class HistoryViewTests(TestCase):
    """Unit tests for battodo.present.history.HistoryView."""

    def setUp(t) -> None:
        t.history = Mock(spec=['task_id', 'title', 'entries'])
        t.history.task_id = 'ab12cd'
        t.history.title = 'A task title'
        t.hv = HistoryView(t.history)

    @patch.object(HistoryView, '_entry_lines', new_callable=PropertyMock)
    @patch.object(HistoryView, '_header', 'A header')
    def test_text(t, entry_lines: PropertyMock) -> None:
        with t.subTest('the header, then the lines of the entries'):
            entry_lines.return_value = ['  a day', '    k=v']
            ret = t.hv.text
            t.assertEqual(ret, 'A header\n  a day\n    k=v')

        with t.subTest('a history with no entries is its header'):
            entry_lines.reset_mock()
            entry_lines.return_value = []

            ret = t.hv.text

            t.assertEqual(ret, 'A header')

        with (
            t.subTest('each line reads as a terminal shows it'),
            patch(f'{SRC}.shown_lines', autospec=True) as shown_lines,
        ):
            entry_lines.reset_mock()
            entry_lines.return_value = ['  a day']

            ret = t.hv.text

            shown_lines.assert_called_once_with(['A header', '  a day'])
            t.assertEqual(ret, shown_lines.return_value)

    @patch.object(HistoryView, '_marker', 'the marker')
    def test_header(t) -> None:
        with t.subTest('the title, then the id'):
            ret = t.hv._header
            t.assertEqual(ret, 'A task title the marker')

        with t.subTest('the id alone where no title is recorded'):
            t.history.title = None
            ret = t.hv._header
            t.assertEqual(ret, 'the marker')

    @patch.object(HistoryView, '_entries', new_callable=PropertyMock)
    def test__entry_lines(t, entries: PropertyMock) -> None:
        entries.return_value = [
            Mock(spec=['lines'], lines=['  a day', '    k=v']),
            Mock(spec=['lines'], lines=['  another day']),
        ]

        ret = t.hv._entry_lines

        t.assertEqual(ret, ['  a day', '    k=v', '  another day'])

    def test__marker(t) -> None:
        ret = t.hv._marker
        t.assertEqual(ret, '[ID:ab12cd]')

    @patch(f'{SRC}._HistoryEntryView', autospec=True)
    def test_entries(t, history_entry_view: MagicMock) -> None:
        t.history.entries = [sentinel.first, sentinel.second]
        history_entry_view.side_effect = [sentinel.shown, sentinel.next]

        ret = t.hv._entries

        t.assertEqual(ret, [sentinel.shown, sentinel.next])
        history_entry_view.assert_has_calls(
            [call(sentinel.first), call(sentinel.second)]
        )


class HistoryEntryViewTests(TestCase):
    """Unit tests for battodo.present.history._HistoryEntryView."""

    def setUp(t) -> None:
        t.entry = Mock(spec=['kind', 'day', 'attrs'])
        t.entry.kind = 'TaskCompleted'
        t.entry.day = date(2026, 9, 30)
        t.entry.attrs = {}
        t.hev = _HistoryEntryView(t.entry)

    @patch.object(_HistoryEntryView, '_day', 'the day')
    def test_lines(t) -> None:
        with t.subTest('the day and the kind'):
            ret = t.hev.lines
            t.assertEqual(ret, ['  the day  TaskCompleted'])

        with t.subTest('then each attribute, in recorded order'):
            t.entry.attrs = {'place': 'Main St, Suite 4', 'a_number': '4.50'}

            ret = t.hev.lines

            t.assertEqual(
                ret,
                [
                    '  the day  TaskCompleted',
                    '    place=Main St, Suite 4',
                    '    a_number=4.50',
                ],
            )

    def test__day(t) -> None:
        ret = t.hev._day
        t.assertEqual(ret, '2026-09-30')


class HistoryJsonViewTests(TestCase):
    """Unit tests for battodo.present.history.HistoryJsonView."""

    def setUp(t) -> None:
        t.history = Mock(spec=['task_id', 'title', 'entries'])
        t.history.task_id = 'ab12cd'
        t.history.title = 'A task title'
        t.hjv = HistoryJsonView(t.history)

    @patch.object(HistoryJsonView, '_data', new_callable=PropertyMock)
    def test_json(t, data: PropertyMock) -> None:
        data.return_value = {'id': 'ab12cd', 'entries': []}
        ret = t.hjv.json
        t.assertEqual(ret, '{\n  "id": "ab12cd",\n  "entries": []\n}')

    @patch.object(HistoryJsonView, '_entries', new_callable=PropertyMock)
    def test_data(t, entries: PropertyMock) -> None:
        entries.return_value = [Mock(spec=['data'], data={'k': 'v'})]

        with t.subTest('the id, the title and the entries'):
            ret = t.hjv._data
            t.assertEqual(
                ret,
                {
                    'id': 'ab12cd',
                    'title': 'A task title',
                    'entries': [{'k': 'v'}],
                },
            )

        with t.subTest('a title that is not recorded is null'):
            t.history.title = None
            ret = t.hjv._data
            t.assertIsNone(ret['title'])

    @patch(f'{SRC}._HistoryEntryJsonView', autospec=True)
    def test_entries(t, history_entry_json_view: MagicMock) -> None:
        t.history.entries = [sentinel.first, sentinel.second]
        history_entry_json_view.side_effect = [sentinel.shown, sentinel.next]

        ret = t.hjv._entries

        t.assertEqual(ret, [sentinel.shown, sentinel.next])
        history_entry_json_view.assert_has_calls(
            [call(sentinel.first), call(sentinel.second)]
        )


class HistoryEntryJsonViewTests(TestCase):
    """Unit tests for battodo.present.history._HistoryEntryJsonView."""

    def setUp(t) -> None:
        t.entry = Mock(spec=['kind', 'day', 'attrs'])
        t.entry.kind = 'TaskCompleted'
        t.entry.day = date(2026, 9, 30)
        t.entry.attrs = {'a_number': '4.50'}
        t.hejv = _HistoryEntryJsonView(t.entry)

    def test_data(t) -> None:
        ret = t.hejv.data
        t.assertEqual(
            ret,
            {
                'kind': 'TaskCompleted',
                'day': '2026-09-30',
                'attrs': {'a_number': '4.50'},
            },
        )
