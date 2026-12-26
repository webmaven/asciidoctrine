"""
Base transformer class and shared AST node helpers.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from lark import Token

from ..nodes import Node, SourceSpan, Text

__all__ = [
    "BaseTransformer",
    "LocationDict",
    "consolidate_adjacent_text_nodes",
]


def consolidate_adjacent_text_nodes(nodes: Sequence[Node]) -> list[Node]:
    """
    Merge adjacent `Text` nodes with matching attributes and expand location bounds.

    *Parameters:*

    `nodes`:: Sequence of inline AST nodes to consolidate.

    *Returns:*

    List of `Node` instances with adjacent compatible `Text` nodes merged.
    """
    consolidated: list[Node] = []
    for node in nodes:
        if (
            consolidated
            and isinstance(consolidated[-1], Text)
            and isinstance(node, Text)
            and consolidated[-1].attributes == node.attributes
        ):
            consolidated[-1].value += node.value
            if node.location:
                if not consolidated[-1].location:
                    consolidated[-1].location = node.location
                else:
                    prev_loc = consolidated[-1].location
                    consolidated[-1].location = SourceSpan(
                        prev_loc.start_line,
                        prev_loc.start_col,
                        node.location.end_line,
                        node.location.end_col,
                        prev_loc.file or node.location.file,
                    )
        else:
            consolidated.append(node)
    return consolidated


class LocationDict(dict[str, Any]):
    """A dictionary subclass that can hold location coordinates."""

    location: SourceSpan | None
    raw: str

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.location = None
        self.raw = ""


class BaseTransformer:
    """
    Base class for all Lark Transformers, providing shared location-tracking utilities.
    """

    def _set_location_from_children(self, node: Any, children: list[Any]) -> Any:
        """Sets the location of a node based on its children's locations."""
        from lark import Tree

        valid_points: list[tuple[int, int]] = []
        file_name: str | None = None

        def collect_locations(item: Any) -> None:
            nonlocal file_name
            # Duck-type: collect from any item carrying a .location SourceSpan (e.g. Node or LocationDict)
            if hasattr(item, "location") and isinstance(item.location, SourceSpan):
                span = item.location
                valid_points.append((span.start_line, span.start_col))
                valid_points.append((span.end_line, span.end_col))
                if file_name is None and span.file is not None:
                    file_name = span.file
            elif isinstance(item, Token):
                if item.type == "_NEWLINE" or item.type.startswith("__ANON_"):
                    return
                if item.line is not None and item.column is not None:
                    valid_points.append((item.line, item.column))
                if item.end_line is not None and item.end_column is not None:
                    # Subtract 1 for inclusive end column
                    valid_points.append((item.end_line, item.end_column - 1))
            elif isinstance(item, Tree):
                for child in item.children:
                    collect_locations(child)
            elif isinstance(item, (list, tuple)):
                for subitem in item:
                    collect_locations(subitem)

        for child in children:
            collect_locations(child)

        if valid_points:
            valid_points.sort()
            start_line, start_col = valid_points[0]
            end_line, end_col = valid_points[-1]
            node.location = SourceSpan(
                start_line=start_line,
                start_col=start_col,
                end_line=end_line,
                end_col=end_col,
                file=file_name,
            )
        return node
