"""
Error and diagnostic definitions for AsciiDoctrine (pure stdlib).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from .nodes import SourceSpan

__all__ = [
    "AsciiDocDiagnostic",
    "AsciiDocError",
    "AsciiDocSyntaxError",
    "AsciiDocConfinementError",
    "PreprocessorError",
    "CircularIncludeError",
    "PreprocessorWarning",
]


class AsciiDocError(Exception):
    """Root exception for all AsciiDoctrine errors."""


class AsciiDocConfinementError(AsciiDocError, PermissionError):
    """Raised when a confined loader rejects path traversal outside its base directory."""


class PreprocessorError(AsciiDocError):
    """Raised when AsciiDoc preprocessing encounters an error."""


class CircularIncludeError(PreprocessorError):
    """Raised when circular `include::` loops are detected."""


class PreprocessorWarning(UserWarning):
    """Warning category for fragile preprocessor constructs."""


@dataclass(frozen=True, slots=True)
class AsciiDocDiagnostic:
    """Typed, pure-data diagnostic attached to `Document.diagnostics`."""

    severity: Literal["error", "warning", "info"]
    code: str
    message: str
    target: str | None = None
    span: SourceSpan | None = None

    @property
    def file(self) -> str | None:
        return self.span.file if self.span is not None else None

    @property
    def line(self) -> int | None:
        return self.span.start_line if self.span is not None else None

    @property
    def column(self) -> int | None:
        return self.span.start_col if self.span is not None else None


class AsciiDocSyntaxError(AsciiDocError, ValueError):
    """
    Raised when AsciiDoc source parsing encounters a syntax error.

    *Attributes:*

    `message`:: Human-readable diagnostic message.
    `line`:: Optional 1-based line number where the error occurred.
    `column`:: Optional 1-based column number where the error occurred.
    `context`:: Optional source snippet with caret indicator.
    `filepath`:: Optional source file path (`"<root>"` is normalized to `None`).
    """

    def __init__(
        self,
        message: str,
        line: int | None = None,
        column: int | None = None,
        context: str | None = None,
        filepath: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.line = line
        self.column = column
        self.context = context
        self.filepath: str | None = None if filepath == "<root>" else filepath

    def __str__(self) -> str:
        if self.context:
            header = (
                f"Syntax error in '{os.path.basename(self.filepath)}'"
                if self.filepath
                else "Syntax error"
            )
            location = (
                f" at line {self.line}, column {self.column}"
                if self.line is not None and self.column is not None
                else ""
            )
            prefix = f"{header}{location}."
            if self.message and not self.message.startswith("Syntax error"):
                return f"{prefix} {self.message}\n{self.context}"
            return f"{prefix}\n{self.context}"
        return self.message
