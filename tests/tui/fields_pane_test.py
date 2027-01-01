"""End-to-end tests of the parts of a form, and of a banner above its rows."""

from unittest import IsolatedAsyncioTestCase

from textual.geometry import Region
from textual.pilot import Pilot
from textual.widget import Widget

from battodo.tui.app import TodoApp
from battodo.tui.page_screen import Banner
from tests.sources import source_dir, write

from .apps import todo_app
from .form_fields import no_burst
from .form_help_test import CLOSE, EDIT, SIZES, panel
from .outline_test import TASK, THREE

ADD = ('o',)
PARTS = ('Banner', 'FormScroll', '#reduced', 'KeyFooter', 'MessageRow')


class FormPartsTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the layout of a FormScreen."""

    def setUp(t) -> None:
        no_burst(t)
        t.source = source_dir(t)
        write(t.source, 'a-list', TASK, *THREE)

    async def test_places(t) -> None:
        # Each part starts below the one before it. The banner takes half of
        # the rows above the line of the keys.
        for form, steps in (('add', ADD), ('edit', EDIT), ('close', CLOSE)):
            for size, expected in (
                ((80, 24), [(0, 11), (11, 10), (21, 1), (22, 1), (23, 1)]),
                ((40, 14), [(0, 6), (6, 4), (10, 2), (12, 1), (13, 1)]),
            ):
                with t.subTest(form, size=size):
                    app = todo_app(t, t.source)

                    async with app.run_test(size=size) as pilot:
                        await pilot.press(*steps)
                        await show_long_banner(pilot)
                        app.screen.query_one('#reduced').display = True
                        await pilot.pause()
                        ret = places(app)

                    t.assertEqual(ret, expected)

    async def test_banner_keys(t) -> None:
        app = todo_app(t, t.source)
        ret, rows = [], []

        async with app.run_test(size=(30, 24)) as pilot:
            await pilot.press(*EDIT)
            banner = await show_long_banner(pilot)
            form = app.screen.query_one('FormScroll')
            for key in ('ctrl+down', 'ctrl+down', 'ctrl+up', 'ctrl+up'):
                await pilot.press(key)
                await pilot.pause()
                ret.append(round(banner.scroll_offset.y))
                rows.append(round(form.scroll_offset.y))

        t.assertEqual(ret, [1, 2, 1, 0])
        t.assertEqual(rows, [0, 0, 0, 0])

    async def test_help(t) -> None:
        # The help covers the banner too, and all but the last two rows. It
        # moves no part below it.
        app = todo_app(t, t.source)
        ret = []

        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press(*EDIT)
            await show_long_banner(pilot)
            before = places(app)
            await pilot.press('?')
            await pilot.pause()
            during = places(app)
            for size in SIZES:
                await pilot.resize_terminal(*size)
                ret.append(panel(app))

        t.assertEqual(during, before)
        t.assertEqual(ret, [Region(0, 0, x, y - 2) for x, y in SIZES])

    async def test_help_after_scroll(t) -> None:
        # The parts of a form need more rows than this terminal has.
        app = todo_app(t, t.source)

        async with app.run_test(size=(30, 6)) as pilot:
            await pilot.press(*EDIT)
            await show_long_banner(pilot)
            app.screen.query_one('#reduced').display = True
            await pilot.pause()
            rows = await scroll_parts(pilot)
            await pilot.press('?')
            await pilot.pause()
            help_top = app.screen.query_one('FormHelp').region.y

        t.assertGreater(rows, 0)
        t.assertEqual(help_top, 0)


async def show_long_banner(pilot: Pilot[None]) -> Banner:
    """Fill the banner with more rows than any screen has."""
    banner = pilot.app.screen.query_one(Banner)
    banner.show('text ' * 1000)
    await pilot.pause()
    return banner


async def scroll_parts(pilot: Pilot[None]) -> int:
    """Scroll the parts of a form that have no room, and give the rows."""
    around = pilot.app.screen.query_one('#reduced').parent
    assert isinstance(around, Widget)
    around.scroll_to(y=2, animate=False)
    await pilot.pause()
    return round(around.scroll_offset.y)


def places(app: TodoApp) -> list[tuple[int, int]]:
    """The first row and the height of each part of the screen."""
    regions = [app.screen.query_one(part).region for part in PARTS]
    return [(region.y, region.height) for region in regions]
