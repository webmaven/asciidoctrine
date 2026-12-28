"""
Semantic AST/ASG resolver for AsciiDoctrine documents.
"""

from __future__ import annotations

import copy
import os
import posixpath
import re
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any, Protocol, TypedDict, TypeVar, Unpack, cast

from . import catalog as _catalog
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
    ExtensionInline,
    IndexTerm,
    Node,
    NodeTransformer,
    Ref,
    Section,
    SourceSpan,
    Table,
    Text,
)

if TYPE_CHECKING:
    from .loader import FileProvider

NodeT = TypeVar("NodeT", bound=Node)

__all__ = [
    "MacroHandler",
    "ResolveOptions",
    "SemanticResolver",
    "resolve",
    "slugify_id",
]

_ADOC_EXTENSIONS: tuple[str, ...] = (".asciidoc", ".adoc", ".asc", ".ad")


def slugify_id(text: str, *, prefix: str = "_", separator: str = "_") -> str:
    """Generate a canonical AsciiDoc section ID slug from *text*."""
    parts = re.findall(r"[a-z0-9]+", text.lower())
    if not parts:
        return ""
    return f"{prefix}{separator.join(parts)}"


def _assign_document_section_ids(
    doc: Node,
    *,
    raw_attributes: dict[str, Any] | None = None,
    resolved_attributes: dict[str, str] | None = None,
) -> None:
    """Populate collision-safe slug IDs on un-anchored sections in document order.

    Accepts either a root `Document` or a standalone fragment `Node` (such as a
    `Section`). Honors `:!sectids:` / `:sectids!:` (in header or body),
    `:idprefix:`, and `:idseparator:`.
    """
    if isinstance(doc, Document):
        top_blocks: list[Node] = doc.blocks
        if not any(isinstance(b, Section) for b in doc.blocks):
            return
    else:
        top_blocks = [doc]
        if not isinstance(doc, Section) and not any(
            isinstance(n, Section) for n in doc.walk()
        ):
            return
    attrs = (
        raw_attributes if raw_attributes is not None else getattr(doc, "attributes", {})
    )
    resolved = (
        resolved_attributes
        if resolved_attributes is not None
        else resolve_attribute_map(attrs)
    )
    idprefix = resolved["idprefix"] if "idprefix" in resolved else "_"
    idseparator = resolved["idseparator"] if "idseparator" in resolved else "_"
    collision_sep = idseparator if idseparator else "_"

    header_unset: set[str] = set(getattr(doc, "_unset_attributes", ()))
    if isinstance(doc, Document) and doc.header is not None:
        header_unset.update(getattr(doc.header, "_unset_attributes", ()))
    sectids_enabled = (
        "sectids" not in header_unset
        and "!sectids" not in attrs
        and "sectids!" not in attrs
        and not ("sectids" in attrs and attrs["sectids"] is None)
    )

    seen_ids: set[str] = set()
    for existing in doc.walk():
        if existing.id:
            seen_ids.add(str(existing.id))
        if (
            isinstance(existing, Ref)
            and existing.variant == "anchor"
            and existing.target
        ):
            seen_ids.add(str(existing.target))

    def _walk_blocks(blocks: list[Node]) -> None:
        nonlocal sectids_enabled, idprefix, idseparator, collision_sep
        for block in blocks:
            if isinstance(block, AttributeEntry):
                if block.attribute_name == "sectids":
                    sectids_enabled = block.value != "!"
                elif block.attribute_name == "idprefix":
                    idprefix = "_" if block.value == "!" else str(block.value)
                elif block.attribute_name == "idseparator":
                    idseparator = "_" if block.value == "!" else str(block.value)
                    collision_sep = idseparator if idseparator else "_"
                continue
            if isinstance(block, Attributes):
                for attr_name, info in block.attributes.items():
                    val = info.get("value", "") if isinstance(info, dict) else info
                    if attr_name == "sectids":
                        sectids_enabled = val != "!"
                    elif attr_name == "idprefix":
                        idprefix = "_" if val == "!" else str(val)
                    elif attr_name == "idseparator":
                        idseparator = "_" if val == "!" else str(val)
                        collision_sep = idseparator if idseparator else "_"
                continue
            if isinstance(block, Section):
                if sectids_enabled and not block.id and block.title is not None:
                    title_text = substitute_attributes(block.title.plain_text, resolved)
                    base_id = slugify_id(
                        title_text, prefix=idprefix, separator=idseparator
                    )
                    if base_id:
                        candidate = base_id
                        suffix_num = 2
                        while candidate in seen_ids:
                            candidate = f"{base_id}{collision_sep}{suffix_num}"
                            suffix_num += 1
                        block.id = candidate
                        seen_ids.add(candidate)
            for child_coll in block.get_child_collections().values():
                if child_coll:
                    _walk_blocks(child_coll)

    _walk_blocks(top_blocks)


class ResolveOptions(TypedDict, total=False):
    """Keyword options accepted by `resolve()` and `parse()` / `parse_file()`."""

    catalog: _catalog.WorkspaceCatalog | None
    current_file_id: str | None
    macro_handlers: Mapping[str, MacroHandler] | None
    loader: FileProvider | None
    base_dir: str | os.PathLike[str] | None
    assign_section_ids: bool
    xref_ext: str | None


class MacroHandler(Protocol):
    """
    Protocol for custom block and inline macro expansion hooks in `SemanticResolver`.

    *Parameters:*

    `node`:: The macro `Node` (`BlockNode`, `ExtensionInline`, or `InlineNode`) with `name`, `attributes`, and `location`.
    `resolver`:: The active `SemanticResolver` instance providing `attributes`, `catalog`, and `diagnostics`.

    *Returns:*

    A replacement `Node`, a sequence of replacement `Node`s, or `None` to remove the macro.
    """

    def __call__(
        self,
        node: Node,
        resolver: SemanticResolver,
    ) -> Node | Sequence[Node] | None: ...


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
        catalog: _catalog.WorkspaceCatalog | None = None,
        current_file_id: str = "root",
        macro_handlers: Mapping[str, MacroHandler] | None = None,
        *,
        loader: FileProvider | None = None,
        base_dir: str | os.PathLike[str] | None = None,
        assign_section_ids: bool = True,
        xref_ext: str | None = None,
    ) -> None:
        self.catalog = catalog if catalog is not None else _catalog.WorkspaceCatalog()
        self.current_file_id: str = current_file_id
        self.loader = loader
        self.base_dir = base_dir
        self.assign_section_ids: bool = assign_section_ids
        if xref_ext is None:
            self.xref_ext: str | None = None
        elif xref_ext == "" or xref_ext.startswith("."):
            self.xref_ext = xref_ext
        else:
            self.xref_ext = f".{xref_ext}"
        self.macro_handlers: dict[str, MacroHandler] = (
            {k.lower(): v for k, v in macro_handlers.items()} if macro_handlers else {}
        )
        self.attributes: dict[str, Any] = {}
        self.resolved_attributes: dict[str, Any] = {}
        self.footnote_registry = FootnoteRegistry()
        self.diagnostics: list[AsciiDocDiagnostic] = []

    def visit(self, node: Node, **kwargs: Any) -> Any:
        """Dispatch to registered `macro_handlers` for macro nodes before standard visiting."""
        if self.macro_handlers:
            macro_key: str | None = None
            if isinstance(node, ExtensionInline):
                macro_key = node.kind.lower()
            elif getattr(node, "is_macro", False):
                macro_key = node.name.lower()
            if macro_key is not None and macro_key in self.macro_handlers:
                handler = self.macro_handlers[macro_key]
                result = handler(node, self)
                if result is None:
                    return None
                if isinstance(result, Node):
                    return result
                return list(result)
        return super().visit(node, **kwargs)

    def _assign_section_ids(self, doc: Node) -> None:
        """Populate collision-safe slug IDs on un-anchored sections before catalog indexing."""
        _assign_document_section_ids(
            doc,
            raw_attributes=self.attributes,
            resolved_attributes=self.resolved_attributes,
        )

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

            if self.assign_section_ids:
                self._assign_section_ids(target)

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
            if self.assign_section_ids:
                self._assign_section_ids(target)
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

    def visit_text(self, node: Text, **kwargs: Any) -> Node:
        node.value = substitute_attributes(node.value, self.resolved_attributes)
        return node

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
        if (
            self.xref_ext is not None
            and isinstance(node.target, str)
            and "://" not in node.target
        ):
            path_part, sep, frag = node.target.partition("#")
            lower_path = path_part.lower()
            for adoc_ext in _ADOC_EXTENSIONS:
                if lower_path.endswith(adoc_ext):
                    new_path = path_part[: -len(adoc_ext)] + self.xref_ext
                    node.target = f"{new_path}{sep}{frag}" if sep else new_path
                    break
        return self.generic_visit(node, **kwargs)


def resolve(
    node: NodeT,
    *,
    in_place: bool = False,
    **options: Unpack[ResolveOptions],
) -> NodeT:
    """
    Resolve semantic elements, attributes, and cross-references on `node`.

    Thin delegate to `SemanticResolver(...).resolve(node, in_place=in_place)`.
    """
    current_file_id = options.get("current_file_id")
    return SemanticResolver(
        catalog=options.get("catalog"),
        current_file_id=current_file_id if current_file_id is not None else "root",
        macro_handlers=options.get("macro_handlers"),
        loader=options.get("loader"),
        base_dir=options.get("base_dir"),
        assign_section_ids=options.get("assign_section_ids", True),
        xref_ext=options.get("xref_ext"),
    ).resolve(node, in_place=in_place)
