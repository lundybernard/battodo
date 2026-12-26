"""End-to-end tests of the description in the form of an edit."""

from unittest import IsolatedAsyncioTestCase

from tests.sources import source_dir, write

from .apps import todo_app
from .closes import no_quiet_time, written
from .form_fields import fill, no_burst, send

TASK = ('- [ ] A task [ID:ab12cd]', '      One [b]line', '      Two')
OPEN = ('j', 'enter', 'e')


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
