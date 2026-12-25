"""The text that the terminal UI shows. This module imports no Textual."""


def one_line(text: str) -> str:
    """Replace each character that can end the line or steer a terminal.

    Parameters
    ----------
    text : str
        Text from outside the program, such as a path or an error message.

    Returns
    -------
    str
        The text on one line, with U+FFFD for each replaced character.
    """
    raise NotImplementedError
