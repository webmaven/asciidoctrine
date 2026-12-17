"""Stateless AsciiDoc metadata and macro-attribute formatting helpers."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .nodes import Node

__all__ = ["format_block_metadata", "format_macro_attributes"]


def _format_kv_attr(key: str, value: Any) -> str | None:
    """Format a single named or boolean attribute entry for bracket lists."""
    if isinstance(value, bool):
        return str(key) if value else None
    val_s = str(value)
    if " " in val_s or "," in val_s:
        return f'{key}="{val_s}"'
    return f"{key}={val_s}"


def _format_attribution_attrs(
    node: Node, attrs: dict[str, Any], style_name: str, *, always_emit: bool
) -> list[str]:
    """Format `[quote/verse, attribution, citetitle]` positional metadata."""
    attribution = getattr(node, "attribution", None) or attrs.get("attribution")
    citetitle = getattr(node, "citetitle", None) or attrs.get("citetitle")
    if not always_emit and not (attribution or citetitle):
        return []
    parts = [style_name]
    if attribution:
        attr_s = str(attribution)
        parts.append(f'"{attr_s}"' if "," in attr_s else attr_s)
        if citetitle:
            cite_s = str(citetitle)
            parts.append(f'"{cite_s}"' if "," in cite_s else cite_s)
    elif citetitle:
        cite_s = str(citetitle)
        parts.append('""')
        parts.append(f'"{cite_s}"' if "," in cite_s else cite_s)
    return parts


def _default_render_title(title_node: Any) -> str:
    """Fallback plain-text title renderer when no visitor callback is supplied."""
    if isinstance(title_node, list):
        return "".join(_default_render_title(item) for item in title_node)
    if isinstance(title_node, str):
        return title_node
    return str(getattr(title_node, "plain_text", str(title_node)))


def format_macro_attributes(node: Node, default_first_attr: str = "") -> str:
    """
    Format macro bracket attributes (`[attrlist]`) for inline or block macros.

    *Parameters:*

    `node`:: The macro `Node` containing attributes.
    `default_first_attr`:: Optional attribute key (e.g. `'alt'`) placed first if positional attributes are absent.

    *Returns:*

    Comma-separated string of formatted macro attributes.
    """
    attrs = getattr(node, "attributes", {}) or {}
    parts: list[str] = []
    positional = attrs.get("positional")
    if positional:
        parts.extend(str(p) for p in positional)
    elif default_first_attr and default_first_attr in attrs:
        parts.append(str(attrs[default_first_attr]))

    skip_keys = {
        "positional",
        "positional_attributes",
        "form",
        "target",
        "id",
    }
    if default_first_attr:
        skip_keys.add(default_first_attr)

    for k, v in attrs.items():
        if k in skip_keys or (isinstance(k, str) and k.isdigit()):
            continue
        formatted = _format_kv_attr(str(k), v)
        if formatted is not None:
            parts.append(formatted)
    return ", ".join(parts)


def format_block_metadata(
    node: Node, render_title: Callable[[Any], str] | None = None
) -> str:
    """
    Format block-level metadata (anchor IDs, roles, titles, and block attributes).

    *Parameters:*

    `node`:: The `Node` whose metadata is being serialized.
    `render_title`:: Optional callback to serialize `node.title` AST nodes into AsciiDoc inline markup.

    *Returns:*

    A string containing the formatted metadata lines (ending in `\\n` if non-empty).
    """
    attrs = getattr(node, "attributes", {}) or {}
    lines: list[str] = []

    if attrs.get("id"):
        lines.append(f"[[{attrs['id']}]]\n")

    if attrs.get("role"):
        lines.append(f"[.{attrs['role']}]\n")

    node_name = getattr(node, "name", "")
    if node_name not in ("heading", "section"):
        title_node = getattr(node, "title", None)
        if title_node:
            renderer = render_title or _default_render_title
            lines.append(f".{renderer(title_node)}\n")
        elif attrs.get("title"):
            lines.append(f".{attrs['title']}\n")

    ignored_keys = {
        "id",
        "role",
        "title",
        "form",
        "delimiter",
        "checked",
        "positional",
        "positional_attributes",
    }
    style = attrs.get("style")
    language = attrs.get("language")
    if style:
        ignored_keys.add("style")
    if language:
        ignored_keys.add("language")

    attr_parts: list[str] = []
    if node_name == "list":
        ignored_keys.update({"numeration", "start", "reversed"})
        numeration = (
            getattr(node, "numeration", None)
            or attrs.get("numeration")
            or (
                style
                if style
                in (
                    "loweralpha",
                    "upperalpha",
                    "lowerroman",
                    "upperroman",
                    "arabic",
                )
                else None
            )
        )
        if numeration:
            attr_parts.append(numeration)
            if style == numeration:
                style = None

        start = getattr(node, "start", None)
        if start is None and "start" in attrs:
            try:
                start = int(attrs["start"])
            except (ValueError, TypeError):
                pass
        if start is not None:
            attr_parts.append(f"start={start}")

        is_reversed = (
            getattr(node, "reversed", False)
            or "reversed" in str(attrs.get("options", "")).split(",")
            or attrs.get("reversed") is not None
            or style == "reversed"
        )
        if is_reversed:
            attr_parts.append("%reversed")
            if style == "reversed":
                style = None
            if "options" in attrs:
                opts = [
                    o.strip()
                    for o in str(attrs["options"]).split(",")
                    if o.strip() and o.strip() != "reversed"
                ]
                if not opts:
                    ignored_keys.add("options")
                else:
                    attrs = dict(attrs)
                    attrs["options"] = ",".join(opts)

    elif node_name == "quote":
        ignored_keys.update({"attribution", "citetitle"})
        delim = getattr(node, "delimiter", "____")
        form = getattr(node, "form", "delimited" if delim else "paragraph")
        always_emit = form == "paragraph" or delim != "____"
        attr_parts.extend(
            _format_attribution_attrs(node, attrs, "quote", always_emit=always_emit)
        )

    elif node_name == "verse":
        ignored_keys.update({"attribution", "citetitle"})
        attr_parts.extend(
            _format_attribution_attrs(node, attrs, "verse", always_emit=True)
        )

    elif node_name == "collapsible":
        ignored_keys.add("options")
        opts_raw = attrs.get("options", "")
        opts = (
            [o.strip() for o in str(opts_raw).split(",") if o.strip()]
            if opts_raw
            else []
        )
        if "collapsible" in opts:
            opts.remove("collapsible")
        attr_parts.append("%collapsible")
        if opts:
            attrs = dict(attrs)
            attrs["options"] = ",".join(opts)
            ignored_keys.discard("options")

    elif node_name == "sidebar":
        delim = getattr(node, "delimiter", "****")
        form = getattr(node, "form", "delimited" if delim else "paragraph")
        if form == "paragraph" or delim != "****":
            attr_parts.append("sidebar")

    if (
        style
        and node_name.lower() != "stem"
        and style.lower()
        not in (
            node_name.lower(),
            "collapsible",
            "verse",
            "quote",
        )
    ):
        attr_parts.append(style)
        if language:
            attr_parts.append(language)

    for k, v in attrs.items():
        if k in ignored_keys or (isinstance(k, str) and k.isdigit()):
            continue
        formatted = _format_kv_attr(str(k), v)
        if formatted is not None:
            attr_parts.append(formatted)

    if attr_parts:
        lines.append(f"[{', '.join(attr_parts)}]\n")

    return "".join(lines)
