"""End-to-end tests of a task screen whose text gets its height late."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from textual.widgets import Static

from battodo.tui.app import TodoApp
from tests.sources import source_dir, write

from .apps import todo_app
from .outline_test import TASK, THREE, under_cursor
from .task_test import scroll, write_notes


class LateTextTests(IsolatedAsyncioTestCase):
    """End-to-end tests for battodo.tui.task_screen.TaskText."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)

    async def test_late_description(t) -> None:
        one, three = ('[ ] One', 'painted'), ('[ ] Three', 'painted')
        page, cut = ['pagedown'], ('[ ] One', 'cut')
        for label, size, turns, counts, places, line in (
            ('longer, first line', (80, 24), ['jk'], (1, 30), (0, 20), one),
            ('longer, last line', (80, 24), ['G'], (1, 30), (0, 22), three),
            ('longer, small screen', (60, 20), ['G'], (1, 30), (0, 26), three),
            ('shorter, first line', (80, 24), ['jk'], (60, 1), (51, 12), one),
            ('shorter, last line', (80, 24), ['G'], (60, 1), (52, 14), three),
            ('stays in view', (80, 24), ['G'], (30, 20), (22, 22), three),
            ('scrolled away', (80, 24), [page], (1, 5), (22, 22), cut),
            # The user scrolls back to where the first jump took the text.
            ('scrolled back', (80, 24), [page, 'g'], (1, 40, 45), (0, 0), cut),
        ):
            with t.subTest(label):
                ret = await late_read(t, size, turns, counts)
                t.assertEqual(ret, (places, line))


async def late_read(
    t: LateTextTests,
    size: tuple[int, int],
    turns: Sequence[Sequence[str]],
    counts: Sequence[int],
) -> tuple[tuple[int, int], tuple[str, str]]:
    """The scroll before and after the last read, and the line of the cursor.

    The description starts with the first of `counts` lines. In each of
    `turns`, the user presses the keys, another writer changes the count to the
    next one, and the page gets its new height after the read.
    """
    first, *later = (['      A line'] * count for count in counts)
    write(t.source, 'a-list', TASK, *first, *THREE)
    write_notes(t.source, 'A line\n' * 40)
    app = todo_app(t, t.source)
    async with app.run_test(size=size) as pilot:
        await pilot.press('j', 'enter')
        for keys, description in zip(turns, later):
            await pilot.press(*keys)
            start = scroll(app)
            write(t.source, 'a-list', TASK, *description, *THREE)
            with late_layout(app):
                await pilot.press('r')
            await pilot.pause()
        return (start, scroll(app)), under_cursor(app)


@contextmanager
def late_layout(app: TodoApp) -> Iterator[None]:
    """Hold the new height of each text back until the block ends.

    On a busy machine, the page can jump to the cursor before that.
    """
    with patch.object(Static, '_check_refresh', autospec=True):
        yield
    for text in app.screen.query(Static):
        text.check_idle()
