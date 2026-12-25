from unittest import TestCase

from ..form_page import Block, FormPage
from ..task_page import Entry


class FormPageTests(TestCase):
    """Unit tests for battodo.tui.form_page.FormPage."""

    def setUp(t) -> None:
        t.page = FormPage('a\tlist', 'agent\x1b')

    def test_target(t) -> None:
        ret = t.page.target
        entry = Entry('List         ', 'a\ufffdlist')
        t.assertEqual(ret, Block('New task', (entry,)))

    def test_writer(t) -> None:
        ret = t.page.writer
        label = 'The name is a label that the writing program supplied.'
        entries = (
            Entry('Recorded as  ', 'agent\ufffd'),
            Entry('             ', label),
            Entry('             ', 'It does not prove who wrote the record.'),
        )
        t.assertEqual(ret, Block('Writer', entries))
