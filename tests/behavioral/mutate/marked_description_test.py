"""Behavioral tests for a description that holds the parked marker."""

from typing import Any
from unittest import TestCase

from battodo.lib import get_lists, get_view, update_item
from tests.environment import configured
from tests.import_script import files
from tests.samples import TODAY_MORNING
from tests.sources import source_dir, write

MARKER = 'battodo:parked'


class MarkedDescriptionTests(TestCase):
    """Behavioral tests for battodo.lib.update_item, with the marker."""

    def test_parked(t) -> None:
        """A description line is no loose line of its list: it parks no list."""
        for line in (MARKER, f'See <!-- {MARKER} --> here'):
            for parked, shown in (
                (False, ['a-list', 'b-list']),
                (True, ['b-list']),
            ):
                with t.subTest(line, parked=parked):
                    source = source_dir(t)
                    task = '- [ ] A task [ID:ta01ab]'
                    write(source, 'a-list', task, parked=parked)
                    write(source, 'b-list', '- [ ] Another task')
                    conf: Any = configured({'source_dir': str(source)})

                    update_item(
                        conf,
                        TODAY_MORNING,
                        front_end='tui',
                        selector='ta01ab',
                        description=f'A line\n{line}',
                    )
                    lists = get_lists(conf, TODAY_MORNING)
                    view = get_view(conf, TODAY_MORNING, show_all=True)

                    states = {each.name: each.todo.parked for each in lists}
                    names = sorted(each.name for each in view.categories)
                    t.assertIn(f'      {line}\n', files(source)['a-list'])
                    t.assertEqual(states, {'a-list': parked, 'b-list': False})
                    t.assertEqual(names, shown)
