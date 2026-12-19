"""
Semantic AST/ASG resolver for AsciiDoctrine documents.
"""

from __future__ import annotations

import copy
import os
import posixpath
import re
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any, Protocol, TypeVar, cast

from . import workspace
from .attributes import resolve_attribute_map, substitute_attributes
from .columns import parse_cols
from .docinfo import resolve_docinfo
from .errors import AsciiDocDiagnostic
from .footnotes import FootnoteEntry, FootnoteRegistry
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
    SourceSpan,
    Table,
    Text,
)

if TYPE_CHECKING:
    from .loader import FileProvider

NodeT = TypeVar("NodeT", bound=Node)

__all__ = ["SemanticResolver", "MacroHandler", "resolve"]


class MacroHandler(Protocol):
    """
    Protocol for custom block and inline macro expansion hooks in `SemanticResolver`.

    *Parameters:*

    `node`:: The macro `Node` (`BlockNode` or `InlineNode`) with `name`, `attributes`, and `location`.
    `resolver`:: The active `SemanticResolver` instance providing `attributes`, `catalog`, and `diagnostics`.

    *Returns:*

    A replacement `Node`, a sequence of replacement `Node`s, or `None` to remove the macro.
    """

    def __call__(
        self,
        node: Node,
        resolver: SemanticResolver,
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


class SemanticResolver(NodeTransformer):
    """
    Resolve semantic elements in an AsciiDoc AST using a `NodeTransformer` pass.

    Evaluates document-level and block-level attribute substitutions, filters out
    transient syntax-only elements (comments and standalone attribute entries),
    propagates table column alignments, registers footnotes, and binds
    interdocument cross-references (`Ref` nodes) via 3-tier resolution.

    *Parameters:*

    `catalog`:: Optional `WorkspaceCatalog` for multi-file workspace resolution.
    `current_file_id`:: Relative file ID of the document being resolved (`"root"`).
    `macro_handlers`:: Optional mapping of macro names to `MacroHandler` callables.
    `loader`:: Optional `FileProvider` passed to `resolve_docinfo()`.
    `base_dir`:: Optional base directory passed to `resolve_docinfo()`.

    *Attributes:*

    `diagnostics`:: `list[AsciiDocDiagnostic]` collected during the resolution pass.
    `footnotes`:: Property returning collected `list[FootnoteEntry]` items.
    """

    def __init__(
        self,
        catalog: workspace.WorkspaceCatalog | None = None,
        current_file_id: str = "root",
        macro_handlers: Mapping[str, MacroHandler] | None = None,
        *,
        loader: FileProvider | None = None,
        base_dir: str | os.PathLike[str] | None = None,
    ) -> None:
        self.catalog = catalog if catalog is not None else workspace.WorkspaceCatalog()
        self.current_file_id: str = current_file_id
        self.loader = loader
        self.base_dir = base_dir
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
        self.diagnostics: list[AsciiDocDiagnostic] = []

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
    def footnotes(self) -> list[FootnoteEntry]:
        """Return collected footnote entries from the active resolution pass."""
        return self.footnote_registry.footnotes

    def resolve(self, node: NodeT, *, in_place: bool = False) -> NodeT:
        """
        Resolve semantic elements, attributes, and cross-references on `node`.

        Pure by default (`in_place=False` deep-copies `node` before mutating);
        pass `in_place=True` to mutate `node` directly.

        *Parameters:*

        `node`:: Root AST node (typically a `Document`) to resolve.
        `in_place`:: When `True`, mutate `node` in-place; when `False`, deep-copy first.

        *Returns:*

        The resolved `Node` instance (of the same type as `node`).
        """
        target = node if in_place else copy.deepcopy(node)
        if isinstance(target, Document):
            self.attributes = getattr(target, "attributes", {})
            self.resolved_attributes = resolve_attribute_map(self.attributes)
            effective_file_id = self.current_file_id

            if f"{effective_file_id}#" not in self.catalog.by_fqid:
                self.catalog.index_document(effective_file_id, target)

            head_content, footer_content = resolve_docinfo(
                target,
                resolved_attributes=self.resolved_attributes,
                current_file_id=effective_file_id,
                loader=self.loader,
                base_dir=self.base_dir,
            )
            if head_content or footer_content:
                target.docinfo = Docinfo(
                    head_content=head_content, footer_content=footer_content
                )

            self.footnote_registry.reset()
            self.diagnostics = []

            if target.header is not None and target.header.title is not None:
                self.visit(target.header.title)

            self.visit(target)

            target.footnotes = self.footnote_registry.footnotes
            target.attributes = cast(dict[str, Any], self.resolved_attributes)
            existing = set(target.diagnostics)
            for diag in self.diagnostics:
                if diag not in existing:
                    target.diagnostics.append(diag)
                    existing.add(diag)
        else:
            self.footnote_registry.reset()
            self.diagnostics = []
            self.visit(target)

        return target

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

        if node.title is not None and node.name != "heading":
            self.visit(node.title)

        def flush_group(
            curr: list[AttributeEntry],
            dest: list[Node],
        ) -> None:
            if not curr:
                return
            group_attrs: dict[str, Any] = {}
            first_loc: SourceSpan | None = None
            last_loc: SourceSpan | None = None
            for entry in curr:
                name = entry.attribute_name
                val = entry.value
                loc = entry.location
                if loc is not None:
                    if first_loc is None:
                        first_loc = loc
                    last_loc = loc
                group_attrs[name] = {"value": val}
                if loc is not None:
                    group_attrs[name]["location"] = loc

            attributes_node = Attributes(group_attrs)
            if first_loc is not None and last_loc is not None:
                attributes_node.location = SourceSpan(
                    first_loc.start_line,
                    first_loc.start_col,
                    last_loc.end_line,
                    last_loc.end_col,
                    first_loc.file or last_loc.file,
                )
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
                            cell.halign = col_spec.halign
                        if cell.valign is None:
                            cell.valign = col_spec.valign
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

        if isinstance(node.target, str):
            node.target = substitute_attributes(node.target, self.resolved_attributes)
        target_str = str(node.target)

        target_file: str | None = None
        target_anchor: str = ""
        if "#" in target_str:
            parts = target_str.split("#", 1)
            target_file = parts[0] if parts[0] else None
            target_anchor = parts[1]
        elif target_str.endswith((".adoc", ".asciidoc", ".ad", ".asc")):
            target_file = target_str
        else:
            target_anchor = target_str

        resolved_file = target_file
        if target_file:
            cur_dir = posixpath.dirname(self.current_file_id.replace("\\", "/"))
            raw_path = (
                posixpath.join(cur_dir, target_file.replace("\\", "/"))
                if cur_dir
                else target_file.replace("\\", "/")
            )
            resolved_file = posixpath.normpath(raw_path)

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
            self.diagnostics.append(
                AsciiDocDiagnostic(
                    severity="warning",
                    code="unresolved_xref",
                    message=f"Unresolved cross-reference: {target_str}",
                    target=target_str,
                    span=node.location,
                )
            )
            node.resolved_strategy = "unresolved"
            if resolved_file:
                node.resolved_file_target = resolved_file

        node.resolved_anchor_target = target_anchor
        return self.generic_visit(node, **kwargs)


def resolve(
    node: NodeT,
    *,
    catalog: workspace.WorkspaceCatalog | None = None,
    current_file_id: str = "root",
    macro_handlers: Mapping[str, MacroHandler] | None = None,
    loader: FileProvider | None = None,
    base_dir: str | os.PathLike[str] | None = None,
    in_place: bool = False,
) -> NodeT:
    """
    Resolve semantic elements, attributes, and cross-references on `node`.

    Thin delegate to `SemanticResolver(...).resolve(node, in_place=in_place)`.
    """
    return SemanticResolver(
        catalog=catalog,
        current_file_id=current_file_id,
        macro_handlers=macro_handlers,
        loader=loader,
        base_dir=base_dir,
    ).resolve(node, in_place=in_place)
