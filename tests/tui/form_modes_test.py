"""End-to-end tests of the two modes of a form: on a line, and in a field."""

from typing import Any
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import patch

from textual.app import App
from textual.events import AppBlur, AppFocus, MouseDown, MouseUp, Paste
from textual.pilot import Pilot

from battodo.lock import SourceLock
from battodo.tui.forms import FormScreen
from battodo.tui.fresh_screen import bound
from tests.behavioral.mutate.last_subtask_test import recorded
from tests.pinned_keys import PINNED, pin_keys
from tests.sources import file_texts, source_dir, write

from .apps import shown, table_app, todo_app
from .closes import (
    after_real_keys,
    ended,
    key_at,
    no_quiet_time,
    unchanged,
    until,
)
from .command_line_test import state
from .form_fields import (
    edit,
    fill,
    focused,
    forms,
    in_field,
    key_wait,
    no_burst,
    not_saved,
    rest,
    send,
    typed,
)
from .outline_test import TASK, THREE
from .tick_test import press_at

FORMS = {
    'the form of a task': ('j', 'enter', 'e'),
    'the form of a subtask': ('j', 'enter', 'E'),
}
EDIT_FIRST = 'Press enter to edit this line.'
# The keys that go to a line or a field of each form.
FIELDS = {
    'a new task': ('o',),
    'a new subtask': ('j', 'enter', 'o'),
    'an edit of a task': ('j', 'enter', 'e'),
    'an edit of a subtask': ('j', 'enter', 'E'),
    'a note': ('j', 'enter', 'n'),
}
DESCRIPTIONS = {
    'a new description': ('o', 'shift+tab'),
    'a description': ('j', 'enter', 'e', 'G'),
}
# The label of the field that each form opens in, or that the keys reach.
OPENED = {'a note': 'Note'} | dict.fromkeys(DESCRIPTIONS, 'Description')
TITLE_DUE = ('A title', '2026-08-31')
TAGS_TO_DESCRIPTION = ('home,garden', '5', '1w', 'First\n\n\tsecond')
TASK_TEXTS = (*TITLE_DUE, '2', *TAGS_TO_DESCRIPTION)
SUBTASK_TEXTS = (*TITLE_DUE, *TAGS_TO_DESCRIPTION)
SAVED = {
    'title': 'A title',
    'DUE': '2026-08-31',
    'TAGS': 'home,garden',
    'LOE': '5',
    'REPEAT': '1w',
    'description': 'First\nsecond',
}
# The texts for the fields of each form, and the record of their save.
SAVES: dict[str, tuple[tuple[str, ...], tuple[str, str, dict[str, str]]]] = {
    'a new task': (
        TASK_TEXTS,
        ('TaskAdded', 'task/nw01ab', SAVED | {'P': '2'}),
    ),
    'a new subtask': (SUBTASK_TEXTS, ('TaskAdded', 'task/nw01ab', SAVED)),
    'an edit of a task': (
        TASK_TEXTS,
        ('TaskUpdated', 'task/ab12cd', SAVED | {'P': '2'}),
    ),
    'an edit of a subtask': (
        SUBTASK_TEXTS,
        ('TaskUpdated', 'task/st01ab', SAVED),
    ),
    'a note': (
        ('A note',),
        (
            'TaskAnnotated',
            'task/ab12cd',
            {'title': 'A task', 'note': 'A note'},
        ),
    ),
}
LEAVE_AGAIN = 'press escape again to drop what you typed'
LEAVE_WAIT = 'Wait 1 second without a key, then press escape again.'
QUIT_AGAIN = 'a change is not saved: press ctrl+c again to quit without it'


class LineTests(IsolatedAsyncioTestCase):
    """End-to-end tests for a form with the focus on a line."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        no_quiet_time(t)
        no_burst(t)

    async def test_letters(t) -> None:
        for form, keys in FORMS.items():
            with t.subTest('no key changes a field', form=form):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*keys)
                    before = typed(app)
                    await pilot.press('backspace', 'delete', 'x', 'space')
                    await unchanged(pilot)
                    ret = (typed(app), shown(app, '#message').strip())

                t.assertEqual(ret, (before, EDIT_FIRST))

    async def test_queued(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*FORMS['the form of a task'])
            before, start = typed(app), after_real_keys()
            # No key waits for the end of the one before it.
            for count, name in enumerate(('x', 'j', 'backspace', 'tab', 'y')):
                app.post_message(key_at(start + count, name))
            await unchanged(pilot)
            ret = typed(app)

        t.assertEqual(ret, before)

    async def test_paste(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*FORMS['the form of a task'])
            before = typed(app)
            app.post_message(Paste('pasted\ntext'))
            await unchanged(pilot)
            ret = (typed(app), shown(app, '#message').strip())

        line = 'Nothing is pasted. Press enter to edit this line first.'
        t.assertEqual(ret, (before, line))

    async def test_moves(t) -> None:
        for keys, expected in (
            (('j',), 1),
            (('down',), 1),
            (('tab',), 1),
            (('j', 'k'), 0),
            (('j', 'up'), 0),
            (('j', 'shift+tab'), 0),
            (('k',), 6),
            (('G',), 6),
            (('end',), 6),
            (('G', 'j'), 0),
            (('G', 'g'), 0),
            (('G', 'home'), 0),
        ):
            with t.subTest('a key goes to a line', keys=keys):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*FORMS['the form of a task'])
                    before = typed(app)
                    # The letter shows that the focus is not in the field.
                    await pilot.press(*keys, 'x')
                    ret = (focused(app), typed(app))

                t.assertEqual(ret, (expected, before))

    async def test_scroll(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 10)) as pilot:
            await pilot.press(*FORMS['the form of a task'], 'G')
            form = app.screen.query_one('FormScroll')
            low = form.scroll_offset.y
            await pilot.press('pageup')
            await unchanged(pilot)
            ret = (form.scroll_offset.y, focused(app), shown(app, '#message'))

        t.assertGreater(low, 0)
        t.assertEqual(ret, (0, 6, ''))

    async def test_click(t) -> None:
        for widget, added in (('LineLabel', ''), ('FormField', 'x')):
            with t.subTest(widget):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*FORMS['the form of a task'])
                    await pilot.click(app.screen.query(widget)[1])
                    await pilot.press('x')
                    ret = (focused(app), typed(app)[1])

                t.assertEqual(ret, (1, added))

    async def test_moves_in_field(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*FORMS['the form of a task'])
            await edit(pilot)
            await pilot.press('down', 'a', 'tab', 'b', 'shift+tab', 'c')
            await pilot.press('up', 'up', 'd', 'up', 'e')
            ret = typed(app)

        t.assertEqual(ret, ['A task', 'ac', 'b', '', '', 'e', 'd'])

    async def test_starts(t) -> None:
        for key in ('enter', 'e', 'i'):
            with t.subTest('a key starts an edit', key=key):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*FORMS['the form of a task'])
                    before = typed(app)
                    await pilot.press(key)
                    await unchanged(pilot)
                    await pilot.press('e', 'i', 'j')
                    ret = typed(app)

                t.assertEqual(ret, [f'{before[0]}eij', *before[1:]])


async def edit_field(pilot: Pilot[None], *keys: str) -> None:
    """Press `keys`, and go into the field of the line that they reach."""
    await pilot.press(*keys)
    if not in_field(pilot.app):
        await edit(pilot)


class EndTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the end of an edit: the text stays."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        no_quiet_time(t)
        no_burst(t)

    async def test_enter(t) -> None:
        before = file_texts(t.source)
        for form, keys in FIELDS.items():
            with t.subTest('no Enter writes', form=form):
                app, start = todo_app(t, t.source), after_real_keys()

                async with app.run_test(size=(80, 24)) as pilot:
                    await edit_field(pilot, *keys)
                    await pilot.press('x')
                    texts = typed(app)
                    ret = [in_field(app)]
                    # The first one ends the edit, and the second one starts it.
                    for time in (0, 1):
                        await press_at(pilot, start + time, 'enter')
                        await unchanged(pilot)
                        ret.append(in_field(app))
                    kept = typed(app)

                t.assertEqual(texts[0][-1:], 'x')
                t.assertEqual((ret, kept), ([True, False, True], texts))
                t.assertEqual(file_texts(t.source), before)

    async def test_escape(t) -> None:
        before = file_texts(t.source)
        for form, keys in (FIELDS | DESCRIPTIONS).items():
            with t.subTest('each Escape goes up one level', form=form):
                app, start = todo_app(t, t.source), after_real_keys()

                async with app.run_test(size=(80, 24)) as pilot:
                    await edit_field(pilot, *keys)
                    await pilot.press('x')
                    texts, place = typed(app), focused(app)
                    ret = []
                    for time in (0, 1):
                        await press_at(pilot, start + time, 'escape')
                        await unchanged(pilot)
                        kept = (typed(app), focused(app)) == (texts, place)
                        line = shown(app, '#message').strip()
                        ret.append((kept, in_field(app), line))
                    await press_at(pilot, start + 2, 'escape')
                    await unchanged(pilot)
                    count = forms(app)

                t.assertEqual(texts[place][-1:], 'x')
                first = not_saved(OPENED.get(form, 'Title'))
                lines = [(True, False, each) for each in (first, LEAVE_AGAIN)]
                t.assertEqual(ret, lines)
                t.assertEqual(count, 0)
                t.assertEqual(file_texts(t.source), before)

    async def test_held_escape(t) -> None:
        for label, times, line in (
            ('a second Escape too soon', (0, 0.5), LEAVE_WAIT),
            (
                'a held Escape',
                (0, 0.75, 0.875),
                f'{LEAVE_WAIT} 2 keys refused.',
            ),
        ):
            with t.subTest(label):
                app, start = todo_app(t, t.source), after_real_keys()

                async with app.run_test(size=(80, 24)) as pilot:
                    await edit_field(pilot, *FIELDS['an edit of a task'])
                    for time in times:
                        app.post_message(key_at(start + time, 'escape'))
                    await unchanged(pilot)
                    ret = (
                        forms(app),
                        in_field(app),
                        shown(app, '#message').strip(),
                    )

                t.assertEqual(ret, (1, False, line))

    async def test_count(t) -> None:
        app, start = todo_app(t, t.source), after_real_keys()

        async with app.run_test(size=(80, 24)) as pilot:
            await edit_field(pilot, *FIELDS['an edit of a task'])
            for time, name in (
                (0, 'escape'),
                (0.5, 'escape'),
                (2, 'enter'),
                (3, 'escape'),
                (3.5, 'escape'),
            ):
                await press_at(pilot, start + time, name)
                await unchanged(pilot)
            ret = shown(app, '#message').strip()

        # The end of an edit starts the count of the refused keys again.
        t.assertEqual(ret, LEAVE_WAIT)

    async def test_question(t) -> None:
        app, start = todo_app(t, t.source), after_real_keys()

        async with app.run_test(size=(80, 24)) as pilot:
            await edit_field(pilot, *FIELDS['an edit of a task'])
            await pilot.press('x')
            await press_at(pilot, start, 'escape')
            await press_at(pilot, start + 1, 'escape')
            asked = shown(app, '#message').strip()
            t.assertEqual(asked, LEAVE_AGAIN)
            await pilot.click(app.screen.query('FormField')[0])
            # It ends the new edit, and answers no question.
            await press_at(pilot, start + 2, 'escape')
            await unchanged(pilot)
            ret = (forms(app), in_field(app), shown(app, '#message').strip())

        t.assertEqual(ret, (1, False, not_saved('Title')))

    async def test_queued(t) -> None:
        for name in ('enter', 'escape'):
            with t.subTest('no key behind the end is typed', key=name):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await edit_field(pilot, *FIELDS['an edit of a task'])
                    await pilot.press('x')
                    before, start = typed(app), after_real_keys()
                    for wait, key in enumerate((name, 'y', 'z')):
                        app.post_message(key_at(start + wait / 4, key))
                    await unchanged(pilot)
                    ret = (typed(app), shown(app, '#message').strip())

                t.assertEqual(before[0], 'A taskx')
                t.assertEqual(ret, (before, EDIT_FIRST))

    async def test_paste(t) -> None:
        app, start = todo_app(t, t.source), after_real_keys()

        async with app.run_test(size=(80, 24)) as pilot:
            await edit_field(pilot, *FIELDS['an edit of a task'])
            with patch('battodo.tui.keys._BURST', 0.25):
                app.post_message(key_at(start, 'x'))
                app.post_message(key_at(start + 0.125, 'enter'))
                await unchanged(pilot)
            ret = (
                typed(app)[0],
                in_field(app),
                shown(app, '#message').strip(),
            )

        line = 'Press enter again to end the edit.'
        t.assertEqual(ret, ('A taskx', True, line))

    async def test_copy(t) -> None:
        app, start = todo_app(t, t.source), after_real_keys()

        async with app.run_test(size=(80, 24)) as pilot:
            await edit_field(pilot, *FIELDS['an edit of a task'])
            await pilot.press('x')
            await app.run_action('select_all', app.focused)
            await press_at(pilot, start, 'ctrl+c')
            copied = app.clipboard
            await press_at(pilot, start + 1, 'escape')
            await press_at(pilot, start + 2, 'ctrl+c')
            await unchanged(pilot)
            ret = shown(app, '#message').strip()

        t.assertEqual((copied, ret), ('A taskx', QUIT_AGAIN))


class SaveTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the record of a save, from a line and a field."""

    maxDiff = None

    def setUp(t) -> None:
        no_quiet_time(t)
        no_burst(t)
        # The id of a new task is random.
        new_task_id = patch('battodo.lists.new_task_id', autospec=True)
        t.enterContext(new_task_id).return_value = 'nw01ab'

    async def test_record(t) -> None:
        for form, (texts, expected) in SAVES.items():
            for on_line in (False, True):
                with t.subTest(form=form, on_line=on_line):
                    source = source_dir(t)
                    write(source, 'a-list', TASK, *THREE)
                    app = todo_app(t, source)

                    async with app.run_test(size=(80, 24)) as pilot:
                        await edit_field(pilot, *FIELDS[form])
                        await fill(pilot, *texts)
                        if on_line:
                            await rest(pilot)
                        place = in_field(app)
                        await send(pilot)
                    ret = [saved(event) for event in recorded(source)]

                    t.assertEqual(place, not on_line)
                    t.assertEqual(ret, [expected])


def saved(event: dict[str, Any]) -> tuple[str, str, dict[str, str]]:
    """The type, the task and the texts of a record, but its id and its day."""
    payload = event['payload']
    texts = {
        name: payload['snapshot'][name]
        for name in ('title', 'description')
            if name in payload['snapshot']
    }  # fmt: skip
    changes = {
        name: new
        for name, (_, new) in payload.get('delta', {}).items()
            if name not in ('ID', 'ADDED')
    }  # fmt: skip
    texts |= payload.get('attrs', {}) | changes
    return event['type'], event['stream_id'], texts


class RefusedTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the place of the focus after a refused save."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        no_quiet_time(t)
        no_burst(t)

    async def test_line(t) -> None:
        for label, keys, texts, expected in (
            ('a field that the form needs', ('o', 'tab', 'tab'), (), 0),
            ('a refused priority', ('o', 'tab'), ('A title', '', 'P9'), 2),
            ('no change, so no field', ('j', 'enter', 'e', 'j'), (), 1),
        ):
            with t.subTest('a line has the focus', refusal=label):
                app = todo_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await edit_field(pilot, *keys)
                    await fill(pilot, *texts)
                    before = typed(app)
                    await send(pilot)
                    # The letter shows that the focus is not in the field.
                    await pilot.press('x')
                    ret = (focused(app), in_field(app), typed(app))

                t.assertEqual(ret, (expected, False, before))

    async def test_changed_parent(t) -> None:
        app = todo_app(t, t.source)

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'enter', 'o', 'a', 'tab', 'b')
            before = typed(app)
            write(t.source, 'a-list', TASK.replace('task', 'chore'), *THREE)
            await send(pilot)
            await pilot.press('x')
            await unchanged(pilot)
            ret = (focused(app), in_field(app), typed(app))

        # The refusal names no field, so the line of the last edit has it.
        t.assertEqual(before[:2], ['a', 'b'])
        t.assertEqual(ret, (1, False, before))

    async def test_no_focus(t) -> None:
        app, start = todo_app(t, t.source), after_real_keys()

        async with app.run_test(size=(80, 24)) as pilot:
            await edit_field(pilot, *FIELDS['an edit of a task'], 'j')
            # The terminal loses the focus while the key of the save waits.
            with patch('battodo.tui.keys._BURST', 0.25):
                await press_at(pilot, start, 'ctrl+s')
                app.post_message(AppBlur())
                await unchanged(pilot)
            ret = [(focused(app), in_field(app))]
            app.post_message(AppFocus())
            await unchanged(pilot)
            ret.append((focused(app), in_field(app)))

        t.assertEqual(ret, [(0, False)] * 2)


def bind_form(t: TestCase) -> None:
    """Bind the keys of a form as an import does with the table of the test.

    A change of the table after the import leaves no key of Textual, because
    the class of the form replaced it before.
    """
    form: Any = FormScreen
    rows = [bound(each.id, each.action) for each in form.BINDINGS]
    t.enterContext(patch.object(form, 'BINDINGS', rows))
    merged = form._merge_bindings()
    t.enterContext(patch.object(form, '_merged_bindings', merged))


class FreeTabTests(IsolatedAsyncioTestCase):
    """End-to-end tests for a `tab` that no row of the key table holds."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        no_quiet_time(t)
        no_burst(t)
        moves = {'next_field': ('f4',), 'previous_field': ('f5',)}
        pin_keys(t, PINNED | moves)
        bind_form(t)

    async def test_line(t) -> None:
        for key in ('tab', 'shift+tab'):
            with t.subTest('the key moves no focus', key=key):
                app = table_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*FIELDS['an edit of a task'], 'j')
                    before = typed(app)
                    # The letter shows that the focus is not in a field.
                    await pilot.press(key, 'x')
                    ret = (focused(app), in_field(app), typed(app))

                t.assertEqual(ret, (1, False, before))

    async def test_field(t) -> None:
        for label, keys, place in (
            ('one line', FIELDS['a new task'], 0),
            ('a description', DESCRIPTIONS['a description'], 6),
        ):
            for key in ('tab', 'shift+tab'):
                with t.subTest('the edit goes on', field=label, key=key):
                    app = table_app(t, t.source)

                    async with app.run_test(size=(80, 24)) as pilot:
                        await edit_field(pilot, *keys)
                        await pilot.press('x', key, 'y')
                        ret = (focused(app), in_field(app), typed(app)[place])

                    t.assertEqual(ret, (place, True, 'xy'))

    async def test_table(t) -> None:
        for label, keys, expected in (
            ('from a line', FIELDS['an edit of a task'], (1, False)),
            ('from a field', FIELDS['a new task'], (1, True)),
        ):
            with t.subTest('the keys of the table still move', label=label):
                app = table_app(t, t.source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*keys, 'f4', 'f4', 'f5')
                    ret = (focused(app), in_field(app))

                t.assertEqual(ret, expected)


TITLE, DESCRIPTION = FIELDS['an edit of a task'], DESCRIPTIONS['a description']
# The keys that open a form and reach a line, whether an edit of the line
# starts, and the keys up to the one that waits.
WAITING = {
    'i on a line': (TITLE, False, ('i',)),
    'a command that saves': (TITLE, False, ('colon', 'w', 'enter')),
    'enter in a field': (TITLE, True, ('enter',)),
    'ctrl+s in a description': (DESCRIPTION, True, ('ctrl+s',)),
}
# A key that waits, and a next key that can be a line break.
WAITS = (
    ('i on a line', 'ctrl+j'),
    ('a command that saves', 'ctrl+j'),
    ('enter in a field', 'ctrl+j'),
    ('ctrl+s in a description', 'enter'),
)


async def waiting_key(form: Any) -> None:
    """Wait until a key of `form` waits for the text of a paste."""
    await until(lambda: key_wait(form)._held is not None)


def click_line(app: App[None], place: int) -> None:
    """Click on the line at `place`."""
    x, y = app.screen.query('LineLabel')[place].region.offset
    for kind in (MouseDown, MouseUp):
        app.post_message(kind(None, x, y, 0, 0, 1, False, False, False))


class StallTests(IsolatedAsyncioTestCase):
    """End-to-end tests for keys that come before the form handles one."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        no_quiet_time(t)

    async def test_no_focus(t) -> None:
        before = file_texts(t.source)
        for keys in (('x', 'escape', 'escape'), ('x', 'ctrl+s'), ('x', 'j')):
            with t.subTest('only the first key counts', keys=keys):
                app, start = todo_app(t, t.source), after_real_keys()

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*FIELDS['an edit of a task'])
                    await fill(pilot, 'A title')
                    app.screen.set_focus(None)
                    for count, name in enumerate(keys):
                        app.post_message(key_at(start + 2 * count, name))
                    await unchanged(pilot)
                    ret = (forms(app), focused(app), in_field(app))

                t.assertEqual(ret, (1, 0, False))
                t.assertEqual(file_texts(t.source), before)

    async def test_letter_before_click(t) -> None:
        # The letter came to the line, so the edit of the click has no part of
        # it.
        for label, edits in (('no edit', False), ('an edit by a key', True)):
            with t.subTest('the field keeps its text', before=label):
                app, start = todo_app(t, t.source), after_real_keys()

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*FIELDS['an edit of a task'])
                    if edits:
                        await edit(pilot)
                        await rest(pilot)
                    before = typed(app)
                    x, y = app.screen.query('FormField')[0].region.offset
                    app.post_message(key_at(start, 'z'))
                    for kind in (MouseDown, MouseUp):
                        app.post_message(
                            kind(None, x, y, 0, 0, 1, False, False, False)
                        )
                    await unchanged(pilot)
                    ret = (focused(app), in_field(app), typed(app))

                t.assertEqual(ret, (0, True, before))

    async def test_click_after_start(t) -> None:
        # The key meant the line of before the click.
        for label, waits in (('one stall', False), ('during the wait', True)):
            with t.subTest('no field gets the letter', clicks=label):
                app, start = todo_app(t, t.source), after_real_keys()

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*FIELDS['an edit of a task'])
                    before = typed(app)
                    app.post_message(key_at(start, 'i'))
                    if waits:
                        await waiting_key(app.screen)
                    click_line(app, 2)
                    app.post_message(key_at(start + 0.0625, 'y'))
                    await unchanged(pilot)
                    ret = (focused(app), in_field(app), typed(app))

                t.assertEqual(ret, (2, False, before))

    async def test_click_and_back(t) -> None:
        # The line of before the click takes keys again, once the user is back.
        app, start = todo_app(t, t.source), after_real_keys()

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*FIELDS['an edit of a task'])
            before = typed(app)
            click_line(app, 2)
            await pilot.pause()
            keys = ('k', 'k', 'i', 'y', 'escape', *'jjkkiz')
            for count, key in enumerate(keys):
                app.post_message(key_at(start + count / 8, key))
                await pilot.pause()
            await unchanged(pilot)
            ret = (focused(app), in_field(app), typed(app))

        t.assertEqual(ret, (0, True, [f'{before[0]}yz', *before[1:]]))

    async def test_backspace_after_start(t) -> None:
        app, start = todo_app(t, t.source), after_real_keys()

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*FIELDS['an edit of a task'])
            before = typed(app)[0]
            for count, key in enumerate(('i', 'backspace')):
                app.post_message(key_at(start + count / 16, key))
            await unchanged(pilot)
            ret = typed(app)[0]

        t.assertEqual(ret, before[:-1])

    async def test_letter_after_tab(t) -> None:
        # The tab moves the focus after the last letter, so no field has it.
        app, start = todo_app(t, t.source), after_real_keys()

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*FIELDS['an edit of a task'])
            title, *others = typed(app)
            for count, key in enumerate(('i', 'z', 'tab', 'y')):
                app.post_message(key_at(start + count / 16, key))
            await unchanged(pilot)
            ret = typed(app)

        t.assertEqual(ret, [f'{title}z', *others])

    async def test_letter_after_start(t) -> None:
        for label, keys, place in (
            ('one line', FIELDS['an edit of a task'], 0),
            ('a description', DESCRIPTIONS['a description'], 6),
        ):
            # On a line, the second text moves the focus.
            for name, text in (('i', 'z'), ('enter', 'jk')):
                with t.subTest('the field types', field=label, text=text):
                    app, start = todo_app(t, t.source), after_real_keys()

                    async with app.run_test(size=(80, 24)) as pilot:
                        await pilot.press(*keys)
                        before = typed(app)[place]
                        for count, key in enumerate((name, *text)):
                            app.post_message(key_at(start + count / 16, key))
                        await unchanged(pilot)
                        ret = (focused(app), in_field(app), typed(app)[place])

                    t.assertEqual(ret, (place, True, f'{before}{text}'))

    async def test_letter_on_other_line(t) -> None:
        # The letter came to the first line, and the edit began on another one.
        for label, keys, text, place in (
            ('one line', 'ji', 'z', 1),
            ('two letters', 'ji', 'zy', 1),
            ('a description', 'Gi', 'z', 6),
        ):
            with t.subTest('the field types', field=label):
                app, start = todo_app(t, t.source), after_real_keys()

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*FIELDS['an edit of a task'])
                    expected = typed(app)
                    expected[place] += text
                    for count, key in enumerate((*keys, *text)):
                        app.post_message(key_at(start + count / 8, key))
                    await unchanged(pilot)
                    ret = (focused(app), in_field(app), typed(app))

                t.assertEqual(ret, (place, True, expected))

        with t.subTest('no letter lands behind a key that did nothing'):
            app, start = todo_app(t, t.source), after_real_keys()

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*FIELDS['an edit of a task'])
                expected = typed(app)
                expected[1] += 'z'
                for count, key in enumerate((*'jiz', 'escape', *'ky')):
                    app.post_message(key_at(start + count / 8, key))
                await unchanged(pilot)
                ret = (focused(app), in_field(app), typed(app))

            t.assertEqual(ret, (1, True, expected))

        for name in ('escape', 'backspace', 'left'):
            # The key is lost, so a letter behind it can mean something else.
            with t.subTest('no letter behind a lost key', key=name):
                app, start = todo_app(t, t.source), after_real_keys()

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*FIELDS['an edit of a task'])
                    expected = typed(app)
                    expected[1] += 'z'
                    for count, key in enumerate((*'jiz', name, 'y')):
                        app.post_message(key_at(start + count / 8, key))
                    await unchanged(pilot)
                    ret = (focused(app), in_field(app), typed(app))

                t.assertEqual(ret, (1, True, expected))

        with t.subTest('a click on another field wins'):
            app, start = todo_app(t, t.source), after_real_keys()

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press(*FIELDS['an edit of a task'])
                before = typed(app)
                x, y = app.screen.query('FormField')[1].region.offset
                app.post_message(key_at(start, 'z'))
                for kind in (MouseDown, MouseUp):
                    app.post_message(
                        kind(None, x, y, 0, 0, 1, False, False, False)
                    )
                await unchanged(pilot)
                ret = (focused(app), in_field(app), typed(app))

            t.assertEqual(ret, (1, True, before))

    async def test_quit_behind_command(t) -> None:
        # The form closes first: by the end of a wait, by another key, or at
        # once.
        command = ('colon', 'x', 'enter')
        for keys in (command, (*command, 'enter'), ('q',), ('escape',)):
            with t.subTest('the program ends', behind=keys):
                app, start = todo_app(t, t.source), after_real_keys()

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*FIELDS['an edit of a task'])
                    for count, key in enumerate((*keys, 'ctrl+q')):
                        app.post_message(key_at(start + count / 16, key))
                    await unchanged(pilot)
                    ret = ended(app)

                t.assertTrue(ret)

    async def test_end_of_wait(t) -> None:
        for label, name in WAITS:
            with t.subTest(
                'a late timer changes nothing', key=label, then=name
            ):
                waiting = WAITING[label]
                expected = await t.after(*waiting, name, stalls=False)

                ret = await t.after(*waiting, name, stalls=True)

                t.assertEqual(ret, expected)

    async def after(
        t,
        opens: tuple[str, ...],
        edits: bool,
        waiting: tuple[str, ...],
        name: str,
        *,
        stalls: bool,
    ) -> tuple[object, ...]:
        """What stands after the key `name`, right after the end of a wait.

        With `stalls`, it comes before the timer of the wait can run.
        """
        write(t.source, 'a-list', TASK, *THREE)
        app, start = todo_app(t, t.source), after_real_keys()

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*opens)
            if edits:
                await edit(pilot)
            await fill(pilot, 'A title')
            form: Any = app.screen
            # The key comes during each write: the lock holds it open.
            with SourceLock(t.source):
                for count, key in enumerate(waiting, start=1 - len(waiting)):
                    app.post_message(key_at(start + count / 4, key))
                if not stalls:
                    await pilot.pause()
                    await until(lambda: key_wait(form)._held is None)
                app.post_message(key_at(start + 0.0625, name))
                await pilot.pause()
            await unchanged(pilot)
            place = (focused(app), in_field(app), typed(app))
            stands = place if app.is_running else ()
            return state(app), stands, file_texts(t.source)['a-list.md']

    async def test_other_line(t) -> None:
        app, start = todo_app(t, t.source), after_real_keys()

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*FIELDS['an edit of a task'])
            before = typed(app)
            paste = Paste('pasted')
            paste.time = start + 4
            for event in (key_at(start, 'j'), key_at(start + 2, 'enter')):
                app.post_message(event)
            app.post_message(paste)
            await unchanged(pilot)
            ret = (focused(app), in_field(app), typed(app))

        t.assertEqual(ret, (1, True, before))
