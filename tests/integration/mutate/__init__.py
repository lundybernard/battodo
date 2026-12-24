"""Contract tests for the write objects, against real files.

Inputs are real directories holding real todo lists. Each object
derives the list text, the log entries and the journal events from
them, and this layer asserts those values. Interaction checks stay in
the isolation tests beside the code.
"""
