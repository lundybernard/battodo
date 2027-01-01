from datetime import date
from typing import Any
from unittest import TestCase
from unittest.mock import Mock

from ..history_event import HistoryEvent


class HistoryEventTests(TestCase):
    """Unit tests for battodo.tui.history_event.HistoryEvent."""

    def test_of_entry(t) -> None:
        with t.subTest('each value as a text'):
            entry = an_entry(
                kind=5,
                reopen=True,
                changes={'P': (None, 3), 'DUE': ('a day', None)},
                attrs={'note': 4},
            )

            ret = HistoryEvent.of_entry(entry)

            event = HistoryEvent(
                day='2026-10-02',
                kind='5',
                reopen=True,
                closes=False,
                changes={'P': (None, '3'), 'DUE': ('a day', None)},
                attrs={'note': '4'},
                actor=None,
                front_end=None,
            )
            t.assertEqual(ret, event)

        with t.subTest('the writer and the front end'):
            entry = an_entry(actor='a-writer', front_end='tui')
            ret = HistoryEvent.of_entry(entry)
            t.assertEqual((ret.actor, ret.front_end), ('a-writer', 'tui'))

        for label, values in (
            ('the kind', {'kind': NoText()}),
            ('an old value', {'changes': {'P': (NoText(), '3')}}),
            ('a new value', {'changes': {'P': ('3', NoText())}}),
            ('an attribute', {'attrs': {'note': NoText()}}),
        ):
            with t.subTest('a value that has no text', value=label):
                entry = an_entry(**values)

                with t.assertRaises(ValueError) as caught:
                    HistoryEvent.of_entry(entry)

                t.assertEqual(str(caught.exception), 'why')


class NoText:
    """A stand-in for a value that cannot become a text."""

    def __str__(self) -> str:
        raise ValueError('why')


def an_entry(**values: Any) -> Mock:
    """A stand-in for one entry, with `values` in place of its own."""
    own = {
        'kind': 'TaskAdded',
        'day': date(2026, 10, 2),
        'reopen': False,
        'closes': False,
        'changes': {},
        'attrs': {},
        'actor': None,
        'front_end': None,
    }
    return Mock(spec=[*own], **{**own, **values})
