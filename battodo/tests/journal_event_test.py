from datetime import UTC, date, datetime
from typing import Any
from unittest import TestCase
from unittest.mock import PropertyMock, patch, sentinel

from ..journal_event import JournalEvent, RefusalError


class JournalEventTests(TestCase):
    """Unit tests for battodo.journal_event.JournalEvent."""

    def setUp(t) -> None:
        t.payload: dict[str, Any] = {}
        t.raw = {
            'seq': 7,
            'type': 'TaskCompleted',
            'occurred_at': '2026-10-02T08:30:00+00:00',
            'payload': t.payload,
        }
        t.je = JournalEvent(t.raw)

    def test_raw(t) -> None:
        ret = t.je.raw
        t.assertIs(ret, t.raw)

    def test_own(t) -> None:
        with t.subTest('an event of the task'):
            ret = t.je.own
            t.assertIs(ret, True)

        with t.subTest('the close of a child in an old journal'):
            t.payload['checklist_item'] = True
            ret = t.je.own
            t.assertIs(ret, False)

    def test__payload(t) -> None:
        ret = t.je._payload
        t.assertIs(ret, t.payload)

    def test_seq(t) -> None:
        ret = t.je.seq
        t.assertEqual(ret, 7)

    def test_kind(t) -> None:
        ret = t.je.kind
        t.assertEqual(ret, 'TaskCompleted')

    @patch.object(JournalEvent, '_raw_day', new_callable=PropertyMock)
    @patch.object(JournalEvent, '_day_key', new_callable=PropertyMock)
    def test_day(t, day_key: PropertyMock, raw_day: PropertyMock) -> None:
        with t.subTest('none where the record holds no day'):
            raw_day.return_value = None
            ret = t.je.day
            t.assertIsNone(ret)

        with t.subTest('the recorded day'):
            raw_day.reset_mock()
            raw_day.return_value = '2026-09-30'

            ret = t.je.day

            t.assertEqual(ret, date(2026, 9, 30))

        for key in ('date', 'completed_on'):
            for value in ('no date', '2026-13-01', '', 20260930, ['a day']):
                with t.subTest('no date', key=key, value=value):
                    day_key.reset_mock()
                    raw_day.reset_mock()
                    day_key.return_value = key
                    raw_day.return_value = value

                    with t.assertRaises(RefusalError) as caught:
                        _ = t.je.day

                    t.assertEqual(
                        str(caught.exception),
                        f'{key} of the journal record 7 in .journal/log.jsonl '
                        'must be an ISO date',
                    )

        # The message is one line, with at most 40 characters of the number.
        numbers = {
            'no number': ({}, 'None'),
            'a text with a line feed': ({'seq': 'a\nseq'}, "'a\\nseq'"),
            'a long text': (
                {'seq': '1234567890' * 5},
                "'123456789012345678901234567890123456789",
            ),
        }
        for name, (number, shown) in numbers.items():
            with t.subTest(name):
                day_key.reset_mock()
                raw_day.reset_mock()
                day_key.return_value = 'date'
                raw_day.return_value = 'no date'
                t.je.raw = number

                with t.assertRaises(RefusalError) as caught:
                    _ = t.je.day

                t.assertEqual(
                    str(caught.exception),
                    f'date of the journal record {shown} in '
                    '.journal/log.jsonl must be an ISO date',
                )

    def test__day_key(t) -> None:
        cases: dict[str, tuple[dict[str, Any], str]] = {
            'the `date` of a record': ({'date': '2026-09-22'}, 'date'),
            'the `completed_on` of an old record': (
                {'completed_on': '2026-09-30'},
                'completed_on',
            ),
            '`date` comes first': (
                {'completed_on': '2026-09-30', 'date': '2026-09-22'},
                'date',
            ),
            'a `date` of None beside the `completed_on` of an old record': (
                {'completed_on': '2026-09-30', 'date': None},
                'completed_on',
            ),
            'an empty `date`': ({'date': ''}, 'date'),
        }
        for name, (payload, expected) in cases.items():
            with t.subTest(name):
                t.raw['payload'] = payload
                ret = t.je._day_key
                t.assertEqual(ret, expected)

    @patch.object(JournalEvent, '_day_key', new_callable=PropertyMock)
    def test__raw_day(t, day_key: PropertyMock) -> None:
        with t.subTest('absent reads as none'):
            day_key.return_value = 'a-key'
            ret = t.je._raw_day
            t.assertIsNone(ret)

        with t.subTest('the value under the key'):
            day_key.reset_mock()
            day_key.return_value = 'a-key'
            t.payload['a-key'] = sentinel.day

            ret = t.je._raw_day

            t.assertIs(ret, sentinel.day)

    def test_occurred_at(t) -> None:
        ret = t.je.occurred_at
        t.assertEqual(ret, datetime(2026, 10, 2, 8, 30, tzinfo=UTC))

    def test_actor(t) -> None:
        for name, metadata, expected in (
            ('the recorded name', {'actor': 'a-writer'}, 'a-writer'),
            ('none where the record names nobody', {}, None),
        ):
            with t.subTest(name):
                t.raw['metadata'] = metadata
                ret = t.je.actor
                t.assertEqual(ret, expected)

    def test_front_end(t) -> None:
        for name, metadata, expected in (
            ('the recorded front end', {'front_end': 'tui'}, 'tui'),
            ('none where the record names nothing', {}, None),
        ):
            with t.subTest(name):
                t.raw['metadata'] = metadata
                ret = t.je.front_end
                t.assertEqual(ret, expected)

    def test__metadata(t) -> None:
        with t.subTest('absent reads as empty'):
            ret = t.je._metadata
            t.assertEqual(ret, {})

        with t.subTest('a damaged part reads as empty'):
            t.raw['metadata'] = 'a text'
            ret = t.je._metadata
            t.assertEqual(ret, {})

        with t.subTest('the recorded part'):
            t.raw['metadata'] = {'actor': 'a-writer'}
            ret = t.je._metadata
            t.assertIs(ret, t.raw['metadata'])

    def test_attrs(t) -> None:
        with t.subTest('absent reads as none'):
            ret = t.je.attrs
            t.assertEqual(ret, {})

        with t.subTest('the attributes in recorded order'):
            t.payload['attrs'] = {'k': 'v', 'a': 'b'}

            ret = t.je.attrs

            in_order = [('k', 'v'), ('a', 'b')]
            t.assertEqual([*ret.items()], in_order)

    def test_reopen(t) -> None:
        cases: dict[str, tuple[dict[str, Any], bool]] = {
            'no delta': ({}, False),
            'a delta without done': ({'delta': {'P': ['1', '2']}}, False),
            'a completion': ({'delta': {'done': [False, True]}}, False),
            'done turns false': ({'delta': {'done': [True, False]}}, True),
        }
        for name, (payload, expected) in cases.items():
            with t.subTest(name):
                t.payload.clear()
                t.payload.update(payload)

                ret = t.je.reopen

                t.assertIs(ret, expected)

    def test_delta(t) -> None:
        with t.subTest('absent reads as none'):
            ret = t.je.delta
            t.assertEqual(ret, {})

        with t.subTest('the recorded changes'):
            t.payload['delta'] = sentinel.delta
            ret = t.je.delta
            t.assertIs(ret, sentinel.delta)

    def test_title(t) -> None:
        snapshot = {'title': 'A first'}
        cases: dict[str, tuple[dict[str, Any], str]] = {
            'the snapshot title': ({}, 'A first'),
            'the title delta applied': (
                {'delta': {'title': ['A first', 'A second']}},
                'A second',
            ),
        }
        for name, (payload, expected) in cases.items():
            with t.subTest(name):
                t.raw['payload'] = {'snapshot': snapshot, **payload}

                ret = t.je.title

                t.assertEqual(ret, expected)

    def test__title_delta(t) -> None:
        with t.subTest('none where the event renames nothing'):
            t.payload['delta'] = {'P': ['1', '2']}
            ret = t.je._title_delta
            t.assertIsNone(ret)

        with t.subTest('the old and the new title'):
            t.payload['delta'] = {'title': ['A first', 'A second']}
            ret = t.je._title_delta
            t.assertEqual(ret, ['A first', 'A second'])

    def test__snapshot_title(t) -> None:
        t.payload['snapshot'] = {'title': 'A first'}
        ret = t.je._snapshot_title
        t.assertEqual(ret, 'A first')

    def test_snapshot(t) -> None:
        t.payload['snapshot'] = sentinel.snapshot
        ret = t.je.snapshot
        t.assertIs(ret, sentinel.snapshot)

    def test_first_description(t) -> None:
        described = {'snapshot': {'description': 'A first\ndescription'}}
        cases: dict[str, tuple[str, dict[str, Any], str | None]] = {
            'the description of an add': (
                'TaskAdded',
                described,
                'A first\ndescription',
            ),
            'None for an add without a description': (
                'TaskAdded',
                {'snapshot': {}},
                None,
            ),
            'None for an add without a snapshot': ('TaskAdded', {}, None),
            'None for an add with a null snapshot': (
                'TaskAdded',
                {'snapshot': None},
                None,
            ),
            'None for an add whose snapshot is a list': (
                'TaskAdded',
                {'snapshot': ['description']},
                None,
            ),
            'None for any other event': ('TaskUpdated', described, None),
        }
        for name, (kind, payload, expected) in cases.items():
            with t.subTest(name):
                t.raw['type'] = kind
                t.raw['payload'] = payload

                ret = t.je.first_description

                t.assertEqual(ret, expected)

    @patch.object(JournalEvent, 'reopen', new_callable=PropertyMock)
    @patch.object(JournalEvent, 'closes', new_callable=PropertyMock)
    def test_transition(t, closes: PropertyMock, reopen: PropertyMock) -> None:
        cases = {
            'a close': (True, False, True),
            'a reopen': (False, True, True),
            'any other event': (False, False, False),
        }
        for name, (closing, reopening, expected) in cases.items():
            with t.subTest(name):
                closes.return_value = closing
                reopen.return_value = reopening

                ret = t.je.transition

                t.assertIs(ret, expected)

    def test_closes(t) -> None:
        reschedule = {'delta': {'DUE': ['a', 'b']}}
        cases: dict[str, tuple[str, dict[str, Any], bool]] = {
            'a completion closes the task': ('TaskCompleted', {}, True),
            'a completion that reschedules leaves it open': (
                'TaskCompleted',
                reschedule,
                False,
            ),
            'a scratch closes it': ('TaskScratched', {}, True),
            'a scratch closes it, whatever its delta': (
                'TaskScratched',
                reschedule,
                True,
            ),
            'any other event leaves it open': ('TaskUpdated', {}, False),
        }
        for name, (kind, payload, expected) in cases.items():
            with t.subTest(name):
                t.raw['type'] = kind
                t.raw['payload'] = payload

                ret = t.je.closes

                t.assertIs(ret, expected)

    def test_nested(t) -> None:
        cases: dict[str, tuple[str, dict[str, Any], bool]] = {
            'a path past its own title': (
                'A subtask',
                {'ancestry': 'A task > A subtask'},
                True,
            ),
            'its own title alone': (
                'A subtask',
                {'ancestry': 'A subtask'},
                False,
            ),
            'a title that holds the separator': (
                'A > B',
                {'ancestry': 'A > B'},
                False,
            ),
            'its own title before a rename': (
                'A first',
                {
                    'ancestry': 'A first',
                    'delta': {'title': ['A first', 'A second']},
                },
                False,
            ),
            'no ancestry recorded': ('A subtask', {}, False),
        }
        for name, (title, payload, expected) in cases.items():
            with t.subTest(name):
                t.raw['payload'] = {'snapshot': {'title': title}, **payload}

                ret = t.je.nested

                t.assertIs(ret, expected)

    def test__ancestry(t) -> None:
        with t.subTest('absent reads as none'):
            ret = t.je._ancestry
            t.assertIsNone(ret)

        with t.subTest('the recorded path'):
            t.payload['ancestry'] = 'A task > A subtask'
            ret = t.je._ancestry
            t.assertEqual(ret, 'A task > A subtask')

    def test_parent_id(t) -> None:
        with t.subTest('none where the record names no parent'):
            ret = t.je.parent_id
            t.assertIsNone(ret)

        with t.subTest('the parent the record names'):
            t.payload['parent'] = 'pt01ab'
            ret = t.je.parent_id
            t.assertEqual(ret, 'pt01ab')

    def test_parent_path(t) -> None:
        t.payload['snapshot'] = {'title': 'A subtask'}
        cases = {
            'the path without the title of the subtask': (
                'A task > A step > A subtask',
                'A task > A step',
            ),
            'a parent with the same title stays in it': (
                'A task > A subtask > A subtask',
                'A task > A subtask',
            ),
        }
        for name, (ancestry, expected) in cases.items():
            with t.subTest(name):
                t.payload['ancestry'] = ancestry
                ret = t.je.parent_path
                t.assertEqual(ret, expected)
