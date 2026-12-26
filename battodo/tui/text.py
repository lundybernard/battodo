"""The text that the terminal UI shows. This module imports no Textual."""

from ..shown_text import in_place, in_place_lines, many_lines, one_line

__all__ = [
    'error_text',
    'in_place',
    'in_place_lines',
    'many_lines',
    'one_line',
    'shortened',
]


def shortened(text: str, limit: int) -> str:
    """The start and the end of a text that is longer than `limit`.

    A message ends with what the user does next, so its end stays. Filter
    the result, because a cut can part two characters that belong together.
    """
    if len(text) <= limit:
        return text
    half = limit // 2
    return f'{text[:half]}…{text[-half:]}'


def error_text(error: Exception) -> str:
    """The text of an error, or its type where it has no text."""
    return str(error) or type(error).__name__
