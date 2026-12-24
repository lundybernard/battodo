"""Contract tests for Restoration, against real files."""

from pathlib import Path
from unittest import TestCase

from battodo.mutate.restoration import Restoration
from battodo.selector import SelectionError

from .events import a_closed_source, journal_events
from .samples import TODAY, a_task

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

    def test_text(t) -> None:
        with t.subTest('a subtask whose line no list and no record holds'):
            lost = restoration_of(t.source, 'ls01ab')

            with t.assertRaisesRegex(
                ValueError,
                r"'A lost subtask' is a subtask of \[ID:lp00ab\], and "
                'no list and no record of a closed task holds its line',
            ):
                _ = lost.text

        with t.subTest('and no parent id: the path of its last event'):
            snapshot = {'title': 'A lost step'}
            moved = {
                'snapshot': snapshot,
                'ancestry': 'A task > A lost step',
            }
            closed = {
                'delta': {'done': [False, True]},
                'snapshot': snapshot,
                'ancestry': 'A task > A subtask > A lost step',
            }
            journal_events(
                t.source,
                ('TaskUpdated', 'task/ls02ab', moved),
                ('TaskCompleted', 'task/ls02ab', closed),
            )
            lost = restoration_of(t.source, 'ls02ab')

            with t.assertRaises(ValueError) as caught:
                _ = lost.text

            t.assertEqual(
                str(caught.exception),
                "'A lost step' is a subtask of 'A task > A subtask', and "
                'no list and no record of a closed task holds its line',
            )

    def test_stream(t) -> None:
        with t.subTest('the closed stream the selector names'):
            restoration = restoration_of(t.source, 'ft01ab')
            ret = restoration.stream
            t.assertEqual(ret.task_id, 'ft01ab')

        refused = {
            'a selector that names no task at all': (
                restoration_of(t.source, 'nothing'),
                SelectionError,
                "no open task matches 'nothing'",
            ),
            'a title that names several closed tasks': (
                restoration_of(t.source, 'twin'),
                ValueError,
                (
                    "'twin' matches 2 tasks in the journal:\n"
                    'tw02cd  2026-08-03  A twin task\n'
                    'tw01ab  2026-08-01  A twin task'
                ),
            ),
            'a child whose close an old journal keeps on its parent': (
                restoration_of(t.source, 'Its fieldless subtask'),
                SelectionError,
                "no open task matches 'Its fieldless subtask'",
            ),
        }
        for name, (refusal, error, message) in refused.items():
            with t.subTest(name), t.assertRaisesRegex(error, message):
                _ = refusal.stream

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
