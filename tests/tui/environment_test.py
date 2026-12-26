"""Tests for the packages of the environment that runs the terminal UI."""

from importlib.metadata import distributions
from unittest import TestCase


class EnvironmentTests(TestCase):
    """End-to-end tests for the packages beside Textual."""

    def test_textual_packages(t) -> None:
        # Each other package of this name adds a server, a debug client, or
        # compiled code that Textual imports by itself.
        ret = {
            package.name
            for package in distributions()
                if package.name.startswith('textual')
        }  # fmt: skip
        t.assertEqual(ret, {'textual'})
