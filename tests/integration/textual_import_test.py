"""Contract test for the modules that import Textual.

An install without the extra `tui` runs the unit suite, so only a widget
module imports Textual, and only the entry point imports a widget module.
A widget that reads its text as Markdown would make a link of task text.
The source is read, because an import inside a function body counts too.
"""

import ast
from pathlib import Path
from unittest import TestCase

import battodo
from tests.integration.cli_boundary_test import reached

ROOT = Path(battodo.__file__).parent
WIDGET_MODULES = ('app', 'forms', 'screens')


class TextualImportTests(TestCase):
    """Contract test for each module of the package, its tests included."""

    def test_importers(t) -> None:
        imports = package_imports()
        widgets = {f'battodo.tui.{name}' for name in WIDGET_MODULES}
        for name, expected in (
            ('textual', widgets),
            ('rich', set()),
            ('textual.markup', set()),
            ('textual.widgets.Markdown', set()),
            ('textual.widgets.MarkdownViewer', set()),
            ('textual.widgets._markdown', set()),
            ('textual.widgets._markdown_viewer', set()),
            ('battodo.tui.app', {'battodo.tui.run'}),
            ('battodo.tui.forms', {'battodo.tui.app'}),
            ('battodo.tui.screens', {'battodo.tui.app', 'battodo.tui.forms'}),
        ):
            with t.subTest(name):
                ret = {
                    module
                    for module, path in imports
                        if f'{path}.'.startswith(f'{name}.')
                }  # fmt: skip
                t.assertEqual(ret, expected)

    def test_attributes(t) -> None:
        attributes = package_attributes()
        t.assertIn(('screens.py', 'format_title'), attributes)
        for name in ('Markdown', 'MarkdownViewer', 'from_markup'):
            with t.subTest(name):
                ret = {module for module, found in attributes if found == name}
                t.assertEqual(ret, set())


def package_imports() -> set[tuple[str, str]]:
    """Each module of the package, with each dotted path that it imports."""
    return {
        (module, found)
        for path in ROOT.rglob('*.py')
        for module, found in module_imports(path)
    }


def package_attributes() -> set[tuple[str, str]]:
    """Each file of the package, with each attribute that its code reads."""
    return {
        (path.name, node.attr)
        for path in ROOT.rglob('*.py')
        for node in ast.walk(ast.parse(path.read_text(encoding='utf-8')))
            if isinstance(node, ast.Attribute)
    }  # fmt: skip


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
