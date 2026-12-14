"""
Semantic AST/ASG resolver for AsciiDoctrine documents.
"""

from __future__ import annotations

import copy
import os
import re
from collections.abc import Mapping, Sequence
from typing import Any, Protocol, cast

from . import workspace
from .attributes import resolve_attribute_map, substitute_attributes
from .columns import parse_cols
from .docinfo import resolve_docinfo
from .footnotes import FootnoteRegistry
from .nodes import (
    AttributeEntry,
    Attributes,
    Docinfo,
    Document,
    IndexTerm,
    InlineNode,
    Node,
    NodeTransformer,
    Ref,
    Table,
    Text,
)

__all__ = ["ASGResolver", "MacroHandler", "clean_asg_for_tck", "resolve_to_ast"]


class MacroHandler(Protocol):
    """
    Protocol for custom block and inline macro expansion hooks in `ASGResolver`.

    *Parameters:*

    `node`:: The macro `Node` (`BlockNode` or `InlineNode`) with `name`, `attributes`, and `location`.
    `resolver`:: The active `ASGResolver` instance providing `attributes`, `catalog`, and `warnings`.

    *Returns:*

    A replacement `Node`, a sequence of replacement `Node`s, or `None` to remove the macro.
    """

    def __call__(
        self,
        node: Node,
        resolver: ASGResolver,
    ) -> Node | Sequence[Node] | None: ...


def _parse_inline_macro_attrs(raw: str) -> dict[str, Any]:
    """Parse lightweight `key=val` / positional attribute string from an inline macro."""
    attrs: dict[str, Any] = {}
    if not raw.strip():
        return attrs
    positional = 1
    for part in raw.split(","):
        token = part.strip()
        if not token:
            continue
        if "=" in token:
            k, v = token.split("=", 1)
            attrs[k.strip()] = v.strip().strip("\"'")
        else:
            attrs[str(positional)] = token.strip("\"'")
            positional += 1
    return attrs


def _strip_locations(obj: Any) -> Any:
    """Recursively remove ``location`` keys from an ASG structure."""
    if isinstance(obj, dict):
        return {k: _strip_locations(v) for k, v in obj.items() if k != "location"}
    if isinstance(obj, list):
        return [_strip_locations(item) for item in obj]
    return obj


def clean_asg_for_tck(obj: Any, *, include_locations: bool = False) -> Any:
    """
    Canonicalize an ASG dictionary or list for AsciiDoc TCK comparison.

    Strips ``index`` keys, omits ``location`` keys unless ``include_locations``
    is ``True``, and omits empty child collections (``blocks``, ``inlines``,
    ``items``).

    *Parameters:*

    `obj`:: ASG dictionary, list, or scalar value to canonicalize.
    `include_locations`:: When ``True``, preserve ``location`` metadata.

    *Returns:*

    A TCK-canonicalized copy of `obj`.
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


class ASGResolver(NodeTransformer):
    """
    Resolve semantic elements in an AsciiDoc AST using a `NodeTransformer` pass.

    Evaluates document-level and block-level attribute substitutions, filters out
    transient syntax-only elements (comments and standalone attribute entries),
    propagates table column alignments, registers footnotes, and binds
    interdocument cross-references (`Ref` nodes) via 3-tier resolution.

    *Parameters:*

    `catalog`:: Optional `WorkspaceCatalog` for multi-file workspace resolution. Defaults to a new empty catalog.
    `current_file_id`:: Relative file ID of the document being resolved (defaults to `"root"`).
    `macro_handlers`:: Optional mapping of macro names to `MacroHandler` callables for expanding custom block and inline macros.
    """

    def __init__(
        self,
        catalog: workspace.WorkspaceCatalog | None = None,
        current_file_id: str = "root",
        macro_handlers: Mapping[str, MacroHandler] | None = None,
    ) -> None:
        self.catalog = catalog if catalog is not None else workspace.WorkspaceCatalog()
        self.current_file_id: str = current_file_id
        self.macro_handlers: dict[str, MacroHandler] = (
            {k.lower(): v for k, v in macro_handlers.items()} if macro_handlers else {}
        )
        self._inline_macro_re: re.Pattern[str] | None = (
            re.compile(
                r"(?<!\\)\b("
                + "|".join(re.escape(k) for k in self.macro_handlers)
                + r"):([^:\[\]\s][^\[\]\s]*)\[([^\]]*)\]"
            )
            if self.macro_handlers
            else None
        )
        self.attributes: dict[str, Any] = {}
        self.resolved_attributes: dict[str, Any] = {}
        self.footnote_registry = FootnoteRegistry()
        self.warnings: list[dict[str, Any]] = []

    def visit(self, node: Node, **kwargs: Any) -> Any:
        """Dispatch to registered `macro_handlers` for macro nodes before standard visiting."""
        if (
            self.macro_handlers
            and getattr(node, "is_macro", False)
            and node.name.lower() in self.macro_handlers
        ):
            handler = self.macro_handlers[node.name.lower()]
            result = handler(node, self)
            if result is None:
                return None
            if isinstance(result, Node):
                return result
            return list(result)
        return super().visit(node, **kwargs)

    @property
    def footnotes(self) -> list[dict[str, Any]]:
        """Return collected footnote dictionaries from the active resolution pass."""
        return self.footnote_registry.footnotes

    def resolve(self, node: Node, *, include_locations: bool = True) -> dict[str, Any]:
        """
        Convert an AST node tree to a resolved ASG dictionary without mutating `node`.

        Performs a deep copy before applying transformations so the syntax-level
        AST remains unmutated for coordinate tracking and serialization.

        *Parameters:*

        `node`:: Root AST node (typically a `Document`) to resolve.
        `include_locations`:: When ``False``, recursively strip ``location`` keys
            from the returned ASG dictionary.

        *Returns:*

        A spec-compliant Abstract Semantic Graph (ASG) dictionary.
        """
        copied_node = copy.deepcopy(node)
        if isinstance(copied_node, Document):
            resolved_doc = self.resolve_to_ast(copied_node)
            asg = resolved_doc.to_dict()
            if asg.get("name") == "document" and "attributes" in asg:
                asg["attributes"] = self.resolved_attributes
        else:
            self.footnote_registry.reset()
            self.warnings = []
            self.visit(copied_node)
            asg = copied_node.to_dict()

        if not include_locations:
            return cast(dict[str, Any], _strip_locations(asg))
        return asg

    def resolve_to_ast(self, doc: Document) -> Document:
        """
        Resolve semantic elements, attributes, and cross-references in-place on `doc`.

        *Parameters:*

        `doc`:: Root `Document` AST node instance to resolve in-place.

        *Returns:*

        The resolved `Document` AST instance (the same object as `doc`).
        """
        self.attributes = getattr(doc, "attributes", {})
        self.resolved_attributes = resolve_attribute_map(self.attributes)
        doc_id = getattr(doc, "id", None)
        if self.current_file_id == "root" and doc_id is not None:
            self.current_file_id = str(doc_id)

        if f"{self.current_file_id}#" not in self.catalog.by_fqid:
            self.catalog.index_document(self.current_file_id, doc)

        head_content, footer_content = resolve_docinfo(
            doc,
            resolved_attributes=self.resolved_attributes,
            current_file_id=self.current_file_id,
        )
        if head_content or footer_content:
            doc.docinfo = Docinfo(
                head_content=head_content, footer_content=footer_content
            )

        self.footnote_registry.reset()
        self.warnings = []

        self.visit(doc)

        doc.footnotes = self.footnote_registry.footnotes
        doc.attributes = cast(dict[str, Any], self.resolved_attributes)

        return doc

    def generic_visit(self, node: Node, **kwargs: Any) -> Node:
        """
        Recursively visit AST nodes, resolving attributes, target substitutions, and child collections.

        *Parameters:*

        `node`:: The AST node being traversed and transformed.

        *Returns:*

        The visited AST node.
        """
        if node.name not in ("document", "attributes") and node.attributes:
            cleaned_attrs = {}
            for k, v in node.attributes.items():
                if k == "positional" or k.isdigit():
                    continue
                if isinstance(v, str):
                    cleaned_attrs[k] = substitute_attributes(
                        v, self.resolved_attributes
                    )
                else:
                    cleaned_attrs[k] = v
            node.attributes = cleaned_attrs

        if hasattr(node, "target") and isinstance(getattr(node, "target", None), str):
            node.target = substitute_attributes(node.target, self.resolved_attributes)

        def flush_group(
            curr: list[AttributeEntry],
            dest: list[Node],
        ) -> None:
            if not curr:
                return
            group_attrs: dict[str, Any] = {}
            first_loc = None
            last_loc = None
            for entry in curr:
                name = entry.attribute_name
                val = entry.value
                loc = entry.location
                if loc and len(loc) >= 2:
                    if first_loc is None:
                        first_loc = loc[0]
                    last_loc = loc[1]
                group_attrs[name] = {"value": val}
                if loc:
                    group_attrs[name]["location"] = loc

            attributes_node = Attributes(group_attrs)
            if first_loc and last_loc:
                attributes_node.location = [first_loc, last_loc]
            dest.append(attributes_node)
            curr.clear()

        for attr_name, collection in list(node.get_child_collections().items()):
            grouped_children: list[Node] = []
            current_group: list[AttributeEntry] = []

            for child in collection:
                if child.name == "attribute_entry":
                    current_group.append(cast(AttributeEntry, child))
                else:
                    flush_group(current_group, grouped_children)
                    grouped_children.append(child)
            flush_group(current_group, grouped_children)

            new_collection = []
            for child in grouped_children:
                res = self.visit(child, **kwargs)
                if res is None:
                    continue
                elif isinstance(res, list):
                    new_collection.extend(res)
                else:
                    new_collection.append(res)

            setattr(node, attr_name, new_collection)

        return node

    def visit_text(self, node: Text, **kwargs: Any) -> Node | list[Node]:
        node.value = substitute_attributes(node.value, self.resolved_attributes)
        if self._inline_macro_re is None or ":" not in node.value:
            return node

        matches = list(self._inline_macro_re.finditer(node.value))
        if not matches:
            return node

        out: list[Node] = []
        pos = 0
        for m in matches:
            if m.start() > pos:
                out.append(Text(node.value[pos : m.start()]))
            macro_name = m.group(1).lower()
            target = m.group(2)
            attrs = _parse_inline_macro_attrs(m.group(3))
            attrs["target"] = target
            macro_node = InlineNode(attributes=attrs)
            macro_node.name = macro_name
            macro_node.type = "inline"
            macro_node.location = node.location
            macro_node.is_macro = True  # type: ignore[attr-defined]
            res = self.macro_handlers[macro_name](macro_node, self)
            if isinstance(res, Node):
                out.append(res)
            elif res is not None:
                out.extend(res)
            pos = m.end()

        if pos < len(node.value):
            out.append(Text(node.value[pos:]))
        return out

    def visit_attributes(self, node: Attributes, **kwargs: Any) -> Node:
        for attr_info in node.attributes.values():
            if isinstance(attr_info, dict) and "value" in attr_info:
                attr_info["value"] = substitute_attributes(
                    attr_info["value"], self.resolved_attributes
                )
        return node

    def visit_comment(self, node: Node, **kwargs: Any) -> Node | None:
        return None

    def visit_indexterm(self, node: IndexTerm, **kwargs: Any) -> Node:
        """Resolve attributes inside `IndexTerm` terms and child inlines."""
        self.generic_visit(node, **kwargs)
        node.terms = [
            substitute_attributes(t, self.resolved_attributes) for t in node.terms
        ]
        return node

    def visit_table(self, node: Table, **kwargs: Any) -> Node:
        """Resolve table `columns` specs and propagate alignments onto `TableCell` nodes."""
        self.generic_visit(node, **kwargs)
        raw_cols = node.attributes.get("cols")
        cols_str = (
            substitute_attributes(str(raw_cols), self.resolved_attributes)
            if raw_cols is not None
            else None
        )

        fallback_count = 0
        if getattr(node, "rows", None):
            fallback_count = max(
                (
                    sum(getattr(cell, "colspan", 1) or 1 for cell in row.cells)
                    for row in node.rows
                    if getattr(row, "cells", None)
                ),
                default=0,
            )

        node.columns = parse_cols(cols_str, fallback_col_count=fallback_count)
        if node.columns and getattr(node, "rows", None):
            for row in node.rows:
                col_idx = 0
                for cell in row.cells:
                    if col_idx < len(node.columns):
                        col_spec = node.columns[col_idx]
                        if cell.halign is None:
                            cell.halign = col_spec.get("halign")
                        if cell.valign is None:
                            cell.valign = col_spec.get("valign")
                    col_idx += getattr(cell, "colspan", 1) or 1
        return node

    def visit_ref(self, node: Ref, **kwargs: Any) -> Node:
        """Resolve interdocument cross-references and register footnotes."""
        if node.variant == "footnote":
            self.generic_visit(node, **kwargs)
            self.footnote_registry.register(node)
            return node

        if node.variant != "xref":
            return self.generic_visit(node, **kwargs)

        target_str = str(node.target)

        target_file: str | None = None
        target_anchor: str = ""
        if "#" in target_str:
            parts = target_str.split("#", 1)
            target_file = parts[0] if parts[0] else None
            target_anchor = parts[1]
        elif target_str.endswith(".adoc"):
            target_file = target_str
        else:
            target_anchor = target_str

        resolved_file = target_file
        if target_file:
            cur_dir = os.path.dirname(self.current_file_id)
            raw_path = os.path.join(cur_dir, target_file) if cur_dir else target_file
            resolved_file = os.path.normpath(raw_path).replace("\\", "/")

        if resolved_file and f"{resolved_file}#{target_anchor}" in self.catalog.by_fqid:
            node.target_node_instance = self.catalog.by_fqid[
                f"{resolved_file}#{target_anchor}"
            ]
            node.resolved_file_target = resolved_file
            node.resolved_strategy = (
                "same_file" if resolved_file == self.current_file_id else "cross_file"
            )
        elif f"{self.current_file_id}#{target_anchor}" in self.catalog.by_fqid:
            node.target_node_instance = self.catalog.by_fqid[
                f"{self.current_file_id}#{target_anchor}"
            ]
            node.resolved_file_target = self.current_file_id
            node.resolved_strategy = "same_file"
        elif (
            target_anchor in self.catalog.by_local_id
            and len(self.catalog.by_local_id[target_anchor]) == 1
        ):
            matching_file = self.catalog.by_local_id[target_anchor][0]
            node.target_node_instance = self.catalog.by_fqid[
                f"{matching_file}#{target_anchor}"
            ]
            node.resolved_file_target = matching_file
            node.resolved_strategy = (
                "same_file" if matching_file == self.current_file_id else "cross_file"
            )
        else:
            loc = node.location[0] if node.location else {}
            self.warnings.append(
                {
                    "type": "unresolved_xref",
                    "target": target_str,
                    "message": f"Unresolved cross-reference: {target_str}",
                    "location": node.location,
                    "line": loc.get("line"),
                    "column": loc.get("col"),
                }
            )
            node.resolved_strategy = "unresolved"
            if resolved_file:
                node.resolved_file_target = resolved_file

        node.resolved_anchor_target = target_anchor
        return self.generic_visit(node, **kwargs)


def resolve_to_ast(
    doc: Document,
    macro_handlers: Mapping[str, MacroHandler] | None = None,
) -> Document:
    """
    Resolve semantic elements and attributes in-place on a `Document` AST.

    *Parameters:*

    `doc`:: Root `Document` AST node instance to resolve in-place.
    `macro_handlers`:: Optional mapping of custom macro names to `MacroHandler` callables.

    *Returns:*

    The resolved `Document` AST instance.
    """
    return ASGResolver(macro_handlers=macro_handlers).resolve_to_ast(doc)
