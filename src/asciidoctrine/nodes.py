"""Canonical AST node namespace for AsciiDoctrine.

Import the full set of typed AsciiDoc AST node classes via::

    from asciidoctrine import nodes
"""

from __future__ import annotations

import difflib
import re
import warnings
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import (
    TYPE_CHECKING,
    Any,
    NamedTuple,
    Never,
    Protocol,
    TypeVar,
    cast,
    runtime_checkable,
)

if TYPE_CHECKING:
    from .columns import ColumnSpec
    from .errors import AsciiDocDiagnostic
    from .footnotes import FootnoteEntry

NodeT = TypeVar("NodeT", bound="Node")


@dataclass(frozen=True, slots=True)
class SourceSpan:
    """Typed inclusive 1-based source location span for an AST node."""

    start_line: int
    start_col: int
    end_line: int
    end_col: int
    file: str | None = None


@runtime_checkable
class ChildCollection(Protocol):
    """
    Protocol defining the interface for collections that accept child nodes.

    *Methods:*

    `append(child)`:: Appends a child `Node` to the collection.
    `__len__()`:: Returns the number of items in the collection.
    """

    def append(self, child: Node) -> None: ...
    def __len__(self) -> int: ...


"""
Custom Abstract Syntax Tree (AST) for AsciiDoc parsing.
"""


class _NodeAttributeError(AttributeError):
    """Lazy-formatted AttributeError for Node.__getattr__ (zero overhead on hasattr/getattr)."""

    __slots__ = ("_node", "_attr_name")

    def __init__(self, node: Node, name: str) -> None:
        self._node = node
        self._attr_name = name
        super().__init__(name)

    def __str__(self) -> str:
        node = self._node
        name = self._attr_name
        cls_name = type(node).__name__
        if name == "to_dict":
            return (
                f"'{cls_name}' has no attribute 'to_dict'; "
                f"use serialize_to_asg(node) instead."
            )
        if name in ("get", "keys", "items", "values"):
            return (
                f"'{cls_name}' is a typed Node, not a dict (no '.{name}()'); "
                f"access typed attributes directly or use serialize_to_asg(node)."
            )
        attrs = node.__dict__.get("attributes")
        if isinstance(attrs, dict) and name in attrs:
            return (
                f"'{cls_name}' has no attribute '{name}', but '{name}' is in "
                f"node.attributes; use node.attributes.get({name!r})."
            )
        colls = list(node.get_child_collections().keys())
        prop_names = [
            k
            for cls in type(node).__mro__
            for k, v in cls.__dict__.items()
            if isinstance(v, property) and not k.startswith("_")
        ]
        candidates = list(vars(node).keys()) + colls + prop_names
        close = difflib.get_close_matches(name, candidates, n=3, cutoff=0.6)
        hint = ""
        if close:
            hint = f" Did you mean: {', '.join(close)}?"
        elif colls:
            hint = f" Child collections: {', '.join(colls)}."
        return f"'{cls_name}' object has no attribute '{name}'.{hint}"


class Node:
    """
    Base class for all Abstract Syntax Tree (AST) nodes in AsciiDoc.

    `Node` provides tree navigation, child collection indexing, attribute management,
    and traversal helpers (`walk()`, `find_all()`, `find_first()`, `pretty()`).
    Use `serialize_to_asg(node)` to convert nodes into ASG-compatible dictionaries.

    *Attributes:*

    `name`:: Canonical node name identifier (e.g. `"document"`, `"section"`, `"paragraph"`).
    `type`:: Structural node categorization (`"block"`, `"inline"`, `"string"`, `"metadata"`).
    `attributes`:: Mapping of AsciiDoc element attributes (e.g. id, role, style, options).
    `title`:: Optional `Title` node or title AST representation.
    `location`:: Optional `SourceSpan` with inclusive 1-based line and column coordinates.

    *Example:*

    [source,python]
    ----
    from asciidoctrine.nodes import Paragraph, Text

    para = Paragraph([Text("Hello world")])
    assert para.type == "block"
    assert para.name == "paragraph"
    assert len(para.inlines) == 1
    ----
    """

    _source_text: str | None = None

    def __init__(
        self,
        attributes: dict[str, Any] | None = None,
    ) -> None:
        self.name: str = "unknown"
        self.type: str = "block"
        self.attributes: dict[str, Any] = dict(attributes) if attributes else {}
        self._title: Title | None = None
        self.location: SourceSpan | None = None
        self._source_text: str | None = None

    def __repr__(self) -> str:
        """Return a concise, human-readable representation of this node."""
        cls_name = type(self).__name__
        details: list[str] = []
        variant = getattr(self, "variant", None)
        if variant:
            details.append(f"variant={variant!r}")
        level = getattr(self, "level", None)
        if level is not None:
            details.append(f"level={level!r}")
        target = getattr(self, "target", None)
        if target:
            details.append(f"target={target!r}")
        val = getattr(self, "value", None)
        if val is not None:
            val_repr = repr(val)
            if len(val_repr) > 40:
                val_repr = val_repr[:37] + "..."
            details.append(f"value={val_repr}")
        if self.name and self.name != cls_name.lower():
            details.append(f"name={self.name!r}")
        if self.attributes:
            details.append(f"attributes={self.attributes!r}")
        return f"{cls_name}({', '.join(details)})"

    @property
    def plain_text(self) -> str:
        """Return the concatenated plain text content of this node and its children."""
        collections = self.get_child_collections()
        if not collections:
            val = getattr(self, "value", None)
            if val is None:
                return ""
            if isinstance(val, (list, tuple)):
                return "+".join(str(item) for item in val)
            return str(val)
        parts: list[str] = []
        for key, children in collections.items():
            if key in ("inlines", "principal", "terms"):
                text = "".join(child.plain_text for child in children)
            else:
                text = "\n".join(t for child in children if (t := child.plain_text))
            if text:
                parts.append(text)
        return "\n".join(parts)

    @property
    def title_text(self) -> str | None:
        """Return the plain text of this node's title, falling back to `attributes['title']`."""
        if self.title is not None:
            return self.title.plain_text
        attr_title = self.attributes.get("title")
        if attr_title is None:
            return None
        return (
            attr_title.plain_text if isinstance(attr_title, Node) else str(attr_title)
        )

    @property
    def id(self) -> str | None:
        """Return the element ID from `attributes['id']` if present."""
        raw = self.attributes.get("id")
        if raw is None:
            return None
        if isinstance(raw, Node):
            return raw.plain_text
        if hasattr(raw, "value"):
            return str(raw.value)
        return str(raw)

    @id.setter
    def id(self, value: str | None) -> None:
        if value is None:
            self.attributes.pop("id", None)
        else:
            self.attributes["id"] = value

    @property
    def role(self) -> str | None:
        """Return the raw role string from `attributes['role']` if present."""
        raw = self.attributes.get("role")
        if raw is None:
            return None
        if isinstance(raw, str):
            return raw
        if isinstance(raw, (list, tuple, set)):
            return " ".join(str(r) for r in raw if r)
        return str(raw)

    @property
    def roles(self) -> tuple[str, ...]:
        """Return normalized role names from `attributes['role']`."""
        raw = self.attributes.get("role")
        if not raw:
            return ()
        if isinstance(raw, str):
            return tuple(r for r in raw.split() if r)
        if isinstance(raw, (list, tuple, set)):
            parts: list[str] = []
            for r in raw:
                text = (r.plain_text if isinstance(r, Node) else str(r)).strip()
                parts.extend(part for part in text.split() if part)
            return tuple(parts)
        return (str(raw),)

    def has_role(self, role: str, *, include_positional: bool = False) -> bool:
        """
        Return `True` if `role` is present in `self.roles` (or `self.markers` when `include_positional=True`).

        *Parameters:*

        `role`:: Role name to check.
        `include_positional`:: When `True`, also check positional, style, option, and boolean flag markers.

        *Returns:*

        `True` if the role/marker is present on this node.
        """
        if role in self.roles:
            return True
        if include_positional:
            return self.has_marker(role, case_sensitive=True)
        return False

    @property
    def markers(self) -> tuple[str, ...]:
        """Return deduplicated semantic markers from roles, options, style, positional args, and bool flags."""
        seen: dict[str, None] = {}
        for r in self.roles:
            seen[r] = None
        for opt in self.options:
            seen[opt] = None

        style = self.attributes.get("style")
        if isinstance(style, str) and style.strip():
            seen[style.strip()] = None

        positional = self.attributes.get("positional")
        if isinstance(positional, (list, tuple)):
            for item in positional:
                text = (
                    item.plain_text if isinstance(item, Node) else str(item)
                ).strip()
                if text:
                    seen[text] = None

        numeric_keys = sorted(
            (k for k in self.attributes if isinstance(k, str) and k.isdigit()),
            key=int,
        )
        for k in numeric_keys:
            val = self.attributes[k]
            text = (val.plain_text if isinstance(val, Node) else str(val)).strip()
            if text:
                seen[text] = None

        for k, v in self.attributes.items():
            if v is True and isinstance(k, str) and k.strip():
                seen[k.strip()] = None

        return tuple(seen.keys())

    def has_marker(self, marker: str, *, case_sensitive: bool = False) -> bool:
        """
        Return `True` if `marker` is present in `self.markers`.

        *Parameters:*

        `marker`:: Marker, role, style, option, or positional classifier to check.
        `case_sensitive`:: Whether comparison is case-sensitive (defaults to `False`).

        *Returns:*

        `True` if the marker is present.
        """
        if case_sensitive:
            return marker in self.markers
        target = marker.lower()
        return any(m.lower() == target for m in self.markers)

    @property
    def options(self) -> tuple[str, ...]:
        """Return normalized option names from `attributes['options']`."""
        raw = self.attributes.get("options")
        if not raw:
            return ()
        if isinstance(raw, str):
            return tuple(o.strip() for o in raw.split(",") if o.strip())
        if isinstance(raw, (list, tuple, set)):
            opt_parts: list[str] = []
            for o in raw:
                text = (o.plain_text if isinstance(o, Node) else str(o)).strip()
                opt_parts.extend(
                    part.strip() for part in text.split(",") if part.strip()
                )
            return tuple(opt_parts)
        return (str(raw).strip(),)

    def has_option(self, option: str) -> bool:
        """Return `True` if `option` is present in `self.options`."""
        return option in self.options

    @property
    def title(self) -> Title | None:
        """Optional title node, normalized to `Title | None`."""
        return self._title

    @title.setter
    def title(self, value: Title | Sequence[Node] | str | None) -> None:
        if value is None or isinstance(value, Title):
            self._title = value
        elif isinstance(value, str):
            self._title = Title(inlines=[Text(value)])
        elif (
            isinstance(value, Sequence)
            and not isinstance(value, (str, bytes, bytearray))
            and all(isinstance(n, Node) for n in value)
        ):
            self._title = Title(inlines=list(value))
        else:
            raise TypeError(
                f"title must be a Title, str, a sequence of Nodes, or None, got {type(value).__name__}"
            )

    def append(self, child: Node) -> None:
        raise TypeError(f"{type(self).__name__} does not support append()")

    def get_child_collections(self) -> dict[str, list[Node]]:
        """Return a mapping of collection names to lists of child nodes."""
        return {}

    def walk(self) -> Iterator[Node]:
        """Walk the AST, yielding each node including header, title, and footnote inlines."""
        if isinstance(self, Document) and self.footnotes:
            seen: set[int] = set()
            yield self
            if self.header is not None:
                for node in self.header.walk():
                    seen.add(id(node))
                    yield node
            if self.title is not None:
                for node in self.title.walk():
                    seen.add(id(node))
                    yield node
            for collection in self.get_child_collections().values():
                for child in collection:
                    for node in child.walk():
                        seen.add(id(node))
                        yield node
            for fn in self.footnotes:
                for inline in fn.inlines:
                    if id(inline) not in seen:
                        for node in inline.walk():
                            if id(node) not in seen:
                                seen.add(id(node))
                                yield node
            return
        yield self
        if isinstance(self, Document) and self.header is not None:
            yield from self.header.walk()
        if self.title is not None and self.name != "heading":
            yield from self.title.walk()
        for collection in self.get_child_collections().values():
            for child in collection:
                yield from child.walk()

    def find_all(
        self,
        node_type: type[NodeT] | tuple[type[NodeT], ...],
        *,
        role: str | None = None,
    ) -> list[NodeT]:
        """Return all descendant nodes (including self) matching `node_type` and optional `role`."""
        matches: list[NodeT] = []
        for node in self.walk():
            if isinstance(node, node_type) and (role is None or node.has_role(role)):
                matches.append(node)
        return matches

    def find_first(
        self,
        node_type: type[NodeT] | tuple[type[NodeT], ...],
        *,
        role: str | None = None,
    ) -> NodeT | None:
        """Return the first descendant node (including self) matching `node_type` and optional `role`."""
        for node in self.walk():
            if isinstance(node, node_type) and (role is None or node.has_role(role)):
                return node
        return None

    def pretty(self, *, include_locations: bool = False) -> str:
        """Return a compact, indented human-readable tree outline for debugging."""
        lines: list[str] = []

        def _fmt(node: Node, indent: int) -> None:
            prefix = "  " * indent
            loc = ""
            if include_locations and node.location is not None:
                s = node.location
                loc = f" [{s.start_line}:{s.start_col}-{s.end_line}:{s.end_col}]"
            lines.append(f"{prefix}{node!r}{loc}")
            for coll in node.get_child_collections().values():
                for child in coll:
                    _fmt(child, indent + 1)

        _fmt(self, 0)
        return "\n".join(lines)

    def collect_node_types(self) -> list[str]:
        """Return sorted unique lowercase node names (and extension kinds) in this subtree."""
        node_types: set[str] = set()
        for node in self.walk():
            name = node.name
            if name:
                node_types.add(name.lower())
                if isinstance(node, (ExtensionBlock, ExtensionInline)) and node.kind:
                    node_types.add(node.kind.lower())
        return sorted(node_types)

    if not TYPE_CHECKING:

        def __getattr__(self, name: str) -> Never:
            if name.startswith("_"):
                raise AttributeError(name)
            raise _NodeAttributeError(self, name)


class InlineNode(Node):
    """
    A base class for nodes that represent inline content and text formatting.

    Inline nodes represent character-level markup and inline macros, including
    spans (bold, italic, monospace, mark), references (hyperlinks, cross-references, footnotes),
    inline macros (kbd, button, menu), stem equations, and raw text segments.

    *Attributes:*

    `inlines`:: List of child inline-level `Node` instances contained within this node.
    `is_macro`:: `True` when this inline node represents a custom inline macro invocation.
    """

    is_macro: bool = False

    def append(self, child: Node) -> None:
        cast(ChildCollection, getattr(self, "inlines")).append(child)  # noqa: B009


class BlockNode(Node):
    """
    A base class for nodes that represent block-level structural content.

    Block nodes represent structural document elements such as sections, paragraphs,
    lists, delimited blocks (listings, sidebars, quotes, examples), tables, and containers.
    They encapsulate child `blocks` or principal inline sequences.

    *Attributes:*

    `blocks`:: List of child block-level `Node` instances contained within this block.
    """

    def append(self, child: Node) -> None:
        cast(ChildCollection, getattr(self, "blocks")).append(child)  # noqa: B009

    @property
    def has_metadata(self) -> bool:
        """Return True if this block node has attached attributes or a title."""
        return bool(self.attributes) or (getattr(self, "title", None) is not None)


class Docinfo(Node):
    """Represents header and footer injected document metadata."""

    def __init__(
        self,
        head_content: str = "",
        footer_content: str = "",
        attributes: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(attributes=attributes)
        self.name = "docinfo"
        self.type = "metadata"
        self.head_content = head_content
        self.footer_content = footer_content


class Document(BlockNode):
    """
    The root node of an AsciiDoc document AST.

    `Document` encapsulates the top-level structure of an AsciiDoc file, including the
    optional document `Header` (title, authors, revision, and document attributes),
    injected `Docinfo` metadata, body block elements, footnotes, and diagnostics.

    *Attributes:*

    `blocks`:: List of top-level `BlockNode` elements constituting the document body.
    `header`:: Optional `Header` node with document title, authors, revision, and attrs.
    `docinfo`:: Optional `Docinfo` node holding injected raw HTML header/footer content.
    `base_dir`:: Base directory path used during parsing to resolve relative includes.
    `is_preprocessed`:: Boolean flag indicating if directives were expanded.
    `included_files`:: List of file path strings included during document preprocessing.
    `footnotes`:: `list[FootnoteEntry]` of resolved footnotes collected across the document.
    `diagnostics`:: `list[AsciiDocDiagnostic]` collected by permissive parsing or resolution.
    `title`:: Optional document title `Title` node.

    *Example:*

    [source,python]
    ----
    from asciidoctrine import parse_ast

    doc = parse_ast("= My Document\\nAuthor Name\\n\\nFirst paragraph.")
    assert doc.name == "document"
    assert doc.header is not None
    assert len(doc.blocks) == 1
    ----
    """

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"blocks": self.blocks}

    def __init__(
        self,
        blocks: Sequence[Node] | None = None,
        base_dir: str | None = None,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "document"
        self.type = "block"
        self.blocks: list[Node] = list(blocks) if blocks else []
        self.header: Header | None = None
        self.docinfo: Docinfo | None = None
        self.had_trailing_newline: bool = True
        self.line_ending: str = "\n"
        self.is_preprocessed: bool = False
        self.included_files: list[str] = []
        self.base_dir: str | None = base_dir
        self.footnotes: list[FootnoteEntry] = []
        self.diagnostics: list[AsciiDocDiagnostic] = []
        self._unset_attributes: set[str] = set()

    @property
    def document_title(self) -> str | None:
        """Return the plain-text document title from `header.title` or `self.title_text`."""
        if self.header and self.header.title:
            return self.header.title.plain_text or None
        return self.title_text or None


class Title(InlineNode):
    """Represents the title of a document or a section."""

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"inlines": self.inlines}

    def __init__(
        self,
        inlines: Sequence[Node] | None = None,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "title"
        self.type = "inline"
        self.inlines: list[Node] = list(inlines) if inlines else []


class Author(Node):
    """Represents an author entry in the document header."""

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"inlines": self.inlines}

    def __init__(
        self,
        inlines: Sequence[Node] | None = None,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "author"
        self.type = "metadata"
        self.inlines: list[Node] = list(inlines) if inlines else []

    def append(self, child: Node) -> None:
        self.inlines.append(child)

    def _parsed_fields(self) -> dict[str, str]:
        """Parse author plain text into structured name/address components."""
        raw = self.plain_text.strip()
        m = re.match(r"^(.*?)(?:\s*<([^<>]+)>)?$", raw)
        name_part = m.group(1).strip() if m else raw
        address = m.group(2).strip() if (m and m.group(2)) else ""

        words = [w for w in name_part.split() if w]
        firstname = ""
        middlename = ""
        lastname = ""
        if len(words) == 1:
            firstname = words[0].replace("_", " ")
        elif len(words) == 2:
            firstname = words[0].replace("_", " ")
            lastname = words[1].replace("_", " ")
        elif len(words) >= 3:
            firstname = words[0].replace("_", " ")
            middlename = words[1].replace("_", " ")
            lastname = " ".join(w.replace("_", " ") for w in words[2:])

        parts = [p for p in (firstname, middlename, lastname) if p]
        fullname = " ".join(parts) if parts else name_part
        initials = "".join(p[0] for p in parts if p)

        result: dict[str, str] = {}
        if fullname:
            result["fullname"] = fullname
        if initials:
            result["initials"] = initials
        if firstname:
            result["firstname"] = firstname
        if middlename:
            result["middlename"] = middlename
        if lastname:
            result["lastname"] = lastname
        if address:
            result["address"] = address
        return result

    @property
    def fullname(self) -> str:
        return self._parsed_fields().get("fullname", "")

    @property
    def firstname(self) -> str:
        return self._parsed_fields().get("firstname", "")

    @property
    def middlename(self) -> str:
        return self._parsed_fields().get("middlename", "")

    @property
    def lastname(self) -> str:
        return self._parsed_fields().get("lastname", "")

    @property
    def initials(self) -> str:
        return self._parsed_fields().get("initials", "")

    @property
    def address(self) -> str:
        return self._parsed_fields().get("address", "")


class Revision(Node):
    """Represents a revision entry in the document header."""

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"inlines": self.inlines}

    def __init__(
        self,
        inlines: Sequence[Node] | None = None,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "revision"
        self.type = "metadata"
        self.value: str = ""
        self.inlines: list[Node] = list(inlines) if inlines else []

    def append(self, child: Node) -> None:
        self.inlines.append(child)

    def parse_attributes(self) -> dict[str, str]:
        """Parse revision line into `revnumber`, `revdate`, and `revremark` attributes."""
        raw = self.plain_text.strip()
        if not raw:
            return {}

        revremark = ""
        if ":" in raw:
            left, remark_part = raw.split(":", 1)
            revremark = remark_part.strip()
        else:
            left = raw

        revdate = ""
        if "," in left:
            num_part, date_part = left.split(",", 1)
            revdate = date_part.strip()
        else:
            num_part = left

        num_part = num_part.strip()
        if any(ch.isdigit() for ch in num_part):
            revnumber = re.sub(r"^[^\d]+", "", num_part)
        else:
            revnumber = num_part

        attrs: dict[str, str] = {}
        if revnumber:
            attrs["revnumber"] = revnumber
        if revdate:
            attrs["revdate"] = revdate
        if revremark:
            attrs["revremark"] = revremark
        return attrs

    @property
    def revnumber(self) -> str:
        return self.parse_attributes().get("revnumber", "")

    @property
    def revdate(self) -> str:
        return self.parse_attributes().get("revdate", "")

    @property
    def revremark(self) -> str:
        return self.parse_attributes().get("revremark", "")


def validate_absolute_level(
    value: int | None, strict: bool = False, stacklevel: int = 3
) -> int | None:
    """
    Validate and optionally clamp an absolute heading level to the range 1–6.

    In strict mode, an `AsciiDocSyntaxError` is raised if `value` is outside `[1, 6]`.
    In default mode, values < 1 are clamped to 1 and values > 6 are clamped to 6,
    emitting a `UserWarning`.

    *Parameters:*

    `value`::
      The proposed integer absolute level, or `None`.
    `strict`::
      Boolean flag indicating whether to enforce strict mode validation. Defaults to `False`.
    `stacklevel`::
      Stacklevel integer passed to `warnings.warn`. Defaults to `3` so warnings attribute caller code.

    *Returns:*

    The validated integer in `[1, 6]`, or `None` if `value` is `None`.
    """
    if value is None:
        return None
    if not (1 <= value <= 6):
        if strict:
            from .errors import AsciiDocSyntaxError

            raise AsciiDocSyntaxError(
                f"Absolute heading level {value} is out of range [1, 6]."
            )
        clamped = max(1, min(6, value))
        warnings.warn(
            f"Absolute heading level {value} is out of range [1, 6]; clamping to {clamped}.",
            UserWarning,
            stacklevel=stacklevel,
        )
        return clamped
    return value


class DiscreteHeading(BlockNode):
    """
    Represents a discrete (floating) heading that does not start a structural section.

    In AsciiDoc, discrete headings are block elements that render visually as headings
    but do not create a new nesting level or affect the document's outline or TOC.
    They are typically created by applying the `[discrete]` block attribute to a heading.

    *Attributes:*

    `level`:: 1-based integer heading level (1 = `==`, 2 = `===`, etc.).
    `title`:: A `Title` node containing the inline elements of the heading text.
    `absolute_level`:: Optional 1-based integer (1–6) specifying an absolute HTML heading level. When set, renderers use it directly as the heading depth.

    *Example:*

    [source,python]
    ----
    from asciidoctrine.nodes import DiscreteHeading, Title
    from asciidoctrine.nodes import Text

    heading = DiscreteHeading(level=2, title=Title([Text("My Floating Heading")]), absolute_level=3)
    assert heading.name == "heading"
    assert heading.absolute_level == 3
    ----
    """

    def get_child_collections(self) -> dict[str, list[Node]]:
        if self.title is not None:
            return {"inlines": self.title.inlines}
        return {}

    def __init__(
        self,
        level: int,
        title: Title | Sequence[Node] | str | None = None,
        absolute_level: int | None = None,
        strict: bool = False,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "heading"
        self.type = "block"
        self.level = level
        self.title = title
        self._absolute_level: int | None = None
        if absolute_level is not None:
            self._absolute_level = validate_absolute_level(
                absolute_level, strict=strict, stacklevel=3
            )

    @property
    def absolute_level(self) -> int | None:
        """
        Optional 1-based integer heading level (1–6) specifying an absolute HTML heading level.

        When set, document renderers use this value directly as the heading depth, bypassing
        document-relative section depth. Valid range is 1 to 6 inclusive. In strict mode,
        values outside 1–6 raise an `AsciiDocSyntaxError`; in default mode, out-of-range values
        are clamped to [1, 6] with a `UserWarning`.
        """
        return self._absolute_level

    @absolute_level.setter
    def absolute_level(self, value: int | None) -> None:
        self._absolute_level = validate_absolute_level(value, strict=False)

    def set_absolute_level(self, value: int | None, strict: bool = False) -> None:
        """
        Set the absolute heading level with mode-dependent validation.

        *Parameters:*

        `value`::
          The proposed 1-based integer heading level (1–6), or `None` to clear.
        `strict`::
          If `True`, raises `AsciiDocSyntaxError` when `value` is outside `[1, 6]`.
          If `False` (default mode), clamps out-of-range values to `[1, 6]` and emits a `UserWarning`.

        *Returns:*

        `None`
        """
        self._absolute_level = validate_absolute_level(value, strict=strict)


class Header(Node):
    """A container for the document's header metadata."""

    def __init__(
        self,
        title: Title | Sequence[Node] | str | None = None,
        authors: list[Author] | None = None,
        revision: Revision | None = None,
        attributes: dict[str, Any] | None = None,
        docinfo: Docinfo | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "header"
        self.type = "block"
        self.title = title
        self.authors = authors or []
        self.revision = revision
        self.docinfo = docinfo
        self._unset_attributes: set[str] = set()

    def get_implicit_attributes(self) -> dict[str, str]:
        """Compute implicit document attributes derived from header authors and revision."""
        attrs: dict[str, str] = {}
        if self.authors:
            fullnames: list[str] = []
            for idx, author in enumerate(self.authors, start=1):
                info = author._parsed_fields()
                suffix = "" if idx == 1 else f"_{idx}"
                if "fullname" in info:
                    attrs[f"author{suffix}"] = info["fullname"]
                    fullnames.append(info["fullname"])
                if "firstname" in info:
                    attrs[f"firstname{suffix}"] = info["firstname"]
                if "middlename" in info:
                    attrs[f"middlename{suffix}"] = info["middlename"]
                if "lastname" in info:
                    attrs[f"lastname{suffix}"] = info["lastname"]
                if "initials" in info:
                    attrs[f"authorinitials{suffix}"] = info["initials"]
                if "address" in info:
                    attrs[f"email{suffix}"] = info["address"]
            if fullnames:
                attrs["authors"] = ", ".join(fullnames)
        if self.revision:
            attrs.update(self.revision.parse_attributes())
        return attrs


class Section(BlockNode):
    """
    A structural section container within an AsciiDoc document.

    Sections correspond to headed sections (e.g. +== Section Title+, +=== Subsection Title+),
    storing their heading level, section title inlines, section-level metadata attributes (such as anchor IDs and roles),
    and all nested child blocks contained within the section body.

    *Attributes:*

    `level`:: 1-based integer section depth (1 = `==`, 2 = `===`, etc.).
    `title`:: Optional `Title` inline container representing the section title text.
    `blocks`:: List of child `BlockNode` instances comprising the section body and nested subsections.
    `absolute_level`:: Optional 1-based integer (1–6) specifying an absolute HTML heading level. When set, renderers use it directly as the heading depth.

    *Example:*

    [source,python]
    ----
    from asciidoctrine import parse_ast

    doc = parse_ast("== Getting Started\\n\\nFollow these steps.")
    section = doc.blocks[0]
    assert section.name == "section"
    assert section.level == 1
    ----
    """

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"blocks": self.blocks}

    def __init__(
        self,
        level: int,
        title: Title | Sequence[Node] | str | None = None,
        blocks: Sequence[Node] | None = None,
        absolute_level: int | None = None,
        strict: bool = False,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "section"
        self.type = "block"
        self.level = level
        self.title = title
        self.blocks: list[Node] = list(blocks) if blocks else []
        self._absolute_level: int | None = None
        if absolute_level is not None:
            self._absolute_level = validate_absolute_level(
                absolute_level, strict=strict, stacklevel=3
            )

    @property
    def absolute_level(self) -> int | None:
        """
        Optional 1-based integer heading level (1–6) specifying an absolute HTML heading level.

        When set, document renderers use this value directly as the heading depth, bypassing
        document-relative section depth. Valid range is 1 to 6 inclusive. In strict mode,
        values outside 1–6 raise an `AsciiDocSyntaxError`; in default mode, out-of-range values
        are clamped to [1, 6] with a `UserWarning`.
        """
        return self._absolute_level

    @absolute_level.setter
    def absolute_level(self, value: int | None) -> None:
        self._absolute_level = validate_absolute_level(value, strict=False)

    def set_absolute_level(self, value: int | None, strict: bool = False) -> None:
        """
        Set the absolute heading level with mode-dependent validation.

        *Parameters:*

        `value`::
          The proposed 1-based integer heading level (1–6), or `None` to clear.
        `strict`::
          If `True`, raises `AsciiDocSyntaxError` when `value` is outside `[1, 6]`.
          If `False` (default mode), clamps out-of-range values to `[1, 6]` and emits a `UserWarning`.

        *Returns:*

        `None`
        """
        self._absolute_level = validate_absolute_level(value, strict=strict)


class Paragraph(BlockNode):
    """
    A block-level node representing a paragraph of text.

    Paragraphs are contiguous lines of text separated by blank lines or block delimiters.
    They contain a sequence of child inline nodes (formatted text spans, links, references, plain text).

    *Attributes:*

    `inlines`:: List of child `InlineNode` instances (e.g., `Text`, `Span`, `Ref`) forming the paragraph content.

    *Example:*

    [source,python]
    ----
    from asciidoctrine.nodes import Paragraph, Text

    para = Paragraph([Text("This is a paragraph.")])
    assert len(para.inlines) == 1
    ----
    """

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"inlines": self.inlines}

    def __init__(
        self,
        inlines: Sequence[Node] | None = None,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "paragraph"
        self.type = "block"
        self.inlines: list[Node] = list(inlines) if inlines else []

    def append(self, child: Node) -> None:
        self.inlines.append(child)


class Text(InlineNode):
    """A leaf node representing a segment of plain text."""

    def __init__(
        self,
        value: str,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "text"
        self.type = "string"
        self.value = value


class Break(InlineNode):
    """An inline node representing a hard line break."""

    def __init__(self, attributes: dict[str, Any] | None = None) -> None:
        super().__init__(attributes=attributes)
        self.name = "break"
        self.type = "inline"

    @property
    def plain_text(self) -> str:
        """Return a newline for a hard line break."""
        return "\n"


class InlinePassthrough(InlineNode):
    """An inline node representing raw passthrough text."""

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {}

    def __init__(
        self,
        value: str,
        inlines: Sequence[Node] | None = None,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "passthrough"
        self.type = "inline"
        self.value = value
        self.inlines: list[Node] = list(inlines) if inlines else []
        self.form: str | None = None


class Kbd(InlineNode):
    """An inline node for a keyboard shortcut."""

    def __init__(
        self,
        keys: list[str],
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "kbd"
        self.type = "inline"
        self.value = keys


class Button(InlineNode):
    """An inline node for a UI button."""

    def __init__(
        self,
        label: str,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "button"
        self.type = "inline"
        self.value = label


class Menu(InlineNode):
    """An inline node for a UI menu selection."""

    def __init__(
        self,
        menu: str,
        items: list[str],
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "menu"
        self.type = "inline"
        self.menu = menu
        self.items = items

    @property
    def plain_text(self) -> str:
        """Return the menu path as a plain string."""
        if self.items:
            return f"{self.menu} > {' > '.join(self.items)}"
        return self.menu


class Callout(InlineNode):
    """An inline node representing a callout (e.g., <1>)."""

    def __init__(
        self,
        number: int,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "callout"
        self.type = "inline"
        self.value = number

    @property
    def plain_text(self) -> str:
        """Return the callout marker text (e.g., `'<1>'`)."""
        return f"<{self.value}>"


class InlineStem(InlineNode):
    """An inline node for mathematical expressions."""

    def __init__(
        self,
        variant: str,
        value: str,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "stem"
        self.type = "inline"
        self.variant = variant
        self.value = value


class CalloutList(BlockNode):
    """A block node representing a list of callout descriptions."""

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"items": cast(list[Node], self.items)}

    def __init__(
        self,
        items: Sequence[CalloutListItem] | None = None,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "calloutList"
        self.type = "block"
        self.items: list[CalloutListItem] = list(items) if items else []

    def append(self, child: Node) -> None:
        if isinstance(child, CalloutListItem):
            self.items.append(child)
        else:
            super().append(child)


class CalloutListItem(BlockNode):
    """A node representing a single item in a callout list."""

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"principal": self.principal, "blocks": self.blocks}

    def __init__(
        self,
        number: int,
        principal: Sequence[Node] | None = None,
        blocks: Sequence[Node] | None = None,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "calloutListItem"
        self.type = "block"
        self.marker = f"<{number}>"
        self.value = number
        self.principal: list[Node] = list(principal) if principal else []
        self.blocks: list[Node] = list(blocks) if blocks else []


class Span(InlineNode):
    """
    An inline node representing formatted or stylized text spans.

    Spans represent text styling constructs such as strong (+*bold*+, +**bold**+),
    emphasis (+_italic_+, +__italic__+), monospaced code (+`code`+, +``code``+),
    superscript (+^super^+), subscript (+~sub~+), or custom-roled text spans (+[.role]#text#+).

    *Attributes:*

    `variant`:: Formatting style kind (e.g. `"strong"`, `"emphasis"`, `"code"`, `"superscript"`, `"subscript"`, `"mark"`).
    `form`:: Syntax boundary constraint: `"constrained"` (e.g., `*word*`) or `"unconstrained"` (e.g., `**chars**`).
    `inlines`:: List of child inline nodes nested within the formatted span.

    *Example:*

    [source,python]
    ----
    from asciidoctrine.nodes import Span, Text

    bold_span = Span(variant="strong", inlines=[Text("important")], form="constrained")
    assert bold_span.variant == "strong"
    ----
    """

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"inlines": self.inlines}

    def __init__(
        self,
        variant: str,
        inlines: Sequence[Node] | None = None,
        form: str = "constrained",
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "span"
        self.type = "inline"
        self.variant = variant
        self.form = form
        self.inlines: list[Node] = list(inlines) if inlines else []


class Ref(InlineNode):
    """
    An inline node representing hyperlinks, cross-references, and footnote references.

    `Ref` handles URL links, internal cross-references, document anchors,
    and footnote references.

    *Attributes:*

    `variant`:: The reference variant (e.g. `"link"`, `"xref"`, `"anchor"`, `"footnote"`).
    `target`:: Raw target string from source (e.g. `"https://asciidoctor.org"`, `"chapter1.adoc#intro"`, `"intro"`).
    `inlines`:: Optional child inline nodes representing custom link or reference label text.
    `resolved_strategy`:: Set by `SemanticResolver` to `"same_file"`, `"cross_file"`, or `"unresolved"`.
    `resolved_file_target`:: Set by `SemanticResolver` to the resolved target file ID.
    `resolved_anchor_target`:: Set by `SemanticResolver` to the resolved target anchor or section ID.
    `target_node_instance`:: Direct live memory pointer to the resolved target `Node` AST instance. Excluded from `serialize_to_asg()` serialization to prevent circular references.
    `index`:: 1-based sequential numerical index for footnote references set by `SemanticResolver`.

    *Example:*

    [source,python]
    ----
    from asciidoctrine.nodes import Ref, Text

    link = Ref(variant="link", target="https://asciidoctor.org", inlines=[Text("AsciiDoctor")])
    assert link.target == "https://asciidoctor.org"
    ----
    """

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"inlines": self.inlines}

    def __init__(
        self,
        variant: str,
        target: str,
        inlines: list[Node] | None = None,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "ref"
        self.type = "inline"
        self.variant = variant
        self.target = target
        self.inlines: list[Node] = list(inlines) if inlines else []
        self.resolved_strategy: str | None = None
        self.resolved_file_target: str | None = None
        self.resolved_anchor_target: str | None = None
        self.target_node_instance: Node | None = None
        self.index: int | None = None

    @property
    def plain_text(self) -> str:
        """Return label plain text if present, otherwise the target string."""
        if self.inlines:
            return "".join(child.plain_text for child in self.inlines)
        return self.target


class Image(BlockNode):
    """
    A block-level node representing an image macro (`image::target[attrlist]`).
    """

    form: str = "macro"

    def __init__(
        self,
        target: str,
        alt: str = "",
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "image"
        self.type = "block"
        self.target = target
        if alt and "alt" not in self.attributes:
            self.attributes["alt"] = alt

    @property
    def alt(self) -> str:
        """Alternative text from `attributes['alt']`, or empty string."""
        raw = self.attributes.get("alt")
        return str(raw) if raw is not None else ""


class InlineImage(InlineNode):
    """
    An inline-level node representing an inline image macro (`image:target[]`).
    """

    form: str = "macro"

    def __init__(
        self,
        target: str,
        alt: str = "",
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "image"
        self.type = "inline"
        self.target = target
        if alt and "alt" not in self.attributes:
            self.attributes["alt"] = alt

    @property
    def alt(self) -> str:
        """Alternative text from `attributes['alt']`, or empty string."""
        raw = self.attributes.get("alt")
        return str(raw) if raw is not None else ""


class Icon(InlineNode):
    """
    An inline-level node representing an inline icon macro (`icon:name[]`).
    """

    form: str = "macro"

    def __init__(
        self,
        target: str,
        alt: str = "",
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "icon"
        self.type = "inline"
        self.target = target
        if alt and "alt" not in self.attributes:
            self.attributes["alt"] = alt

    @property
    def alt(self) -> str:
        """Alternative text from `attributes['alt']`, or empty string."""
        raw = self.attributes.get("alt")
        return str(raw) if raw is not None else ""


class Audio(BlockNode):
    """
    A block node representing an audio macro.

    Corresponds to the `audio::target[attrlist]` block macro in AsciiDoc.
    Encapsulates the audio media target URI or relative path, syntactic form,
    structural categorization (`"block"`), and named playback and display
    attributes (such as `autoplay`, `loop`, `controls`, and `title`).

    *Attributes:*

    `target`:: Target specifier string representing the audio file path or URL.
    `form`:: Syntactic form identifier, always `"macro"`.
    `type`:: Structural node categorization, always `"block"`.
    `attributes`:: Mapping of audio configuration options (e.g. `autoplay`, `controls`, `loop`, `title`).

    *Example:*

    [source,python]
    ----
    from asciidoctrine.nodes import Audio

    audio = Audio(target="podcast.mp3", attributes={"autoplay": "true"})
    assert audio.name == "audio"
    assert audio.form == "macro"
    assert audio.type == "block"
    assert audio.target == "podcast.mp3"
    assert audio.attributes["autoplay"] == "true"
    ----
    """

    form: str = "macro"

    def __init__(
        self,
        target: str,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "audio"
        self.type = "block"
        self.target = target


class Video(BlockNode):
    """
    A block node representing a video macro.

    Corresponds to the `video::target[attrlist]` block macro in AsciiDoc.
    Encapsulates the video media target URI or relative path, syntactic form,
    structural categorization (`"block"`), and named playback and display
    attributes (such as `width`, `height`, `autoplay`, `controls`, `poster`, and `title`).

    *Attributes:*

    `target`:: Target specifier string representing the video file path or URL.
    `form`:: Syntactic form identifier, always `"macro"`.
    `type`:: Structural node categorization, always `"block"`.
    `attributes`:: Mapping of video configuration options (e.g. `width`, `height`, `controls`, `title`).

    *Example:*

    [source,python]
    ----
    from asciidoctrine.nodes import Video

    video = Video(target="screencast.mp4", attributes={"width": "640", "height": "360"})
    assert video.name == "video"
    assert video.form == "macro"
    assert video.type == "block"
    assert video.target == "screencast.mp4"
    assert video.attributes["width"] == "640"
    ----
    """

    form: str = "macro"

    def __init__(
        self,
        target: str,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "video"
        self.type = "block"
        self.target = target


class List(BlockNode):
    """
    A block node representing a list (ordered, unordered, or callout).

    Encapsulates child `ListItem` elements, list variant (`"ordered"`, `"unordered"`,
    or `"callout"`), list marker string, and optional ordered list properties
    including `numeration`, start offset `start`, and `reversed` order.

    *Attributes:*

    `variant`:: List variant string (`"ordered"`, `"unordered"`, or `"callout"`).
    `marker`:: Repeating marker character string (e.g. `"."`, `"*"`).
    `items`:: List of child `ListItem` nodes contained within this list.
    `numeration`:: Optional numeration style for ordered lists (`"arabic"`,
      `"loweralpha"`, `"upperalpha"`, `"lowerroman"`, `"upperroman"`).
    `start`:: Optional starting number offset for ordered lists.
    `reversed`:: Boolean flag indicating whether ordered list numbering is reversed.

    *Example:*

    [source,python]
    ----
    from asciidoctrine.nodes import List, ListItem, Text

    item = ListItem(marker=".", principal=[Text("First item")])
    olist = List(
        variant="ordered",
        marker=".",
        items=[item],
        numeration="loweralpha",
        start=3,
        reversed=True,
    )
    assert olist.name == "list"
    assert olist.numeration == "loweralpha"
    assert olist.start == 3
    assert olist.reversed is True
    ----
    """

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"items": cast(list[Node], self.items)}

    def __init__(
        self,
        variant: str,
        marker: str,
        items: Sequence[ListItem] | None = None,
        numeration: str | None = None,
        start: int | None = None,
        reversed: bool = False,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "list"
        self.type = "block"
        self.variant = variant
        self.marker = marker
        self.items: list[ListItem] = list(items) if items else []
        self.numeration = numeration
        self.start = start
        self.reversed = reversed

    @property
    def has_metadata(self) -> bool:
        """Return True if this list has attached attributes, title, numeration, start, or reversed."""
        return (
            super().has_metadata
            or self.numeration is not None
            or self.start is not None
            or self.reversed
        )

    def append(self, child: Node) -> None:
        if isinstance(child, ListItem):
            self.items.append(child)
        else:
            super().append(child)


class ListItem(BlockNode):
    """
    A block node representing a single item within a list.

    Can contain principal inline nodes representing the item's primary text content
    as well as child block nodes attached via list continuation (`+`).
    When part of a checklist, the `checked` attribute indicates the checkbox state.

    *Attributes:*

    `marker`:: Repeating marker character string identifying the list level.
    `principal`:: Sequence of inline nodes representing the primary text of the item.
    `blocks`:: Sequence of child block nodes attached to the item.
    `checked`:: Optional boolean indicating checklist state (`True` for checked,
      `False` for unchecked, `None` for standard non-checklist items).

    *Example:*

    [source,python]
    ----
    from asciidoctrine.nodes import ListItem, Text

    item = ListItem(marker="*", principal=[Text("Task item")], checked=False)
    assert item.name == "listItem"
    assert item.checked is False
    ----
    """

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"principal": self.principal, "blocks": self.blocks}

    def __init__(
        self,
        marker: str,
        principal: Sequence[Node] | None = None,
        blocks: Sequence[Node] | None = None,
        checked: bool | None = None,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "listItem"
        self.type = "block"
        self.marker = marker
        self.principal: list[Node] = list(principal) if principal else []
        self.blocks: list[Node] = list(blocks) if blocks else []
        self.checked = checked


class DescriptionList(BlockNode):
    """A block node representing a description list (term-definition pairs)."""

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"items": cast(list[Node], self.items)}

    def __init__(
        self,
        items: Sequence[DescriptionListItem] | None = None,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "descriptionList"
        self.type = "block"
        self.items: list[DescriptionListItem] = list(items) if items else []

    def append(self, child: Node) -> None:
        if isinstance(child, DescriptionListItem):
            self.items.append(child)
        else:
            super().append(child)


class DescriptionListItem(BlockNode):
    """A node representing a single term-description pair within a description list."""

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {
            "terms": cast(list[Node], self.terms),
            "blocks": self.blocks,
        }

    def __init__(
        self,
        terms: list[DescriptionListTerm],
        blocks: Sequence[Node] | None = None,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "descriptionListItem"
        self.type = "block"
        self.terms = terms
        self.blocks: list[Node] = list(blocks) if blocks else []

    @property
    def plain_text(self) -> str:
        """Return newline-joined plain text of terms followed by description blocks."""
        parts = [t.plain_text for t in self.terms] + [b.plain_text for b in self.blocks]
        return "\n".join(p for p in parts if p)


class DescriptionListTerm(InlineNode):
    """A node representing the term part of a description list item."""

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"inlines": self.inlines}

    def __init__(
        self,
        inlines: Sequence[Node] | None = None,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "descriptionListTerm"
        self.type = "inline"
        self.inlines: list[Node] = list(inlines) if inlines else []


CALLOUT_RE = re.compile(
    r"(?:\s+|^)"
    r"(?:(?P<prefix>(?://|#|;;?|--|/\*|<!--)\s*))?"
    r"(?P<markers>(?:<\d+>\s*|<\.>\s*)+)"
    r"(?P<suffix>\*/|-->)?"
    r"\s*$"
)

HTML_BARE_CALLOUT_RE = re.compile(r"(?:\s+|^)<!--\s*(?P<num>\d+|\.)\s*-->\s*$")


class VerbatimBlockMixin:
    """Mixin class for blocks containing verbatim text/code with callouts (e.g., Listing, Literal)."""

    @property
    def code(self) -> str:
        parts = []
        for child in getattr(self, "inlines", []):
            if isinstance(child, Callout):
                parts.append(f" <{child.value}>")
            else:
                parts.append(child.plain_text)
        return "".join(parts)

    @property
    def stripped_code(self) -> str:
        inlines = getattr(self, "inlines", [])
        if any(isinstance(c, Callout) for c in inlines):
            return "".join(
                child.plain_text for child in inlines if not isinstance(child, Callout)
            )

        lines = self.code.splitlines(keepends=True)
        stripped_lines = []
        for line in lines:
            if line.endswith("\r\n"):
                text, nl = line[:-2], "\r\n"
            elif line.endswith("\n"):
                text, nl = line[:-1], "\n"
            else:
                text, nl = line, ""

            m = CALLOUT_RE.search(text)
            if m:
                stripped_text = text[: m.start()]
            else:
                m2 = HTML_BARE_CALLOUT_RE.search(text)
                if m2:
                    stripped_text = text[: m2.start()]
                else:
                    stripped_text = text
            stripped_lines.append(stripped_text + nl)
        return "".join(stripped_lines)

    @property
    def callouts(self) -> dict[int, list[int]]:
        inlines = getattr(self, "inlines", [])
        if any(isinstance(c, Callout) for c in inlines):
            callout_map: dict[int, list[int]] = {}
            cur_line = 1
            for child in inlines:
                if isinstance(child, Callout):
                    val = getattr(child, "value", None)
                    if val is not None:
                        callout_map.setdefault(cur_line, []).append(int(val))
                else:
                    cur_line += child.plain_text.count("\n")
            return callout_map

        lines = self.code.splitlines()
        callout_map = {}
        next_auto = 1
        for idx, line in enumerate(lines, start=1):
            m = CALLOUT_RE.search(line)
            raw_nums = []
            if m:
                markers = m.group("markers")
                raw_nums = re.findall(r"<(\d+|\.)>", markers)
            else:
                m2 = HTML_BARE_CALLOUT_RE.search(line)
                if m2:
                    raw_nums = [m2.group("num")]

            if raw_nums:
                line_callouts = []
                for num in raw_nums:
                    if num == ".":
                        line_callouts.append(next_auto)
                        next_auto += 1
                    else:
                        val = int(num)
                        line_callouts.append(val)
                        next_auto = max(next_auto, val + 1)
                callout_map[idx] = line_callouts
        return callout_map


class Listing(VerbatimBlockMixin, BlockNode):
    """
    A block-level node representing verbatim source code or preformatted listings.

    Listing blocks are enclosed in 4-or-more hyphens (+----+ or +------+) or styled with +[source,language]+.
    They preserve whitespace, provide source highlighting language metadata, and support
    embedded callout markers (+<1>+, +<2>+).

    *Attributes:*

    `inlines`:: List of child inline nodes (e.g. `Text`, `Callout`) containing the verbatim code and callouts.
    `attributes`:: Block attributes mapping, containing keys such as `"language"`, `"title"`, `"style"`, and `"id"`.
    `delimiter`:: The verbatim block delimiter string (defaults to `"----"`).
    `code`:: Property returning the full code content including callout markers.
    `stripped_code`:: Property returning code content with callout markers stripped out.
    `callouts`:: Property returning a mapping of 1-based line numbers to lists of callout integer identifiers.

    *Example:*

    [source,python]
    ----
    from asciidoctrine import parse_ast

    doc = parse_ast("[source,python]\\n----\\nprint('Hello') <1>\\n----")
    listing = doc.blocks[0]
    assert listing.name == "listing"
    assert listing.language == "python"
    assert 1 in listing.callouts
    ----
    """

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"inlines": self.inlines}

    def __init__(
        self,
        inlines: Sequence[Node] | None = None,
        attributes: dict[str, Any] | None = None,
        delimiter: str = "----",
    ):
        super().__init__(attributes=attributes)
        self.name = "listing"
        self.type = "block"
        self.form = "delimited"
        self.delimiter = delimiter
        self.inlines: list[Node] = list(inlines) if inlines else []

    @property
    def code_line(self) -> int:
        """
        Return the exact 1-based line number of the first content line in the listing.

        Uses the location of the first inline content node when available, falling back
        to the listing block's own start line (plus 1 for delimited blocks) or ``1``.
        """
        for inline in self.inlines:
            if inline.location is not None:
                return inline.location.start_line
        if self.location is not None:
            base = self.location.start_line
            return base + 1 if self.form == "delimited" else base
        return 1

    def append(self, child: Node) -> None:
        self.inlines.append(child)

    @property
    def language(self) -> str | None:
        return self.attributes.get("language")

    @language.setter
    def language(self, value: str | None) -> None:
        if value is None:
            self.attributes.pop("language", None)
        else:
            self.attributes["language"] = value

    @property
    def style(self) -> str | None:
        return self.attributes.get("style")

    @style.setter
    def style(self, value: str | None) -> None:
        if value is None:
            self.attributes.pop("style", None)
        else:
            self.attributes["style"] = value


class Literal(VerbatimBlockMixin, BlockNode):
    """A block for literal text, often used for computer output."""

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"inlines": self.inlines}

    def __init__(
        self,
        inlines: Sequence[Node] | None = None,
        attributes: dict[str, Any] | None = None,
        delimiter: str | None = None,
        form: str = "delimited",
    ):
        super().__init__(attributes=attributes)
        self.name = "literal"
        self.type = "block"
        self.form = form
        self.delimiter: str | None = (
            delimiter
            if delimiter is not None
            else ("...." if form == "delimited" else None)
        )
        self.inlines: list[Node] = list(inlines) if inlines else []

    def append(self, child: Node) -> None:
        self.inlines.append(child)

    @property
    def style(self) -> str | None:
        return self.attributes.get("style")

    @style.setter
    def style(self, value: str | None) -> None:
        if value is None:
            self.attributes.pop("style", None)
        else:
            self.attributes["style"] = value


class Passthrough(BlockNode):
    """A block for content that should be passed through without processing."""

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"inlines": self.inlines}

    def __init__(
        self,
        inlines: Sequence[Node] | None = None,
        attributes: dict[str, Any] | None = None,
        delimiter: str = "++++",
    ):
        super().__init__(attributes=attributes)
        self.name = "passthrough"
        self.type = "block"
        self.form = "delimited"
        self.delimiter = delimiter
        self.inlines: list[Node] = list(inlines) if inlines else []


class Comment(BlockNode):
    """A delimited comment block."""

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {}

    def __init__(
        self,
        value: str,
        delimiter: str = "////",
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "comment"
        self.type = "block"
        self.value = value
        self.delimiter = delimiter


class Stem(BlockNode):
    """A block for mathematical expressions."""

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"inlines": self.inlines}

    def __init__(
        self,
        variant: str,
        inlines: Sequence[Node] | None = None,
        attributes: dict[str, Any] | None = None,
        delimiter: str | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "stem"
        self.type = "block"
        self.variant = variant
        self.form = "delimited" if delimiter else "paragraph"
        self.delimiter = delimiter
        self.inlines: list[Node] = list(inlines) if inlines else []


class Example(BlockNode):
    """A block for content that should be rendered as an example."""

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"blocks": self.blocks}

    def __init__(
        self,
        blocks: Sequence[Node] | None = None,
        delimiter: str = "====",
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "example"
        self.type = "block"
        self.form = "delimited"
        self.delimiter = delimiter
        self.blocks: list[Node] = list(blocks) if blocks else []


class Collapsible(BlockNode):
    """A block node representing an interactive disclosure/collapsible section."""

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"blocks": self.blocks}

    def __init__(
        self,
        title: Title | Sequence[Node] | str | None = None,
        blocks: Sequence[Node] | None = None,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "collapsible"
        self.type = "block"
        self.title = title
        self.blocks: list[Node] = list(blocks) if blocks else []


class Quote(BlockNode):
    """A block representing a quotation."""

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"blocks": self.blocks}

    def __init__(
        self,
        blocks: Sequence[Node] | None = None,
        delimiter: str | None = "____",
        attribution: str | None = None,
        citetitle: str | None = None,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "quote"
        self.type = "block"
        self.form = "delimited" if delimiter else "paragraph"
        self.delimiter = delimiter
        self.blocks: list[Node] = list(blocks) if blocks else []
        self.attribution: str | None = attribution
        self.citetitle: str | None = citetitle


class Admonition(BlockNode):
    """A block for admonitions like NOTE, TIP, IMPORTANT, etc."""

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"blocks": self.blocks}

    def __init__(
        self,
        variant: str,
        blocks: Sequence[Node] | None = None,
        delimiter: str | None = "====",
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "admonition"
        self.type = "block"
        self.variant = variant
        self.form = "delimited" if delimiter else "paragraph"
        self.delimiter = delimiter
        self.blocks: list[Node] = list(blocks) if blocks else []


class Sidebar(BlockNode):
    """A block for content that is separate from the main flow of text."""

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"blocks": self.blocks}

    def __init__(
        self,
        blocks: Sequence[Node] | None = None,
        delimiter: str | None = "****",
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "sidebar"
        self.type = "block"
        self.form = "delimited" if delimiter else "paragraph"
        self.delimiter = delimiter
        self.blocks: list[Node] = list(blocks) if blocks else []


class Verse(BlockNode):
    """A block for content that should be rendered as a verse."""

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"blocks": self.blocks}

    def __init__(
        self,
        blocks: Sequence[Node] | None = None,
        delimiter: str | None = None,
        attribution: str | None = None,
        citetitle: str | None = None,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "verse"
        self.type = "block"
        self.form = "delimited" if delimiter else "paragraph"
        self.delimiter = delimiter
        self.blocks: list[Node] = list(blocks) if blocks else []
        self.attribution: str | None = attribution
        self.citetitle: str | None = citetitle


class Open(BlockNode):
    """A block for content that is an anonymous container."""

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"blocks": self.blocks}

    def __init__(
        self,
        blocks: Sequence[Node] | None = None,
        delimiter: str = "--",
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "open"
        self.type = "block"
        self.form = "delimited"
        self.delimiter = delimiter
        self.blocks: list[Node] = list(blocks) if blocks else []


class ExtensionBlock(BlockNode):
    """
    A canonical block node for domain-specific plugin and macro extensions.

    Keeps `node.name == "extension"` while carrying a semantic `kind` identifier
    (serialized as `"kind"` by `serialize_to_asg()`), so `NodeVisitor` dispatch
    remains intact and downstream renderers can route on `kind`.

    *Attributes:*

    `kind`:: Semantic extension block kind identifier (e.g., `"api_class"`, `"widget"`).
    `blocks`:: Child block nodes contained inside the extension block.
    `inlines`:: Child inline nodes associated with the extension block.
    `attributes`:: Optional metadata attributes mapping.
    """

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"blocks": self.blocks, "inlines": self.inlines}

    def __init__(
        self,
        kind: str,
        blocks: Sequence[Node] | None = None,
        inlines: Sequence[Node] | None = None,
        attributes: dict[str, Any] | None = None,
        title: Title | Sequence[Node] | str | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "extension"
        self.type = "block"
        self.kind = kind
        self.blocks: list[Node] = list(blocks) if blocks else []
        self.inlines: list[Node] = list(inlines) if inlines else []
        if title is not None:
            self.title = title


class ExtensionInline(InlineNode):
    """
    A canonical inline node for domain-specific plugin and custom inline macro extensions.

    Keeps `node.name == "extension"` and `node.type == "inline"` while carrying a semantic
    `kind` identifier, `target`, child `inlines`, and `attributes` metadata.
    """

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"inlines": self.inlines}

    def __init__(
        self,
        kind: str,
        target: str = "",
        inlines: Sequence[Node] | None = None,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "extension"
        self.type = "inline"
        self.kind = kind
        self.target: str = target
        self.inlines: list[Node] = list(inlines) if inlines else []
        self.is_macro = True


class TableSections(NamedTuple):
    """Partitioned header, body, and footer rows of a `Table`."""

    header: list[TableRow]
    body: list[TableRow]
    footer: list[TableRow]


class Table(BlockNode):
    """
    A block-level node representing a structured table.

    Tables in AsciiDoc are enclosed in +|===+ delimiters and consist of one or more
    `TableRow` elements containing `TableCell` instances. Tables support column
    specifications, cell alignments, spans (colspans, rowspans), nested block-level
    content, and `partition_rows() -> TableSections`.

    *Attributes:*

    `rows`:: List of `TableRow` instances composing the rows of the table.
    `columns`:: Optional `list[ColumnSpec] | None` of resolved column specifications.
    `attributes`:: Block attributes mapping (e.g., `"cols"`, `"options"`, `"title"`, `"id"`).

    *Example:*

    [source,python]
    ----
    from asciidoctrine import parse_ast

    p = "|"
    doc = parse_ast(
        f"{p}===\\n{p} Header 1 {p} Header 2\\n{p} Cell 1 {p} Cell 2\\n{p}==="
    )
    table = doc.blocks[0]
    assert table.name == "table"
    assert len(table.rows) == 2
    ----
    """

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"rows": cast(list[Node], self.rows)}

    def __init__(
        self,
        rows: Sequence[TableRow] | None = None,
        columns: Sequence[ColumnSpec] | None = None,
        attributes: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(attributes=attributes)
        self.name = "table"
        self.type = "block"
        self.rows: list[TableRow] = list(rows) if rows else []
        self.columns: list[ColumnSpec] | None = (
            list(columns) if columns is not None else None
        )

    def partition_rows(self) -> TableSections:
        """Partition rows into `TableSections(header, body, footer)` without mutating this table."""
        rows = list(self.rows)
        header: list[TableRow] = []
        footer: list[TableRow] = []
        if rows and self.has_option("header") and not self.has_option("noheader"):
            header = [rows.pop(0)]
        if rows and self.has_option("footer"):
            footer = [rows.pop()]
        return TableSections(header=header, body=rows, footer=footer)

    def append(self, child: Node) -> None:
        if isinstance(child, TableRow):
            self.rows.append(child)
        else:
            super().append(child)


class TableRow(Node):
    """A node representing a single row in a table."""

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"cells": cast(list[Node], self.cells)}

    def __init__(
        self,
        cells: Sequence[TableCell] | None = None,
        attributes: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(attributes=attributes)
        self.name = "row"
        self.type = "block"
        self.cells: list[TableCell] = list(cells) if cells else []

    def append(self, child: Node) -> None:
        if isinstance(child, TableCell):
            self.cells.append(child)
        else:
            super().append(child)


class TableCell(BlockNode):
    """A node representing a single cell in a table row."""

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"blocks": self.blocks}

    def __init__(
        self,
        blocks: Sequence[Node] | None = None,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "cell"
        self.type = "block"
        self.blocks: list[Node] = list(blocks) if blocks else []
        self.colspan: int = 1
        self.rowspan: int = 1
        self.halign: str | None = None
        self.valign: str | None = None
        self.style: str | None = None
        self.multiplier: int | None = None


class ThematicBreak(BlockNode):
    """Represents a horizontal rule or thematic break (---, ``***``, ''')."""

    def __init__(self, attributes: dict[str, Any] | None = None) -> None:
        super().__init__(attributes=attributes)
        self.name = "thematic_break"
        self.type = "block"


class PageBreak(BlockNode):
    """Represents a page break (<<<)."""

    def __init__(self, attributes: dict[str, Any] | None = None) -> None:
        super().__init__(attributes=attributes)
        self.name = "page_break"
        self.type = "block"


class AttributeEntry(BlockNode):
    """A node representing an attribute declaration in the document header."""

    def __init__(
        self,
        name: str,
        value: str,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "attribute_entry"
        self.type = "block"
        self.attribute_name = name
        self.value = value


class Attributes(BlockNode):
    """A resolved semantic block grouping contiguous attribute_entry declarations."""

    _should_serialize_attributes = True

    def __init__(self, attributes: dict[str, Any]):
        super().__init__(attributes=attributes)
        self.name = "attributes"
        self.type = "block"


class Include(BlockNode):
    """A node representing an `include::` directive."""

    def __init__(
        self,
        filename: str,
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "include"
        self.type = "block"
        self.filename = filename


class Toc(BlockNode):
    """
    A block node representing a table of contents macro.

    Corresponds to the `toc::[attrlist]` block macro in AsciiDoc, allowing
    explicit placement of the document table of contents within the document flow.
    Encapsulates the optional target specifier, syntactic form, structural
    categorization (`"block"`), and named configuration attributes (such as
    `levels` and `title`).

    *Attributes:*

    `target`:: Target specifier string, typically empty (`""`) for standard document TOC placement.
    `form`:: Syntactic form identifier, always `"macro"`.
    `type`:: Structural node categorization, always `"block"`.
    `attributes`:: Mapping of TOC macro configuration options (e.g. `levels`, `title`).

    *Example:*

    [source,python]
    ----
    from asciidoctrine.nodes import Toc

    toc = Toc(attributes={"levels": "2"})
    assert toc.name == "toc"
    assert toc.form == "macro"
    assert toc.type == "block"
    assert toc.attributes["levels"] == "2"
    ----
    """

    form: str = "macro"

    def __init__(
        self,
        target: str = "",
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "toc"
        self.type = "block"
        self.target = target


class IndexTerm(InlineNode):
    """
    An inline AST node representing an index term entry.

    `IndexTerm` encapsulates index term occurrences within an AsciiDoc document,
    supporting standard macro syntax (`indexterm:[...]`), flow double-parenthesis
    shorthand (`((visible term))`), and flow triple-parenthesis shorthand
    (`(((primary, secondary, tertiary)))`).

    *Attributes:*

    `terms`:: Ordered list of index term components (`[primary, secondary, tertiary]`).
    `variant`:: Syntactic variant identifier: `"macro"`, `"flow_double"`, or `"flow_triple"`. Note: retained in ASG dictionary output for internal tooling (non-normative).
    `inlines`:: Optional child inline AST nodes representing the visible inline text when `variant == "flow_double"`.

    *ASG Field Mapping:*

    - `"name"`: `"indexterm"`
    - `"type"`: `"inline"`
    - `"primary"`: String mapped from `terms[0]` (required)
    - `"secondary"`: Optional string mapped from `terms[1]` (present when `len(terms) > 1`)
    - `"tertiary"`: Optional string mapped from `terms[2]` (present when `len(terms) > 2`)
    - `"visible"`: Boolean flag derived from syntactic variant: `True` when `variant == "flow_double"`, otherwise `False`
    - `"variant"`: String variant retained for internal tooling (non-normative)
    - `"inlines"`: Child inline node representations when present (e.g. for visible flow terms)

    *Example:*

    [source,python]
    ----
    from asciidoctrine import serialize_to_asg
    from asciidoctrine.nodes import IndexTerm, Text

    # Concealed index term macro
    macro_term = IndexTerm(terms=["AsciiDoc", "syntax"], variant="macro")
    d = serialize_to_asg(macro_term)
    assert d["primary"] == "AsciiDoc"
    assert d["secondary"] == "syntax"
    assert d["visible"] is False

    # Visible flow index term
    flow_term = IndexTerm(
        terms=["indexing"],
        variant="flow_double",
        inlines=[Text("indexing")],
    )
    d2 = serialize_to_asg(flow_term)
    assert d2["primary"] == "indexing"
    assert d2["visible"] is True
    assert len(d2["inlines"]) == 1
    ----
    """

    @property
    def primary(self) -> str:
        """
        The primary index term string.

        Derived from the first element of `terms`, or an empty string if `terms` is empty.
        """
        return self.terms[0] if self.terms else ""

    @property
    def secondary(self) -> str | None:
        """
        The optional secondary index term string.

        Derived from the second element of `terms` if present, otherwise `None`.
        """
        return self.terms[1] if len(self.terms) > 1 else None

    @property
    def tertiary(self) -> str | None:
        """
        The optional tertiary index term string.

        Derived from the third element of `terms` if present, otherwise `None`.
        """
        return self.terms[2] if len(self.terms) > 2 else None

    @property
    def visible(self) -> bool:
        """
        Boolean flag indicating if this index term is visible in flow text.

        Derived from `variant`: returns `True` when `variant == "flow_double"`, otherwise `False`.
        """
        return self.variant == "flow_double"

    def get_child_collections(self) -> dict[str, list[Node]]:
        """
        Returns child node collections contained within this index term.

        *Returns:*

        A mapping containing `"inlines"` pointing to any child inline AST nodes.
        """
        return {"inlines": self.inlines}

    def __init__(
        self,
        terms: Sequence[str],
        variant: str = "macro",
        inlines: Sequence[Node] | None = None,
        attributes: dict[str, Any] | None = None,
    ) -> None:
        """
        Initializes an `IndexTerm` node.

        *Parameters:*

        `terms`:: Ordered sequence of index term strings (`primary`, optional `secondary`, optional `tertiary`).
        `variant`:: Syntactic variant identifier: `"macro"`, `"flow_double"`, or `"flow_triple"`. Defaults to `"macro"`.
        `inlines`:: Optional sequence of child inline `Node` instances representing visible content for `flow_double`.
        `attributes`:: Optional dictionary of node attributes.
        """
        super().__init__(attributes=attributes)
        self.name = "indexterm"
        self.type = "inline"
        self.terms: list[str] = list(terms)
        self.variant: str = variant  # "macro", "flow_double", "flow_triple"
        self.inlines: list[Node] = list(inlines) if inlines else []


def _collect_document_footnote_inline_ids(doc: Document) -> set[int]:
    roots: list[Node] = []
    if doc.header is not None:
        roots.append(doc.header)
    if doc.title is not None:
        roots.append(doc.title)
    roots.extend(doc.blocks)
    return {
        id(inline)
        for root in roots
        for ref in root.find_all(Ref)
        if ref.variant == "footnote"
        for inline in ref.inlines
    }


class NodeVisitor:
    """A base class for implementing the visitor pattern to traverse the AST."""

    def visit(self, node: Node, **kwargs: Any) -> Any:
        method_name = f"visit_{node.name.lower()}"
        visitor = getattr(self, method_name, self.generic_visit)
        return visitor(node, **kwargs)

    def generic_visit(self, node: Node, **kwargs: Any) -> Any:
        if isinstance(node, Document) and node.header is not None:
            self.visit(node.header, **kwargs)
        if node.title is not None and node.name != "heading":
            self.visit(node.title, **kwargs)
        for collection in node.get_child_collections().values():
            for child in collection:
                self.visit(child, **kwargs)
        if isinstance(node, Document) and node.footnotes:
            body_footnote_inlines = _collect_document_footnote_inline_ids(node)
            for fn in node.footnotes:
                for inline in fn.inlines:
                    if id(inline) not in body_footnote_inlines:
                        self.visit(inline, **kwargs)


class NodeTransformer(NodeVisitor):
    """A base class for implementing the transformer pattern to modify/rewrite the AST."""

    def generic_visit(self, node: Node, **kwargs: Any) -> Node:
        body_footnote_inlines = (
            _collect_document_footnote_inline_ids(node)
            if isinstance(node, Document) and node.footnotes
            else set()
        )
        if isinstance(node, Document) and node.header is not None:
            res_header = self.visit(node.header, **kwargs)
            node.header = res_header if isinstance(res_header, Header) else None
        if node.title is not None and node.name != "heading":
            res_title = self.visit(node.title, **kwargs)
            node.title = res_title if isinstance(res_title, Title) else None
        for attr_name, collection in list(node.get_child_collections().items()):
            new_collection = []
            for child in collection:
                res = self.visit(child, **kwargs)
                if res is None:
                    continue
                elif isinstance(res, list):
                    new_collection.extend(res)
                else:
                    new_collection.append(res)
            setattr(node, attr_name, new_collection)
        if isinstance(node, Document) and node.footnotes:
            for fn in node.footnotes:
                new_inlines: list[Node] = []
                for inline in fn.inlines:
                    if id(inline) in body_footnote_inlines:
                        new_inlines.append(inline)
                        continue
                    res = self.visit(inline, **kwargs)
                    if res is None:
                        continue
                    elif isinstance(res, list):
                        new_inlines.extend(res)
                    else:
                        new_inlines.append(res)
                fn.inlines = new_inlines
        return node


__all__ = [
    "SourceSpan",
    "ChildCollection",
    "Node",
    "InlineNode",
    "BlockNode",
    "Docinfo",
    "Document",
    "Title",
    "Author",
    "Revision",
    "validate_absolute_level",
    "DiscreteHeading",
    "Header",
    "Section",
    "Paragraph",
    "Text",
    "Break",
    "InlinePassthrough",
    "Kbd",
    "Button",
    "Menu",
    "Callout",
    "InlineStem",
    "CalloutList",
    "CalloutListItem",
    "Span",
    "Ref",
    "Image",
    "InlineImage",
    "Icon",
    "Audio",
    "Video",
    "List",
    "ListItem",
    "DescriptionList",
    "DescriptionListItem",
    "DescriptionListTerm",
    "VerbatimBlockMixin",
    "Listing",
    "Literal",
    "Passthrough",
    "Comment",
    "Stem",
    "Example",
    "Collapsible",
    "Quote",
    "Admonition",
    "Sidebar",
    "Verse",
    "Open",
    "ExtensionBlock",
    "ExtensionInline",
    "TableSections",
    "Table",
    "TableRow",
    "TableCell",
    "ThematicBreak",
    "PageBreak",
    "AttributeEntry",
    "Attributes",
    "Include",
    "Toc",
    "IndexTerm",
    "NodeVisitor",
    "NodeTransformer",
]
