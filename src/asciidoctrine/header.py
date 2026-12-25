"""Fast header-only scanner for AsciiDoc documents."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

__all__ = ["DocumentHeaderInfo", "parse_header"]

_DOC_TITLE_RE = re.compile(r"^=\s+(?P<title>.+?)\s*$")
_ATTR_ENTRY_RE = re.compile(
    r"^:(?P<neg_lead>!?)(?P<name>[A-Za-z0-9_][A-Za-z0-9_-]*)(?P<neg_trail>!?):(?P<rest>.*)$"
)
_REVISION_RE = re.compile(r"^v?\d+(?:\.\d+)*\b")
_AUTHOR_RE = re.compile(r"^[^\s:=][^:=]*$")


@dataclass(frozen=True, slots=True)
class DocumentHeaderInfo:
    """
    Lightweight metadata extracted from an AsciiDoc document header.

    *Attributes:*

    `title`:: Document title string (from `= Title`), or `None` if absent.
    `attributes`:: Read-only mapping of header attribute entries (`:name: value`).
    `has_content_body`:: `True` if non-blank, non-comment body content follows the header.
    `authors`:: Tuple of author strings from the optional author line.
    `revision`:: Optional revision line string.
    """

    title: str | None
    attributes: Mapping[str, str]
    has_content_body: bool
    authors: tuple[str, ...] = ()
    revision: str | None = None


def _join_continuation_lines(
    lines: list[str], idx: int, raw_val: str
) -> tuple[str, int]:
    """Consume trailing `` \\`` or `` +`` attribute continuation lines."""
    result_parts: list[str] = []
    sep_next = ""
    cur = raw_val
    while True:
        if cur.endswith(" \\"):
            part = cur[:-2].rstrip()
            if part:
                result_parts.append(sep_next + part)
            sep_next = " "
            idx += 1
            if idx < len(lines):
                cur = lines[idx].strip()
                continue
            break
        if cur.endswith(" +"):
            part = cur[:-2].rstrip()
            result_parts.append(sep_next + part + "\n")
            sep_next = ""
            idx += 1
            if idx < len(lines):
                cur = lines[idx].strip()
                continue
            break
        if cur:
            result_parts.append(sep_next + cur)
        break
    return "".join(result_parts), idx


def _is_block_comment_delim(stripped: str) -> bool:
    return len(stripped) >= 4 and stripped[0] == "/" and stripped.strip("/") == ""


def _has_remaining_body(lines: list[str], start_idx: int) -> bool:
    """Return True if any non-blank, non-comment line exists at or after `start_idx`."""
    comment_delim: str | None = None
    for line in lines[start_idx:]:
        stripped = line.strip()
        if comment_delim is not None:
            if stripped == comment_delim:
                comment_delim = None
            continue
        if not stripped:
            continue
        if _is_block_comment_delim(stripped):
            comment_delim = stripped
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
    attributes: dict[str, str] = {}
    authors: list[str] = []
    revision: str | None = None
    comment_delim: str | None = None
    header_started = False

    # 1. Skip leading blank lines, comments, and leading attribute entries before title
    while idx < n:
        line = lines[idx]
        stripped = line.strip()
        if comment_delim is not None:
            if stripped == comment_delim:
                comment_delim = None
            idx += 1
            continue
        if not stripped:
            idx += 1
            if header_started:
                return DocumentHeaderInfo(
                    title=None,
                    attributes=MappingProxyType(attributes),
                    has_content_body=_has_remaining_body(lines, idx),
                )
            continue
        if _is_block_comment_delim(stripped):
            comment_delim = stripped
            idx += 1
            continue
        if stripped.startswith("//"):
            idx += 1
            continue

        m_attr = _ATTR_ENTRY_RE.match(line)
        if m_attr:
            header_started = True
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
            attributes=MappingProxyType(attributes),
            has_content_body=_has_remaining_body(lines, idx),
        )

    if idx >= n:
        return DocumentHeaderInfo(
            title=title,
            attributes=MappingProxyType(attributes),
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
        if _is_block_comment_delim(stripped):
            open_delim = stripped
            idx += 1
            while idx < n and lines[idx].strip() != open_delim:
                idx += 1
            if idx < n:
                idx += 1
            continue
        if stripped.startswith("//"):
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
            authors.extend(a.strip() for a in stripped.split(";") if a.strip())
            idx += 1
            continue

        if (
            not saw_header_attr
            and saw_author
            and not saw_revision
            and _REVISION_RE.match(stripped)
        ):
            saw_revision = True
            revision = stripped
            idx += 1
            continue

        # First non-header line terminates header
        break

    return DocumentHeaderInfo(
        title=title,
        attributes=MappingProxyType(attributes),
        has_content_body=_has_remaining_body(lines, idx),
        authors=tuple(authors),
        revision=revision,
    )
