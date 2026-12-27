"""End-to-end tests of the history screen, with no terminal behind it."""

from pathlib import Path
from typing import Any
from unittest import IsolatedAsyncioTestCase

from textual.pilot import Pilot

from battodo.tui.app import TodoApp
from battodo.tui.history_page import EventBlock
from battodo.tui.history_screen import EventScroll
from tests.journals import ENVELOPE, a_record, write_journal
from tests.sources import source_dir, write

from .apps import footer, painted, rendered, shown, styles, todo_app
from .closes import unchanged

SNAPSHOT = {'title': 'A \x1b[b]task', 'done': False, 'fields': {}}
ADD = ('TaskAdded', {'delta': {'P': [None, '3'], 'ID': [None, 'ab12cd']}})
CLOSE = (
    'TaskCompleted',
    {
        'delta': {'done': [False, True], 'DUE': ['2026-10-02', '2026-10-09']},
        'completed_on': '2026-10-03',
    },
)
NOTE = (
    'TaskAnnotated',
    {'attrs': {'note': f'{"word " * 15}\x1b[2Jend', 'cost': '4'}},
)
EVENTS = """\
2026-10-03  Completed, and open again
            Due  2026-10-02 → 2026-10-09
2026-10-02  Note
            word word word word word word word word word word word word word
              word word \ufffd[2Jend
            cost=4
2026-10-02  Added
            Priority  3"""


class HistoryScreenTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.history_screen.HistoryScreen."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        lines = ('- [ ] A task [P:2] [ID:ab12cd]', '- [ ] Another task')
        write(t.source, 'a-list', *lines)

    async def test_open(t) -> None:
        write_events(t.source, ADD, NOTE, CLOSE)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter')
            page = app.screen
            await pilot.press('i')
            # A second key can arrive below the new screen.
            await page.run_action('history')
            await unchanged(pilot)
            keys = await footer(pilot)
            heading = shown(app, '#heading')
            events = event_lines(app)
            banner = app.screen.query_one('#banner').display
            depth = len(app.screen_stack)

        t.assertEqual(heading, 'History: A \ufffd[b]task')
        t.assertEqual('\n'.join(events), EVENTS)
        t.assertEqual((banner, depth), (False, 3))
        t.assertEqual(
            keys,
            [
                'k Up',
                'g First',
                'G Last',
                'r Read again',
                'h Back',
                '? Keys',
                'q Quit',
            ],
        )

    async def test_lines(t) -> None:
        gap = ' ' * 40
        texts = ['One\ntwo', f'Three{gap}four\nfive']
        for label, event, expected in (
            (
                'a detail that wraps',
                ('TaskAnnotated', {'attrs': {'note': f'One{gap}two'}}),
                [
                    '2026-10-02  Note',
                    '            One',
                    '              two',
                ],
            ),
            (
                'a detail with too little room for its last word',
                ('TaskAnnotated', {'attrs': {'note': f'{"word" * 6} end'}}),
                [
                    '2026-10-02  Note',
                    f'            {"word" * 6}',
                    '              end',
                ],
            ),
            (
                'a headline that wraps',
                (f'Task{gap}Added', {}),
                ["2026-10-02  Unknown event 'Task", "  Added'"],
            ),
            (
                'two texts on several lines',
                ('TaskUpdated', {'delta': {'description': texts}}),
                [
                    '2026-10-02  Changed',
                    '            Description  One',
                    '              two',
                    '              →',
                    '              Three',
                    '              four',
                    '              five',
                ],
            ),
        ):
            with t.subTest(label):
                write_events(t.source, event)
                app = todo_app(t, t.source)

                async with app.run_test(size=(40, 24)) as pilot:
                    await open_history(pilot)
                    ret = event_lines(app)

                t.assertEqual(ret, expected)

    async def test_narrow_screen(t) -> None:
        write_events(t.source, ADD)

        with t.subTest('two cells for the text, behind the indent'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(8, 8)) as pilot:
                await open_history(pilot)
                headline = app.screen.query('#events > *').first()
                ret = '|'.join(line.rstrip() for line in rendered(headline))

            t.assertEqual(ret, '20|  26|  -1|  0-|  02||  Ad|  de|  d')

        with t.subTest('one cell for the line'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(5, 8)) as pilot:
                await open_history(pilot)
                headline = app.screen.query('#events > *').first()
                width = headline.size.width
                words = ''.join(rendered(headline)).split()

            # The height of the headline has room for its last letter.
            t.assertEqual((width, words), (1, ['2026-10-02', 'Added']))

    async def test_styles(t) -> None:
        write_events(t.source, ADD)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await open_history(pilot)
            ret = [
                (line.strip(), *styles(part, 0))
                for part in app.screen.query('#events > *')
                for line in rendered(part)
            ]

        t.assertEqual(
            ret,
            [
                ('2026-10-02  Added', 'dim', 'bold'),
                ('Priority  3', 'dim', ''),
            ],
        )

    async def test_writer(t) -> None:
        add = ENVELOPE | a_record('TaskAdded', 'ab12cd', snapshot=SNAPSHOT)
        metadata = {'actor': 'a-writer', 'front_end': 'tui'}
        write_journal(t.source, [add | {'metadata': metadata}])
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await open_history(pilot)
            (headline,) = app.screen.query('#events > *')
            ret = (event_lines(app), styles(headline, 0))

        line = '2026-10-02  Added · a-writer, tui'
        t.assertEqual(ret, ([line], ['dim', 'bold', 'dim']))

    async def test_writer_markup(t) -> None:
        write_events(t.source, ADD)
        app = todo_app(t, t.source)
        block = EventBlock('2026-10-02', 'Added', (), ' · a[b]')

        async with app.run_test(size=(80, 24)) as pilot:
            await open_history(pilot)
            app.screen.query_one(EventScroll).show((block,), '')
            await pilot.pause()
            ret = event_lines(app)

        # No record can hold such a name, so no journal shows this line.
        t.assertEqual(ret, ['2026-10-02  Added · a[b]'])

    async def test_scroll(t) -> None:
        write_events(t.source, *[NOTE] * 5)
        app = todo_app(t, t.source)
        ret = {}

        async with app.run_test(size=(80, 12)) as pilot:
            await open_history(pilot)
            for key in ('j', 'down', 'k', 'up', 'G', 'g'):
                await pilot.press(key)
                await pilot.pause()
                ret[key] = scroll(app)

        end = ret.pop('G')
        t.assertGreater(end, 2)
        t.assertEqual(ret, {'j': 1, 'down': 2, 'k': 1, 'up': 0, 'g': 0})

    async def test_back(t) -> None:
        write_events(t.source, ADD)
        for key in ('h', 'escape'):
            with t.subTest(key):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await open_history(pilot)
                    await pilot.press(key)
                    heading, *_ = shown(app, '#task').splitlines()

                t.assertEqual(heading, 'A task')

    async def test_read_again(t) -> None:
        notes = [NOTE] * 5
        write_events(t.source, *notes)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 12)) as pilot:
            await open_history(pilot)
            before = app.screen.query('#events > *').first()
            await pilot.press('j', 'j', 'r')
            await unchanged(pilot)
            after = app.screen.query('#events > *').first()
            place = scroll(app)
            write_events(t.source, *notes, CLOSE)
            await pilot.press('r')
            await pilot.pause()
            changed, *_ = shown(app, '#events').splitlines()

        # Where nothing changed, the widgets stay, and so does the place.
        t.assertIs(after, before)
        t.assertEqual(place, 2)
        t.assertEqual(changed, '2026-10-03  Completed, and open again')

    async def test_notice(t) -> None:
        write_events(t.source, ADD)
        app = todo_app(t, t.source)
        app._session._messages = ('A message of a write',)

        async with app.run_test(size=(80, 24)) as pilot:
            await open_history(pilot)
            ret = shown(app, '#banner')

        t.assertEqual(ret, 'A message of a write')

    async def test_no_event(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await open_history(pilot)
            ret = (shown(app, '#heading'), shown(app, '#events'))

        note = 'The journal holds no history of this task.'
        t.assertEqual(ret, ('History', note))

    async def test_no_id(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('G', 'enter', 'i')
            await unchanged(pilot)
            banner = shown(app, '#banner')
            depth = len(app.screen_stack)

        hint = 'This task has no id, so the journal holds no history of it.'
        t.assertEqual((banner, depth), (hint, 2))

    async def test_refused(t) -> None:
        write_events(t.source, ADD)
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await open_history(pilot)
            write_events(t.source, ('TaskUpdated', {'delta': {'P': 'ab'}}))
            await pilot.press('r')
            await unchanged(pilot)
            banner = shown(app, '#banner')
            ret = (shown(app, '#heading'), shown(app, '#events'))
            code = app.return_code

        refusal = "the change of 'P' is not a list of two values"
        t.assertEqual(banner, refusal)
        t.assertEqual(ret, ('History', ''))
        t.assertIsNone(code)


async def open_history(pilot: Pilot[None]) -> None:
    """Open the history of the first task."""
    await pilot.press('j', 'enter', 'i')
    await pilot.pause()


def write_events(source: Path, *events: tuple[str, dict[str, Any]]) -> None:
    """The journal of a source: `events` of the task `ab12cd`.

    No record names its writer.
    """
    records = [
        ENVELOPE
        | a_record(kind, 'ab12cd', snapshot=SNAPSHOT, **payload)
        | {'seq': seq, 'stream_seq': seq, 'event_id': f'event-{seq}'}
        | {'metadata': {}}
        for seq, (kind, payload) in enumerate(events, 1)
    ]
    write_journal(source, records)


def event_lines(app: TodoApp) -> list[str]:
    """Each line of the events that stands on the screen, with its indent."""
    lines = painted(app, '#events').splitlines()
    return [line[1:].rstrip() for line in lines if line.strip()]


def scroll(app: TodoApp) -> int:
    """The first line of the events that stands on the screen."""
    return round(app.screen.query_one('#events').scroll_offset.y)
