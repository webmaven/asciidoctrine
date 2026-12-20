"""Workspace symbol catalog for cross-file anchor and ID indexing."""

from __future__ import annotations

from .nodes import Document, Node

__all__ = ["WorkspaceCatalog"]


class WorkspaceCatalog:
    """
    Global symbol table managing cross-file anchors and IDs across an AsciiDoc workspace.

    `WorkspaceCatalog` collects and indexes all target anchors (`[[id]]` or `[#id]`) and document roots
    across all parsed files in a multi-document workspace, mapping them to live `Node` AST instances.

    *Attributes:*

    `by_fqid`:: Fully-Qualified ID map matching `"file_id#anchor_id"` to the live target `Node` AST instance. Document roots are indexed under `"file_id#"`.
    `by_local_id`:: Local anchor ID map matching `"anchor_id"` to a list of file IDs containing that anchor.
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
