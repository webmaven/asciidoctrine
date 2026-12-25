"""
Post-parse list continuation (`+`) resolution and adjacent list merging helpers.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from .nodes import (
    BlockNode,
    CalloutList,
    DescriptionList,
    DescriptionListItem,
    List,
    ListItem,
    Node,
    Paragraph,
    SourceSpan,
    Text,
)

__all__ = [
    "find_deepest_active_list_item",
    "is_continuation_paragraph",
    "merge_consecutive_lists",
    "resolve_block_internals",
    "resolve_list_continuations",
    "split_continuation_paragraphs",
]


def is_continuation_paragraph(node: Node) -> bool:
    """Return `True` if `node` is a standalone `+` list-continuation paragraph."""
    if isinstance(node, Paragraph):
        if len(node.inlines) == 1 and isinstance(node.inlines[0], Text):
            return node.inlines[0].value.strip() == "+"
    return False


def find_deepest_active_list_item(
    node: Node,
) -> ListItem | DescriptionListItem | None:
    """
    Find the deepest trailing `ListItem` or `DescriptionListItem` inside `node`.

    *Parameters:*

    `node`:: A list or list-item AST node.

    *Returns:*

    The deepest trailing active item, or `None`.
    """
    if isinstance(node, ListItem):
        if node.blocks:
            nested = find_deepest_active_list_item(node.blocks[-1])
            if nested is not None:
                return nested
        return node
    elif isinstance(node, DescriptionListItem):
        if node.blocks:
            nested = find_deepest_active_list_item(node.blocks[-1])
            if nested is not None:
                return nested
        return node
    elif isinstance(node, List):
        if node.items:
            return find_deepest_active_list_item(node.items[-1])
    elif isinstance(node, DescriptionList):
        if node.items:
            return find_deepest_active_list_item(node.items[-1])
    return None


def resolve_block_internals(block: Node) -> Node:
    """Recursively resolve list continuations inside `block`'s child collections."""
    if isinstance(block, List):
        for item in block.items:
            item.blocks = resolve_list_continuations(item.blocks)
    elif isinstance(block, DescriptionList):
        for d_item in block.items:
            d_item.blocks = resolve_list_continuations(d_item.blocks)
    elif isinstance(block, (ListItem, DescriptionListItem)):
        block.blocks = resolve_list_continuations(block.blocks)
    else:
        collections = block.get_child_collections()
        if "blocks" in collections:
            block.blocks = resolve_list_continuations(collections["blocks"])  # type: ignore[attr-defined]
    return block


def split_continuation_paragraphs(
    blocks: list[Node],
) -> list[Node]:
    """
    Split joint `Paragraph` nodes containing `\\n+\\n` into alternating text and `+` paragraphs.

    *Parameters:*

    `blocks`:: Sequence of block AST nodes.

    *Returns:*

    Expanded list of block nodes with explicit `+` continuation paragraphs.
    """
    expanded: list[Node] = []
    for block in blocks:
        if (
            isinstance(block, Paragraph)
            and len(block.inlines) == 1
            and isinstance(block.inlines[0], Text)
        ):
            text_val = block.inlines[0].value
            if "\n+\n" in text_val or text_val.startswith("+\n") or text_val == "+":
                parts = re.split(r"(?:^|\n)\+(?:\n|$)", text_val)
                for idx, part in enumerate(parts):
                    if idx > 0:
                        cp = Paragraph(inlines=[Text("+")])
                        cp.location = block.location
                        expanded.append(cp)
                    if part:
                        p = Paragraph(inlines=[Text(part)])
                        p.location = block.location
                        expanded.append(p)
                continue
        expanded.append(block)
    return expanded


def resolve_list_continuations(blocks: list[Node]) -> list[Node]:
    """
    Attach `+` continuation blocks to preceding list items and merge unattributed adjacent lists.

    *Parameters:*

    `blocks`:: Sequence of block AST nodes to process.

    *Returns:*

    List of block AST nodes with continuations attached and compatible lists merged.
    """
    blocks = split_continuation_paragraphs(blocks)
    resolved: list[Node] = []
    last_active_item: ListItem | DescriptionListItem | None = None

    i = 0
    while i < len(blocks):
        block = blocks[i]

        if is_continuation_paragraph(block):
            if last_active_item is not None and i + 1 < len(blocks):
                continued_block = blocks[i + 1]
                continued_block = resolve_block_internals(continued_block)
                last_active_item.blocks.append(continued_block)
                i += 2
                continue

        block = resolve_block_internals(block)

        block_has_metadata = (
            block.has_metadata
            if isinstance(block, BlockNode)
            else bool(getattr(block, "attributes", {}))
            or getattr(block, "title", None) is not None
        )

        if (
            not block_has_metadata
            and isinstance(block, List)
            and resolved
            and isinstance(resolved[-1], List)
        ):
            if (
                resolved[-1].variant == block.variant
                and resolved[-1].marker == block.marker
            ):
                resolved[-1].items.extend(block.items)
                deepest = find_deepest_active_list_item(resolved[-1])
                if deepest is not None:
                    last_active_item = deepest
                i += 1
                continue
        elif (
            not block_has_metadata
            and isinstance(block, DescriptionList)
            and resolved
            and isinstance(resolved[-1], DescriptionList)
        ):
            resolved[-1].items.extend(block.items)
            deepest = find_deepest_active_list_item(resolved[-1])
            if deepest is not None:
                last_active_item = deepest
            i += 1
            continue

        if isinstance(block, (List, DescriptionList)):
            deepest = find_deepest_active_list_item(block)
            if deepest is not None:
                last_active_item = deepest
        elif isinstance(block, (ListItem, DescriptionListItem)):
            last_active_item = find_deepest_active_list_item(block)

        resolved.append(block)
        i += 1

    return resolved


def merge_consecutive_lists(blocks: Sequence[BlockNode]) -> list[Node]:
    """
    Merge adjacent unattributed lists of the same kind (`List`, `DescriptionList`, `CalloutList`).

    *Parameters:*

    `blocks`:: Sequence of block AST nodes.

    *Returns:*

    List of block AST nodes with adjacent compatible lists merged.
    """
    if not blocks:
        return []

    merged_blocks: list[Node] = [blocks[0]]
    for current_block in blocks[1:]:
        prev_block = merged_blocks[-1]

        has_metadata = (
            current_block.has_metadata
            if isinstance(current_block, BlockNode)
            else bool(getattr(current_block, "attributes", {}))
            or getattr(current_block, "title", None) is not None
        )

        if not has_metadata and (
            isinstance(current_block, List)
            and isinstance(prev_block, List)
            and current_block.variant == prev_block.variant
        ):
            prev_block.items.extend(current_block.items)
            if prev_block.location and current_block.location:
                prev_block.location = SourceSpan(
                    prev_block.location.start_line,
                    prev_block.location.start_col,
                    current_block.location.end_line,
                    current_block.location.end_col,
                    prev_block.location.file or current_block.location.file,
                )
        elif not has_metadata and (
            isinstance(current_block, DescriptionList)
            and isinstance(prev_block, DescriptionList)
        ):
            prev_block.items.extend(current_block.items)
            if prev_block.location and current_block.location:
                prev_block.location = SourceSpan(
                    prev_block.location.start_line,
                    prev_block.location.start_col,
                    current_block.location.end_line,
                    current_block.location.end_col,
                    prev_block.location.file or current_block.location.file,
                )
        elif not has_metadata and (
            isinstance(current_block, CalloutList)
            and isinstance(prev_block, CalloutList)
        ):
            prev_block.items.extend(current_block.items)
            if prev_block.location and current_block.location:
                prev_block.location = SourceSpan(
                    prev_block.location.start_line,
                    prev_block.location.start_col,
                    current_block.location.end_line,
                    current_block.location.end_col,
                    prev_block.location.file or current_block.location.file,
                )
        else:
            merged_blocks.append(current_block)
    return merged_blocks
