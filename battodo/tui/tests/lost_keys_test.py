"""Unit tests for battodo.tui.lost_keys."""

from unittest import TestCase
from unittest.mock import Mock, call

from .. import lost_keys


class LostKeysTests(TestCase):
    """Unit tests for battodo.tui.lost_keys.LostKeys."""

    def setUp(t) -> None:
        t.keys = Mock(spec=lost_keys.FormKeys)
        t.lost = lost_keys.LostKeys(keys=t.keys, clock=lambda: 8.0)

    def test___init__(t) -> None:
        with t.subTest('default parameters'):
            lost = lost_keys.LostKeys(keys=t.keys)

            t.assertIs(lost._clock, lost_keys.monotonic)

    def test_start_write(t) -> None:
        for stays in (True, False):
            with t.subTest(stays=stays):
                t.lost.is_in_write, t.lost.is_any = not stays, True

                t.lost.start_write(stays=stays)

                t.assertIs(t.lost.is_in_write, stays)
                t.assertIs(t.lost.is_any, False)

    def test_start_question(t) -> None:
        t.lost.is_in_write = True

        t.lost.start_question()

        t.assertIs(t.lost.is_in_write, False)

    def test_start_paint(t) -> None:
        with t.subTest('default parameters'):
            for in_write in (True, False):
                with t.subTest(in_write=in_write):
                    t.lost.is_in_write, t.lost._uncovers = in_write, True

                    t.lost.start_paint()

                    t.assertIs(t.lost.is_in_write, in_write)
                    t.assertIs(t.lost._uncovers, False)

        with t.subTest('the rows below the help'):
            t.lost.is_in_write, t.lost._uncovers = True, False

            t.lost.start_paint(uncovers=True)

            t.assertIs(t.lost.is_in_write, False)
            t.assertIs(t.lost._uncovers, True)

    def test_note_unseen(t) -> None:
        noted = [call(5.0)]
        for in_write, uncovers, calls in (
            (True, False, noted),
            (False, True, noted),
            (False, False, []),
        ):
            with t.subTest(in_write=in_write, uncovers=uncovers):
                t.keys.reset_mock()
                t.lost.is_in_write, t.lost._uncovers = in_write, uncovers

                t.lost.note_unseen(5.0)

                t.assertEqual(t.keys.note_missed.mock_calls, calls)

    def test_note_written(t) -> None:
        for in_write, calls in ((True, [call(5.0)]), (False, [])):
            for was_any, counts, is_any in (
                (False, True, True),
                (False, False, False),
                (True, False, True),
            ):
                with t.subTest(in_write=in_write, any=was_any, counts=counts):
                    t.keys.reset_mock()
                    t.lost.is_in_write, t.lost.is_any = in_write, was_any

                    t.lost.note_written(5.0, counts=counts)

                    t.assertEqual(t.keys.note_missed.mock_calls, calls)
                    t.assertIs(t.lost.is_any, is_any)

    def test_start_pause(t) -> None:
        t.lost.start_pause()

        t.assertIs(t.lost.is_any, True)
        t.keys.note_missed.assert_called_once_with(8.0)
