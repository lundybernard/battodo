"""Contract test for the modules that import Textual.

An install without the extra `tui` runs the unit suite, so only a widget
module imports Textual, and only the entry point imports a widget module.
The source is read, because an import inside a function body counts too.
"""

import ast
from pathlib import Path
from unittest import TestCase

import battodo
from tests.integration.cli_boundary_test import reached

ROOT = Path(battodo.__file__).parent


class TextualImportTests(TestCase):
    """Contract test for each module of the package, its tests included."""

    def test_importers(t) -> None:
        imports = package_imports()
        for name, expected in (
            ('textual', {'battodo.tui.app', 'battodo.tui.screens'}),
            ('rich', set()),
            ('battodo.tui.app', {'battodo.tui.run'}),
            ('battodo.tui.screens', {'battodo.tui.app'}),
        ):
            with t.subTest(name):
                ret = {
                    module
                    for module, path in imports
                        if f'{path}.'.startswith(f'{name}.')
                }  # fmt: skip
                t.assertEqual(ret, expected)


def package_imports() -> set[tuple[str, str]]:
    """Each module of the package, with each dotted path that it imports."""
    return {
        (module, found)
        for path in ROOT.rglob('*.py')
        for module, found in module_imports(path)
    }


def module_imports(path: Path) -> set[tuple[str, str]]:
    """The module at `path`, with each dotted path that it imports."""
    parts = path.relative_to(ROOT.parent).with_suffix('').parts
    module, package = '.'.join(parts), '.'.join(parts[:-1])
    tree = ast.parse(path.read_text(encoding='utf-8'))
    return {
        (module, found)
        for node in ast.walk(tree)
        for found in reached(node, package)
    }
