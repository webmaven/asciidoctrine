"""
Document-level footnote registration and sequential indexing.
"""

from __future__ import annotations

from typing import Any

from .nodes import Ref


class FootnoteRegistry:
    """
    Collect and sequentially index `footnote` and `footnoteref` `Ref` nodes.

    Handles auto-numbered footnotes, named definitions, duplicate references,
    and forward references where a `footnoteref:[id]` precedes its definition.

    *Attributes:*

    `footnotes`:: Ordered list of footnote entry dictionaries.
    `counter`:: Current 1-based footnote index counter.
    `by_id`:: Mapping from custom footnote IDs to their registered entry dictionaries.
    """

    def __init__(self) -> None:
        self.footnotes: list[dict[str, Any]] = []
        self.counter: int = 0
        self.by_id: dict[str, dict[str, Any]] = {}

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
                    node.index = fn_entry["index"]
                    if not fn_entry.get("inlines"):
                        fn_entry["text"] = "".join(c.plain_text for c in node.inlines)
                        fn_entry["inlines"] = [n.to_dict() for n in node.inlines]
                    return int(fn_entry["index"])
                self.counter += 1
                node.index = self.counter
                fn_entry = {
                    "id": custom_id,
                    "index": self.counter,
                    "text": "".join(c.plain_text for c in node.inlines),
                    "inlines": [n.to_dict() for n in node.inlines],
                }
                self.by_id[custom_id] = fn_entry
                self.footnotes.append(fn_entry)
                return self.counter

            if custom_id in self.by_id:
                fn_entry = self.by_id[custom_id]
                node.index = fn_entry["index"]
                return int(fn_entry["index"])

            self.counter += 1
            node.index = self.counter
            fn_entry = {
                "id": custom_id,
                "index": self.counter,
                "text": "",
                "inlines": [],
            }
            self.by_id[custom_id] = fn_entry
            self.footnotes.append(fn_entry)
            return self.counter

        self.counter += 1
        node.index = self.counter
        fn_entry = {
            "id": None,
            "index": self.counter,
            "text": "".join(c.plain_text for c in node.inlines),
            "inlines": [n.to_dict() for n in node.inlines],
        }
        self.footnotes.append(fn_entry)
        return self.counter
