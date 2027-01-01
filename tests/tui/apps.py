"""The application that the tests of the terminal UI drive.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from asyncio import get_running_loop
from collections.abc import Awaitable, Callable, Sequence
from functools import partial
from typing import Any
from unittest import TestCase
from unittest.mock import Mock, patch

from textual.app import App
from textual.pilot import Pilot
from textual.screen import Screen
from textual.widget import Widget

from battodo.conf import get_config
from battodo.tui.app import TodoApp
from battodo.tui.line_list import LineList
from battodo.tui.session import Session
from battodo.tui.tests.pinned_labels import pin_labels
from tests.config_files import enter_search_dirs
from tests.environment import CLOCK, NOW, SOURCE_VAR, isolate_environ
from tests.pinned_keys import pin_keys

from .quiet import quiet

# The time between two repaints, in seconds: `quiet` waits for the next one.
# A test that needs the period of Textual to catch its fault sets it, as
# `ListScreenTests.test_fast_keys` does.
_REPAINT_PERIOD = 0.001


def todo_app(t: TestCase, source: object, **settings: str) -> TodoApp:
    """The application of `table_app`, with the keys that the tests press."""
    pin_keys(t)
    return table_app(t, source, **settings)


def table_app(t: TestCase, source: object, **settings: str) -> TodoApp:
    """The application on the directory `source`, at the time `NOW`.

    It takes the keys of the key table as it stands, and the labels that the
    tests expect. Each of `settings` is an item of the view configuration, such
    as `top`.
    """
    pin_labels(t)
    _, _, config_home = enter_search_dirs(t)
    values = {'XDG_CONFIG_HOME': str(config_home), SOURCE_VAR: str(source)}
    for name, value in settings.items():
        values[f'BATTODO_VIEW_{name.upper()}'] = value
    t.enterContext(isolate_environ(values))
    # A test with subtests builds several applications, and `autospec`
    # refuses a clock that is patched already.
    clock = Mock(spec=['now'], now=Mock(spec=['__call__'], return_value=NOW))
    t.enterContext(patch(CLOCK, clock))
    t.enterContext(patch('textual.screen.UPDATE_PERIOD', _REPAINT_PERIOD))
    app = TodoApp(Session(get_config()))
    # A scroll then ends within the key press that starts it.
    app.animation_level = 'none'
    # The test case turns on the debug mode of the loop, which slows each test.
    get_running_loop().set_debug(False)
    use_wait(t, partial(quiet, app))
    return app


def use_wait(t: TestCase, wait: Callable[..., Awaitable[None]]) -> None:
    """End each key press, and each pause without a time, with `wait`.

    A test gives `wait_for_idle` of Textual for a screen that never rests.
    """
    for module in ('app', 'pilot'):
        t.enterContext(patch(f'textual.{module}.wait_for_idle', wait))


def rendered(widget: Widget) -> list[str]:
    """Each line of `widget` as the terminal gets it, padding included."""
    return [widget.render_line(y).text for y in range(widget.size.height)]


def style(widget: Widget, y: int) -> str:
    """The text style of the first word on the line `y` of `widget`."""
    return styles(widget, y)[0]


def styles(widget: Widget, y: int) -> list[str]:
    """The text style of each part of the line `y` of `widget`."""
    names = ('bold', 'dim', 'underline')
    return [
        ' '.join(name for name in names if getattr(part.style, name))
        for part in widget.render_line(y)
            if part.text.strip()
    ]  # fmt: skip


def toned(widget: Widget, y: int) -> list[str]:
    """Each text on the line `y` of `widget` in another style than its start."""
    texts = [part for part in widget.render_line(y) if part.text.strip()]
    # The style of a part also holds its place on the line.
    looks = [
        part.style and part.style.clear_meta_and_links() for part in texts
    ]
    return [
        part.text
        for part, look in zip(texts, looks)
            if look != looks[0]
    ]  # fmt: skip


def shown(app: App[None], selector: str) -> str:
    """The lines with text of the one widget that `selector` names.

    The lines of each widget inside it follow its own.
    """
    outer = app.screen.query_one(selector)
    lines = [
        line.rstrip()
        for widget in (outer, *outer.query('*'))
        for line in rendered(widget)
    ]
    return '\n'.join(line for line in lines if line)


def painted(app: App[None], selector: str) -> str:
    """The part of the screen that the widget `selector` names stands on.

    `shown` renders the widget, also a line that the screen does not hold.
    """
    region = app.screen.query_one(selector).region
    strips = app.screen._compositor.render_strips()
    lines = [strip.text[region.x : region.right] for strip in strips]
    return '\n'.join(lines[region.y : region.bottom])


async def footer(pilot: Pilot[None]) -> list[str]:
    """Each key that the footer names, with what the key does.

    A key that stands outside the terminal has no text.
    """
    await pilot.pause()
    screen = pilot.app.screen
    return [
        ''.join(rendered(key)).strip()
        if screen.region.contains_region(key.region)
        else ''
        for key in screen.query('FooterKey')
    ]


async def copied(
    app: App[None],
    keys: Sequence[str],
    selector: str,
    drag: tuple[tuple[int, int], tuple[int, int]],
    widths: Sequence[int] = (40,),
) -> tuple[str, int | None]:
    """What `ctrl+c` copies after a `drag` over the widget `selector`.

    `keys` open its screen. The screen has the first of `widths` at the drag,
    then each other one. The second value is None if the program still runs.
    """
    width, *later = widths
    start, end = drag
    async with app.run_test(size=(width, 50)) as pilot:
        await pilot.press(*keys)
        await pilot.pause()
        widget = app.screen.query_one(selector)
        await pilot.mouse_down(widget, offset=start)
        await pilot.hover(widget, offset=end)
        await pilot.mouse_up(widget, offset=end)
        for each in later:
            await pilot.resize_terminal(each, 50)
        await pilot.press('ctrl+c')
        return app.clipboard, app.return_code


def action_of(page: Screen[Any], row: str) -> str:
    """The action that the key of `row` of the key table has on `page`.

    Textual runs an action without a method as nothing, so a test that writes
    the name of an action can pass without a check.
    """
    (action,) = {
        each.binding.action
        for each in page.active_bindings.values()
            if each.binding.id == row
    }  # fmt: skip
    return action


def cursor(app: App[None]) -> str:
    """The text of the line under the cursor."""
    lines = app.screen.query_one(LineList)
    if lines.highlighted is None:
        return ''
    return lines.render_line(lines.highlighted).text.strip()
