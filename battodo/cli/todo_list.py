"""The command that acts on one list."""

from argparse import ArgumentParser

from .command import Command


def add() -> Command:
    raise NotImplementedError


def _add_arguments() -> ArgumentParser:
    raise NotImplementedError
