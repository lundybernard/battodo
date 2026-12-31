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
WIDGET_MODULES = (
    'app',
    'command_line',
    'fields_pane',
    'form_box',
    'form_event',
    'form_field',
    'form_help',
    'form_rows',
    'forms',
    'fresh_screen',
    'help_pane',
    'history_pane',
    'line_pane',
    'line_screen',
    'page_message',
    'page_screen',
    'pane_screen',
    'question_screen',
    'screens',
    'task_pane',
    'task_text',
)


class TextualImportTests(TestCase):
    """Contract test for each module of the package, its tests included."""

    def test_importers(t) -> None:
        imports = package_imports()
        widgets = {f'battodo.tui.{name}' for name in WIDGET_MODULES}
        for name, expected in (
            ('textual', widgets),
            ('textual.markup', set()),
            ('textual.widgets.Markdown', set()),
            ('textual.widgets.MarkdownViewer', set()),
            ('textual.widgets._markdown', set()),
            ('textual.widgets._markdown_viewer', set()),
            ('battodo.tui.app', {'battodo.tui.run'}),
            (
                'battodo.tui.command_line',
                {
                    'battodo.tui.app',
                    'battodo.tui.forms',
                    'battodo.tui.page_screen',
                    'battodo.tui.pane_screen',
                },
            ),
            ('battodo.tui.fields_pane', {'battodo.tui.forms'}),
            (
                'battodo.tui.form_box',
                {
                    'battodo.tui.fields_pane',
                    'battodo.tui.form_field',
                    'battodo.tui.form_rows',
                },
            ),
            (
                'battodo.tui.form_event',
                {
                    'battodo.tui.app',
                    'battodo.tui.form_help',
                    'battodo.tui.forms',
                },
            ),
            (
                'battodo.tui.form_field',
                {'battodo.tui.form_rows', 'battodo.tui.forms'},
            ),
            (
                'battodo.tui.form_help',
                {'battodo.tui.fields_pane', 'battodo.tui.forms'},
            ),
            (
                'battodo.tui.form_rows',
                {
                    'battodo.tui.fields_pane',
                    'battodo.tui.form_help',
                    'battodo.tui.forms',
                },
            ),
            ('battodo.tui.forms', {'battodo.tui.app'}),
            (
                'battodo.tui.fresh_screen',
                {
                    'battodo.tui.app',
                    'battodo.tui.command_line',
                    'battodo.tui.form_box',
                    'battodo.tui.form_field',
                    'battodo.tui.forms',
                    'battodo.tui.line_screen',
                    'battodo.tui.page_screen',
                    'battodo.tui.pane_screen',
                    'battodo.tui.question_screen',
                    'battodo.tui.screens',
                    'battodo.tui.task_pane',
                },
            ),
            (
                'battodo.tui.help_pane',
                {'battodo.tui.app', 'battodo.tui.pane_screen'},
            ),
            (
                'battodo.tui.history_pane',
                {'battodo.tui.pane_screen', 'battodo.tui.task_pane'},
            ),
            (
                'battodo.tui.line_pane',
                {'battodo.tui.line_screen', 'battodo.tui.pane_screen'},
            ),
            ('battodo.tui.line_screen', {'battodo.tui.app'}),
            (
                'battodo.tui.page_message',
                {
                    'battodo.tui.app',
                    'battodo.tui.command_line',
                    'battodo.tui.forms',
                    'battodo.tui.line_pane',
                    'battodo.tui.line_screen',
                    'battodo.tui.page_screen',
                    'battodo.tui.pane_screen',
                    'battodo.tui.task_pane',
                },
            ),
            (
                'battodo.tui.page_screen',
                {
                    'battodo.tui.app',
                    'battodo.tui.fields_pane',
                    'battodo.tui.form_box',
                    'battodo.tui.form_field',
                    'battodo.tui.form_help',
                    'battodo.tui.forms',
                    'battodo.tui.help_pane',
                    'battodo.tui.history_pane',
                    'battodo.tui.line_pane',
                    'battodo.tui.line_screen',
                    'battodo.tui.pane_screen',
                    'battodo.tui.question_screen',
                    'battodo.tui.screens',
                    'battodo.tui.task_pane',
                    'battodo.tui.task_text',
                },
            ),
            (
                'battodo.tui.pane_screen',
                {'battodo.tui.app', 'battodo.tui.line_screen'},
            ),
            ('battodo.tui.question_screen', {'battodo.tui.app'}),
            (
                'battodo.tui.screens',
                {
                    'battodo.tui.line_pane',
                    'battodo.tui.line_screen',
                    'battodo.tui.pane_screen',
                },
            ),
            (
                'battodo.tui.task_pane',
                {
                    'battodo.tui.app',
                    'battodo.tui.line_pane',
                    'battodo.tui.pane_screen',
                },
            ),
            ('battodo.tui.task_text', {'battodo.tui.task_pane'}),
        ):
            with t.subTest(name):
                ret = {
                    module
                    for module, path in imports
                        if f'{path}.'.startswith(f'{name}.')
                }  # fmt: skip
                t.assertEqual(ret, expected)

    def test_rich(t) -> None:
        ret = {
            (module, path)
            for module, path in package_imports()
                if path.split('.')[0] == 'rich'
        }  # fmt: skip
        t.assertEqual(
            ret,
            {
                ('battodo.tui.form_field', 'rich.highlighter.Highlighter'),
                ('battodo.tui.form_field', 'rich.text.Text'),
            },
        )

    def test_attributes(t) -> None:
        attributes = package_attributes()
        t.assertIn(('page_screen.py', 'format_title'), attributes)
        for name in (
            'Markdown',
            'MarkdownViewer',
            'from_markup',
            'from_ansi',
            'render_str',
        ):
            with t.subTest(name):
                ret = {module for module, found in attributes if found == name}
                t.assertEqual(ret, set())

    def test_notify(t) -> None:
        # Textual reads the text of a notification as markup by default.
        for call, expected in (
            ('app.notify(text)', 1),
            ('app.notify(text, markup=True)', 1),
            ('app.notify(text, markup=flag)', 1),
            ('app.notify(text, **options)', 1),
            ('app.notify(text, markup=False)', 0),
        ):
            with t.subTest(call):
                ret = marked_notices(call)
                t.assertEqual(ret, expected)
        for path in ROOT.rglob('*.py'):
            with t.subTest(path.name):
                ret = marked_notices(path.read_text(encoding='utf-8'))
                t.assertEqual(ret, 0)


def marked_notices(source: str) -> int:
    """The count of the `notify` calls that can read their text as markup."""
    options = [
        {keyword.arg: ast.unparse(keyword.value) for keyword in node.keywords}
        for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == 'notify'
    ]  # fmt: skip
    return sum(each.get('markup') != 'False' for each in options)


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
