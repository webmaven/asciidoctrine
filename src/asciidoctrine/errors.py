"""
Syntax error definitions and diagnostic formatting helpers for AsciiDoctrine.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from lark.exceptions import UnexpectedInput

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


_TERMINAL_NAMES: dict[str, str] = {
    "_NEWLINE": "newline",
    "NEWLINE": "newline",
    "WHITESPACE": "whitespace",
    "_WS": "whitespace",
    "WS": "whitespace",
    "DOC_TITLE_LEAD": "document title marker (=)",
    "SECTION_TITLE_LEAD": "section title marker (=)",
    "BLOCK_TITLE_PREFIX": "block title prefix (.)",
    "ULIST_MARKER": "unordered list marker (* or -)",
    "OLIST_MARKER": "ordered list marker (1. or .)",
    "CHECKBOX": "task list checkbox",
    "DLIST_MARKER_2": ":: (description list marker)",
    "DLIST_MARKER_3": "::: (description list marker)",
    "DLIST_MARKER_4": ":::: (description list marker)",
    "DLIST_MARKER_5": "::::: (description list marker)",
    "LISTING_DELIM": "listing block delimiter (----)",
    "LITERAL_DELIM": "literal block delimiter (....)",
    "PASSTHROUGH_BLOCK_DELIM": "passthrough block delimiter (++++)",
    "TABLE_DELIM": "table delimiter (|===)",
    "TABLE_CELL": "table cell",
    "THEMATIC_BREAK_MARKER": "thematic break (' ' ' or * * * or - - -)",
    "PAGE_BREAK_MARKER": "page break (<<<)",
    "OPEN_BLOCK_DELIM": "open block delimiter (--)",
    "OPEN_BLOCK_DELIM_4": "open block delimiter (~~~~)",
    "OPEN_BLOCK_DELIM_5": "open block delimiter (~~~~~)",
    "OPEN_BLOCK_DELIM_6": "open block delimiter (~~~~~~)",
    "OPEN_BLOCK_DELIM_LONG": "open block delimiter (~~~~~~~+)",
    "QUOTE_DELIM_4": "quote delimiter (____)",
    "QUOTE_DELIM_5": "quote delimiter (_____)",
    "QUOTE_DELIM_6": "quote delimiter (______)",
    "QUOTE_DELIM_LONG": "quote delimiter (_______+)",
    "SIDEBAR_DELIM_4": "sidebar delimiter (****)",
    "SIDEBAR_DELIM_5": "sidebar delimiter (*****)",
    "SIDEBAR_DELIM_6": "sidebar delimiter (******)",
    "SIDEBAR_DELIM_LONG": "sidebar delimiter (*******+)",
    "ADMONITION_START": "admonition marker ([NOTE], [TIP], etc.)",
    "ADMONITION_TYPE": "admonition type (NOTE, TIP, etc.)",
    "ADMONITION_DELIM_4": "admonition delimiter (====)",
    "ADMONITION_DELIM_5": "admonition delimiter (=====)",
    "ADMONITION_DELIM_6": "admonition delimiter (======)",
    "ADMONITION_DELIM_LONG": "admonition delimiter (=======+)",
    "INDENTED_LITERAL_LEAD": "indented literal lead",
    "INDENTED_LITERAL_LINE": "indented literal line",
    "PARA_FIRST_RAW_LINE": "paragraph text",
    "COMMENT_CONTENT": "comment content",
    "LISTING_CONTENT": "listing block content",
    "LITERAL_CONTENT": "literal block content",
    "PASSTHROUGH_CONTENT": "passthrough block content",
    "ATTR_LIST_CONTENT": "attribute list content",
    "ATTR_NAME": "attribute name",
    "FN_ID": "footnote identifier",
    "MACRO_TARGET": "macro target",
    "TARGET": "target",
    "URI": "URI",
    "EMAIL": "email address",
    "AUTHOR_SPECIAL_CHARS": "author special characters",
    "STYLE_SPEC": "style specifier",
    "HORIZ_ALIGN": "horizontal alignment",
    "VERT_ALIGN": "vertical alignment",
    "EQUALS": "=",
    "ASTERISK": "*",
    "UNDERSCORE": "_",
    "OPEN_UNDERSCORE": "_ (italic start)",
    "CLOSE_UNDERSCORE": "_ (italic end)",
    "BACKTICK": "`",
    "OPEN_BACKTICK": "` (monospace start)",
    "CLOSE_BACKTICK": "` (monospace end)",
    "CIRCUMFLEX": "^ (superscript)",
    "TILDE": "~ (subscript)",
    "HASH": "# (mark)",
    "COLON": ":",
    "LT": "<",
    "GT": ">",
    "PLUS": "+",
    "INLINE_BREAK": "inline break ( +)",
    "LSQB": "[",
    "RSQB": "]",
    "LBRACE": "{",
    "RBRACE": "}",
    "LPAR": "(",
    "RPAR": ")",
    "BANG": "!",
    "NUMBER": "number",
    "WORD": "word",
    "WORD_WITH_UNDERSCORE": "word",
    "MONOSPACE_TEXT": "monospace text",
    "UNCONSTRAINED_MONOSPACE_TEXT": "monospace text",
    "PASS_MACRO_CONTENT": "passthrough macro content",
    "PASS_TRIPLE_CONTENT": "triple-plus passthrough content",
    "IMAGE_PREFIX": "image: (inline image prefix)",
    "ICON_PREFIX": "icon: (inline icon prefix)",
    "ANCHOR_PREFIX": "anchor: (inline anchor prefix)",
    "XREF_PREFIX": "xref: (inline xref prefix)",
    "LINK_PREFIX": "link: (inline link prefix)",
    "OUTER_LISTING_START": "outer listing block start",
    "OUTER_LISTING_END": "outer listing block end",
    "OUTER_LISTING_CONTENT": "outer listing block content",
    "OUTER_LITERAL_START": "outer literal block start",
    "OUTER_LITERAL_END": "outer literal block end",
    "OUTER_LITERAL_CONTENT": "outer literal block content",
    "OUTER_PASSTHROUGH_START": "outer passthrough block start",
    "OUTER_PASSTHROUGH_END": "outer passthrough block end",
    "OUTER_PASSTHROUGH_CONTENT": "outer passthrough block content",
    "OUTER_COMMENT_START": "outer comment block start",
    "OUTER_COMMENT_END": "outer comment block end",
    "OUTER_COMMENT_CONTENT": "outer comment block content",
}


def _format_expected_terminals(e: UnexpectedInput) -> str:
    """
    Format expected tokens from Lark's `UnexpectedInput` into human-readable text.

    *Parameters:*

    `e`:: The `UnexpectedInput` exception raised by Lark.

    *Returns:*

    A formatted `"Expected one of: ..."` string, or `""` when none are available.
    """
    raw_expected = (
        getattr(e, "expected", None)
        or getattr(e, "accepts", None)
        or getattr(e, "allowed", None)
    )
    if not raw_expected:
        return ""
    translated: list[str] = []
    for tok in raw_expected:
        tok_str = str(tok)
        if tok_str in _TERMINAL_NAMES:
            translated.append(_TERMINAL_NAMES[tok_str])
        elif not tok_str.startswith("__ANON_"):
            translated.append(tok_str)
    if not translated:
        return ""
    unique_sorted = sorted(set(translated))
    return f"Expected one of: {', '.join(unique_sorted)}"


def _check_unclosed_inline_footnote(
    processed_source: str,
    line_map: dict[int, tuple[str, int]],
    orig_exc: Exception,
) -> None:
    """
    Raise a descriptive `AsciiDocSyntaxError` if an unclosed inline footnote exists.

    *Parameters:*

    `processed_source`:: Normalized/preprocessed source text.
    `line_map`:: Mapping from preprocessed 1-based line numbers to `(filepath, line)`.
    `orig_exc`:: The original Lark exception to chain via `raise ... from orig_exc`.
    """
    for raw_ln_idx, raw_line in enumerate(processed_source.splitlines(), start=1):
        line_strip = raw_line.strip()
        for fn_type in ("footnote:[", "footnoteref:["):
            if fn_type in line_strip:
                start_i = line_strip.find(fn_type)
                sub = line_strip[start_i:]
                open_cnt, closed = 0, False
                for ch in sub:
                    if ch == "[":
                        open_cnt += 1
                    elif ch == "]":
                        open_cnt -= 1
                        if open_cnt == 0:
                            closed = True
                            break
                if not closed:
                    fn_origin_file, fn_origin_line = line_map.get(
                        raw_ln_idx, (None, raw_ln_idx)
                    )
                    raise AsciiDocSyntaxError(
                        f"Syntax error: Unclosed inline footnote at line {fn_origin_line}.",
                        line=fn_origin_line,
                        column=raw_line.find(fn_type) + 1,
                        filepath=fn_origin_file,
                    ) from orig_exc
