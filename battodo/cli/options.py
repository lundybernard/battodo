"""The options that several commands share, each as a parent parser."""

from argparse import ArgumentParser


def output_form() -> ArgumentParser:
    """The option of a reading command that names the form of its output."""
    raise NotImplementedError
