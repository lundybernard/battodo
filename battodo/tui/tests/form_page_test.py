from unittest import TestCase

from ..form_page import Addition, Block, Entry, FormPage


class FormPageTests(TestCase):
    """Unit tests for battodo.tui.form_page.FormPage."""

    def setUp(t) -> None:
        t.page = FormPage(Addition('a\tlist'), 'agent\x1b')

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

    def test_filled(t) -> None:
        texts = {'title': 'A\x1b', 'due': 'b', 'priority': 'c', 'tags': 'd'}
        ret = t.page.filled(texts)
        t.assertEqual(ret, Addition('a\tlist', 'A\x1b', 'b', 'c', 'd'))
