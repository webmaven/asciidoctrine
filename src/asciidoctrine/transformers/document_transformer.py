"""
Document-level CST-to-AST transformer combining block and inline transformers.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any, cast

from lark import Discard, Lark, Token, Transformer, v_args
from lark.exceptions import UnexpectedInput

from .._lark_diagnostics import _format_expected_terminals
from ..attributes import resolve_node_to_string
from ..errors import AsciiDocDiagnostic, AsciiDocSyntaxError
from ..grammar import DEFAULT_GRAMMAR
from ..list_continuations import merge_consecutive_lists
from ..nodes import (
    AttributeEntry,
    Audio,
    Author,
    BlockNode,
    Comment,
    DiscreteHeading,
    Document,
    Header,
    Image,
    Include,
    List,
    Node,
    PageBreak,
    Revision,
    Section,
    SourceSpan,
    Table,
    TableCell,
    Text,
    ThematicBreak,
    Title,
    Toc,
    Video,
)
from .base_transformer import LocationDict
from .block_promotions import (
    promote_block_for_style,
    promote_collapsible_and_attribution,
)
from .block_transformer import BlockTransformer
from .inline_transformer import InlineTransformer
from .table_layout import build_table_rows, infer_table_column_count

__all__ = [
    "AsciiDocTransformer",
    "Children",
    "Transformed",
    "is_plain_prose",
]

Children = list[Any]
Transformed = Node | Any | dict[str, Any] | list[Any] | str

_INLINE_TRIGGER_CHARS = frozenset("*_`#[]{}<>~^\\+:@")
_PLAIN_PROSE_INLINE_RE = re.compile(r"[*_`#\[\]{}<>~^\\+:@]")
_LINE_START_TRIGGER_CHARS = frozenset("=*-./|'+ \t")
_ORDERED_LIST_LINE_RE = re.compile(r"^(?:\d+|[a-zA-Z])\.\s")
_INLINE_TRIGGER_RE = re.compile(
    r"[*_`#\[\]{}<>~^\\\n\r]"
    r'|"`|`"' + r"|\'`|`\'"
    r"|\(\(|\)\)| \+$|\+\+\+"
    r"|[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,5}"
    r"|(?:footnote|footnoteref|indexterm|image|icon|link|anchor|xref|menu|kbd|btn|stem|asciimath|latexmath|pass|mailto|data|tel|sms):"
    r"|(?:https?|ftps?|file|ircs?|wss?|git|ssh)://"
)


def is_plain_prose(source: str) -> bool:
    """Return True if *source* contains no AsciiDoc block or inline triggers."""
    if "\r" in source or ";;" in source or "((" in source or "))" in source:
        return False
    if _PLAIN_PROSE_INLINE_RE.search(source) is not None:
        return False
    for line in source.splitlines():
        if not line.strip():
            continue
        if line[0] in _LINE_START_TRIGGER_CHARS:
            return False
        if _ORDERED_LIST_LINE_RE.match(line):
            return False
    return True


def _shift_node_locations(node: Node, line_off: int, col_off: int) -> None:
    """Shifts inline AST node locations from 1-based line-local coords to document coords."""
    loc = node.location
    if loc is not None:
        new_start_line = loc.start_line + line_off
        new_start_col = (
            loc.start_col + col_off if new_start_line == line_off + 1 else loc.start_col
        )
        new_end_line = loc.end_line + line_off
        new_end_col = (
            loc.end_col + col_off if new_end_line == line_off + 1 else loc.end_col
        )
        node.location = SourceSpan(
            start_line=new_start_line,
            start_col=new_start_col,
            end_line=new_end_line,
            end_col=new_end_col,
            file=loc.file,
        )
    for attr in ("inlines", "blocks", "items", "terms", "principal"):
        val = getattr(node, attr, None)
        if isinstance(val, list):
            for child in val:
                if isinstance(child, Node):
                    _shift_node_locations(child, line_off, col_off)


class AsciiDocTransformer(
    BlockTransformer, InlineTransformer, Transformer[Token, Transformed]
):
    """
    Transforms the Lark parse tree (CST) into a structured AST.
    Inherits from BlockTransformer and InlineTransformer for modularity.
    """

    # Regex to match author lines (e.g., "John R. Doe <john.doe@example.com>")
    AUTHOR_REGEX = re.compile(r"[\w\s.\-']+(<[^<>]+>)?")
    # Regex to match revision lines (e.g., "v1.0, 2023-01-01")
    REVISION_REGEX = re.compile(r"(v\d+\.\d+.*)|(\d{4}-\d{2}-\d{2})")

    def __init__(
        self,
        strict: bool = True,
        grammar_file: str | None = None,
        extra_authority_schemes: tuple[str, ...] = (),
        extra_opaque_schemes: tuple[str, ...] = (),
        extra_inline_macros: tuple[str, ...] = (),
        inline_parser_factory: Callable[..., Lark] | None = None,
        *args: Any,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.strict = strict
        self._grammar_file = grammar_file or DEFAULT_GRAMMAR
        self._extra_authority_schemes = extra_authority_schemes
        self._extra_opaque_schemes = extra_opaque_schemes
        self._extra_inline_macros = extra_inline_macros
        self._inline_parser_factory = inline_parser_factory
        self.attributes: dict[str, list[Node]] = {}
        self.diagnostics: list[AsciiDocDiagnostic] = []

    def _parse_raw_inline_token(self, tok: Token) -> list[Node]:
        raw = str(tok.value)
        if not raw:
            return []
        has_custom = bool(
            self._extra_authority_schemes
            or self._extra_opaque_schemes
            or self._extra_inline_macros
        )
        has_loc = (
            tok.line is not None
            and tok.column is not None
            and tok.end_line is not None
            and tok.end_column is not None
        )

        first_match = _INLINE_TRIGGER_RE.search(raw)
        if first_match is None and not (has_custom and ":" in raw):
            node = Text(raw)
            if has_loc:
                node.location = SourceSpan(
                    start_line=cast(int, tok.line),
                    start_col=cast(int, tok.column),
                    end_line=cast(int, tok.end_line),
                    end_col=cast(int, tok.end_column) - 1,
                )
            return [node]

        prefix = ""
        suffix = ""
        p_end = 0
        s_start = len(raw)

        if (
            first_match is not None
            and not (has_custom and ":" in raw)
            and len(raw) >= 32
        ):
            cut_p = raw.rfind(" ", 0, first_match.start())
            if cut_p >= 15:
                p_end = cut_p + 1
                prefix = raw[:p_end]

            last_end = first_match.end()
            for m in _INLINE_TRIGGER_RE.finditer(raw, last_end):
                last_end = m.end()
            cut_s = raw.find(" ", last_end)
            while cut_s != -1 and raw[p_end:cut_s].endswith(" +"):
                cut_s = raw.find(" ", cut_s + 1)
            if cut_s != -1 and (len(raw) - cut_s) >= 16:
                s_start = cut_s
                suffix = raw[s_start:]

        middle = raw[p_end:s_start]
        factory = self._inline_parser_factory
        if factory is None:
            from asciidoctrine.lark_parser import _get_inline_parser

            factory = _get_inline_parser
        parser = factory(
            grammar_file=self._grammar_file,
            extra_authority_schemes=self._extra_authority_schemes,
            extra_opaque_schemes=self._extra_opaque_schemes,
            extra_inline_macros=self._extra_inline_macros,
        )
        try:
            inline_tree = parser.parse(middle)
        except UnexpectedInput as e:
            context = e.get_context(middle)
            expected_str = _format_expected_terminals(e)
            context_display = f"{context}\n{expected_str}" if expected_str else context
            err_line = (tok.line or 1) + (e.line - 1 if e.line and e.line > 0 else 0)
            err_col = (
                (tok.column or 1)
                + p_end
                + (e.column - 1 if e.column and e.column > 0 else 0)
            )
            message = (
                f"Syntax error at line {err_line}, column {err_col}.\n{context_display}"
            )
            raise AsciiDocSyntaxError(
                message, line=err_line, column=err_col, context=context_display
            ) from e

        result = self.transform(inline_tree)
        if isinstance(result, list):
            nodes = result
        elif isinstance(result, Node):
            nodes = [result]
        else:
            nodes = []

        if tok.line is not None and tok.column is not None:
            line_off = tok.line - 1
            col_off = (tok.column - 1) + p_end
            if line_off or col_off:
                for n in nodes:
                    _shift_node_locations(n, line_off, col_off)

        if prefix:
            if nodes and isinstance(nodes[0], Text):
                t_attr = "value" if hasattr(nodes[0], "value") else "text"
                setattr(nodes[0], t_attr, prefix + getattr(nodes[0], t_attr))
                if has_loc and nodes[0].location:
                    loc0 = nodes[0].location
                    nodes[0].location = SourceSpan(
                        start_line=cast(int, tok.line),
                        start_col=cast(int, tok.column),
                        end_line=loc0.end_line,
                        end_col=loc0.end_col,
                        file=loc0.file,
                    )
            else:
                p_node = Text(prefix)
                if has_loc:
                    p_node.location = SourceSpan(
                        start_line=cast(int, tok.line),
                        start_col=cast(int, tok.column),
                        end_line=cast(int, tok.line),
                        end_col=cast(int, tok.column) + p_end - 1,
                    )
                nodes.insert(0, p_node)

        if suffix:
            if nodes and isinstance(nodes[-1], Text):
                t_attr = "value" if hasattr(nodes[-1], "value") else "text"
                setattr(nodes[-1], t_attr, getattr(nodes[-1], t_attr) + suffix)
                if has_loc and nodes[-1].location:
                    loc_last = nodes[-1].location
                    nodes[-1].location = SourceSpan(
                        start_line=loc_last.start_line,
                        start_col=loc_last.start_col,
                        end_line=cast(int, tok.end_line),
                        end_col=cast(int, tok.end_column) - 1,
                        file=loc_last.file,
                    )
            else:
                s_node = Text(suffix)
                if has_loc:
                    s_node.location = SourceSpan(
                        start_line=cast(int, tok.end_line),
                        start_col=cast(int, tok.column) + s_start,
                        end_line=cast(int, tok.end_line),
                        end_col=cast(int, tok.end_column) - 1,
                    )
                nodes.append(s_node)

        return nodes

    @v_args(meta=True)
    def document(self, meta: Any, children: Children) -> Document:
        doc = cast(Document, children[0])
        # Propagate all collected attributes (both header and body) to the Document node
        for k, v in self.attributes.items():
            if k not in doc.attributes:
                doc.attributes[k] = v
        return cast(Document, self._set_location_from_children(doc, children))

    @v_args(meta=True)
    def document_header_with_body(self, meta: Any, children: Children) -> Document:
        header = None
        blocks = []

        for i, child in enumerate(children):
            if isinstance(child, Header):
                header = child
                blocks = [c for c in children[i + 1 :] if isinstance(c, BlockNode)]
                break

        final_blocks = self._finalize_document_blocks(blocks)
        doc = Document(final_blocks)
        if header:
            doc.header = header
            doc._unset_attributes = set(header._unset_attributes)
            implicit_attrs: dict[str, list[Node]] = {
                k: [Text(v)] for k, v in header.get_implicit_attributes().items()
            }
            doc.attributes.update(implicit_attrs)
            doc.attributes.update(header.attributes)
            self.attributes.update(implicit_attrs)
            self.attributes.update(header.attributes)
        return cast(Document, self._set_location_from_children(doc, children))

    @v_args(meta=True)
    def body_only(self, meta: Any, children: Children) -> Document:
        final_blocks = self._finalize_document_blocks(children)
        doc = Document(final_blocks)
        return cast(Document, self._set_location_from_children(doc, children))

    def _finalize_document_blocks(self, blocks: list[Any]) -> list[Node]:
        block_nodes = [b for b in blocks if isinstance(b, BlockNode)]
        # 1. Merge consecutive lists of same type
        merged = merge_consecutive_lists(block_nodes)
        # 2. Nest sections correctly
        return self._nest_sections(merged)

    def _nest_sections(self, blocks: list[Node]) -> list[Node]:
        root: list[Node] = []
        stack: list[Section] = []
        for block in blocks:
            if isinstance(block, Section):
                while stack and stack[-1].level >= block.level:
                    stack.pop()
                if stack:
                    stack[-1].blocks.append(block)
                else:
                    root.append(block)
                stack.append(block)
            else:
                if stack:
                    stack[-1].blocks.append(block)
                else:
                    root.append(block)
        return root

    @v_args(meta=True)
    def document_header(self, meta: Any, children: Children) -> Header:
        title = next(c for c in children if isinstance(c, Title))
        authors = []
        revision = None

        text_lines = [c for c in children if isinstance(c, list)]

        if len(text_lines) > 0:
            line1_nodes = text_lines[0]
            author_groups = []
            current_group = []
            for node in line1_nodes:
                if isinstance(node, Text) and not node.attributes and ";" in node.value:
                    parts = node.value.split(";")
                    for i, part in enumerate(parts):
                        if part:
                            current_group.append(Text(part))
                        if i < len(parts) - 1:
                            if current_group:
                                author_groups.append(current_group)
                            current_group = []
                else:
                    current_group.append(node)
            if current_group:
                author_groups.append(current_group)

            valid_authors = []
            for group in author_groups:
                trimmed = list(group)
                while trimmed and isinstance(trimmed[0], Text):
                    trimmed[0] = Text(trimmed[0].value.lstrip())
                    if not trimmed[0].value:
                        trimmed.pop(0)
                    else:
                        break
                while trimmed and isinstance(trimmed[-1], Text):
                    trimmed[-1] = Text(trimmed[-1].value.rstrip())
                    if not trimmed[-1].value:
                        trimmed.pop()
                    else:
                        break
                txt = "".join(
                    [getattr(n, "value", "") for n in trimmed if hasattr(n, "value")]
                ).strip()
                if txt and self.AUTHOR_REGEX.fullmatch(txt):
                    valid_authors.append(Author(trimmed))

            if valid_authors:
                authors = valid_authors

        if len(text_lines) > 1:
            line2_text = "".join(
                [node.value for node in text_lines[1] if hasattr(node, "value")]
            )
            if self.REVISION_REGEX.fullmatch(line2_text.strip()):
                revision = Revision(text_lines[1])

        attributes: dict[str, Any] = {}
        unset_attributes: set[str] = set()
        for child in children:
            if isinstance(child, AttributeEntry):
                if child.value == "!":
                    attributes.pop(child.attribute_name, None)
                    unset_attributes.add(child.attribute_name)
                elif child.attribute_name in self.attributes:
                    unset_attributes.discard(child.attribute_name)
                    attributes[child.attribute_name] = self.attributes[
                        child.attribute_name
                    ]

        header = Header(
            title=title, authors=authors, revision=revision, attributes=attributes
        )
        header._unset_attributes = unset_attributes
        header_children = [c for c in children if not isinstance(c, Comment)]
        return cast(Header, self._set_location_from_children(header, header_children))

    @v_args(meta=True)
    def author_rev_line(self, meta: Any, children: Children) -> list[Node]:
        return self.text_content(meta, children)  # type: ignore

    def AUTHOR_SPECIAL_CHARS(self, token: Token) -> Token:
        return Token("WORD", token.value)

    @v_args(meta=True)
    def document_title(self, meta: Any, children: Children) -> Title:
        all_nodes = []
        for c in children:
            if isinstance(c, list):
                all_nodes.extend(c)
        title = Title(all_nodes)
        return cast(Title, self._set_location_from_children(title, children))

    @v_args(meta=True)
    def blank_line(self, meta: Any, children: Children) -> Any:
        return Discard

    @v_args(meta=True)
    def comment(self, meta: Any, children: Children) -> Any:
        return Discard

    @v_args(meta=True)
    def attributed_block(self, meta: Any, children: Children) -> BlockNode:
        metadata = [c for c in children[:-1] if c is not Discard]
        block = cast(BlockNode, children[-1])

        if isinstance(block, List):
            self._apply_list_attributes(block, metadata)

        for item in metadata:
            if isinstance(item, Title):
                block.title = item
            elif isinstance(item, dict):
                for k, v in item.items():
                    if k == "role":
                        existing = block.attributes.get("role")
                        if existing:
                            block.attributes["role"] = f"{existing} {v}"
                        else:
                            block.attributes["role"] = v
                    elif k == "style":
                        block, handled = promote_block_for_style(
                            block, v, self.attributes, strict=self.strict
                        )
                        if handled and isinstance(block, List):
                            continue
                    elif isinstance(block, List) and k in ("start", "reversed"):
                        continue
                    elif isinstance(block, List) and k == "options":
                        opts = [
                            opt.strip()
                            for opt in str(v).split(",")
                            if opt.strip() and opt.strip() != "reversed"
                        ]
                        if opts:
                            block.attributes["options"] = ",".join(opts)
                    elif isinstance(block, List) and (
                        (isinstance(k, str) and k.isdigit()) or k == "positional"
                    ):
                        continue
                    elif k == "absolute-level":
                        if isinstance(block, (Section, DiscreteHeading)):
                            try:
                                abs_val = int(str(v).strip())
                            except ValueError as e:
                                if self.strict:
                                    raise AsciiDocSyntaxError(
                                        f"Invalid absolute-level attribute: {v}"
                                    ) from e
                                abs_val = 1
                            block.set_absolute_level(abs_val, strict=self.strict)
                        else:
                            block.attributes[k] = v
                    else:
                        block.attributes[k] = v

        if isinstance(block, Table) and "cols" in block.attributes:
            try:
                num_cols = infer_table_column_count(block.attributes["cols"])
                if num_cols > 0:
                    flat_cells = [
                        cell
                        for row in block.rows
                        for cell in row.cells
                        if isinstance(cell, TableCell)
                    ]
                    block.rows = build_table_rows(flat_cells, num_cols)
            except Exception:
                pass

        if isinstance(block, Table) and getattr(block, "_implicit_header", False):
            opts = list(block.options)
            if "noheader" in opts:
                opts = [o for o in opts if o != "header"]
                block.attributes["options"] = ",".join(opts)
            elif "header" not in opts:
                opts.insert(0, "header")
                block.attributes["options"] = ",".join(opts)

        block = promote_collapsible_and_attribution(block)

        return cast(BlockNode, self._set_location_from_children(block, children))

    @v_args(meta=True)
    def block_title(self, meta: Any, children: Children) -> Title:
        prefix_token = children[0]
        first_char = (
            str(prefix_token.value)[1:]
            if isinstance(prefix_token, Token)
            else str(prefix_token)[1:]
        )

        inlines: list[Node] = []
        if len(children) > 1 and children[1] is not None:
            if isinstance(children[1], list):
                inlines = list(children[1])
            elif isinstance(children[1], Node):
                inlines = [children[1]]

        if inlines and isinstance(inlines[0], Text):
            inlines[0].value = first_char + inlines[0].value
            if (
                inlines[0].location
                and isinstance(prefix_token, Token)
                and prefix_token.line is not None
                and prefix_token.column is not None
            ):
                loc0 = inlines[0].location
                inlines[0].location = SourceSpan(
                    loc0.start_line,
                    prefix_token.column + 1,
                    loc0.end_line,
                    loc0.end_col,
                    loc0.file,
                )
        else:
            first_node = Text(first_char)
            if (
                isinstance(prefix_token, Token)
                and prefix_token.line is not None
                and prefix_token.column is not None
            ):
                first_node.location = SourceSpan(
                    start_line=prefix_token.line,
                    start_col=prefix_token.column + 1,
                    end_line=prefix_token.end_line or prefix_token.line,
                    end_col=(
                        prefix_token.end_column - 1
                        if prefix_token.end_column is not None
                        else prefix_token.column + 1
                    ),
                )
            inlines.insert(0, first_node)

        title = Title(inlines)
        return cast(Title, self._set_location_from_children(title, children))

    @v_args(meta=True)
    def attributed_simple_block(self, meta: Any, children: Children) -> BlockNode:
        return self.attributed_block(meta, children)  # type: ignore

    @v_args(meta=True)
    def section_title(self, meta: Any, children: Children) -> tuple[int, Title]:
        level = 1
        lead = [
            c
            for c in children
            if isinstance(c, Token) and c.type == "SECTION_TITLE_LEAD"
        ]
        if lead:
            level = max(0, lead[0].value.strip().count("=") - 1)

        all_nodes = []
        for c in children:
            if isinstance(c, list):
                all_nodes.extend(c)
        title = Title(all_nodes)
        self._set_location_from_children(title, children)
        return level, title

    @v_args(meta=True)
    def attribute_list(self, meta: Any, children: Children) -> dict[str, str]:
        return self._parse_attribute_list(meta, children, parse_style_shorthand=True)

    def _parse_attribute_list(
        self, meta: Any, children: Children, *, parse_style_shorthand: bool = True
    ) -> dict[str, str]:
        attrs = LocationDict()
        if meta:
            attrs.location = SourceSpan(
                start_line=meta.line,
                start_col=meta.column,
                end_line=meta.end_line,
                end_col=meta.end_column - 1,
            )

        attr_str = ""
        for c in children:
            if isinstance(c, Token) and c.type == "attribute_content":
                attr_str = c.value
                break
            elif isinstance(c, str) and c not in ("[", "]", "\n", "\r", "\r\n"):
                attr_str = c
                break

        attrs.raw = attr_str
        if not attr_str:
            return attrs

        # Split parts by comma, respecting quoted strings
        parts = []
        current = []
        in_double = False
        in_single = False
        for char in attr_str:
            if char == '"' and not in_single:
                in_double = not in_double
                current.append(char)
            elif char == "'" and not in_double:
                in_single = not in_single
                current.append(char)
            elif char == "," and not in_double and not in_single:
                parts.append("".join(current))
                current = []
            else:
                current.append(char)
        parts.append("".join(current))
        parts = [p.strip() for p in parts]

        positional_parts: list[str] = []
        for part in parts:
            if not part:
                continue
            if "=" in part:
                k, v = part.split("=", 1)
                attrs[k.strip()] = v.strip().strip('"').strip("'")
                continue
            if part.startswith("%"):
                option = part[1:]
                attrs["options"] = (
                    f"{attrs['options']},{option}" if "options" in attrs else option
                )
                continue

            is_unquoted = not part.startswith(('"', "'"))
            combined_match = (
                re.match(
                    r"^([A-Za-z][A-Za-z0-9_-]*)((?:[#.%][^#.% \[\]/:]+)+)$",
                    part,
                )
                if (parse_style_shorthand and is_unquoted and not positional_parts)
                else None
            )
            if (is_unquoted and part.startswith(("#", "."))) or combined_match:
                if combined_match:
                    style_prefix, suffix = (
                        combined_match.group(1),
                        combined_match.group(2),
                    )
                    positional_parts.append(style_prefix)
                else:
                    suffix = part
                while suffix:
                    if suffix.startswith("#"):
                        match = re.match(r"^#([^.#% \[\]]+)", suffix)
                        if not match:
                            break
                        attrs["id"] = match.group(1)
                        suffix = suffix[match.end() :]
                    elif suffix.startswith("."):
                        match = re.match(r"^\.([^.#% \[\]]+)", suffix)
                        if not match:
                            break
                        role = match.group(1)
                        attrs["role"] = (
                            f"{attrs['role']} {role}" if "role" in attrs else role
                        )
                        suffix = suffix[match.end() :]
                    elif suffix.startswith("%"):
                        match = re.match(r"^%([^.#% \[\]]+)", suffix)
                        if not match:
                            break
                        opt = match.group(1)
                        attrs["options"] = (
                            f"{attrs['options']},{opt}" if "options" in attrs else opt
                        )
                        suffix = suffix[match.end() :]
                    else:
                        break
            else:
                positional_parts.append(part)

        if positional_parts:
            attrs["style"] = positional_parts[0]
            if attrs["style"].lower() == "source" and len(positional_parts) > 1:
                attrs["language"] = positional_parts[1]

        # Store 1-based string keys and the full positional list
        positional_list = []
        for idx, part in enumerate(parts, 1):
            if not part:
                continue
            if "=" in part:
                continue
            # Shorthands (id, role, options) are included as positional attributes in their raw format
            val = part.strip('"').strip("'")
            attrs[str(idx)] = val
            positional_list.append(val)

        if positional_list:
            attrs["positional"] = positional_list

        return attrs

    def ATTR_LIST_CONTENT(self, token: Token) -> Token:
        return Token("attribute_content", token.value)

    @v_args(meta=True)
    def attribute_entry(self, meta: Any, children: Children) -> AttributeEntry:
        name = ""
        value_nodes: list[Node] = []
        cont_lines: list[str] = []
        negated = False

        for c in children:
            if isinstance(c, Token):
                if c.type == "ATTR_NAME":
                    name = c.value
                elif c.type == "BANG":
                    negated = True
                elif c.type == "ATTR_CONT_LINE":
                    cont_lines.append(c.value)
            elif isinstance(c, list):
                value_nodes = c

        node: AttributeEntry
        if negated:
            if name in self.attributes:
                del self.attributes[name]
            node = AttributeEntry(name, "!")  # Using "!" as a marker for negation
        else:
            if cont_lines:
                merged_nodes: list[Node] = []
                pending_sep: str | None = None
                for idx, raw_line in enumerate(cont_lines):
                    line = raw_line.rstrip("\n")
                    hard_match = re.search(r"(?:^|[ \t]+)\+[ \t]+\\$", line)
                    if hard_match:
                        seg_text = line[: hard_match.start()]
                        sep = "\n"
                    else:
                        seg_text = re.sub(r"[ \t]+\\$", "", line)
                        sep = " "
                    if idx > 0:
                        seg_text = seg_text.lstrip(" \t")
                    if seg_text:
                        if pending_sep is not None:
                            merged_nodes.append(Text(pending_sep))
                            pending_sep = None
                        parsed = (
                            self._parse_raw_inline_token(Token("RAW_LINE", seg_text))
                            if hasattr(self, "_parse_raw_inline_token")
                            else [Text(seg_text)]
                        )
                        merged_nodes.extend(parsed)
                        pending_sep = sep
                    elif sep == "\n":
                        if merged_nodes:
                            merged_nodes.append(Text("\n"))
                            pending_sep = None
                        else:
                            pending_sep = "\n"

                if value_nodes:
                    if isinstance(value_nodes[0], Text):
                        stripped_first = value_nodes[0].value.lstrip(" \t")
                        tail_nodes: list[Node] = []
                        if stripped_first:
                            tail_nodes.append(Text(stripped_first))
                        tail_nodes.extend(value_nodes[1:])
                    else:
                        tail_nodes = list(value_nodes)
                    if tail_nodes:
                        if pending_sep is not None:
                            merged_nodes.append(Text(pending_sep))
                        merged_nodes.extend(tail_nodes)
                value_nodes = merged_nodes

            self.attributes[name] = value_nodes
            # Use centralized logic to resolve rich nodes to a string value
            value_str = "".join(
                [resolve_node_to_string(n) for n in value_nodes]
            ).strip()
            node = AttributeEntry(name, value_str)

        return cast(AttributeEntry, self._set_location_from_children(node, children))

    @v_args(meta=True)
    def block_macro(self, meta: Any, children: Children) -> BlockNode:
        name = str(children[0].value).lower()
        target = ""
        target_token = next(
            (c for c in children if isinstance(c, Token) and c.type == "MACRO_TARGET"),
            None,
        )
        if target_token is not None:
            target = str(target_token.value)
        attrs = {}
        attr_token = next(
            (
                c
                for c in children
                if isinstance(c, Token) and c.type == "attribute_content"
            ),
            None,
        )
        if attr_token is not None:
            attrs = self._parse_attribute_list(
                meta, [attr_token], parse_style_shorthand=False
            )

        block: BlockNode
        if name == "image":
            alt = attrs.get("style", "")
            block = Image(target=target, alt=alt)
            block.attributes.update(attrs)
            if "style" in block.attributes:
                block.attributes["alt"] = block.attributes.pop("style")
        elif name == "toc":
            block = Toc(target=target, attributes=attrs)
        elif name == "include":
            block = Include(filename=target)
            block.attributes.update(attrs)
        elif name == "audio":
            block = Audio(target=target, attributes=attrs)
        elif name == "video":
            block = Video(target=target, attributes=attrs)
        else:
            # Generic block macro
            block = BlockNode()
            block.name = name
            node = block
            node.attributes.update(attrs)
            if target:
                node.attributes["target"] = target

        block.is_macro = True  # type: ignore[attr-defined]
        return cast(BlockNode, self._set_location_from_children(block, children))

    @v_args(meta=True)
    def thematic_break(self, meta: Any, children: Children) -> ThematicBreak:
        return cast(
            ThematicBreak, self._set_location_from_children(ThematicBreak(), children)
        )

    @v_args(meta=True)
    def page_break(self, meta: Any, children: Children) -> PageBreak:
        return cast(PageBreak, self._set_location_from_children(PageBreak(), children))

    @v_args(meta=True)
    def anchor(self, meta: Any, children: Children) -> dict[str, str]:
        return {"id": str(children[0].value)}

    @v_args(meta=True)
    def inline_attribute_list(self, meta: Any, children: Children) -> dict[str, str]:
        return self._parse_attribute_list(meta, children, parse_style_shorthand=False)

    # --- Terminals ---

    def WHITESPACE(self, token: Token) -> Any:
        return token

    def _WS(self, token: Token) -> Any:
        return Discard

    def SECTION_TITLE_LEAD(self, token: Token) -> Any:
        return token

    def _NEWLINE(self, token: Token) -> Any:
        return Discard
