"""Property test for the list files that writes generate from the journal."""

from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest import TestCase
from unittest.mock import patch

from hypothesis import given
from hypothesis import strategies as st

from battodo.author import Author
from battodo.lib import (
    add_item,
    annotate_item,
    complete_item,
    update_item,
)
from battodo.mutate.changeset import Changeset
from battodo.refusal import RefusalError
from tests.import_script import files, journal_texts, run_script, write_files
from tests.sources import make_source

from .mutate.model import NOW, configuration
from .strategies import grammar

Write = tuple[Callable[..., Any], dict[str, Any]]

LISTS = {
    'a-list': (
        '# A list\n\n## Open\n\n'
        '- [ ] A task [P:3] [ID:ta01ab]\n'
        '      Its description.\n'
        '  - [ ] A subtask [ID:ts01ab]\n'
        '- [ ] A repeating task [DUE:2026-08-05] [REPEAT:7d] [ID:tr01ab]\n'
    ),
    'another-list': (
        '# Another list\n\n## Open\n\n- [ ] Another task [ID:tb01ab]\n'
    ),
}
NAMES = st.sampled_from(sorted(LISTS))
TASKS = st.sampled_from(['ta01ab', 'ts01ab', 'tr01ab', 'tb01ab'])
EDITS = {
    'title': grammar.plain_titles,
    'priority': st.sampled_from(['1', '5']),
    'list_name': NAMES,
    'description': st.sampled_from(['A new description', 'Two\nlines']),
}
# An update with no edit reopens a closed task.
WRITES: st.SearchStrategy[Write] = st.one_of(
    st.tuples(
        st.just(add_item),
        st.fixed_dictionaries(
            {'list_name': NAMES, 'title': grammar.plain_titles}
        ),
    ),
    st.tuples(
        st.just(update_item),
        st.fixed_dictionaries({'selector': TASKS}, optional=EDITS),
    ),
    st.tuples(
        st.just(complete_item),
        st.fixed_dictionaries({'selector': TASKS, 'scratch': st.booleans()}),
    ),
    st.tuples(
        st.just(annotate_item),
        st.fixed_dictionaries({'selector': TASKS, 'text': st.just('A note')}),
    ),
)


class GeneratedListsTests(TestCase):
    """Property test for the list files of an imported source."""

    @given(st.lists(WRITES, min_size=1, max_size=6))
    def test_files(t, writes: list[Write]) -> None:
        """Each write, a refused one too, leaves the text of the journal.

        That text is also the one that the command made with its line edits.
        """
        edited = dict(LISTS)
        write_changes = Changeset.write

        def write_and_keep(changeset: Changeset, author: Author) -> None:
            write_changes(changeset, author)
            for path, text in changeset._lists.items():
                edited[path.stem] = text

        with TemporaryDirectory() as tmp:
            source = make_source(Path(tmp).resolve() / 'source')
            write_files(source, **LISTS)
            backup = str(source.parent / 'backup')
            _, err, code = run_script(
                str(source), '--write', '--backup', backup
            )
            t.assertEqual((err, code), ('', None))
            conf = configuration(source)

            for write, inputs in writes:
                with (
                    suppress(RefusalError),
                    patch.object(Changeset, 'write', write_and_keep),
                ):
                    write(conf, NOW, front_end='cli', **inputs)

                written = files(source)
                written.pop('completed', None)
                t.assertEqual(written, journal_texts(source))
                t.assertEqual(written, edited)
