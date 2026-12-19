"""Serialize typed AsciiDoc `Node` trees to ASG JSON-compatible dictionaries."""

from __future__ import annotations

from typing import Any, cast, overload

from .columns import ColumnSpec
from .footnotes import FootnoteEntry
from .nodes import (
    Attributes,
    DiscreteHeading,
    Docinfo,
    Document,
    Header,
    IndexTerm,
    List,
    Menu,
    Node,
    NodeVisitor,
    SourceSpan,
    Title,
)

__all__ = ["ASGSerializerVisitor", "clean_asg_for_tck", "serialize_to_asg"]

_SIMPLE_ATTRS: tuple[str, ...] = (
    "variant",
    "kind",
    "form",
    "delimiter",
    "level",
    "marker",
    "checked",
    "target",
    "value",
    "attribute_name",
    "colspan",
    "rowspan",
    "halign",
    "valign",
    "style",
    "attribution",
    "citetitle",
    "resolved_strategy",
    "resolved_file_target",
    "resolved_anchor_target",
    "index",
    "columns",
)


def _serialize_span(span: SourceSpan) -> list[dict[str, int]]:
    return [
        {"line": span.start_line, "col": span.start_col},
        {"line": span.end_line, "col": span.end_col},
    ]


def _serialize_column(col: ColumnSpec) -> dict[str, Any]:
    return {
        "index": col.index,
        "width": col.width,
        "halign": col.halign,
        "valign": col.valign,
        "style": col.style,
    }


def clean_asg_for_tck(obj: Any, *, include_locations: bool = False) -> Any:
    """
    Canonicalize an ASG dictionary or list for AsciiDoc TCK comparison.

    Strips ``index`` keys, omits ``location`` keys unless ``include_locations``
    is ``True``, and omits empty child collections (``blocks``, ``inlines``,
    ``items``).
    """
    if isinstance(obj, dict):
        res: dict[str, Any] = {}
        for k, v in obj.items():
            if k == "location" and not include_locations:
                continue
            if k == "index":
                continue
            res[k] = clean_asg_for_tck(v, include_locations=include_locations)

        for key in ("blocks", "inlines", "items"):
            if key in res and not res[key]:
                del res[key]
        return res
    if isinstance(obj, list):
        return [
            clean_asg_for_tck(item, include_locations=include_locations) for item in obj
        ]
    return obj


class ASGSerializerVisitor(NodeVisitor):
    """Visitor that serializes typed `Node` trees into ASG dictionaries."""

    def __init__(self, *, include_locations: bool = True) -> None:
        self.include_locations = include_locations

    def _serialize_base(
        self, node: Node, *, serialize_attributes: bool = True
    ) -> dict[str, Any]:
        data: dict[str, Any] = {"name": node.name, "type": node.type}

        if self.include_locations and node.location is not None:
            data["location"] = _serialize_span(node.location)

        node_dict = node.__dict__
        for attr in _SIMPLE_ATTRS:
            val = node_dict.get(attr)
            if val is None and attr == "form":
                val = getattr(type(node), "form", None)
            if val is not None:
                if attr == "columns" and isinstance(val, list):
                    data[attr] = [
                        _serialize_column(c) if isinstance(c, ColumnSpec) else c
                        for c in val
                    ]
                else:
                    data[attr] = val

        abs_level = node_dict.get("_absolute_level")
        if abs_level is not None:
            data["absolute-level"] = abs_level

        for key, children in node.get_child_collections().items():
            data[key] = [self.visit(child) for child in children]

        if node.title is not None:
            data["title"] = self.visit_title(node.title)

        if serialize_attributes and node.attributes:
            data["attributes"] = dict(node.attributes)

        return data

    def generic_visit(self, node: Node, **kwargs: Any) -> dict[str, Any]:
        return self._serialize_base(node)

    def visit_title(self, node: Title, **kwargs: Any) -> list[dict[str, Any]]:
        return [self.visit(child) for child in node.inlines]

    def visit_docinfo(self, node: Docinfo, **kwargs: Any) -> dict[str, Any]:
        data = self._serialize_base(node, serialize_attributes=False)
        data["head_content"] = node.head_content
        data["footer_content"] = node.footer_content
        return data

    def visit_header(self, node: Header, **kwargs: Any) -> dict[str, Any]:
        header_data: dict[str, Any] = {}
        if node.title:
            header_data["title"] = [self.visit(child) for child in node.title.inlines]
        if node.authors:
            header_data["authors"] = [
                author._parsed_fields() for author in node.authors
            ]
        if node.docinfo:
            header_data["docinfo"] = self.visit_docinfo(node.docinfo)
        return header_data

    def visit_document(self, node: Document, **kwargs: Any) -> dict[str, Any]:
        data = self._serialize_base(node, serialize_attributes=False)
        if node.attributes or node.header:
            resolved_attrs: dict[str, str] = {}
            for k, v in node.attributes.items():
                if isinstance(v, list):
                    resolved_attrs[k] = "".join(
                        getattr(n, "value", "") if hasattr(n, "value") else ""
                        for n in v
                    )
                else:
                    resolved_attrs[k] = str(v)
            data["attributes"] = resolved_attrs

        if node.header:
            data["header"] = self.visit_header(node.header)
        if node.docinfo:
            data["docinfo"] = self.visit_docinfo(node.docinfo)
        if node.footnotes:
            data["footnotes"] = [self._serialize_footnote(fn) for fn in node.footnotes]
        return data

    def _serialize_footnote(self, fn: FootnoteEntry) -> dict[str, Any]:
        return {
            "id": fn.id,
            "index": fn.index,
            "text": fn.text,
            "inlines": [self.visit(child) for child in fn.inlines],
        }

    def visit_heading(self, node: DiscreteHeading, **kwargs: Any) -> dict[str, Any]:
        data = self._serialize_base(node)
        data.pop("inlines", None)
        if "title" not in data:
            data["title"] = []
        return data

    def visit_attributes(self, node: Attributes, **kwargs: Any) -> dict[str, Any]:
        data = self._serialize_base(node, serialize_attributes=False)
        if node.attributes:
            serialized: dict[str, Any] = {}
            for k, v in node.attributes.items():
                if isinstance(v, dict):
                    entry: dict[str, Any] = {}
                    for ek, ev in v.items():
                        if ek == "location":
                            if self.include_locations:
                                entry[ek] = (
                                    _serialize_span(ev)
                                    if isinstance(ev, SourceSpan)
                                    else ev
                                )
                        else:
                            entry[ek] = ev
                    serialized[k] = entry
                else:
                    serialized[k] = v
            data["attributes"] = serialized
        return data

    def visit_menu(self, node: Menu, **kwargs: Any) -> dict[str, Any]:
        data = self._serialize_base(node)
        data["menu"] = node.menu
        data["items"] = list(node.items)
        return data

    def visit_list(self, node: List, **kwargs: Any) -> dict[str, Any]:
        data = self._serialize_base(node)
        if node.numeration is not None:
            data["numeration"] = node.numeration
        if node.start is not None:
            data["start"] = node.start
        if node.reversed:
            data["reversed"] = True
        return data

    def visit_indexterm(self, node: IndexTerm, **kwargs: Any) -> dict[str, Any]:
        dct: dict[str, Any] = {
            "name": node.name,
            "type": node.type,
            "primary": node.primary,
            "visible": node.visible,
            "variant": node.variant,
        }
        if node.secondary is not None:
            dct["secondary"] = node.secondary
        if node.tertiary is not None:
            dct["tertiary"] = node.tertiary
        if node.inlines:
            dct["inlines"] = [self.visit(child) for child in node.inlines]
        return dct


@overload
def serialize_to_asg(  # type: ignore[overload-overlap]
    node: Title,
    *,
    strict_tck: bool = False,
    include_locations: bool = True,
) -> list[dict[str, Any]]: ...


@overload
def serialize_to_asg(
    node: Node,
    *,
    strict_tck: bool = False,
    include_locations: bool = True,
) -> dict[str, Any]: ...


def serialize_to_asg(
    node: Node,
    *,
    strict_tck: bool = False,
    include_locations: bool = True,
) -> dict[str, Any] | list[dict[str, Any]]:
    """
    Serialize a typed `Node` tree into an ASG JSON-compatible dictionary (or list for `Title`).

    *Parameters:*

    `node`:: The root `Node` to serialize.
    `strict_tck`:: When `True`, canonicalize output for Eclipse AsciiDoc TCK comparison.
    `include_locations`:: When `True`, include `location` coordinate lists on serialized nodes.

    *Returns:*

    An ASG dictionary (or list of inline dictionaries when `node` is a `Title`).
    """
    visitor = ASGSerializerVisitor(include_locations=include_locations)
    result = visitor.visit(node)
    if strict_tck:
        return cast(
            dict[str, Any] | list[dict[str, Any]],
            clean_asg_for_tck(result, include_locations=include_locations),
        )
    return cast(dict[str, Any] | list[dict[str, Any]], result)
