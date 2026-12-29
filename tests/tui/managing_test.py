"""End-to-end tests of the form that closes a task or keeps it open."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.pilot import Pilot

from battodo.lib import get_history
from battodo.tui.app import TodoApp
from battodo.tui.form_field import FormRow
from battodo.tui.form_table import OUTCOMES, End
from battodo.tui.forms import FormScreen
from tests.environment import NOW
from tests.sources import source_dir, write

from .apps import painted, shown, todo_app
from .closes import unchanged, written
from .form_fields import forms, labels, no_burst, send, typed

SESSION = 'battodo.tui.session'
TASK = '- [ ] A task [ID:ab12cd] [DUE:2026-08-01]'
TODAY = '2026-08-05'
# The day of any other record is that of the clock.
CLOSES = ('TaskCompleted', 'TaskScratched')
LINES = ['Outcome', 'Date', 'Note', 'Details', 'Due', 'Repeat']
START = ['done', TODAY, '', '', '2026-08-01', '']
NO_CHANGE = 'nothing is changed: change a field, or press escape to go back'


class ManagingFormTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.managing_page.ManagingPage in a form."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK)
        no_burst(t)
        # A second save counts at once.
        t.enterContext(patch('battodo.tui.keys.REPEAT', 0.0))

    async def test_lines(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await open_form(pilot)
            ret = (labels(app), typed(app))
            first = painted(app, 'FormRow').rstrip()

        t.assertEqual(ret, (LINES, START))
        t.assertEqual(
            first, 'Outcome      (x) done  ( ) scratched  ( ) stays open'
        )

    async def test_records(t) -> None:
        details = {'cost': '4.50', 'order': '12'}
        for label, texts, kind, day, attrs in (
            ('an unchanged form', {}, 'TaskCompleted', TODAY, {}),
            (
                'done, with a day, a note and details',
                {
                    'date': '2026-08-02',
                    'note': 'Sent',
                    'attrs': 'cost=4.50, order=12',
                },
                *('TaskCompleted', '2026-08-02'),
                {**details, 'note': 'Sent'},
            ),
            (
                'white space is no note and no details',
                {'note': '  ', 'attrs': ' '},
                *('TaskCompleted', TODAY, {}),
            ),
            (
                'scratched',
                {'outcome': 'scratched', 'note': 'Too late'},
                *('TaskScratched', TODAY, {'note': 'Too late'}),
            ),
            (
                'open, with another date and a note',
                {'outcome': 'open', 'due': '2026-08-20', 'note': 'Later'},
                *('TaskUpdated', '', {'note': 'Later'}),
            ),
            (
                'open, with a note alone',
                {'outcome': 'open', 'note': 'Called'},
                *('TaskAnnotated', '', {'note': 'Called'}),
            ),
            (
                'open, with details alone',
                {'outcome': 'open', 'attrs': 'cost=4.50, order=12'},
                *('TaskAnnotated', '', details),
            ),
        ):
            with t.subTest(label):
                t.source = source_dir(t)
                write(t.source, 'a-list', TASK)
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await open_form(pilot)
                    await put(pilot, **texts)
                    await send(pilot)
                    count = forms(app)
                    entries = recorded(app)

                t.assertEqual(entries, [(kind, day, attrs)])
                t.assertEqual(
                    written(t.source), [(kind, 'task/ab12cd', 'agent', 'tui')]
                )
                t.assertEqual(count, 0)

    async def test_row(t) -> None:
        # One row of the table adds an outcome.
        more = {'dropped': End('dropped', scratch=True)}
        t.enterContext(patch.dict(OUTCOMES, more))
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await open_form(pilot)
            await pilot.press(*('right',) * 3)
            line = painted(app, 'FormRow').splitlines()[0].rstrip()
            await send(pilot)
            entries = recorded(app)

        t.assertEqual(
            line,
            'Outcome      ( ) done  ( ) scratched  ( ) stays open  (x) dropped',
        )
        t.assertEqual(entries, [('TaskScratched', TODAY, {})])

    async def test_next_day(t) -> None:
        app = todo_app(t, t.source)
        clock = patch(f'{SESSION}.current_time', autospec=True)

        async with app.run_test(size=(200, 24)) as pilot:
            await open_form(pilot)
            # The day changes while the form is open.
            with clock as current_time:
                current_time.return_value = NOW.replace(day=6)
                await send(pilot)
                banner = shown(app, '#banner').strip()
            entries = recorded(app)

        t.assertEqual(banner, f"'A task' is completed for {TODAY}")
        t.assertEqual(entries, [('TaskCompleted', TODAY, {})])

    async def test_refusals(t) -> None:
        only_open = ' changes only a task that stays open'
        for label, texts, marked, hint in (
            ('a due date', {'due': '2026-08-20'}, 'Due', f'Due{only_open}'),
            ('a repeat', {'repeat': '7d'}, 'Repeat', f'Repeat{only_open}'),
            (
                'a day of a task that stays open',
                {'outcome': 'open', 'note': 'a', 'date': '2026-08-02'},
                *(
                    'Date',
                    'Date is the day of a close, and the task stays open',
                ),
            ),
            (
                'no change',
                {'outcome': 'open', 'note': ' '},
                *('', NO_CHANGE),
            ),
            # The library refuses these.
            ('no day', {'date': ''}, 'Date', ''),
            ('no real day', {'date': 'yesterday'}, 'Date', ''),
            ('a control character', {'note': 'a\x07'}, 'Note', ''),
            (
                'the same in a note alone',
                *({'outcome': 'open', 'note': 'a\x07'}, 'Note', ''),
            ),
            ('details without a key', {'attrs': 'a cost'}, 'Details', ''),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await open_form(pilot)
                    await put(pilot, **texts)
                    before = typed(app)
                    await send(pilot)
                    await unchanged(pilot)
                    marks = [each for each in labels(app) if '!' in each]
                    message = shown(app, '#message').strip()
                    after = typed(app)

                t.assertEqual(marks, [f'{marked} !'] if marked else [])
                t.assertEqual(message, hint)
                t.assertEqual(after, before)
                t.assertEqual(written(t.source), [])

    async def test_another_writer(t) -> None:
        again = 'Press ctrl+s again to save this form'
        differs = (
            "'A chore' is not closed: another writer changed it: title "
            "'A task' is now 'A chore'; due '2026-08-01' is now '2026-08-09'; "
            "repeat none is now '7d'; subtasks '0 open' is now '1 open'. "
            f'{again}'
        )
        other = (
            "'A task' is not closed: another writer changed it, but not its "
            'title, list, due date, repeat or count of open subtasks. '
            f'{again}'
        )
        chore = '- [ ] A chore [ID:ab12cd] [DUE:2026-08-09] [REPEAT:7d]'
        for label, lines, message in (
            ('values', (chore, '  - [ ] One [ID:st01ab]'), differs),
            ('another field', (f'{TASK} [TAGS:home]',), other),
        ):
            with t.subTest(label):
                t.source = source_dir(t)
                write(t.source, 'a-list', TASK)
                app = todo_app(t, t.source)

                async with app.run_test(size=(200, 24)) as pilot:
                    await open_form(pilot)
                    await put(pilot, note='Sent')
                    write(t.source, 'a-list', *lines)
                    await send(pilot)
                    await unchanged(pilot)
                    banner = ' '.join(shown(app, '#banner').split())
                    first = written(t.source)
                    await send(pilot)
                    entries = recorded(app)

                t.assertEqual(banner, message)
                t.assertEqual(first, [])
                t.assertEqual(
                    entries, [('TaskCompleted', TODAY, {'note': 'Sent'})]
                )

        with t.subTest('a task that another writer closed'):
            t.source = source_dir(t)
            write(t.source, 'a-list', TASK)
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await open_form(pilot)
                await put(pilot, note='Sent')
                write(t.source, 'a-list', TASK.replace('[ ]', '[x]'))
                ret = []
                for _ in range(2):
                    await send(pilot)
                    await unchanged(pilot)
                    ret.append((forms(app), note(app), written(t.source)))

            t.assertEqual(ret, [(1, ['Sent'], [])] * 2)

    async def test_failure(t) -> None:
        for texts, call, message in (
            (
                {'note': 'Sent'},
                'complete_item',
                (
                    "'A task' can be closed or not: why; look at the task "
                    'before you repeat the change'
                ),
            ),
            (
                {'outcome': 'open', 'due': '2026-08-20', 'note': 'Sent'},
                'update_item',
                (
                    "'A task' can be changed or not: why; look at the task "
                    'before you send the form again'
                ),
            ),
            (
                {'outcome': 'open', 'note': 'Sent'},
                'annotate_item',
                (
                    "the note on 'A task' can be in the journal or not: why; "
                    'look at the task before you send the form again'
                ),
            ),
        ):
            with t.subTest(call):
                app = todo_app(t, t.source)
                failing = patch(f'{SESSION}.{call}', autospec=True)

                async with app.run_test(size=(200, 24)) as pilot:
                    await open_form(pilot)
                    await put(pilot, **texts)
                    with failing as write_call:
                        write_call.side_effect = OSError('why')
                        await send(pilot)
                    await unchanged(pilot)
                    banner = ' '.join(shown(app, '#banner').split())
                    ret = (forms(app), note(app))

                t.assertEqual(banner, message)
                t.assertEqual(ret, (1, ['Sent']))


async def open_form(pilot: Pilot[None]) -> None:
    """Show the form that closes the first task."""
    await pilot.press('j', 'enter', 'd')
    await pilot.pause()
    assert isinstance(pilot.app.screen, FormScreen)


async def put(pilot: Pilot[None], **texts: str) -> None:
    """Put each of `texts` in the line of the form that it names."""
    for row in pilot.app.screen.query(FormRow):
        row.fill(texts.get(row.field.name, row.text))
    await pilot.pause()


def note(app: TodoApp) -> list[str]:
    """The text of the line of the note."""
    rows = app.screen.query(FormRow)
    return [row.text for row in rows if row.field.name == 'note']


def recorded(app: TodoApp) -> list[tuple[str, str, dict[str, str]]]:
    """The kind, the day of a close and the attributes of each event."""
    if not written(app._session.source_dir):
        return []
    history = get_history(
        app._session._conf, NOW, selector='ab12cd', exact_id=True
    )
    return [
        (
            each.kind,
            each.day.isoformat() if each.kind in CLOSES else '',
            each.attrs,
        )
        for each in history.every_entry
    ]
