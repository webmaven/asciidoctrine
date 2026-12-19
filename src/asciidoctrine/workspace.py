"""
Multi-document workspace symbol catalog and build orchestration.
"""

from __future__ import annotations

import os
import posixpath
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING

from .errors import AsciiDocDiagnostic
from .lark_parser import parse_ast
from .loader import FileProvider, FsLoader, MemoryLoader
from .nodes import Document, Node

if TYPE_CHECKING:
    from .resolver import MacroHandler

__all__ = ["WorkspaceCatalog", "WorkspaceBuilder"]


class WorkspaceCatalog:
    """
    Global symbol table managing cross-file anchors and IDs across an AsciiDoc workspace.

    `WorkspaceCatalog` collects and indexes all target anchors (`[[id]]` or `[#id]`) and document roots
    across all parsed files in a multi-document workspace, mapping them to live `Node` AST instances.

    *Attributes:*

    `by_fqid`:: Fully-Qualified ID map matching `"file_id#anchor_id"` to the live target `Node` AST instance. Document roots are indexed under `"file_id#"`.
    `by_local_id`:: Local anchor ID map matching `"anchor_id"` to a list of file IDs containing that anchor.

    *Example:*

    [source,python]
    ----
    from asciidoctrine import WorkspaceCatalog, parse_ast

    doc = parse_ast("[[intro]]\\n== Intro")
    catalog = WorkspaceCatalog()
    catalog.index_document("main.adoc", doc)
    target_node = catalog.by_fqid.get("main.adoc#intro")
    assert target_node is not None
    ----
    """

    def __init__(self) -> None:
        self.by_fqid: dict[str, Node] = {}
        self.by_local_id: dict[str, list[str]] = {}

    def index_document(self, file_id: str, document: Document) -> None:
        """
        Recursively walk `document` via `get_child_collections()` to index all anchor IDs.

        *Parameters:*

        `file_id`:: Relative, platform-agnostic file path key (e.g. `"subdir/doc.adoc"`).
        `document`:: Root `Document` AST node instance to index.
        """
        self.by_fqid[f"{file_id}#"] = document

        stack: list[Node] = [document]
        header = getattr(document, "header", None)
        if header:
            stack.append(header)

        while stack:
            current_node = stack.pop()

            node_id = getattr(current_node, "id", None) or current_node.attributes.get(
                "id"
            )
            if node_id:
                id_str = (
                    str(node_id.value) if hasattr(node_id, "value") else str(node_id)
                )
                fqid = f"{file_id}#{id_str}"
                self.by_fqid[fqid] = current_node
                local_files = self.by_local_id.setdefault(id_str, [])
                if file_id not in local_files:
                    local_files.append(file_id)

            for collection in current_node.get_child_collections().values():
                stack.extend(reversed(collection))


class WorkspaceBuilder:
    """
    Orchestrate multi-pass parsing and semantic resolution for a workspace of AsciiDoc files.

    `WorkspaceBuilder` coordinates directory discovery, raw un-mutated AST parsing, global
    symbol table indexing via `WorkspaceCatalog`, and cross-reference resolution via
    `SemanticResolver`.

    *Parameters:*

    `workspace_root`:: Path or prefix to the root directory of the AsciiDoc project.
    `parser`:: Optional custom parser callable or object overriding default `parse_ast`.
    `loader`:: Optional `FileProvider` (`FsLoader` or `MemoryLoader`) supplying files.
    `strict`:: Whether to parse workspace files in strict syntax mode (defaults to `True`).
    `macro_handlers`:: Optional mapping of macro names to `MacroHandler` callables.

    *Attributes:*

    `workspace_root`:: Absolute canonical `Path` or root string identifier.
    `loader`:: `FileProvider` resource loader.
    `parser`:: Optional custom parser callable or object.
    `strict`:: Strict syntax mode flag forwarded to `parse_ast()`.
    `macro_handlers`:: Optional custom macro handler mapping forwarded to `SemanticResolver`.
    `catalog`:: Central global symbol table mapping all anchor IDs across the workspace.
    `raw_documents`:: Map of platform-agnostic file IDs to raw, un-mutated `Document` ASTs.
    `resolved_documents`:: Map of file IDs to resolved semantic `Document` instances.
    `diagnostics`:: Aggregated `AsciiDocDiagnostic` list collected during resolution.

    *Example:*

    [source,python]
    ----
    from asciidoctrine import MemoryLoader, WorkspaceBuilder

    loader = MemoryLoader(
        {
            "index.adoc": "= Home\\n\\nSee xref:guide.adoc#s1[].\\n",
            "guide.adoc": "== [[s1]]Guide\\n\\nBody.\\n",
        },
        base_dir="/workspace",
    )
    docs = WorkspaceBuilder("/workspace", loader=loader).build()
    assert "guide.adoc" in docs
    ----
    """

    def __init__(
        self,
        workspace_root: str | os.PathLike[str] = "/workspace",
        *,
        parser: Callable[[str], Document] | None = None,
        loader: FileProvider | None = None,
        strict: bool = True,
        macro_handlers: Mapping[str, MacroHandler] | None = None,
    ) -> None:
        if loader is not None:
            self.loader: FileProvider = loader
            self.workspace_root_str = loader.resolve_path(workspace_root)
            self.workspace_root = Path(self.workspace_root_str)
        else:
            self.workspace_root = Path(os.fspath(workspace_root)).resolve()
            self.workspace_root_str = str(self.workspace_root)
            self.loader = FsLoader(base_dir=self.workspace_root, confined=True)

        self.parser = parser
        self.strict = strict
        self.macro_handlers = macro_handlers
        self.catalog = WorkspaceCatalog()
        self.raw_documents: dict[str, Document] = {}
        self.resolved_documents: dict[str, Document] = {}
        self.diagnostics: list[AsciiDocDiagnostic] = []

    def _get_file_id(self, path_str: str | Path) -> str:
        """Generate a stable, platform-agnostic string file ID relative to the workspace root."""
        path_str_converted = str(path_str).replace("\\", "/")
        norm_root = self.workspace_root_str.replace("\\", "/")
        if not norm_root.endswith("/"):
            norm_root += "/"

        if path_str_converted.startswith(norm_root):
            return path_str_converted[len(norm_root) :]
        if path_str_converted == self.workspace_root_str.replace("\\", "/"):
            return posixpath.basename(path_str_converted)
        try:
            return str(Path(path_str).relative_to(self.workspace_root).as_posix())
        except ValueError:
            return path_str_converted.lstrip("/")

    def discover_and_parse_project(self) -> None:
        """Pass 1: Discover `.adoc` files via `FileProvider`, parse them, and store raw ASTs."""
        discovered_files = self.loader.find_files(
            "*.adoc", base_dir=self.workspace_root_str
        )

        for file_path in sorted(discovered_files):
            file_id = self._get_file_id(file_path)
            raw_content = self.loader.read_text(file_path)

            if isinstance(self.loader, MemoryLoader):
                parent_dir = posixpath.dirname(file_path.replace("\\", "/"))
            else:
                parent_dir = str(Path(file_path).parent)

            if self.parser is not None:
                ast_root = (
                    self.parser.parse(raw_content)
                    if hasattr(self.parser, "parse")
                    else self.parser(raw_content)
                )
            else:
                ast_root = parse_ast(
                    raw_content,
                    base_dir=parent_dir,
                    loader=self.loader,
                    strict=self.strict,
                )

            self.raw_documents[file_id] = ast_root

    def index_workspace_symbols(self) -> None:
        """Pass 2: Walk saved un-mutated AST trees to populate `WorkspaceCatalog`."""
        for file_id, ast_tree in self.raw_documents.items():
            self.catalog.index_document(file_id, ast_tree)

    def resolve_workspace_semantics(self) -> None:
        """Pass 3: Resolve attributes and bind cross-file references via `SemanticResolver`."""
        from .resolver import SemanticResolver

        for file_id, ast_tree in self.raw_documents.items():
            resolver = SemanticResolver(
                catalog=self.catalog,
                current_file_id=file_id,
                macro_handlers=self.macro_handlers,
                loader=self.loader,
            )
            self.resolved_documents[file_id] = resolver.resolve(ast_tree)
            self.diagnostics.extend(resolver.diagnostics)

    def build(self) -> dict[str, Document]:
        """Run Pass 1 -> Pass 2 -> Pass 3 and return resolved `Document` nodes keyed by file ID."""
        self.catalog = WorkspaceCatalog()
        self.raw_documents = {}
        self.resolved_documents = {}
        self.diagnostics = []
        self.discover_and_parse_project()
        self.index_workspace_symbols()
        self.resolve_workspace_semantics()
        return self.resolved_documents
