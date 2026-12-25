"""Contract test for the import boundary of the CLI.

Every code path a UI executes runs through `battodo.lib`, so the CLI
imports that interface, the presenters, and nothing else of the package
except the wiring `ALLOWED` names. The source is read rather than the
loaded module: an import inside a function body binds the collaborator
all the same.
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
# display strings, and the logging setup. Wiring is not domain surface,
# so it does not pass through lib.
ALLOWED = frozenset({'lib', 'present', 'cli', 'conf', 'messages', 'logconf'})


def cli_modules() -> dict[str, str]:
    """The source of each CLI module, without its tests, by dotted name."""
    names = {
        path: path.relative_to(ROOT.parent).with_suffix('').parts
        for path in ROOT.rglob('*.py')
    }
    return {
        '.'.join(parts): path.read_text(encoding='utf-8')
        for path, parts in names.items()
            if parts[1] == 'cli'
            and 'tests' not in parts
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


class CliImportBoundaryTests(TestCase):
    """Contract tests for the imports of battodo.cli."""

    def test_imports(t):
        imported = {
            name: imported_modules(source, name.rpartition('.')[0])
            for name, source in cli_modules().items()
        }

        for name, modules in imported.items():
            with t.subTest(name):
                t.assertEqual(modules - ALLOWED, set())

        with t.subTest('the reader finds the import of the interface'):
            found = set().union(*imported.values())
            t.assertIn('lib', found)
