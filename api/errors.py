"""Errors the API can show to the user: a plain message plus a hint on what to do."""


class PalpationError(Exception):
    status = 400    # HTTP status the API replies with

    def __init__(self, message: str, hint: str = ""):
        super().__init__(message)
        self.message = message
        self.hint = hint

    def __str__(self) -> str:
        return f"{self.message} {self.hint}".strip()


class DataError(PalpationError):
    """A file or folder is missing, unreadable or in the wrong format."""


class NotFoundError(PalpationError):
    """The thing that was asked for does not exist."""
    status = 404
