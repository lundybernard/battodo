from unittest import TestCase

from ..outcome import (
    Outcome,
    RefusalError,
    field_word,
    progress_text,
    quoted,
    refusal_text,
    refused_field,
)
from .pinned_labels import pin_labels


class OutcomeTests(TestCase):
    """Unit tests for battodo.tui.outcome.Outcome."""

    def test_notices(t) -> None:
        for label, summary, expected in (
            ('a write that is done', 'done', ('done', 'a', 'b')),
            ('no write', '', ('a', 'b')),
        ):
            with t.subTest(label):
                outcome = Outcome(bool(summary), 'a-list', ('a', 'b'), summary)
                ret = outcome.notices
                t.assertEqual(ret, expected)


class QuotedTests(TestCase):
    """Unit tests for battodo.tui.outcome.quoted."""

    def test_length(t) -> None:
        for label, name, expected in (
            ('a short name', 'A task', "'A task'"),
            ('a long name', 'x' * 99 + 'y' * 99, f"'{'x' * 30}…{'y' * 30}'"),
        ):
            with t.subTest(label):
                ret = quoted(name)
                t.assertEqual(ret, expected)


class ProgressTextTests(TestCase):
    """Unit tests for battodo.tui.outcome.progress_text."""

    def test_text(t) -> None:
        ret = progress_text('closing')
        expected = (
            'closing: a quit waits for the end of this write, and no other '
            'write starts before it'
        )
        t.assertEqual(ret, expected)


class RefusalTextTests(TestCase):
    """Unit tests for battodo.tui.outcome.refusal_text."""

    def test_field(t) -> None:
        pin_labels(t)
        for label, error, expected in (
            ('no field', RefusalError('why'), 'why'),
            (
                'a field with another word in the UI',
                RefusalError('why', field='selector'),
                'id: why',
            ),
            (
                'the list',
                RefusalError('why', field='list_name'),
                'list: why',
            ),
            ('the effort', RefusalError('why', field='loe'), 'effort: why'),
            (
                'another field',
                RefusalError('why', field='actor'),
                'actor: why',
            ),
            ('an error of another type', OSError('why'), 'why'),
        ):
            with t.subTest(label):
                ret = refusal_text(error)
                t.assertEqual(ret, expected)


class FieldWordTests(TestCase):
    """Unit tests for battodo.tui.outcome.field_word."""

    def test_word(t) -> None:
        pin_labels(t)
        for field, expected in (
            ('selector', 'id'),
            ('list_name', 'list'),
            ('loe', 'effort'),
            ('text', 'note'),
            ('repeat', 'repeat'),
        ):
            with t.subTest(field):
                ret = field_word(field)
                t.assertEqual(ret, expected)


class RefusedFieldTests(TestCase):
    """Unit tests for battodo.tui.outcome.refused_field."""

    def test_field(t) -> None:
        for label, error, expected in (
            ('a refusal', RefusalError('why', field='due'), 'due'),
            ('a refusal of no field', RefusalError('why'), None),
            ('an error of another type', OSError('why'), None),
        ):
            with t.subTest(label):
                ret = refused_field(error)
                t.assertEqual(ret, expected)
