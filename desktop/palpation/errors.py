"""Our own exceptions. Each carries a plain message and a 'what to do' hint."""


class PalpationError(Exception):
    """Base class: anything the app should show in a message box."""

    def __init__(self, message: str, hint: str = ""):
        super().__init__(message)
        self.message = message
        self.hint = hint

    def __str__(self) -> str:
        return f"{self.message} {self.hint}".strip()


class DataError(PalpationError):
    """A file or folder is missing, unreadable or not in the expected format."""


class ReportError(PalpationError):
    """The PDF report could not be written."""
