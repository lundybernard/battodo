"""End-to-end tests of what every screen shows, for text of every kind."""

from pathlib import Path
from unicodedata import category
from unittest import IsolatedAsyncioTestCase

from textual.app import App
from textual.widgets.option_list import Option

from battodo.conf import get_config
from battodo.lib import get_view
from battodo.present import View
from battodo.tui.line_list import LineList, LineOption
from battodo.tui.models import ListLine
from tests.environment import NOW
from tests.journals import ENVELOPE, a_record, write_journal
from tests.sources import source_dir, write

from .apps import cursor, rendered, shown, todo_app

# A direction mark and a direction override, which the name of a list can
# hold. A text can hold a control character of each block and a character
# that shows nothing too.
MARKS = '\u200e\u202e'
UNSAFE = f'\x07\x9b{MARKS}\u2060'
MARKUP = '[red]it\'s[/red] [@click=app.quit]"b"[/] [link=x] ]['


class ShownTextTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the text of every screen."""

    async def test_filter(t) -> None:
        source = source_dir(t)
        write(
            source,
            f'a{MARKS}list',
            f'- [ ] one{UNSAFE} [ID:ab12cd] [TAGS:t{UNSAFE}] [DUE:2026-08-05]',
            f'      text{UNSAFE}',
            f'  - [ ] step{UNSAFE}',
        )
        write_notes(source, f'note{UNSAFE}\ud800')
        app = todo_app(t, source)
        texts = {}

        async with app.run_test(size=(100, 40)) as pilot:
            for screen, keys in (
                ('home', ['r']),
                ('list', ['enter']),
                ('task', ['enter']),
            ):
                await pilot.press(*keys)
                await pilot.pause()
                texts[screen] = everything(app)

        replaced = '\ufffd' * len(UNSAFE)
        for screen, expected in (
            ('home', ('A\ufffd\ufffdlist', f'one{replaced}')),
            ('list', ('A\ufffd\ufffdlist', f'one{replaced}')),
            (
                'task',
                (
                    'List      a\ufffd\ufffdlist',
                    f'one{replaced}',
                    f'Tags      t{replaced}',
                    f'text{replaced}',
                    f'step{replaced}',
                    f'note{replaced}\ufffd',
                ),
            ),
        ):
            with t.subTest(screen):
                for text in expected:
                    t.assertIn(text, texts[screen])
                kinds = {category(character) for character in texts[screen]}
                t.assertEqual(kinds & {'Cc', 'Cs', 'Cf', 'Zl', 'Zp'}, set())

    async def test_markup(t) -> None:
        source = source_dir(t)
        write(
            source,
            '[b]list[b]',
            f'- [ ] {MARKUP} [P:3] [ID:ab12cd]',
            f'      text {MARKUP}',
            f'  - [ ] step {MARKUP}',
            f'- [ ] {MARKUP}',
            f'- [ ] {MARKUP}',
        )
        write_notes(source, f'note {MARKUP}')
        app = todo_app(t, source)

        async with app.run_test(size=(120, 40)) as pilot:
            home = everything(app)
            await pilot.press('enter')
            in_full = everything(app)
            await pilot.press('g', 'enter')
            task = everything(app)
            await pilot.press('escape', 'G', 'enter')
            depth = len(app.screen_stack)
            last = shown(app, '#task')

        t.assertEqual(home.count(MARKUP), 3)
        t.assertIn('[b]list[b]', home)
        t.assertEqual(in_full.count(MARKUP), 3)
        t.assertIn('[b]list[b]', in_full)
        for text in ('', 'text ', 'step ', 'note '):
            t.assertIn(f'{text}{MARKUP}', task)
        t.assertEqual(depth, 3)
        t.assertIn(MARKUP, last)

    async def test_same_as_view(t) -> None:
        source = source_dir(t)
        write(
            source,
            'side-work',
            '- [ ] Late [P:3] [LOE:8] [DUE:2026-08-01]',
            '- [ ] At this day [P:2] [DUE:2026-08-05] [REPEAT:7d]',
            '- [ ] Later [P:4] [DUE:2026-09-30]',
            '- [ ] With a dated step [P:1]',
            '  - [ ] A step [DUE:2026-08-20]',
            '- [ ] Old [ADDED:2025-01-01]',
            '- [ ] Held back',
        )
        write(source, 'garden', '- [ ] Ａ wide title')
        write(source, 'attic', '- [ ] Parked', parked=True)
        app = todo_app(t, source, top='5')

        async with app.run_test(size=(100, 40)):
            heading = shown(app, '#heading')
            lines = app.screen.query_one(LineList)
            ret = [
                (words(text), shows_title(option))
                for text, option in zip(rendered(lines), lines.options)
            ]

        selection = get_view(get_config(), NOW, show_all=False)
        view = View(selection).text.splitlines()
        titles = [line for line in view if line.startswith('──')]
        tasks = [
            words(line)
            for line in view[1:]
                if line and line not in titles
                and words(line) != 'RANK P LOE TASK DUE'
        ]  # fmt: skip
        t.assertEqual(heading, view[0])
        t.assertEqual(
            [text for text, is_title in ret if is_title],
            [title.strip('─ ') for title in titles],
        )
        t.assertEqual([text for text, is_title in ret if not is_title], tasks)

    async def test_quit(t) -> None:
        source = source_dir(t)
        write(source, 'a-list', '- [ ] One')
        for keys in ([], ['enter'], ['enter', 'enter']):
            for key in ('ctrl+q', 'ctrl+c'):
                with t.subTest(key, keys=keys):
                    app = todo_app(t, source)

                    async with app.run_test() as pilot:
                        await pilot.press(*keys)
                        depth = len(app.screen_stack)
                        t.assertNotEqual(cursor(app) if depth < 3 else '-', '')
                        await pilot.press(key)

                    t.assertEqual(depth, len(keys) + 1)
                    t.assertEqual(app.return_code, 0)


def everything(app: App[None]) -> str:
    """Each line of each widget of the screen, and the title of the window."""
    widgets = app.screen.query('*')
    return '\n'.join(
        [app.title, app.sub_title]
        + [line for widget in widgets for line in rendered(widget)]
    ).replace('\n', ' ')


def words(line: str) -> str:
    """The text of a line with one space between two words."""
    return ' '.join(line.split())


def shows_title(option: Option) -> bool:
    """Whether an option shows the title of a list."""
    line = option.line if isinstance(option, LineOption) else None
    return isinstance(line, ListLine) and line.heading


def write_notes(source: Path, note: str) -> None:
    """The journal of a source: one note on the task `ab12cd`."""
    snapshot = {'title': 'one', 'done': False, 'fields': {}}
    record = a_record(
        'TaskAnnotated', 'ab12cd', snapshot=snapshot, attrs={'note': note}
    )
    write_journal(source, [ENVELOPE | record])
