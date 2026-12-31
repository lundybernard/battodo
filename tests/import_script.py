"""A run of `scripts/import_lists.py`, and the files of its source.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

import sys
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from runpy import run_path
from typing import Any
from unittest.mock import patch

from battodo.journal import Journal
from battodo.list_text import ListText
from battodo.projection import Projection

SCRIPT = Path(__file__).parents[1] / 'scripts' / 'import_lists.py'
REFUSED = 'refused, no list or journal is written'


def run_script(*args: str, script: Path = SCRIPT) -> tuple[str, str, Any]:
    """Run the script, or another one. Returns stdout, stderr and exit code.

    The code of a refusal is its message, which Python prints on stderr,
    with exit code 1. The code is None when the script ends by itself.
    """
    out, err = StringIO(), StringIO()
    with (
        patch.object(sys, 'argv', [str(script), *args]),
        redirect_stdout(out),
        redirect_stderr(err),
    ):
        try:
            run_path(str(script), run_name='__main__')
        except SystemExit as exit:
            return out.getvalue(), err.getvalue(), exit.code
    return out.getvalue(), err.getvalue(), None


def write_files(source: Path, **texts: str) -> None:
    """Write each text to the file of the list that carries its name."""
    for name, text in texts.items():
        (source / f'{name}.md').write_bytes(text.encode())


def files(source: Path) -> dict[str, str]:
    """The text of each list file, by the name of the list."""
    return {
        path.stem: path.read_bytes().decode() for path in source.glob('*.md')
    }


def journal_texts(source: Path) -> dict[str, str]:
    """The text that the journal gives for each list."""
    lists = Projection(Journal(source).events).lists
    return {name: ListText(state).text for name, state in lists.items()}


def tree(directory: Path) -> dict[str, bytes]:
    """The bytes of each file below the directory, by its relative path."""
    return {
        str(path.relative_to(directory)): path.read_bytes()
        for path in directory.rglob('*')
            if path.is_file()
    }  # fmt: skip
