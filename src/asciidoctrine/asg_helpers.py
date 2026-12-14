"""Headless ASG dictionary and AST convenience helpers."""

from __future__ import annotations

from typing import Any

from .nodes import Document, Node

__all__ = ["extract_plain_text", "get_document_title", "partition_table_rows"]


def extract_plain_text(node: Any) -> str:
    """
    Extract concatenated plain text from an ASG dictionary, list, string, or AST `Node`.

    *Parameters:*

    `node`:: An AST `Node`, serialized ASG dictionary, list of inline/block nodes, or string.

    *Returns:*

    Plain-text content extracted from the node tree.
    """
    if isinstance(node, Node):
        return node.plain_text
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return "".join(extract_plain_text(item) for item in node)
    if not isinstance(node, dict):
        return ""

    if node.get("name") == "callout":
        val = node.get("value")
        return f"<{val}>" if val is not None else ""

    inlines = node.get("inlines")
    if isinstance(inlines, list) and inlines:
        return "".join(extract_plain_text(child) for child in inlines)

    terms = node.get("terms")
    blocks = node.get("blocks")
    if isinstance(terms, list) and terms:
        term_parts = [extract_plain_text(t) for t in terms]
        block_parts = (
            [extract_plain_text(b) for b in blocks] if isinstance(blocks, list) else []
        )
        parts = [p for p in (*term_parts, *block_parts) if p]
        return "\n".join(parts)

    items = node.get("items")
    if isinstance(items, list) and items:
        parts = [extract_plain_text(item) for item in items]
        return "\n".join(p for p in parts if p)

    if isinstance(blocks, list) and blocks:
        parts = [extract_plain_text(b) for b in blocks]
        return "\n".join(p for p in parts if p)

    if "value" in node:
        val = node["value"]
        return val if isinstance(val, str) else (str(val) if val is not None else "")

    title = node.get("title")
    if title is not None:
        return extract_plain_text(title)

    return ""


def get_document_title(document: Any) -> str | None:
    """
    Extract the plain-text document title from an AST `Document` or ASG dictionary.

    *Parameters:*

    `document`:: An AST `Document` or serialized ASG document dictionary.

    *Returns:*

    The document title string if present and non-empty, otherwise `None`.
    """
    if isinstance(document, Document):
        if document.header and document.header.title:
            return document.header.title.plain_text or None
        return document.title_text or None

    if not isinstance(document, dict):
        return None

    header = document.get("header")
    if isinstance(header, dict) and header.get("title"):
        text = extract_plain_text(header["title"]).strip()
        if text:
            return text

    title = document.get("title")
    if title:
        text = extract_plain_text(title).strip()
        if text:
            return text

    return None


def partition_table_rows(table: Any) -> tuple[list[Any], list[Any]]:
    """
    Partition a `Table` AST node or ASG table dictionary into `(header_rows, body_rows)`.

    Does not mutate the input `Table` or ASG dictionary, preserving ASG 1.0 schema conformance.

    *Parameters:*

    `table`:: A `Table` AST node or serialized ASG table dictionary.

    *Returns:*

    A 2-tuple `(header_rows, body_rows)`.
    """
    if isinstance(table, dict):
        if "header_rows" in table or "body_rows" in table:
            return list(table.get("header_rows") or []), list(
                table.get("body_rows") or []
            )
        rows = list(table.get("rows") or [])
        attrs = table.get("attributes")
        if not isinstance(attrs, dict):
            metadata = table.get("metadata")
            attrs = metadata.get("attributes", {}) if isinstance(metadata, dict) else {}
        raw_options = attrs.get("options", "") if isinstance(attrs, dict) else ""
        if isinstance(raw_options, str):
            has_header = "header" in [
                opt.strip() for opt in raw_options.split(",") if opt.strip()
            ]
        elif isinstance(raw_options, (list, tuple, set)):
            has_header = "header" in [str(opt).strip() for opt in raw_options]
        else:
            has_header = False
    else:
        rows = list(getattr(table, "rows", []) or [])
        has_header = (
            table.has_option("header")
            if hasattr(table, "has_option")
            else "header"
            in str(getattr(table, "attributes", {}).get("options", "")).split(",")
        )

    if has_header and rows:
        return [rows[0]], rows[1:]
    return [], rows
