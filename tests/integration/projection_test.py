"""Contract tests for the replay: events in, the text of each list out.

A source here starts from import records that `an_import` builds by hand.
"""

from unittest import TestCase

from tests.journals import replayed
from tests.replays import (
    WRITES,
    alpha_beta_texts,
    recorded,
    write_once,
    written_source,
)


class WrittenListsTests(TestCase):
    """Integration tests for battodo.projection.Projection.lists.

    Each list file, as `battodo.lib` writes it, is the expected text.
    """

    def setUp(t) -> None:
        t.source = written_source(t)

    def test_lists(t) -> None:
        for name, write, inputs in WRITES:
            with t.subTest(f'the replay gives the files after: {name}'):
                write_once(t.source, write, inputs)

                ret = replayed(recorded(t.source))

                t.assertEqual(ret, alpha_beta_texts(t.source))
