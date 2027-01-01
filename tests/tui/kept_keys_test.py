"""End-to-end tests for the keys that a form does after its write.

A test holds the lock of the source, so a real write waits for it.
"""

from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.events import Key

from battodo.lock import SourceLock
from battodo.tui.key_table import COMMANDS
from tests.pinned_keys import PINNED, pin_keys

from .apps import table_app, todo_app
from .closes import key_at, unchanged, written
from .command_line_test import state
from .kept_fields import (
    GAP,
    WAITS,
    WRITE,
    begin_write,
    kept,
    like,
    names_of,
    open_form,
    send,
    stand,
    timed,
)
from .save_command_test import three_steps


class KeptKeysTests(IsolatedAsyncioTestCase):
    """End-to-end tests for keys during the write of `:w`."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = three_steps(t)
        t.start = 0.0

    async def test_like_no_write(t) -> None:
        for label, keys, place in (
            ('a move', 'jj', (2, False, 'A taskx')),
            ('an edit', 'iz', (0, True, 'A taskxz')),
            ('a key that acts between letters', 'i<b', (0, True, 'A taskb')),
            ('a field behind a field', 'iz\tx', (1, True, 'A taskxz')),
            ('an edit and its undo', 'iz~u', (0, False, 'A taskx')),
            ('a line of a description', 'Gia\nb', (6, True, 'A taskx')),
            ('a question mark in a field', 'i?', (0, True, 'A taskx?')),
            ('the start of a command', 'j:q', (1, False, 'A taskx')),
            ('a command that refuses', 'iz~:q\n', (0, False, 'A taskxz')),
        ):
            with t.subTest(label):
                ret, expected = await like(t, names_of(keys))

                t.assertEqual(ret, expected)
                t.assertEqual(ret.place, place)

    async def test_row(t) -> None:
        # The row names the wait while a key waits, and not before.
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await open_form(t, pilot)
            with SourceLock(t.source):
                await begin_write(t, pilot)
                before = state(app).message
                await send(pilot, key_at(t.start + 1, 'j'))
                await pilot.pause()
                during = state(app).message
            await unchanged(pilot)
            after = state(app).message

        t.assertNotEqual(before, WAITS)
        t.assertEqual(during, WAITS)
        t.assertNotEqual(after, WAITS)

    async def test_other_keys(t) -> None:
        # The form reads the key table at the turn of each key.
        pin_keys(t, {**PINNED, 'undo': ('n',), 'leave_unchanged': ('b',)})
        row = replace(COMMANDS['save_and_leave'], names=('z',))
        t.enterContext(patch.dict(COMMANDS, save_and_leave=row))
        for keys, place in (
            ('n', (0, False, 'A task')),
            ('u', (0, False, 'A taskx')),
            ('b', (-1, False, '')),
            ('q', (0, False, 'A taskx')),
            (':z\n', (-1, False, '')),
            (':x\n', (0, False, 'A taskx')),
        ):
            with t.subTest(keys):
                t.source = three_steps(t)
                app = table_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await open_form(t, pilot)
                    with SourceLock(t.source):
                        await begin_write(t, pilot)
                        await send(pilot, *timed(t.start + 1, names_of(keys)))
                    await unchanged(pilot)
                    ret = stand(app, t.source, t.start)

                t.assertEqual(ret.place, place)
                t.assertEqual(ret.records, 1)

    async def test_live_keys(t) -> None:
        # The last keys come at the end of the write, or right after it.
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await open_form(t, pilot)
            *first, last = timed(t.start + 1, names_of('ia<bcdefgh'))
            with SourceLock(t.source):
                await begin_write(t, pilot)
                await send(pilot, *first[:4])
            for key in (*first[4:], last):
                app.post_message(key)
            await unchanged(pilot)
            ret = stand(app, t.source, t.start)

        t.assertEqual(ret.place, (0, True, 'A taskxbcdefgh'))

    async def test_letter_at_end(t) -> None:
        # The letter comes to the first line as a write ends. The kept keys
        # then go to another line and start its edit.
        for label, keys, title, records in (
            ('the first write', 'ji', 'A taskx', 1),
            ('a second write', 'iz~:w\nji', 'A taskxz', 2),
        ):
            with t.subTest('the field gets the letter', at=label):
                t.source = three_steps(t)
                app: Any = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await open_form(t, pilot)
                    *names, last = timed(t.start + 1, names_of(f'{keys}2'))
                    type_at_end(app, t.source, records, last)
                    with SourceLock(t.source):
                        await begin_write(t, pilot)
                        await send(pilot, *names)
                    await unchanged(pilot)
                    ret = stand(app, t.source, t.start)

                t.assertEqual(ret.place, (1, True, title))
                t.assertEqual((ret.texts[1], ret.records), ('2', records))

    async def test_second_write(t) -> None:
        for label, keys, place, records in (
            ('a new change', 'iz~:w\nji2', (1, True, 'A taskxz'), 2),
            ('no new change', ':w\nji2', (1, True, 'A taskx'), 1),
            ('a third write', 'iz~:w\niy~:w\nj', (1, False, 'A taskxzy'), 3),
        ):
            with t.subTest(label):
                ret, expected = await like(t, names_of(keys))

                t.assertEqual(ret, expected)
                t.assertEqual((ret.place, ret.records), (place, records))

    async def test_quit(t) -> None:
        for label, keys, records in (
            ('alone', 'Q', 1),
            ('behind a move', 'jQ', 1),
            ('behind a saved change', 'iz~:w\nQ', 2),
            ('a command', ':q\n', 1),
            ('a command that drops the change', 'iz~:q!\n', 1),
        ):
            with t.subTest(label):
                t.source = three_steps(t)

                ret = await kept(t, *names_of(keys))

                t.assertEqual((ret.state.code, ret.records), (0, records))

    async def test_help(t) -> None:
        for label, keys, place in (
            ('the help stays open', '?', (0, False, 'A taskx')),
            ('its keys scroll', '?jj', (0, False, 'A taskx')),
            ('a command', 'j:h\n', (1, False, 'A taskx')),
        ):
            with t.subTest(label):
                ret, expected = await like(t, names_of(keys))

                t.assertEqual(ret, expected)
                t.assertEqual(ret.place, place)

    async def test_held_key(t) -> None:
        # The first repeat comes late, and the later ones come fast.
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await open_form(t, pilot)
            with SourceLock(t.source):
                await begin_write(t, pilot)
                times = (1, 1.625, 1.65625, 1.6875)
                await send(pilot, *(key_at(t.start + n, 'j') for n in times))
            await unchanged(pilot)
            ret = stand(app, t.source, t.start)

        t.assertEqual(ret.place, (4, False, 'A taskx'))

    async def test_no_key(t) -> None:
        # Nothing of a write without a key stays for the next one.
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await open_form(t, pilot)
            await send(pilot, *timed(t.start, WRITE))
            await unchanged(pilot)
            start = t.start + 1
            for n, key in enumerate(('j', 'i', '2')):
                await send(pilot, key_at(start + GAP * n, key))
                await unchanged(pilot)
            ret = (stand(app, t.source, t.start).place, written(t.source))

        t.assertEqual(ret[0], (1, True, 'A taskx'))
        t.assertEqual(len(ret[1]), 1)


def type_at_end(app: Any, source: Path, records: int, key: Key) -> None:
    """Type `key` right before the program shows the end of a write.

    It is the write after which the journal holds `records` records.
    """
    show_after = app._show_after

    def type_then_show(outcome: object) -> None:
        if len(written(source)) == records:
            app.post_message(key)
        show_after(outcome)

    app._show_after = type_then_show
