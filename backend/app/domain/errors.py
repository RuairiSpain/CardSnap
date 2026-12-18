"""Domain-level exceptions (mapped to API errors by the service layer)."""

from __future__ import annotations


class DomainError(Exception):
    """A business rule was violated."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code
