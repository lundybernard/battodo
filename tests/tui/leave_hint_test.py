"""End-to-end tests of the hints of a changed form: each has its own answer.

Each key has a time of its own, so no test waits for one.
"""

from unittest import IsolatedAsyncioTestCase

from textual.pilot import Pilot

from battodo.tui.app import TodoApp
from tests.sources import file_texts, source_dir, write

from .apps import shown, todo_app
from .closes import after_real_keys, ended, key_at, no_quiet_time, unchanged
from .form_fields import fill, no_burst, rest, typed
from .outline_test import TASK, THREE

ESCAPE = 'press escape again to drop what you typed'
QUITS = {
    'ctrl+q': 'a change is not saved: press ctrl+q again to quit without it',
    'ctrl+c': 'a change is not saved: press ctrl+c again to quit without it',
}
FORMS = {'a new task': ['o'], 'an edit of a task': ['j', 'enter', 'e']}
KEPT = ['A change']
ENDED = 'the program is over'


class LeaveHintTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the hints of battodo.tui.forms.FormScreen."""

    def setUp(t) -> None:
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)
        t.before = file_texts(t.source)
        no_burst(t)
        no_quiet_time(t)

    async def test_escape_after_quit(t) -> None:
        for label, keys in FORMS.items():
            for key, hint in QUITS.items():
                with t.subTest(label, key=key):
                    app = todo_app(t, t.source)

                    async with app.run_test() as pilot:
                        await pilot.press(*keys)
                        await fill(pilot, 'A change')
                        await rest(pilot)
                        ret = await states(app, pilot, key, 'escape', 'escape')

                    t.assertEqual(
                        ret, [(hint, KEPT), (ESCAPE, KEPT), ('', [])]
                    )
                    t.assertIsNone(app.return_code)
                    t.assertEqual(file_texts(t.source), t.before)

    async def test_quit_after_escape(t) -> None:
        for label, keys in FORMS.items():
            for key, hint in QUITS.items():
                with t.subTest(label, key=key):
                    app = todo_app(t, t.source)

                    async with app.run_test() as pilot:
                        await pilot.press(*keys)
                        await fill(pilot, 'A change')
                        await rest(pilot)
                        ret = await states(app, pilot, 'escape', key, key)

                    t.assertEqual(ret, [(ESCAPE, KEPT), (hint, KEPT), ENDED])
                    t.assertEqual(app.return_code, 0)
                    t.assertEqual(file_texts(t.source), t.before)


async def states(
    app: TodoApp,
    pilot: Pilot[None],
    *keys: str,
) -> list[object]:
    """What `state` says after each of three keys.

    The third key comes a second after the second one, so it is no repeat of
    a held key.
    """
    start = after_real_keys()
    ret = []
    for time, name in zip((0, 0.25, 1.25), keys, strict=True):
        app.post_message(key_at(start + time, name))
        await unchanged(pilot)
        ret.append(state(app))
    return ret


def state(app: TodoApp) -> object:
    """The text of the message row and the title in the form, or the end.

    The list of titles is empty after the form is gone.
    """
    return ENDED if ended(app) else (shown(app, '#message'), typed(app)[:1])
