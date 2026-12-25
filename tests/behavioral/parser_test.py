"""Behavioral tests for the edges of a list file, through a read or a write."""

from json import loads
from typing import Any
from unittest import TestCase

from battodo.lib import complete_item, get_item, get_view
from battodo.present import ItemJsonView
from tests.environment import NOW, configured
from tests.import_script import files
from tests.sources import source_dir


class GetItemTests(TestCase):
    """Behavioral tests for battodo.lib.get_item, on the edges of a list.

    `get_view` shows that each edge adds no top-level task.
    """

    def setUp(t) -> None:
        t.source = source_dir(t)
        t.conf: Any = configured(
            {'source_dir': str(t.source), 'format': 'json'}
        )

    def test_description(t) -> None:
        with t.subTest('a ### heading in Open is a line of the task above'):
            # Suspect: #126 decides this edge.
            t.write(
                '## Open\n\n- [ ] Parent task [P:1]\n### Sub heading\n'
                '- [ ] Next task [P:2]\n'
            )

            ret = t.item('Parent task')
            titles = t.titles()

            t.assertEqual(ret['description'], '### Sub heading')
            t.assertEqual(titles, ['Next task', 'Parent task'])

        with t.subTest('a comment tail on its own line is a description'):
            # Suspect: #126 decides this edge.
            t.write('## Open\n\n- [ ] Parent task [P:1]\n<!-- one\ntwo -->\n')

            ret = t.item('Parent task')
            titles = t.titles()

            t.assertEqual(ret['description'], 'two -->')
            t.assertEqual(titles, ['Parent task'])

        with t.subTest('a note line before any task is dropped'):
            t.write(
                '## Open\n\nA note line before any task.\n'
                '- [ ] First task [P:1]\n'
            )

            ret = t.item('First task')
            titles = t.titles()

            t.assertIsNone(ret['description'])
            t.assertEqual(titles, ['First task'])

    def test_subtasks(t) -> None:
        with t.subTest('indents 0, 4, 2 make the 4 and the 2 children of 0'):
            t.write(
                '## Open\n\n- [ ] Parent task [P:1]\n'
                '    - [ ] Deep child\n  - [ ] Shallow child\n'
            )

            ret = t.item('Parent task')
            titles = t.titles()

            subtasks = [task['title'] for task in ret['subtasks']]
            t.assertEqual(subtasks, ['Deep child', 'Shallow child'])
            t.assertEqual(titles, ['Parent task'])

    def write(t, text: str) -> None:
        """Write the one list of the source."""
        (t.source / 'a-list.md').write_text(text)

    def item(t, selector: str) -> dict[str, Any]:
        """The item that `selector` names."""
        item = get_item(t.conf, NOW, selector=selector)
        return loads(ItemJsonView(item).json)

    def titles(t) -> list[str]:
        """The titles of the top-level tasks, the highest rank first."""
        view = loads(get_view(t.conf, NOW, show_all=True))
        (category,) = view['categories']
        return [task['title'] for task in category['tasks']]


class CompleteItemTests(TestCase):
    """Behavioral tests for battodo.lib.complete_item, on the list it writes."""

    def test_blank_lines(t) -> None:
        with t.subTest('a blank on either side leaves one blank behind'):
            source = source_dir(t)
            (source / 'a-list.md').write_text(
                '# A heading\n\n## Open\n\n\n- [ ] First task [P:1]\n\n\n\n'
                '- [ ] Second task [P:2]\n\n## Done\n'
            )
            conf: Any = configured({'source_dir': str(source)})

            complete_item(conf, NOW, selector='Second task')

            t.assertEqual(
                files(source)['a-list'],
                '# A heading\n\n## Open\n\n\n- [ ] First task [P:1]\n\n\n\n'
                '## Done\n',
            )
