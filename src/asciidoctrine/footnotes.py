"""
Document-level footnote registration and sequential indexing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .nodes import Node, Ref

__all__ = ["FootnoteEntry", "FootnoteRegistry"]


@dataclass(slots=True)
class FootnoteEntry:
    """Typed document-level footnote entry."""

    id: str | None
    index: int
    inlines: list[Node] = field(default_factory=list)

    @property
    def text(self) -> str:
        """Plain-text concatenation of this footnote's inline nodes."""
        return "".join(c.plain_text for c in self.inlines)


class FootnoteRegistry:
    """
    Collect and sequentially index `footnote` and `footnoteref` `Ref` nodes.

    Handles auto-numbered footnotes, named definitions, duplicate references,
    and forward references where a `footnoteref:[id]` precedes its definition.

    *Attributes:*

    `footnotes`:: Ordered list of typed `FootnoteEntry` instances.
    `counter`:: Current 1-based footnote index counter.
    `by_id`:: Mapping from custom footnote IDs to their registered `FootnoteEntry`.
    """

    def __init__(self) -> None:
        self.footnotes: list[FootnoteEntry] = []
        self.counter: int = 0
        self.by_id: dict[str, FootnoteEntry] = {}

    def reset(self) -> None:
        """Clear all registered footnotes and reset the sequential counter."""
        self.footnotes = []
        self.counter = 0
        self.by_id = {}

    def register(self, node: Ref) -> int:
        """
        Register a `Ref(variant="footnote")` node and assign its 1-based `node.index`.

        *Parameters:*

        `node`:: The footnote `Ref` AST node to register.

        *Returns:*

        The assigned 1-based integer footnote index.
        """
        custom_id = node.target if node.target else None
        if custom_id:
            if node.inlines:
                if custom_id in self.by_id:
                    fn_entry = self.by_id[custom_id]
                    node.index = fn_entry.index
                    if not fn_entry.inlines:
                        fn_entry.inlines = list(node.inlines)
                    return fn_entry.index
                self.counter += 1
                node.index = self.counter
                fn_entry = FootnoteEntry(
                    id=custom_id,
                    index=self.counter,
                    inlines=list(node.inlines),
                )
                self.by_id[custom_id] = fn_entry
                self.footnotes.append(fn_entry)
                return self.counter

            if custom_id in self.by_id:
                fn_entry = self.by_id[custom_id]
                node.index = fn_entry.index
                return fn_entry.index

            self.counter += 1
            node.index = self.counter
            fn_entry = FootnoteEntry(
                id=custom_id,
                index=self.counter,
                inlines=[],
            )
            self.by_id[custom_id] = fn_entry
            self.footnotes.append(fn_entry)
            return self.counter

        self.counter += 1
        node.index = self.counter
        fn_entry = FootnoteEntry(
            id=None,
            index=self.counter,
            inlines=list(node.inlines),
        )
        self.footnotes.append(fn_entry)
        return self.counter
