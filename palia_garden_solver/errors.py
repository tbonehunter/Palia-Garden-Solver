# errors.py - Error type shared by every part of the Palia Garden Solver
"""One exception for bad user input, so the command line, the question mode
and the browser page can all show a plain message instead of a traceback."""


class InputError(ValueError):
    """Bad input from the user: shown as a message, never a traceback."""
