from __future__ import annotations

import re
import warnings
from collections.abc import Iterator, Sequence
from typing import (
    TYPE_CHECKING,
    Any,
    Protocol,
    cast,
    runtime_checkable,
)

if TYPE_CHECKING:
    from .loader import FileProvider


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


class Node:
    """
    Base class for all Abstract Syntax Tree (AST) nodes in AsciiDoc.

    `Node` provides tree navigation, child collection indexing, attribute management,
    and serialization methods to convert nodes into ASG-compatible dictionaries or
    traverse them recursively.

    *Attributes:*

    `children`:: List of generic child `Node` instances.
    `name`:: Canonical node name identifier (e.g. `"document"`, `"section"`, `"paragraph"`).
    `type`:: Structural node categorization (e.g. `"block"`, `"inline"`, `"string"`, `"metadata"`).
    `attributes`:: Mapping of AsciiDoc element attributes (e.g. id, role, title, style, options).
    `title`:: Optional `Title` node or title AST representation.
    `location`:: Optional source location coordinate map containing line and column indices.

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

    # Controls whether self.attributes is automatically serialized in to_dict()
    _should_serialize_attributes: bool = True
    _source_text: str | None = None

    def __init__(
        self,
        children: Sequence[Node] | None = None,
        attributes: dict[str, Any] | None = None,
    ) -> None:
        self.children: list[Node] = list(children) if children else []
        self.name: str = "unknown"
        self.type: str = "block"
        self.attributes: dict[str, Any] = dict(attributes) if attributes else {}
        self._title: Title | None = None
        self.location: list[dict[str, int]] | None = None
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
        self.children.append(child)

    def get_child_collections(self) -> dict[str, list[Node]]:
        """Return a mapping of collection names to lists of child nodes."""
        return {"children": self.children} if self.children else {}

    def to_dict(self) -> dict[str, Any]:
        """Serialize to ASG-compatible dictionary."""
        data: dict[str, Any] = {"name": self.name, "type": self.type}

        # Handle location
        if self.location:
            data["location"] = self.location

        # Handle simple attributes
        for attr in [
            "variant",
            "kind",
            "form",
            "delimiter",
            "level",
            "marker",
            "checked",
            "target",
            "value",
            "attribute_name",
            "colspan",
            "rowspan",
            "halign",
            "valign",
            "style",
            "attribution",
            "citetitle",
            "resolved_strategy",
            "resolved_file_target",
            "resolved_anchor_target",
            "index",
            "columns",
        ]:
            if hasattr(self, attr):
                val = getattr(self, attr)
                if val is not None:
                    data[attr] = val

        abs_level = getattr(self, "absolute_level", None)
        if abs_level is not None:
            data["absolute-level"] = abs_level

        # Handle child nodes
        for key, nodes in self.get_child_collections().items():
            data[key] = [n.to_dict() for n in nodes]

        if self.title is not None:
            data["title"] = self.title.to_list()

        if self.attributes and self._should_serialize_attributes:
            data["attributes"] = self.attributes

        return data

    def walk(self) -> Iterator[Node]:
        """Walk the AST, yielding each node."""
        yield self
        for collection in self.get_child_collections().values():
            for child in collection:
                yield from child.walk()


class InlineNode(Node):
    """
    A base class for nodes that represent inline content and text formatting.

    Inline nodes represent character-level markup and inline macros, including
    spans (bold, italic, monospace, mark), references (hyperlinks, cross-references, footnotes),
    inline macros (kbd, button, menu), stem equations, and raw text segments.

    *Attributes:*

    `inlines`:: List of child inline-level `Node` instances contained within this node.
    """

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

    _should_serialize_attributes = False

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

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        data["head_content"] = self.head_content
        data["footer_content"] = self.footer_content
        return data


class Document(BlockNode):
    """
    The root node of an AsciiDoc document AST.

    `Document` encapsulates the top-level structure of an AsciiDoc file,
    including the optional document `Header` (with title, authors, revision, and document attributes),
    injected `Docinfo` metadata, body block elements, and footnotes.

    *Attributes:*

    `blocks`:: List of top-level `BlockNode` elements constituting the document body.
    `header`:: Optional `Header` node containing document title, authors, and document-level attributes.
    `docinfo`:: Optional `Docinfo` node holding injected raw HTML header/footer content.
    `base_dir`:: Base directory path used during parsing to resolve relative file includes.
    `safe_mode`:: Security confinement level (0 = unsafe, 1 = safe, 2 = server).
    `is_preprocessed`:: Boolean flag indicating if directives were expanded during preprocessing.
    `included_files`:: List of file path strings included during document preprocessing.
    `footnotes`:: List of resolved footnote dictionaries collected across the document.
    `loader`:: Optional `FileProvider` instance used to read source documents and included resources.
    `title`:: Optional document title, represented as a `Title` node or normalized from a sequence of inline AST nodes.

    *Example:*

    [source,python]
    ----
    from asciidoctrine.lark_parser import parse_to_ast

    doc = parse_to_ast("= My Document\\nAuthor Name\\n\\nFirst paragraph.")
    assert doc.name == "document"
    assert doc.header is not None
    assert len(doc.blocks) == 1
    ----
    """

    _should_serialize_attributes = False

    def get_child_collections(self) -> dict[str, list[Node]]:
        return {"blocks": self.blocks}

    def __init__(
        self,
        blocks: Sequence[Node] | None = None,
        base_dir: str | None = None,
        safe_mode: int = 0,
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
        self.safe_mode: int = safe_mode
        self.footnotes: list[dict[str, Any]] = []
        self.loader: FileProvider | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize document with header and resolved attributes."""
        data = super().to_dict()
        if self.attributes or self.header:
            resolved_attrs = {}
            for k, v in self.attributes.items():
                if isinstance(v, list):
                    resolved_attrs[k] = "".join(
                        [
                            getattr(n, "value", "") if hasattr(n, "value") else ""
                            for n in v
                        ]
                    )
                else:
                    resolved_attrs[k] = str(v)
            data["attributes"] = resolved_attrs

        if self.header:
            data["header"] = self.header.to_dict()
        if hasattr(self, "docinfo") and self.docinfo:
            data["docinfo"] = self.docinfo.to_dict()
        if hasattr(self, "footnotes") and self.footnotes:
            data["footnotes"] = self.footnotes
        return data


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

    def to_list(self) -> list[dict[str, Any]]:
        """Return the list of serialized inlines."""
        return [n.to_dict() for n in self.inlines]


class Author(InlineNode):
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
        self.type = "inline"
        self.inlines: list[Node] = list(inlines) if inlines else []

    def to_asg_dict(self) -> dict[str, str]:
        """Parse author text into ASG `$defs/author` fields."""
        import re

        raw = "".join(
            getattr(n, "value", "") for n in self.inlines if hasattr(n, "value")
        ).strip()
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


class Revision(BlockNode):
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
        self.type = "block"
        self.value: str = ""
        self.inlines: list[Node] = list(inlines) if inlines else []

    def append(self, child: Node) -> None:
        self.inlines.append(child)

    def parse_attributes(self) -> dict[str, str]:
        """Parse revision line into `revnumber`, `revdate`, and `revremark` attributes."""
        import re

        raw = "".join(
            getattr(n, "value", "") for n in self.inlines if hasattr(n, "value")
        ).strip()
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

    def to_dict(self) -> dict[str, Any]:
        """
        Serialize the discrete heading to an ASG-compatible dictionary representation.

        Emits the standard heading ASG structure with `name`, `type`, `level`, and `title`,
        omitting redundant `inlines` child collection keys. Emits `absolute-level` when set.

        *Returns:*

        A dictionary containing the ASG representation of this discrete heading.
        """
        data = super().to_dict()
        data.pop("inlines", None)
        if "title" not in data:
            data["title"] = []
        return data


class Header(Node):
    """A container for the document's header metadata."""

    _should_serialize_attributes = False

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

    def get_implicit_attributes(self) -> dict[str, str]:
        """Compute implicit document attributes derived from header authors and revision."""
        attrs: dict[str, str] = {}
        if self.authors:
            fullnames: list[str] = []
            for idx, author in enumerate(self.authors, start=1):
                info = author.to_asg_dict()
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

    def to_dict(self) -> dict[str, Any]:
        """Serialize header metadata per ASG schema (title, authors, optional docinfo)."""
        header_data: dict[str, Any] = {}
        if self.title:
            header_data["title"] = [n.to_dict() for n in self.title.inlines]
        if self.authors:
            header_data["authors"] = [author.to_asg_dict() for author in self.authors]
        if hasattr(self, "docinfo") and self.docinfo:
            header_data["docinfo"] = self.docinfo.to_dict()
        return header_data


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
    from asciidoctrine.lark_parser import parse_to_ast

    doc = parse_to_ast("== Getting Started\\n\\nFollow these steps.")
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

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        data["menu"] = self.menu
        data["items"] = self.items
        return data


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
    `resolved_strategy`:: Set by `ASGResolver` to `"same_file"`, `"cross_file"`, or `"unresolved"`.
    `resolved_file_target`:: Set by `ASGResolver` to the resolved target file ID.
    `resolved_anchor_target`:: Set by `ASGResolver` to the resolved target anchor or section ID.
    `target_node_instance`:: Direct live memory pointer to the resolved target `Node` AST instance. Excluded from `to_dict()` serialization to prevent circular references.
    `index`:: 1-based sequential numerical index for footnote references set by `ASGResolver`.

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
    A block or inline node representing an image macro.

    Corresponds to the `pass:[image::target[attrlist]]` block macro or the
    `pass:[image:target[attrlist]]` inline macro in AsciiDoc. Encapsulates the image
    target URI or relative path, syntactic form, structural categorization
    (`"block"` or `"inline"`), and named attributes (such as `alt`, `width`,
    `height`, and `title`).

    *Attributes:*

    `target`:: Target specifier string representing the image file path or URL.
    `form`:: Syntactic form identifier, always `"macro"`.
    `type`:: Structural node categorization (`"block"` or `"inline"`).
    `attributes`:: Mapping of image attributes including `alt`, `width`, `height`, and `title`.

    *Example:*

    [source,python]
    ----
    from asciidoctrine.nodes import Image

    img = Image(target="sunset.jpg", alt="Sunset", attributes={"width": "300"})
    assert img.name == "image"
    assert img.form == "macro"
    assert img.target == "sunset.jpg"
    assert img.attributes["alt"] == "Sunset"
    assert img.attributes["width"] == "300"
    ----
    """

    form: str = "macro"

    def __init__(
        self,
        target: str,
        alt: str = "",
        type: str = "block",
        attributes: dict[str, Any] | None = None,
    ):
        super().__init__(attributes=attributes)
        self.name = "image"
        self.type = type
        self.target = target
        if alt and "alt" not in self.attributes:
            self.attributes["alt"] = alt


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
    assert olist.to_dict()["numeration"] == "loweralpha"
    assert olist.to_dict()["start"] == 3
    assert olist.to_dict()["reversed"] is True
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

    def to_dict(self) -> dict[str, Any]:
        """Serialize list block to ASG-compatible dictionary."""
        data = super().to_dict()
        if self.numeration is not None:
            data["numeration"] = self.numeration
        if self.start is not None:
            data["start"] = self.start
        if self.reversed:
            data["reversed"] = True
        return data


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
    assert item.to_dict()["checked"] is False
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
    from asciidoctrine.lark_parser import parse_to_ast

    doc = parse_to_ast("[source,python]\\n----\\nprint('Hello') <1>\\n----")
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
            if inline.location and isinstance(inline.location[0].get("line"), int):
                return int(inline.location[0]["line"])
        if self.location and isinstance(self.location[0].get("line"), int):
            base = int(self.location[0]["line"])
            return base + 1 if self.form == "delimited" else base
        return 1

    def append(self, child: Node) -> None:
        self.inlines.append(child)

    @property
    def id(self) -> str | None:
        return self.attributes.get("id")

    @id.setter
    def id(self, value: str | None) -> None:
        if value is None:
            self.attributes.pop("id", None)
        else:
            self.attributes["id"] = value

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
        # Only set delimiter if it is provided or if form is delimited
        if delimiter is not None:
            self.delimiter = delimiter
        elif form == "delimited":
            self.delimiter = "...."
        self.inlines: list[Node] = list(inlines) if inlines else []

    def append(self, child: Node) -> None:
        self.inlines.append(child)

    @property
    def id(self) -> str | None:
        return self.attributes.get("id")

    @id.setter
    def id(self, value: str | None) -> None:
        if value is None:
            self.attributes.pop("id", None)
        else:
            self.attributes["id"] = value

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
    (serialized as `"kind"` in `to_dict()`), so `NodeVisitor` dispatch remains intact
    and downstream renderers can route on `kind`.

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


class Table(BlockNode):
    """
    A block-level node representing a structured table.

    Tables in AsciiDoc are enclosed in +|===+ delimiters and consist of one or more `TableRow`
    elements containing `TableCell` instances. Tables support column specifications, cell alignments,
    spans (colspans, rowspans), and nested block-level content.

    *Attributes:*

    `rows`:: List of `TableRow` instances composing the rows of the table.
    `columns`:: Optional list of resolved column metadata dictionaries.
    `attributes`:: Block attributes mapping (e.g., `"cols"`, `"options"`, `"title"`, `"id"`).

    *Example:*

    [source,python]
    ----
    from asciidoctrine.lark_parser import parse_to_ast

    p = "|"
    doc = parse_to_ast(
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
        columns: Sequence[dict[str, Any]] | None = None,
        attributes: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(attributes=attributes)
        self.name = "table"
        self.type = "block"
        self.rows: list[TableRow] = list(rows) if rows else []
        self.columns: list[dict[str, Any]] | None = (
            list(columns) if columns is not None else None
        )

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
    from asciidoctrine.nodes import IndexTerm, Text

    # Concealed index term macro
    macro_term = IndexTerm(terms=["AsciiDoc", "syntax"], variant="macro")
    d = macro_term.to_dict()
    assert d["primary"] == "AsciiDoc"
    assert d["secondary"] == "syntax"
    assert d["visible"] is False

    # Visible flow index term
    flow_term = IndexTerm(
        terms=["indexing"],
        variant="flow_double",
        inlines=[Text("indexing")],
    )
    d2 = flow_term.to_dict()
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

    def to_dict(self) -> dict[str, Any]:
        """
        Converts this `IndexTerm` AST node to an ASG-compliant dictionary representation.

        Maps `terms[0]` to the required `"primary"` field, `terms[1]` to the optional
        `"secondary"` field, and `terms[2]` to the optional `"tertiary"` field.
        Derives `"visible"` as `True` when `variant == "flow_double"`, and `False`
        otherwise. Retains `"variant"` for internal tooling (non-normative).

        *Returns:*

        A dictionary matching the Eclipse AsciiDoc Language ASG schema for index terms.
        """
        dct: dict[str, Any] = {
            "name": self.name,
            "type": self.type,
            "primary": self.primary,
            "visible": self.visible,
            "variant": self.variant,
        }
        if self.secondary is not None:
            dct["secondary"] = self.secondary
        if self.tertiary is not None:
            dct["tertiary"] = self.tertiary
        if self.inlines:
            dct["inlines"] = [child.to_dict() for child in self.inlines]
        return dct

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


class NodeVisitor:
    """A base class for implementing the visitor pattern to traverse the AST."""

    def visit(self, node: Node, **kwargs: Any) -> Any:
        method_name = f"visit_{node.name.lower()}"
        visitor = getattr(self, method_name, self.generic_visit)
        return visitor(node, **kwargs)

    def generic_visit(self, node: Node, **kwargs: Any) -> Any:
        for collection in node.get_child_collections().values():
            for child in collection:
                self.visit(child, **kwargs)


class NodeTransformer(NodeVisitor):
    """A base class for implementing the transformer pattern to modify/rewrite the AST."""

    def generic_visit(self, node: Node, **kwargs: Any) -> Node:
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
        return node


__all__ = [
    "Admonition",
    "AttributeEntry",
    "Attributes",
    "Audio",
    "Author",
    "BlockNode",
    "Break",
    "Button",
    "Callout",
    "CalloutList",
    "CalloutListItem",
    "ChildCollection",
    "Collapsible",
    "Comment",
    "DescriptionList",
    "DescriptionListItem",
    "DescriptionListTerm",
    "DiscreteHeading",
    "Docinfo",
    "Document",
    "Example",
    "ExtensionBlock",
    "Header",
    "Image",
    "Include",
    "IndexTerm",
    "InlineNode",
    "InlinePassthrough",
    "InlineStem",
    "Kbd",
    "List",
    "ListItem",
    "Listing",
    "Literal",
    "Menu",
    "Node",
    "NodeTransformer",
    "NodeVisitor",
    "Open",
    "PageBreak",
    "Paragraph",
    "Passthrough",
    "Quote",
    "Ref",
    "Revision",
    "Section",
    "Sidebar",
    "Span",
    "Stem",
    "Table",
    "TableCell",
    "TableRow",
    "Text",
    "ThematicBreak",
    "Title",
    "Toc",
    "VerbatimBlockMixin",
    "Verse",
    "Video",
]
