"""The commands that act on one task: each function builds one."""

from argparse import ArgumentParser

from .command import Command


def show() -> Command:
    raise NotImplementedError


def _selector(command: str) -> ArgumentParser:
    """The argument that names the task, with the texts of one command."""
    raise NotImplementedError


def history() -> Command:
    raise NotImplementedError


def update() -> Command:
    raise NotImplementedError


def _update_arguments() -> ArgumentParser:
    raise NotImplementedError


def done() -> Command:
    raise NotImplementedError


def _done_arguments() -> ArgumentParser:
    raise NotImplementedError


def note() -> Command:
    raise NotImplementedError


def _note_arguments() -> ArgumentParser:
    raise NotImplementedError
