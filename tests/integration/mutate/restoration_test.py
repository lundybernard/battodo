"""Contract tests for Restoration, against real files."""

from pathlib import Path
from unittest import TestCase

from battodo.mutate.restoration import Restoration
from tests.events import a_closed_source
from tests.samples import TODAY, a_task

# A list whose open subtask carries the id of the scratched task sc01ab,
# so the list restored from its record holds that id twice. The titles
# name the role each line plays.
TWIN_ID_LIST = (
    '## Open\n\n'
    '- [ ] A task above a twin id [P:2] [ID:tp01ab]\n'
    '  - [ ] An open subtask with a twin id [LOE:1] [ID:sc01ab]\n'
)


class RestorationTests(TestCase):
    """Contract tests for battodo.mutate.restoration.Restoration."""

    def setUp(t) -> None:
        t.source = a_closed_source(t)

    def test_stream(t) -> None:
        with t.subTest('the closed stream the selector names'):
            restoration = restoration_of(t.source, 'ft01ab')
            ret = restoration.stream
            t.assertEqual(ret.task_id, 'ft01ab')

    def test_ancestry(t) -> None:
        # Pins the current match; a ruling may change it.
        twin = t.source / 'a-twin-list.md'
        twin.write_text(TWIN_ID_LIST, encoding='utf-8')
        restoration = restoration_of(t.source, 'sc01ab', 'a-twin-list')

        ret = restoration.ancestry

        # Two tasks hold the id: the shallowest, the restored line.
        t.assertEqual([task.title for task in ret], ['A scratched task'])


def restoration_of(
    source: Path, selector: str, list_name: str | None = None
) -> Restoration:
    """The closed task `selector` names in `source`, in its list."""
    return Restoration(a_task(source, selector, TODAY), list_name)
