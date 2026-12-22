from unittest import TestCase
from unittest.mock import MagicMock, patch, sentinel

from ...tests.samples import bare_node
from ..id_assignment import Event, IdAssignment, TaskNode


class IdAssignmentTests(TestCase):
    """Unit tests for battodo.mutate.id_assignment.IdAssignment."""

    def setUp(t) -> None:
        t.ia = IdAssignment(bare_node(), 'pp02cd', 'a-list')

    @patch.object(TaskNode, 'listed_snapshot', autospec=True)
    def test_event(t, snapshot: MagicMock) -> None:
        snapshot.return_value = sentinel.snapshot

        ret = t.ia.event

        snapshot.assert_called_once_with(t.ia.node, 'a-list')
        t.assertEqual(
            ret,
            Event(
                'TaskUpdated',
                'task/pp02cd',
                {
                    'delta': {'ID': [None, 'pp02cd']},
                    'snapshot': sentinel.snapshot,
                },
            ),
        )
