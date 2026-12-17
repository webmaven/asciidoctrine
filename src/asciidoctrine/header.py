"""Fast header-only scanner for AsciiDoc documents."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

__all__ = ["DocumentHeaderInfo", "parse_header"]

_DOC_TITLE_RE = re.compile(r"^=\s+(?P<title>.+?)\s*$")
_ATTR_ENTRY_RE = re.compile(
    r"^:(?P<neg_lead>!?)(?P<name>[A-Za-z0-9_][A-Za-z0-9_-]*)(?P<neg_trail>!?):(?P<rest>.*)$"
)
_REVISION_RE = re.compile(r"^v?\d+(?:\.\d+)*\b")
_AUTHOR_RE = re.compile(r"^[^\s:=][^:=]*$")


@dataclass(frozen=True)
class DocumentHeaderInfo:
    """
    Lightweight metadata extracted from an AsciiDoc document header.

    *Attributes:*

    `title`:: Document title string (from `= Title`), or `None` if absent.
    `attributes`:: Mapping of header attribute entries (`:name: value`).
    `has_content_body`:: `True` if non-blank, non-comment body content follows the header.
    """

    title: str | None
    attributes: dict[str, Any]
    has_content_body: bool


def _join_continuation_lines(
    lines: list[str], idx: int, raw_val: str
) -> tuple[str, int]:
    """Consume trailing `` \\`` or `` +`` attribute continuation lines."""
    parts: list[str] = []
    cur = raw_val
    while True:
        if cur.endswith(" \\"):
            parts.append(cur[:-2].rstrip())
            idx += 1
            if idx < len(lines):
                cur = lines[idx].strip()
                continue
            break
        if cur.endswith(" +"):
            parts.append(cur[:-2].rstrip() + "\n")
            idx += 1
            if idx < len(lines):
                cur = lines[idx].strip()
                continue
            break
        parts.append(cur)
        break
    return " ".join(p for p in parts if p != ""), idx


def _has_remaining_body(lines: list[str], start_idx: int) -> bool:
    """Return True if any non-blank, non-comment line exists at or after `start_idx`."""
    in_block_comment = False
    for line in lines[start_idx:]:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped == "////":
            in_block_comment = not in_block_comment
            continue
        if in_block_comment:
            continue
        if stripped.startswith("//"):
            continue
        return True
    return False


def parse_header(source: str) -> DocumentHeaderInfo:
    """
    Parse only the document header without running full two-pass Earley body parsing.

    Scans leading comments, optional document title (`= Title`), optional author and
    revision lines, and header attribute entries (`:name: value`, `:!name:`, `:name!:`)
    through the first blank line or non-header line.

    *Parameters:*

    `source`:: Raw AsciiDoc document text.

    *Returns:*

    A `DocumentHeaderInfo` instance with `title`, `attributes`, and `has_content_body`.
    """
    lines = source.splitlines()
    n = len(lines)
    idx = 0
    title: str | None = None
    attributes: dict[str, Any] = {}
    in_block_comment = False

    # 1. Skip leading blank lines, comments, and leading attribute entries before title
    while idx < n:
        line = lines[idx]
        stripped = line.strip()
        if in_block_comment:
            if stripped == "////":
                in_block_comment = False
            idx += 1
            continue
        if not stripped:
            idx += 1
            continue
        if stripped == "////":
            in_block_comment = True
            idx += 1
            continue
        if stripped.startswith("//"):
            idx += 1
            continue

        m_attr = _ATTR_ENTRY_RE.match(line)
        if m_attr:
            name = m_attr.group("name").lower()
            if m_attr.group("neg_lead") or m_attr.group("neg_trail"):
                attributes.pop(name, None)
            else:
                val, idx = _join_continuation_lines(
                    lines, idx, m_attr.group("rest").strip()
                )
                attributes[name] = val
            idx += 1
            continue

        m_title = _DOC_TITLE_RE.match(line)
        if m_title:
            title = m_title.group("title")
            idx += 1
            break

        # Non-header line encountered before any title
        return DocumentHeaderInfo(
            title=None,
            attributes=attributes,
            has_content_body=_has_remaining_body(lines, idx),
        )

    if idx >= n:
        return DocumentHeaderInfo(
            title=title,
            attributes=attributes,
            has_content_body=False,
        )

    # 2. If a title was found, consume optional author + revision lines and header attributes
    saw_author = False
    saw_revision = False
    saw_header_attr = False
    while idx < n:
        line = lines[idx]
        stripped = line.strip()
        if not stripped:
            idx += 1
            break
        if stripped.startswith("//") and stripped != "////":
            idx += 1
            continue

        m_attr = _ATTR_ENTRY_RE.match(line)
        if m_attr:
            saw_header_attr = True
            name = m_attr.group("name").lower()
            if m_attr.group("neg_lead") or m_attr.group("neg_trail"):
                attributes.pop(name, None)
            else:
                val, idx = _join_continuation_lines(
                    lines, idx, m_attr.group("rest").strip()
                )
                attributes[name] = val
            idx += 1
            continue

        if not saw_header_attr and not saw_author and _AUTHOR_RE.match(line):
            saw_author = True
            idx += 1
            continue

        if (
            not saw_header_attr
            and saw_author
            and not saw_revision
            and _REVISION_RE.match(stripped)
        ):
            saw_revision = True
            idx += 1
            continue

        # First non-header line terminates header
        break

    return DocumentHeaderInfo(
        title=title,
        attributes=attributes,
        has_content_body=_has_remaining_body(lines, idx),
    )
