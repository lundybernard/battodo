from unittest import TestCase
from unittest.mock import MagicMock, patch

from ...tests.samples import bare_node
from ..id_assignment import IdAssignment

SRC = 'battodo.mutate.id_assignment'


class IdAssignmentTests(TestCase):
    """Unit tests for battodo.mutate.id_assignment.IdAssignment."""

    def setUp(t) -> None:
        t.ia = IdAssignment(bare_node(), 'pp02cd', 'a-list')

    @patch(f'{SRC}.TaskEvent', autospec=True)
    def test_event(t, task_event: MagicMock) -> None:
        ret = t.ia.event

        task_event.assert_called_once_with(
            'TaskUpdated',
            'pp02cd',
            t.ia.node,
            'a-list',
            delta={'ID': [None, 'pp02cd']},
        )
        t.assertIs(ret, task_event.return_value.event)
