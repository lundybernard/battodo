"""The terminal UI is readable in each theme that Textual brings.

No test here holds the colour of a theme, so a theme can change its colours.
"""

from os import environ
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import patch

from rich.color import Color
from rich.color_triplet import ColorTriplet
from rich.style import Style
from textual.theme import BUILTIN_THEMES

from battodo.tui.app import TodoApp
from tests.pinned_keys import quick_tick
from tests.sources import source_dir, write

from .apps import todo_app
from .closes import (
    after_real_keys,
    key_at,
    no_burst_time,
    press_with_pause,
    settled,
)

ANSI = [name for name, theme in BUILTIN_THEMES.items() if theme.ansi]
RGB = [name for name, theme in BUILTIN_THEMES.items() if not theme.ansi]
# The least contrast of a text of normal size, by WCAG 2.2, level AA.
READABLE = 4.5
REFUSAL = 'is not closed'
HINT = 'to quit'
OVERDUE = 'OVERDUE'


class ThemeTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the colours of battodo.tui in each theme."""

    def setUp(t) -> None:
        quick_tick(t)
        # With this variable, Textual paints no colour.
        t.enterContext(patch.dict(environ))
        environ.pop('NO_COLOR', None)

    async def test_rgb(t) -> None:
        for theme in RGB:
            with t.subTest(theme=theme):
                styles = await painted_styles(t, theme)

                ratios = {
                    text: contrast(*rgb(style))
                    for text, style in styles.items()
                }
                low = {
                    text: round(ratio, 2)
                    for text, ratio in ratios.items()
                        if ratio < READABLE
                }  # fmt: skip
                t.assertEqual(low, {})

    async def test_ansi(t) -> None:
        """The terminal picks the colours, so no contrast is known."""
        for theme in ANSI:
            with t.subTest(theme=theme):
                styles = await painted_styles(t, theme)

                hidden = [text for text in styles if is_hidden(styles[text])]
                reverse = [text for text in styles if is_reverse(styles[text])]
                t.assertEqual((hidden, reverse), ([], [REFUSAL]))


async def painted_styles(
    t: IsolatedAsyncioTestCase, theme: str
) -> dict[str, Style]:
    """The style of a refusal, of a hint and of an overdue date in `theme`."""
    no_burst_time(t)
    source = source_dir(t)
    write(
        source,
        'a-list',
        '- [ ] A late task [P:3] [DUE:2026-08-01] [ID:ab12cd]',
        '- [ ] A task without an id [P:2]',
        '  - [ ] A step without an id',
    )
    app = todo_app(t, source)
    app.theme = theme
    start = after_real_keys()
    async with app.run_test(size=(80, 24)) as pilot:
        await press_with_pause(pilot, 'j', 'j', 'l', 'g', 'space')
        await settled(pilot)
        await pilot.press('escape')
        # The cursor goes from the last line to the heading, so it does not
        # stand on the overdue date.
        for time, key in ((0.0, 'j'), (0.125, 'q')):
            app.post_message(key_at(start + time, key))
        await settled(pilot)
        return {
            text: painted_style(app, text) for text in (REFUSAL, HINT, OVERDUE)
        }


def painted_style(app: TodoApp, text: str) -> Style:
    """The style of the first part of the screen that holds `text`."""
    for strip in app.screen._compositor.render_strips():
        for part in strip:
            if text in part.text and part.style:
                return part.style
    raise AssertionError(f'{text!r} is not on the screen')


def rgb(style: Style) -> tuple[ColorTriplet, ColorTriplet]:
    """The colour of the text, and that of its background."""
    text, back = style.color, style.bgcolor
    if not (text and text.triplet and back and back.triplet):
        raise AssertionError(f'{style} leaves a colour to the terminal')
    return text.triplet, back.triplet


def is_hidden(style: Style) -> bool:
    """Whether the text has the colour of its background.

    The default colour of a terminal is one colour for a text, and another
    one for a background.
    """
    color = style.color
    return color == style.bgcolor and not (color is None or color.is_default)


def is_reverse(style: Style) -> bool:
    """Whether the text is the reverse of a plain text on the page."""
    colors = {style.color, style.bgcolor}
    return bool(style.reverse) and colors == {Color.default()}


class ContrastTests(TestCase):
    """Unit tests for tests.tui.theme_test.contrast."""

    def test_ratio(t) -> None:
        white = ColorTriplet(255, 255, 255)
        for name, color, ratio in (
            ('grey', ColorTriplet(119, 119, 119), 4.48),
            ('red', ColorTriplet(255, 0, 0), 4.0),
            ('blue', ColorTriplet(0, 0, 255), 8.59),
        ):
            with t.subTest(name):
                dark_text = contrast(color, white)
                light_text = contrast(white, color)

                t.assertEqual(round(dark_text, 2), ratio)
                t.assertEqual(light_text, dark_text)


def contrast(one: ColorTriplet, two: ColorTriplet) -> float:
    """The contrast ratio of two colours by WCAG 2.2, from 1 to 21."""
    low, high = sorted((luminance(one), luminance(two)))
    return (high + 0.05) / (low + 0.05)


def luminance(color: ColorTriplet) -> float:
    """The relative luminance of a colour of sRGB, from 0 to 1."""
    red, green, blue = (linear(part) for part in color.normalized)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def linear(part: float) -> float:
    """The light of one part of a colour of sRGB."""
    return part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4
