from unittest import TestCase

from ..refusal import RefusalError


class RefusalErrorTests(TestCase):
    """Unit tests for battodo.refusal.RefusalError."""

    def test___init__(t) -> None:
        with t.subTest('default parameters'):
            ret = RefusalError('a reason')

            t.assertEqual(str(ret), 'a reason')
            t.assertIsNone(ret.field)

        with t.subTest('names the field at fault'):
            ret = RefusalError('a reason', field='a_field')

            t.assertEqual(str(ret), 'a reason')
            t.assertEqual(ret.field, 'a_field')

        with t.subTest('is a ValueError'):
            t.assertIsInstance(ret, ValueError)
