"""Optional Sphinx `addnodes` builders for Docutils AST rendering."""

from __future__ import annotations

from docutils import nodes

from .nodes import IndexTerm, Open, Paragraph

__all__ = ["build_index_node", "build_toctree_node"]


def build_toctree_node(node: Open) -> nodes.Node | None:
    """
    Build a Sphinx `addnodes.toctree` node from a `[toctree]` open block.

    *Parameters:*

    `node`:: The `Open` AST node with `style == "toctree"`.

    *Returns:*

    A `sphinx.addnodes.toctree` node when Sphinx is installed, or `None` if unavailable.
    """
    try:
        from sphinx import addnodes
    except ImportError:
        return None

    toctree = addnodes.toctree()
    try:
        maxdepth = int(node.attributes.get("maxdepth", 1))
    except (ValueError, TypeError):
        maxdepth = 1
    toctree["maxdepth"] = maxdepth
    toctree["caption"] = node.attributes.get("caption")
    toctree["hidden"] = (
        "hidden" in node.attributes
        or "%hidden" in node.attributes
        or node.has_option("hidden")
    )

    entries: list[tuple[str | None, str]] = []
    for block in node.blocks:
        if isinstance(block, Paragraph):
            content = "".join(getattr(n, "value", "") for n in block.inlines)
            for line in content.splitlines():
                if line.strip():
                    entries.append((None, line.strip()))

    toctree["entries"] = entries
    toctree["includefiles"] = [entry[1] for entry in entries]
    toctree["glob"] = False
    return toctree


def build_index_node(node: IndexTerm) -> nodes.Node | None:
    """
    Build a Sphinx `addnodes.index` node from an `IndexTerm` AST node.

    *Parameters:*

    `node`:: The `IndexTerm` AST node.

    *Returns:*

    A `sphinx.addnodes.index` node when Sphinx is installed, or `None` if unavailable.
    """
    try:
        from sphinx import addnodes
    except ImportError:
        return None

    entry_text = ", ".join(node.terms)
    entry = ("single", entry_text, "", "", None)
    return addnodes.index(entries=[entry])
