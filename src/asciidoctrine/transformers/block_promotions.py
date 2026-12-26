"""
Pure block promotion helpers for styled containers, collapsibles, and attributions.
"""

from __future__ import annotations

from typing import Any

from ..nodes import (
    Admonition,
    BlockNode,
    Collapsible,
    DiscreteHeading,
    Example,
    List,
    Node,
    Open,
    Paragraph,
    Passthrough,
    Quote,
    Section,
    Sidebar,
    Stem,
    Text,
    Verse,
)

__all__ = [
    "promote_block_for_style",
    "promote_collapsible_and_attribution",
]

_ADMONITION_VARIANTS = frozenset({"note", "tip", "important", "warning", "caution"})
_LIST_STYLES = frozenset(
    {"loweralpha", "upperalpha", "lowerroman", "upperroman", "arabic", "reversed"}
)


def _promote_container(
    block: Paragraph | Example | Open,
    target_cls: type[Quote] | type[Sidebar],
    style_value: str,
) -> BlockNode:
    old_title = block.title
    old_attrs = dict(block.attributes)
    old_loc = block.location
    if isinstance(block, Paragraph):
        block.title = None
        block.attributes = {}
        blocks: list[Node] = [block]
    else:
        blocks = block.blocks
    delimiter = getattr(block, "delimiter", None)
    promoted = target_cls(blocks=blocks, delimiter=delimiter)
    promoted.title = old_title
    promoted.attributes.update(old_attrs)
    promoted.attributes["style"] = style_value
    promoted.location = old_loc
    return promoted


def promote_block_for_style(
    block: BlockNode,
    style_value: str,
    document_attributes: dict[str, Any],
    strict: bool = True,
) -> tuple[BlockNode, bool]:
    """
    Promote or annotate `block` according to a `[style]` positional attribute.

    *Parameters:*

    `block`:: Target `BlockNode` to promote or annotate.
    `style_value`:: Raw style name (e.g. `"note"`, `"quote"`, `"sidebar"`, `"discrete"`).
    `document_attributes`:: Active document-level attribute map (used for `[stem]`).
    `strict`:: Strict mode flag forwarded to `DiscreteHeading`.

    *Returns:*

    Tuple `(resulting_block, handled)` where `handled` is `True` if the style
    was consumed (promoted or intentionally ignored for `List`).
    """
    variant = style_value.lower()
    if variant in _ADMONITION_VARIANTS:
        if isinstance(block, Example):
            old_title = block.title
            old_attrs = dict(block.attributes)
            old_loc = block.location
            adm = Admonition(variant=variant, blocks=block.blocks, attributes=old_attrs)
            adm.title = old_title
            adm.location = old_loc
            return adm, True
        block.attributes["style"] = style_value
        return block, True
    if variant == "source":
        block.attributes["style"] = style_value
        return block, True
    if variant == "verse":
        if isinstance(block, (Paragraph, Quote, Example, Open)):
            blocks = block.blocks if hasattr(block, "blocks") else [block]
            delimiter = getattr(block, "delimiter", None)
            return Verse(blocks=blocks, delimiter=delimiter), True
        block.attributes["style"] = style_value
        return block, True
    if variant == "quote":
        if isinstance(block, (Paragraph, Example, Open)):
            return _promote_container(block, Quote, style_value), True
        block.attributes["style"] = style_value
        return block, True
    if variant == "sidebar":
        if isinstance(block, (Paragraph, Example, Open)):
            return _promote_container(block, Sidebar, style_value), True
        block.attributes["style"] = style_value
        return block, True
    if variant in ("discrete", "float"):
        if isinstance(block, Section) and block.title:
            old_attrs = dict(block.attributes)
            old_loc = block.location
            old_abs = getattr(block, "absolute_level", None)
            promoted = DiscreteHeading(
                level=block.level,
                title=block.title,
                absolute_level=old_abs,
                strict=strict,
            )
            promoted.attributes.update(old_attrs)
            promoted.location = old_loc
            return promoted, True
        block.attributes["style"] = style_value
        return block, True
    if variant == "stem":
        stem_variant = document_attributes.get("stem", [Text("asciimath")])
        if isinstance(stem_variant, list) and stem_variant:
            variant_str = getattr(stem_variant[0], "value", "asciimath")
        else:
            variant_str = "asciimath"
        if isinstance(block, (Passthrough, Paragraph)):
            return (
                Stem(
                    variant=variant_str,
                    inlines=block.inlines,
                    delimiter=getattr(block, "delimiter", None),
                ),
                True,
            )
        block.attributes["style"] = style_value
        return block, True
    if isinstance(block, List) and variant in _LIST_STYLES:
        return block, True
    block.attributes["style"] = style_value
    return block, False


def promote_collapsible_and_attribution(block: BlockNode) -> BlockNode:
    """
    Apply `%collapsible` promotion and extract `Quote`/`Verse` `attribution`/`citetitle`.

    *Parameters:*

    `block`:: The `BlockNode` after metadata attachment.

    *Returns:*

    The promoted `Collapsible` (if applicable) or the updated `block`.
    """
    is_collapsible = block.has_option("collapsible")
    style = block.attributes.get("style", "")
    if isinstance(style, str) and style.lower() == "collapsible":
        is_collapsible = True

    if is_collapsible and isinstance(block, (Example, Open)):
        blocks = block.blocks if hasattr(block, "blocks") else [block]
        collapsible_block = Collapsible(
            title=block.title,
            blocks=blocks,
            attributes=block.attributes,
        )
        collapsible_block.location = block.location
        block = collapsible_block

    if isinstance(block, (Quote, Verse)):
        attrs = block.attributes
        attribution = attrs.get("attribution") or attrs.get("author")
        citetitle = attrs.get("citetitle") or attrs.get("title")
        pos = attrs.get("positional", [])
        if not attribution and len(pos) > 1:
            attribution = pos[1]
        if not citetitle and len(pos) > 2:
            citetitle = pos[2]
        if attribution:
            block.attribution = attribution
        if citetitle:
            block.citetitle = citetitle

    return block
