"""Contract test for the terminal boundary below the CLI.

No module below the CLI prints, because the front end shows the warnings of
a receipt.
"""

import ast
from collections.abc import Iterator
from importlib.util import resolve_name
from pathlib import Path
from unittest import TestCase

import battodo

ROOT = Path(battodo.__file__).parent


def modules() -> dict[str, str]:
    """The source of each module, without its tests, by dotted name."""
    names = {
        path: path.relative_to(ROOT.parent).with_suffix('').parts
        for path in ROOT.rglob('*.py')
    }
    return {
        '.'.join(parts): path.read_text(encoding='utf-8')
        for path, parts in names.items()
            if 'tests' not in parts
    }  # fmt: skip


def reached(node: ast.AST, parent: str) -> Iterator[str]:
    """Every dotted path one import statement of a module reaches.

    `parent` is the package that holds the module.
    """
    if isinstance(node, ast.Import):
        yield from (alias.name for alias in node.names)
    elif isinstance(node, ast.ImportFrom):
        name = '.' * node.level + (node.module or '')
        root = resolve_name(name, parent)
        yield from (f'{root}.{alias.name}' for alias in node.names)


def written_streams(source: str) -> set[str]:
    """The names by which `source` writes to the terminal."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        match node:
            case ast.Name(id='print'):
                found.add('print')
            case (
                ast.Attribute(attr='stdout' | 'stderr' as name)
                | ast.alias(name='stdout' | 'stderr' as name)
            ):
                found.add(name)
    return found


class TerminalBoundaryTests(TestCase):
    """Contract tests for the modules below battodo.cli."""

    def test_streams(t):
        sources = modules()
        below = {
            name: source
            for name, source in sources.items()
                if name.split('.')[1:2] != ['cli']
        }  # fmt: skip

        for name, source in below.items():
            with t.subTest(name):
                t.assertEqual(written_streams(source), set())

        with t.subTest('the reader finds both streams of the CLI'):
            streams = [
                written_streams(source)
                for name, source in sources.items()
                    if name not in below
            ]  # fmt: skip

            found = set().union(*streams)

            t.assertEqual(found, {'print', 'stderr'})
