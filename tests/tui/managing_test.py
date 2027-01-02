"""End-to-end tests of the form that closes a task or keeps it open."""

from typing import Any
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.pilot import Pilot

from battodo.lib import get_history
from battodo.tui.app import TodoApp
from battodo.tui.form_table import OUTCOMES, End
from battodo.tui.forms import FormScreen
from tests.environment import NOW
from tests.sources import file_texts, source_dir, write

from .apps import painted, shown, todo_app
from .closes import unchanged, written
from .form_fields import (
    form_rows,
    forms,
    labels,
    manage,
    no_burst,
    send,
    typed,
)
from .tick_test import events

SESSION = 'battodo.tui.session'
TASK = '- [ ] A task [ID:ab12cd] [DUE:2026-08-01]'
TODAY = '2026-08-05'
LINES = ['State', 'Date', 'Note', 'Details', 'Due', 'Repeat']
START = ['done', TODAY, '', '', '2026-08-01', '']
NO_CHANGE = 'no change to save: change a field, or press escape to go back'
DAY_ALONE = (
    'Date alone is no change: change another field, or press escape to go back'
)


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
            first, 'State        ( ) Open  (x) Complete  ( ) scratched'
        )

    async def test_update(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(200, 24)) as pilot:
            await open_form(pilot)
            await put(
                pilot,
                outcome='open',
                date='2026-08-02',
                attrs='status=shipped',
                due='2026-08-20',
            )
            await send(pilot)
            banner = shown(app, '#banner').strip()
        ret: Any = events(t.source)

        t.assertEqual(
            [
                (
                    each['type'],
                    each['payload'].get('date'),
                    each['payload'].get('attrs'),
                    each['payload'].get('delta'),
                )
                for each in ret
            ],
            [
                (
                    'TaskUpdated',
                    '2026-08-02',
                    {'status': 'shipped'},
                    {'DUE': ['2026-08-01', '2026-08-20']},
                )
            ],
        )
        line = '\n- [ ] A task [ID:ab12cd] [DUE:2026-08-20]\n'
        t.assertIn(line, file_texts(t.source)['a-list.md'])
        t.assertEqual(
            banner,
            "'A task' is changed: due '2026-08-20', and details are added, "
            'recorded for 2026-08-02',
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
                *('TaskUpdated', TODAY, {'note': 'Later'}),
            ),
            (
                'open, with a note alone',
                {'outcome': 'open', 'note': 'Called'},
                *('TaskAnnotated', TODAY, {'note': 'Called'}),
            ),
            (
                'open, with a day and a note alone',
                {'outcome': 'open', 'note': 'Called', 'date': '2026-08-02'},
                *('TaskAnnotated', '2026-08-02', {'note': 'Called'}),
            ),
            (
                'open, with details alone',
                {'outcome': 'open', 'attrs': 'cost=4.50, order=12'},
                *('TaskUpdated', TODAY, details),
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
            'State        ( ) Open  ( ) Complete  ( ) scratched  (x) dropped',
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
                'a day alone of a task that stays open',
                {'outcome': 'open', 'note': ' ', 'date': '2026-08-02'},
                *('', DAY_ALONE),
            ),
            (
                'no change',
                {'outcome': 'open', 'note': ' '},
                *('', NO_CHANGE),
            ),
            # The library refuses these.
            ('no day', {'date': ''}, 'Date', ''),
            ('no real day', {'date': 'yesterday'}, 'Date', ''),
            (
                'no day for details',
                {'outcome': 'open', 'attrs': 'a=1', 'date': ''},
                *('Date', ''),
            ),
            (
                'no real day for a note',
                {'outcome': 'open', 'note': 'a', 'date': 'yesterday'},
                *('Date', ''),
            ),
            ('a control character', {'note': 'a\x07'}, 'Note', ''),
            (
                'the same in a note alone',
                *({'outcome': 'open', 'note': 'a\x07'}, 'Note', ''),
            ),
            ('details without a key', {'attrs': 'a cost'}, 'Details', ''),
            (
                'details without an attribute, of a task that stays open',
                *({'outcome': 'open', 'attrs': ','}, 'Details', ''),
            ),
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


class ManagingLeaveTests(IsolatedAsyncioTestCase):
    """End-to-end tests for a leave of the form before its save."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, '  - [ ] A step [ID:cd34ef]')
        t.before = file_texts(t.source)
        no_burst(t)
        # A second `escape` counts at once.
        t.enterContext(patch('battodo.tui.keys.REPEAT', 0.0))

    async def test_escape(t) -> None:
        for label, keys in (
            ('d on a task', ('j', 'l', 'd')),
            ('x on a task', ('j', 'l', 'x')),
            ('d on a line', ('j', 'd')),
            ('space on a line', ('j', 'space')),
            ('space on a subtask', ('j', 'l', 'space')),
            ('D on a subtask', ('j', 'l', 'D')),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await manage(t, pilot, *keys)
                    ret = await lines(pilot, 'escape', 'escape')

                t.assertEqual(
                    ret,
                    [
                        (
                            1,
                            (
                                'The close is not saved. ctrl+s saves it, '
                                'escape again goes back.'
                            ),
                        ),
                        (0, 'The close is not saved.'),
                    ],
                )
                t.assertEqual(file_texts(t.source), t.before)

    async def test_q(t) -> None:
        refusal = 'The close is not saved. ctrl+s saves it, escape goes back.'
        question = (
            'The close is not saved. ctrl+s saves it, escape again goes back.'
        )
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await manage(t, pilot, 'j', 'd')
            ret = await lines(pilot, 'q', 'q', 'escape')

        t.assertEqual(ret, [(1, refusal), (1, refusal), (1, question)])
        t.assertEqual(file_texts(t.source), t.before)

    async def test_command(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await manage(t, pilot, 'j', 'd')
            await pilot.press(':', 'q')
            ret = await lines(pilot, 'enter')

        t.assertEqual(
            ret, [(1, 'A change is not saved. :q! quits without it.')]
        )
        t.assertIsNone(app.return_code)
        t.assertEqual(file_texts(t.source), t.before)

    async def test_unknown_result(t) -> None:
        # No line says that the save is done or not, or names a key that saves.
        known = 'A save has no known result. Look at the task.'
        leaves = (1, f'{known} escape again drops the form.')
        quits = (1, f'{known} :q! quits.')
        for call, texts in (
            ('complete_item', {}),
            ('update_item', {'outcome': 'open', 'due': '2026-08-20'}),
            ('annotate_item', {'outcome': 'open', 'note': 'A note'}),
        ):
            with t.subTest(call):
                app = todo_app(t, t.source)
                failing = patch(f'{SESSION}.{call}', autospec=True)

                async with app.run_test(size=(80, 24)) as pilot:
                    await manage(t, pilot, 'j', 'd')
                    await put(pilot, **texts)
                    with failing as write_call:
                        write_call.side_effect = OSError('why')
                        await send(pilot)
                    await unchanged(pilot)
                    refused, *_, command = await lines(
                        pilot, 'q', *':q', 'enter'
                    )
                    ret = await lines(
                        pilot, 'ctrl+q', 'escape', 'ctrl+c', 'escape', 'escape'
                    )

                t.assertEqual(refused, (1, f'{known} escape goes back.'))
                t.assertEqual(command, quits)
                t.assertEqual(ret, [quits, leaves, quits, leaves, (0, '')])
                t.assertIsNone(app.return_code)

    async def test_other_line(t) -> None:
        refusal = 'A change is not saved. ctrl+s saves it, escape goes back.'
        for texts in ({'note': 'A note'}, {'date': '2026-08-01'}):
            with t.subTest(texts=texts):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await manage(t, pilot, 'j', 'd')
                    await put(pilot, **texts)
                    ret = await lines(pilot, 'q', 'escape', 'escape')

                t.assertEqual(
                    ret,
                    [
                        (1, refusal),
                        (1, 'press escape again to drop what you typed'),
                        (0, ''),
                    ],
                )
                t.assertEqual(file_texts(t.source), t.before)

    async def test_stays_open(t) -> None:
        for keys in (('escape',), ('q',), (':', 'x', 'enter')):
            with t.subTest(keys=keys):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await manage(t, pilot, 'j', 'd')
                    await pilot.press('left')
                    *_, last = await lines(pilot, *keys)

                t.assertEqual(last, (0, ''))
                t.assertEqual(file_texts(t.source), t.before)

        with t.subTest('a typed note'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await manage(t, pilot, 'j', 'd')
                await pilot.press('left')
                await put(pilot, note='A note')
                ret = await lines(pilot, 'escape', 'escape')

            t.assertEqual(
                ret,
                [(1, 'press escape again to drop what you typed'), (0, '')],
            )
            t.assertEqual(file_texts(t.source), t.before)


async def lines(pilot: Pilot[None], *keys: str) -> list[tuple[int, str]]:
    """The count of the forms and the message row after each of `keys`."""
    app: Any = pilot.app
    ret = []
    for key in keys:
        await pilot.press(key)
        await unchanged(pilot)
        ret.append((forms(app), shown(app, '#message').strip()))
    return ret


async def open_form(pilot: Pilot[None]) -> None:
    """Show the form that closes the first task."""
    await pilot.press('j', 'l', 'd')
    await pilot.pause()
    assert isinstance(pilot.app.screen, FormScreen)


async def put(pilot: Pilot[None], **texts: str) -> None:
    """Put each of `texts` in the line of the form that it names."""
    for row in form_rows(pilot.app):
        row.fill(texts.get(row.field.name, row.text))
    await pilot.pause()


def note(app: TodoApp) -> list[str]:
    """The text of the line of the note."""
    rows = form_rows(app)
    return [row.text for row in rows if row.field.name == 'note']


def recorded(app: TodoApp) -> list[tuple[str, str, dict[str, str]]]:
    """The kind, the day and the attributes of each event."""
    if not written(app._session.source_dir):
        return []
    history = get_history(
        app._session._conf, NOW, selector='ab12cd', exact_id=True
    )
    return [
        (each.kind, each.day.isoformat(), each.attrs)
        for each in history.every_entry
    ]
