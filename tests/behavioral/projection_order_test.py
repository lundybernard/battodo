"""Behavioral tests for the replay of one journal, in any order."""

from operator import itemgetter
from unittest import TestCase

from tests.journals import replayed
from tests.replays import (
    WRITES,
    alpha_beta_texts,
    recorded,
    write_once,
    written_source,
)


class ShuffledJournalTests(TestCase):
    """Behavioral tests for battodo.projection.Projection.lists.

    The records of one journal, in several orders.
    """

    def setUp(t) -> None:
        source = written_source(t)
        for _, write, inputs in WRITES:
            write_once(source, write, inputs)
        t.events = recorded(source)
        t.files = alpha_beta_texts(source)

    def test_order_of_the_records_has_no_effect(t) -> None:
        middle = len(t.events) // 2
        orders = {
            'the last record first': t.events[::-1],
            'the second half first': [*t.events[middle:], *t.events[:middle]],
            'every other record first': [*t.events[1::2], *t.events[::2]],
            'by stream': sorted(t.events, key=itemgetter('stream_id')),
            'by the random id of the event': sorted(
                t.events, key=itemgetter('event_id')
            ),
        }
        for name, events in orders.items():
            with t.subTest(f'the lists of the journal in order, from: {name}'):
                ret = replayed(events)
                t.assertEqual(ret, t.files)
