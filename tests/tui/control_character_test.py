"""End-to-end tests of a control character in a field of a form."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.events import Key, Paste

from battodo.tui.form_box import FormBox
from tests.import_script import run_script
from tests.sources import empty_dir, file_texts, source_dir, write

from .apps import shown, todo_app
from .closes import close_source, unchanged
from .edit_form_test import OPEN
from .form_fields import edit, fill, focused, labels, no_burst, send, typed
from .shown_field_test import NOTE

STORED = 'An old\x1b title'
SHOWN = 'An old\ufffd title'
EDIT_NOTE = (
    f'{NOTE} A description can show a line break instead, and an edit of the '
    'description stores the line break.'
)


class ControlCharacterTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the refusal of a text in a form."""

    maxDiff = None

    def setUp(t) -> None:
        no_burst(t)

    async def test_paste(t) -> None:
        reason = (
            'title: title must hold no control character U+001B, not '
            "'A\\x1b title'"
        )
        for label, keys, message in (
            ('a new task', ('o',), "'A\ufffd title' is not added: "),
            ('a stored task', OPEN, "'A [b]task[/b]' is not changed: "),
        ):
            with t.subTest(label):
                source = close_source(t)
                before = file_texts(source)
                app = todo_app(t, source)

                async with app.run_test(size=(120, 24)) as pilot:
                    await pilot.press(*keys)
                    if keys == OPEN:
                        await edit(pilot)
                    await fill(pilot, '')
                    app.post_message(Paste('A\x1b title'))
                    await pilot.pause()
                    await send(pilot)
                    await unchanged(pilot)
                    # An accepted title closes the form, with its fields.
                    ret = (typed(app)[:1], labels(app)[:1])
                    banner = shown(app, '#banner')

                t.assertEqual(ret, (['A\x1b title'], ['Title !']))
                t.assertEqual(banner, message + reason)
                t.assertEqual(file_texts(source), before)

    async def test_description(t) -> None:
        for label, line, code in (
            ('inside a line', 'A\x1b line', '1B'),
            # Python counts this one as a space.
            ('at the end of a line', 'A line\x1f', '1F'),
        ):
            with t.subTest(label):
                source = close_source(t)
                before = file_texts(source)
                app = todo_app(t, source)

                async with app.run_test(size=(120, 40)) as pilot:
                    await pilot.press(*OPEN, 'shift+tab')
                    await edit(pilot)
                    app.post_message(Paste(f'One\n{line}'))
                    await pilot.pause()
                    note = shown(app, '#replaced')
                    await send(pilot, 'ctrl+s')
                    await unchanged(pilot)
                    # As above, an accepted text closes the form.
                    ret = (typed(app)[-1:], labels(app)[-1:])
                    banner = shown(app, '#banner')

                t.assertEqual(ret, ([f'One\n{line}'], ['Description !']))
                t.assertEqual(' '.join(note.split()), EDIT_NOTE)
                t.assertEqual(
                    banner,
                    "'A [b]task[/b]' is not changed: description: description "
                    f'line {line!r} holds a control character U+00{code}',
                )
                t.assertEqual(file_texts(source), before)

    async def test_cut_and_paste(t) -> None:
        source = close_source(t)
        before = file_texts(source)
        app = todo_app(t, source)

        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.press(*OPEN, 'shift+tab')
            await edit(pilot)
            app.post_message(Paste('A\x1b line'))
            await pilot.pause()
            app.screen.query_one(FormBox).select_all()
            await pilot.press('ctrl+x', 'ctrl+v')
            await send(pilot, 'ctrl+s')
            await unchanged(pilot)
            # As above, an accepted text closes the form.
            ret = (typed(app)[-1:], labels(app)[-1:])
            banner = shown(app, '#banner')

        t.assertEqual(ret, (['A\x1b line'], ['Description !']))
        t.assertEqual(
            banner,
            "'A [b]task[/b]' is not changed: description: description line "
            "'A\\x1b line' holds a control character U+001B",
        )
        t.assertEqual(file_texts(source), before)

    async def test_key(t) -> None:
        app = todo_app(t, close_source(t))
        ret = []

        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.press(*OPEN)
            await edit(pilot)
            for _ in ('the title', 'the description'):
                for name, character in (
                    ('ctrl+g', '\x07'),
                    ('ctrl+underscore', '\x1f'),
                ):
                    app.post_message(Key(name, character))
                    await unchanged(pilot)
                ret.append((focused(app), typed(app)[0], typed(app)[-1]))
                await pilot.press('shift+tab')

        t.assertEqual(
            ret, [(0, 'A [b]task[/b]', ''), (6, 'A [b]task[/b]', '')]
        )

    async def test_stored(t) -> None:
        # The first Enter names a field, and the second one counts at once.
        t.enterContext(patch('battodo.tui.keys.REPEAT', 0.0))
        source = source_dir(t)
        write(source, 'a-list', f'- [ ] {STORED} [P:3] [ID:st01ab]')
        backup = str(empty_dir(t) / 'copy')
        run_script(str(source), '--write', '--backup', backup)
        app = todo_app(t, source)

        async with app.run_test(size=(120, 24)) as pilot:
            await pilot.press(*OPEN)
            await fill(pilot, STORED, '2026-09-12')
            await send(pilot)
            due = shown(app, '#banner')
            before = file_texts(source)

            await pilot.press('e')
            await fill(pilot, f'{STORED} and more')
            note = shown(app, '#replaced')
            await send(pilot)
            await unchanged(pilot)
            ret = (shown(app, '#banner'), labels(app)[:1])
            refused = file_texts(source)

            await fill(pilot, 'An old title and more')
            await send(pilot)
            title = shown(app, '#banner')

        t.assertEqual(due, f"'{SHOWN}' is changed: due '2026-09-12'")
        task = f'- [ ] {STORED} [P:3] [ID:st01ab] [DUE:2026-09-12]\n'
        t.assertIn(task, before['a-list.md'])
        message = (
            f"'{SHOWN}' is not changed: title: title must hold no control "
            "character U+001B, not 'An old\\x1b title and more'"
        )
        t.assertEqual(ret, (message, ['Title !']))
        t.assertEqual(' '.join(note.split()), EDIT_NOTE)
        t.assertEqual(refused, before)
        t.assertEqual(
            title, f"'{SHOWN}' is changed: title 'An old title and more'"
        )
