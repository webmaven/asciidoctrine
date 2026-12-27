"""AST/ASG hierarchical section outline extraction."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

from .nodes import Node, Section
from .resolver import slugify_id

__all__ = ["OutlineEntry", "extract_outline"]

_EMPTY_ATTRIBUTES: Mapping[str, Any] = MappingProxyType({})


def _freeze_attr_value(value: Any) -> Any:
    """Recursively freeze common mutable containers inside section attributes."""
    if isinstance(value, Mapping):
        return MappingProxyType({k: _freeze_attr_value(v) for k, v in value.items()})
    if isinstance(value, list):
        return tuple(_freeze_attr_value(v) for v in value)
    if isinstance(value, set):
        return frozenset(_freeze_attr_value(v) for v in value)
    return value


@dataclass(frozen=True, slots=True)
class OutlineEntry:
    """Immutable section entry in a document outline tree.

    Attributes:
        id: Canonical section anchor identifier (explicit ``Section.id`` or slugified title).
        title: Plain-text section title.
        level: Section heading level (clamped to at least the outline's base level).
        children: Nested child outline entries in document order.
        attributes: Read-only snapshot of the source ``Section.attributes``.
    """

    id: str
    title: str
    level: int
    children: tuple[OutlineEntry, ...] = ()
    attributes: Mapping[str, Any] = field(default_factory=lambda: _EMPTY_ATTRIBUTES)


@dataclass(slots=True)
class _OutlineBuilder:
    id: str
    title: str
    level: int
    attributes: Mapping[str, Any]
    children: list[_OutlineBuilder] = field(default_factory=list)

    def freeze(self) -> OutlineEntry:
        return OutlineEntry(
            id=self.id,
            title=self.title,
            level=self.level,
            children=tuple(child.freeze() for child in self.children),
            attributes=self.attributes,
        )


def extract_outline(
    node: Node,
    *,
    max_depth: int | None = None,
) -> tuple[OutlineEntry, ...]:
    """Extract a hierarchical section outline from *node* without mutating it.

    Walks all ``Section`` descendants of *node* in document order, clamps any
    section whose level is shallower than the first section's level, and nests
    entries according to their heading levels.

    Args:
        node: Root AST/ASG ``Node`` (typically a ``Document`` or ``Section``).
        max_depth: Optional maximum nesting depth relative to the first
            section's level (``1`` keeps only top-level sections; values
            ``<= 0`` return an empty tuple). ``None`` includes all levels.

    Returns:
        Tuple of top-level immutable ``OutlineEntry`` instances.

    Raises:
        TypeError: If *node* is not an ``asciidoctrine.nodes.Node`` instance.
    """
    if not isinstance(node, Node):
        raise TypeError(f"Expected Node, got {type(node).__name__}")

    if max_depth is not None and max_depth < 1:
        return ()

    sections = node.find_all(Section)
    if not sections:
        return ()

    base_level = sections[0].level
    roots: list[_OutlineBuilder] = []
    stack: list[_OutlineBuilder] = []

    for sec in sections:
        level = sec.level if sec.level >= base_level else base_level
        if max_depth is not None and (level - base_level + 1) > max_depth:
            continue

        title_str = sec.title.plain_text if sec.title is not None else ""
        anchor_id = sec.id or slugify_id(title_str)
        attrs: Mapping[str, Any] = (
            _freeze_attr_value(sec.attributes) if sec.attributes else _EMPTY_ATTRIBUTES
        )
        builder = _OutlineBuilder(
            id=anchor_id,
            title=title_str,
            level=level,
            attributes=attrs,
        )

        while stack and stack[-1].level >= level:
            stack.pop()

        if stack:
            stack[-1].children.append(builder)
        else:
            roots.append(builder)
        stack.append(builder)

    return tuple(root.freeze() for root in roots)
