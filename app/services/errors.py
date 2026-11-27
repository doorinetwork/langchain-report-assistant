
"""Application service-level errors."""


class ServiceError(Exception):
    """Raised when an application service operation fails."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)
