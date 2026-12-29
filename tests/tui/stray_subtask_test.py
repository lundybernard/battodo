"""End-to-end tests of a save that follows a letter, in the form of a subtask.

Each key has a time of its own, so no test waits for one.
"""

from unittest import IsolatedAsyncioTestCase

from tests.sources import source_dir, write

from .apps import shown, todo_app
from .closes import after_real_keys, key_at, unchanged, written
from .outline_test import TASK, THREE
from .stray_save_test import ASKS
from .tick_test import press_at

# The keys that open the form of a subtask, as done.
KEYS = ('D', 'space')


class StraySubtaskTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the first save of the form of a subtask."""

    def setUp(t) -> None:
        t.start = after_real_keys()

    async def test_saves_at_once(t) -> None:
        for key in KEYS:
            for label, *times in (
                ('one press', 0.125),
                ('a second press before the form opens', 0.0625, 0.125),
            ):
                with t.subTest(label, key=key):
                    source = source_dir(t)
                    write(source, 'a-list', TASK, *THREE)
                    app = todo_app(t, source)

                    async with app.run_test(size=(80, 24)) as pilot:
                        await pilot.press('j', 'enter')
                        for time in times:
                            app.post_message(key_at(t.start + time, key))
                        await unchanged(pilot)
                        await press_at(pilot, t.start + 0.28125, 'ctrl+s')
                        await unchanged(pilot)
                        ret = len(written(source))

                    t.assertEqual(ret, 1)

    async def test_typed_text(t) -> None:
        # No letter of these texts opens another page or a field.
        for key in KEYS:
            for keys in (('b', 'u', 't', key), (key, 'b', 'u', 't')):
                with t.subTest(keys=keys):
                    source = source_dir(t)
                    write(source, 'a-list', TASK, *THREE)
                    app = todo_app(t, source)
                    ret = []

                    async with app.run_test(size=(80, 24)) as pilot:
                        await pilot.press('j', 'enter')
                        for n, name in enumerate(keys):
                            await press_at(pilot, t.start + n / 16, name)
                            await unchanged(pilot)
                        for time in (0.5, 0.75):
                            await press_at(pilot, t.start + time, 'ctrl+s')
                            await unchanged(pilot)
                            hint = shown(app, '#message')
                            ret.append((len(written(source)), hint))

                    t.assertEqual(ret, [(0, ASKS), (1, '')])

    async def test_open_subtask_below(t) -> None:
        # The last letter takes the next outcome, a scratch.
        below = '    - [ ] Below [ID:be01ab]'
        for key in KEYS:
            with t.subTest(key=key):
                source = source_dir(t)
                write(source, 'a-list', TASK, THREE[0], below, *THREE[1:])
                app = todo_app(t, source)
                ret = []

                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.press('j', 'enter')
                    for n, name in enumerate((key, 't', 'l')):
                        await press_at(pilot, t.start + n / 16, name)
                        await unchanged(pilot)
                    for time in (0.5, 0.75):
                        await press_at(pilot, t.start + time, 'ctrl+s')
                        await unchanged(pilot)
                        kinds = [kind for kind, *_ in written(source)]
                        ret.append((kinds, shown(app, '#message')))

                t.assertEqual(ret, [([], ASKS), (['TaskScratched'], '')])
