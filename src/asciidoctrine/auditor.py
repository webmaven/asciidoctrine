"""
Post-parse AST syntax auditors for strict and permissive AsciiDoc modes.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from .errors import AsciiDocDiagnostic, AsciiDocSyntaxError
from .nodes import Node, NodeVisitor, SourceSpan

__all__ = ["ASTSyntaxAuditor", "PermissiveSyntaxWarningAuditor"]


def _extract_non_code_text(nodes: Sequence[Node]) -> str:
    """Concatenate prose text while masking literal `Span(variant='code')` subtrees."""
    parts: list[str] = []
    for child in nodes:
        if (
            getattr(child, "name", "") == "span"
            and getattr(child, "variant", "") == "code"
        ):
            parts.append("\ufffc")
            continue
        if getattr(child, "name", "") == "text":
            parts.append(getattr(child, "value", ""))
        inlines = getattr(child, "inlines", None)
        if inlines:
            parts.append(_extract_non_code_text(inlines))
    return "".join(parts)


class ASTSyntaxAuditor(NodeVisitor):
    """
    Traverse the parsed AST to enforce strict syntax validation on elements
    that Lark's permissive Earley parser falls back on.

    *Parameters:*

    `source_lines`:: Normalized source lines from the parsed document.
    `line_map`:: Optional mapping from preprocessed 1-based line indices to `(filepath, line)`.
    """

    def __init__(
        self,
        source_lines: list[str],
        line_map: dict[int, tuple[str, int]] | None = None,
    ) -> None:
        super().__init__()
        self.source_lines = source_lines
        self.line_map = line_map or {}

    def _get_origin(self, line_idx: int) -> tuple[str | None, int]:
        return self.line_map.get(line_idx, (None, line_idx))

    def visit_descriptionlist(self, node: Node) -> None:
        """
        Reject list-marker text accidentally consumed as a description list term.

        *Parameters:*

        `node`:: The `DescriptionList` AST node to inspect.
        """
        if node.location:
            line_idx = node.location.start_line
            if 1 <= line_idx <= len(self.source_lines):
                line = self.source_lines[line_idx - 1]
                if re.match(r"^\s*\*\s+.+::(?:\s|$)", line):
                    origin_file, origin_line = self._get_origin(line_idx)
                    raise AsciiDocSyntaxError(
                        "Syntax error: Malformed description list term "
                        f"(bullet marker before term) at line {origin_line}. "
                        "Remove the leading bullet or nest the description "
                        "list using a list continuation (+).",
                        line=origin_line,
                        column=len(line) - len(line.lstrip()) + 1,
                        filepath=origin_file,
                    )
        self.generic_visit(node)

    def visit_paragraph(self, node: Node) -> None:
        """
        Validate paragraph content for malformed attribute lists, macros, dlists, anchors, and footnotes.

        *Parameters:*

        `node`:: The `Paragraph` AST node to inspect.
        """
        if node.location:
            line_idx = node.location.start_line
        else:
            line_idx = 1

        text_content = _extract_non_code_text(getattr(node, "inlines", ()))

        lines = text_content.splitlines()
        for offset, line in enumerate(lines):
            idx = line_idx + offset
            line_strip = line.strip()
            if not line_strip:
                continue

            # 1. Malformed block attribute lists (unclosed or unbalanced brackets)
            if line_strip.startswith("[") and not line_strip.startswith("[["):
                open_brackets = line_strip.count("[")
                close_brackets = line_strip.count("]")
                if open_brackets != close_brackets:
                    origin_file, origin_line = self._get_origin(idx)
                    raise AsciiDocSyntaxError(
                        f"Syntax error: Malformed block attribute list (unbalanced brackets) at line {origin_line}.",
                        line=origin_line,
                        column=1,
                        filepath=origin_file,
                    )

            # 2. Malformed block macros (e.g. image::logo.png with missing brackets)
            if "::" in line_strip and "[" not in line_strip and "]" not in line_strip:
                if not any(
                    line_strip.startswith(prefix)
                    for prefix in ["http://", "https://", "ftp://", "file://"]
                ):
                    macro_match = re.match(
                        r"^\s*([a-zA-Z0-9_-]+)::([^\s\[:]+)$", line_strip
                    )
                    if macro_match:
                        origin_file, origin_line = self._get_origin(idx)
                        raise AsciiDocSyntaxError(
                            f"Syntax error: Malformed block macro '{macro_match.group(1)}::' (missing brackets) at line {origin_line}.",
                            line=origin_line,
                            column=len(line) - len(line.lstrip()) + 1,
                            filepath=origin_file,
                        )

            # 3. Malformed description lists (e.g. marker on its own with no term)
            if re.match(r"^\s*(::+|;;)\s+", line_strip) or line_strip in (
                "::",
                ":::",
                "::::",
                ";;",
            ):
                origin_file, origin_line = self._get_origin(idx)
                raise AsciiDocSyntaxError(
                    f"Syntax error: Malformed description list marker (missing term) at line {origin_line}.",
                    line=origin_line,
                    column=1,
                    filepath=origin_file,
                )

            # 4. Malformed inline anchors (unclosed [[)
            if "[[" in line_strip and "]]" not in line_strip:
                origin_file, origin_line = self._get_origin(idx)
                raise AsciiDocSyntaxError(
                    f"Syntax error: Unclosed inline anchor at line {origin_line}.",
                    line=origin_line,
                    column=line.find("[[") + 1,
                    filepath=origin_file,
                )

            # 5. Unclosed inline footnotes
            for fn_type in ("footnote:[", "footnoteref:["):
                if fn_type in line_strip:
                    start_idx = line_strip.find(fn_type)
                    sub = line_strip[start_idx:]
                    open_cnt = 0
                    closed = False
                    for char in sub:
                        if char == "[":
                            open_cnt += 1
                        elif char == "]":
                            open_cnt -= 1
                            if open_cnt == 0:
                                closed = True
                                break
                    if not closed:
                        origin_file, origin_line = self._get_origin(idx)
                        raise AsciiDocSyntaxError(
                            f"Syntax error: Unclosed inline footnote at line {origin_line}.",
                            line=origin_line,
                            column=line.find(fn_type) + 1,
                            filepath=origin_file,
                        )

        self.generic_visit(node)

    def visit_cell(self, node: Node) -> None:
        """
        Validate table cell specifiers in strict mode.

        *Parameters:*

        `node`:: The `TableCell` AST node to inspect.
        """
        if node.location:
            line_idx = node.location.start_line
            col_idx = node.location.start_col
            if line_idx and 1 <= line_idx <= len(self.source_lines):
                line = self.source_lines[line_idx - 1]
                cell_text = line[col_idx - 1 :]
                if cell_text.startswith("|") and cell_text != "|===":
                    spec_match = re.match(
                        r"^\|([0-9.+\*]*[<>\^.]*[adehlms]?)\s", cell_text
                    )
                    if spec_match:
                        spec_content = spec_match.group(1)
                        if spec_content:
                            is_valid = True
                            if ".." in spec_content:
                                is_valid = False
                            elif spec_content.endswith("."):
                                is_valid = False
                            elif any(c in spec_content for c in "0123456789.+*"):
                                has_plus = "+" in spec_content
                                has_star = "*" in spec_content
                                if not (has_plus or has_star):
                                    is_valid = False
                            if not is_valid:
                                origin_file, origin_line = self._get_origin(line_idx)
                                raise AsciiDocSyntaxError(
                                    f"Syntax error: Malformed table cell specifier '{spec_content}' at line {origin_line}.",
                                    line=origin_line,
                                    column=col_idx + 1,
                                    filepath=origin_file,
                                )
        self.generic_visit(node)

    def generic_visit(self, node: Node, **kwargs: Any) -> Any:
        if getattr(node, "is_macro", False) and node.location:
            line_idx = node.location.start_line
            if line_idx and 1 <= line_idx <= len(self.source_lines):
                line = self.source_lines[line_idx - 1]
                line_strip = line.strip()
                if "[" not in line_strip or "]" not in line_strip:
                    origin_file, origin_line = self._get_origin(line_idx)
                    raise AsciiDocSyntaxError(
                        f"Syntax error: Malformed block macro '{node.name}::' (missing brackets) at line {origin_line}.",
                        line=origin_line,
                        column=len(line) - len(line.lstrip()) + 1,
                        filepath=origin_file,
                    )
        return super().generic_visit(node, **kwargs)


class PermissiveSyntaxWarningAuditor(NodeVisitor):
    """
    Emit `SyntaxWarning` diagnostics for recoverable syntax that strict mode rejects.

    *Parameters:*

    `source_lines`:: Normalized source lines from the parsed document.
    `line_map`:: Optional mapping from preprocessed 1-based line indices to `(filepath, line)`.
    """

    def __init__(
        self,
        source_lines: list[str],
        line_map: dict[int, tuple[str, int]] | None = None,
    ) -> None:
        super().__init__()
        self.source_lines = source_lines
        self.line_map = line_map or {}
        self.diagnostics: list[AsciiDocDiagnostic] = []

    def visit_descriptionlist(self, node: Node) -> None:
        """
        Record a diagnostic when a bulleted description list term is parsed permissively.

        *Parameters:*

        `node`:: The `DescriptionList` AST node to inspect.
        """
        if node.location:
            line_idx = node.location.start_line
            if 1 <= line_idx <= len(self.source_lines):
                line = self.source_lines[line_idx - 1]
                if re.match(r"^\s*\*\s+.+::(?:\s|$)", line):
                    origin_file, origin_line = self.line_map.get(
                        line_idx, (None, line_idx)
                    )
                    span = SourceSpan(
                        start_line=origin_line,
                        start_col=node.location.start_col,
                        end_line=origin_line,
                        end_col=node.location.end_col,
                        file=(
                            node.location.file
                            if origin_file in (None, "<root>")
                            else origin_file
                        ),
                    )
                    self.diagnostics.append(
                        AsciiDocDiagnostic(
                            severity="warning",
                            code="malformed_dlist_term",
                            message=(
                                "Malformed description list term (bullet marker before term) "
                                f"at line {origin_line}; parsed permissively. Remove the "
                                "leading bullet or nest the description list using a list "
                                "continuation (+)."
                            ),
                            span=span,
                        )
                    )
        self.generic_visit(node)
