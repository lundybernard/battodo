"""Contract test for the import boundary of the CLI.

Every code path a UI executes runs through `battodo.lib`, so the CLI
imports that interface, the presenters, and nothing else of the package
except the wiring `ALLOWED` names. The source is read rather than the
loaded module: an import inside a function body binds the collaborator
all the same.
"""

import ast
from unittest import TestCase

from tests.integration.cli_boundary_test import modules, reached

PACKAGE = 'battodo'
# The interface, the presenters, the modules of the CLI itself, and the
# wiring a UI starts itself with: the configuration it resolves, the
# display strings, and the logging setup. Wiring is not domain surface,
# so it does not pass through lib.
ALLOWED = frozenset({'lib', 'present', 'cli', 'conf', 'messages', 'logconf'})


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
            for name, source in modules().items()
                if name.split('.')[1:2] == ['cli']
        }  # fmt: skip

        for name, imports in imported.items():
            with t.subTest(name):
                t.assertEqual(imports - ALLOWED, set())

        with t.subTest('the reader finds the import of the interface'):
            found = set().union(*imported.values())
            t.assertIn('lib', found)
