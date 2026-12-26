"""End-to-end tests of the description in the form of an edit."""

from unittest import IsolatedAsyncioTestCase

from tests.sources import file_texts, source_dir, write

from .apps import shown, todo_app
from .closes import no_quiet_time, unchanged, written
from .form_fields import fill, no_burst, send
from .tick_test import SIZES

TASK = ('- [ ] A task [ID:ab12cd]', '      One [b]line', '      Two')
OPEN = ('j', 'enter', 'e')
REDUCED = (
    'The list keeps no blank line, no indent and no tab of a description.'
)


class DescriptionTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the last field of the form of an edit."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', *TASK)
        no_quiet_time(t)

    async def test_save_key(t) -> None:
        no_burst(t)
        for label, keys in (
            ('a new task', ['o']),
            *((f'edit, field {n}', [*OPEN, *['tab'] * n]) for n in range(7)),
        ):
            with t.subTest(label):
                source = source_dir(t)
                write(source, 'a-list', *TASK)
                app = todo_app(t, source)

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press(*keys)
                    await fill(pilot, 'A title')
                    await send(pilot, 'ctrl+s')

                t.assertEqual(len(written(source)), 1)

    async def test_reduced(t) -> None:
        no_burst(t)

        with t.subTest('the form for a new task'):
            app = todo_app(t, t.source)

            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.press('o')
                await unchanged(pilot)
                note = shown(app, '#reduced')

            t.assertEqual(note, '')

        for text, note, lines in (
            ('  One\n\n\tTwo', REDUCED, ['One', 'Two']),
            ('One\n', '', ['One']),
            ('\n \n', REDUCED, []),
        ):
            for size in SIZES:
                with t.subTest(text=text, size=size):
                    write(t.source, 'a-list', *TASK)
                    app = todo_app(t, t.source)

                    async with app.run_test(size=size) as pilot:
                        await pilot.press(*OPEN)
                        await fill(pilot, 'A task', *[''] * 5, text)
                        await unchanged(pilot)
                        ret = ' '.join(shown(app, '#reduced').split())
                        place = app.screen.query_one('#reduced').region
                        sees = app.screen.region.contains_region(place)
                        await send(pilot, 'ctrl+s')

                    t.assertEqual((ret, sees), (note, True))
                    stored = file_texts(t.source)['a-list.md'].splitlines()
                    kept = [line.strip() for line in stored[5:]]
                    t.assertEqual(kept, lines)
