"""Contract test for the import boundary of the CLI.

Every code path a UI executes runs through `battodo.lib`, so the CLI
imports that interface, the presenters, and nothing else of the package
except the wiring `ALLOWED` names. The source is read rather than the
loaded module: an import inside a function body binds the collaborator
all the same.

No module below the CLI prints, because the front end shows the warnings of
a receipt.
"""

import ast
from collections.abc import Iterator
from importlib.util import resolve_name
from pathlib import Path
from unittest import TestCase

import battodo

PACKAGE = 'battodo'
ROOT = Path(battodo.__file__).parent
# The interface, the presenters, the modules of the CLI itself, and the
# wiring a UI starts itself with: the configuration it resolves, the
# display strings, the display filter, and the logging setup. Wiring is not
# domain surface, so it does not pass through lib.
ALLOWED = frozenset(
    {'lib', 'present', 'cli', 'conf', 'messages', 'shown_text', 'logconf'}
)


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


def imported_modules(source: str, parent: str) -> set[str]:
    """The package modules `source` imports, by first component."""
    return {
        path.split('.')[1]
        for node in ast.walk(ast.parse(source))
        for path in reached(node, parent)
        if path.split('.')[0] == PACKAGE and '.' in path
    }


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


class CliImportBoundaryTests(TestCase):
    """Contract tests for the imports of battodo.cli."""

    def test_imports(t):
        imported = {
            name: imported_modules(source, name.rpartition('.')[0])
            for name, source in modules().items()
                if name.split('.')[1:2] == ['cli']
        }  # fmt: skip

        for name, imports in imported.items():
            with t.subTest(name):
                t.assertEqual(imports - ALLOWED, set())

        with t.subTest('the reader finds the import of the interface'):
            found = set().union(*imported.values())
            t.assertIn('lib', found)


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
