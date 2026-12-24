"""Behavioral tests for the views of a history, against a real journal."""

from json import dumps
from typing import Any
from unittest import TestCase

from battodo.present import HistoryJsonView, HistoryView
from tests.histories import history_of, history_source


class HistoryViewTests(TestCase):
    """Behavioral tests for battodo.present.HistoryView.text."""

    def setUp(t) -> None:
        t.dir = history_source(t)

    def test_stream_with_no_entries_is_its_header(t) -> None:
        ret = HistoryView(history_of(t.dir, 'ao01ab')).text
        t.assertEqual(ret, 'An added one of three [ID:ao01ab]')

    def test_history_with_no_title_is_headed_by_its_id(t) -> None:
        ret = HistoryView(history_of(t.dir, 'no01ab')).text
        t.assertEqual(ret, '[ID:no01ab]')


class HistoryJsonViewTests(TestCase):
    """Behavioral tests for battodo.present.HistoryJsonView.json."""

    def setUp(t) -> None:
        t.dir = history_source(t)

    def test_absent_title_is_null(t) -> None:
        expected: dict[str, Any] = {
            'id': 'no01ab',
            'title': None,
            'entries': [],
        }

        ret = HistoryJsonView(history_of(t.dir, 'no01ab')).json

        t.assertEqual(ret, dumps(expected, indent=2))
