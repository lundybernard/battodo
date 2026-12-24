"""Contract tests for the write objects, against real files.

Inputs are real directories holding real todo lists. This layer asserts
the values that an object derives from them, such as the list text, the
log entries and the journal events, and the files that an object writes.
Interaction checks stay in the isolation tests beside the code.
"""
