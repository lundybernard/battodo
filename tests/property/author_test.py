"""Property tests for the configured name of a writer.

The rule here is a second statement of the one in battodo.author: a set
of characters and a length, in place of a pattern.
"""

from string import ascii_letters, digits
from typing import Any
from unittest import TestCase

from hypothesis import given
from hypothesis import strategies as st

from battodo.journal import Journal
from battodo.lib import RefusalError, create_list
from tests.environment import configured
from tests.sources import held, temporary_source

FIRST = {*ascii_letters, *digits, '_'}
ALLOWED = FIRST | {*'.@+-'}
# An empty value counts as absent, so no drawn name is empty.
fit_texts = st.text(sorted(ALLOWED), min_size=1, max_size=70)
# With no argument, `characters` draws a lone surrogate too.
any_texts = st.text(st.characters(), min_size=1)
near_texts = st.tuples(fit_texts, st.characters()).map(''.join)


class ActorTests(TestCase):
    """Property tests for battodo.lib.create_list, with a drawn `actor`."""

    @given(st.one_of(fit_texts, near_texts, any_texts))
    def test_actor(t, actor: str) -> None:
        fits = (
            len(actor) <= 64
            and actor[0] in FIRST
            and ALLOWED.issuperset(actor)
        )
        with temporary_source() as source:
            conf: Any = configured({'source_dir': str(source), 'actor': actor})
            before = held(source)

            try:
                create_list(conf, front_end='cli', list_name='a-list')
            except RefusalError as refusal:
                t.assertEqual(refusal.field, 'actor')
                t.assertFalse(fits)
                t.assertEqual(held(source), before)
            else:
                (record,) = Journal(source).events
                t.assertTrue(fits)
                t.assertEqual(record['metadata']['actor'], actor)
