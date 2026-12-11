"""
Document-level CST-to-AST transformer combining block and inline transformers.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any, cast

from lark import Discard, Lark, Token, Transformer, v_args
from lark.exceptions import UnexpectedInput

from ..attributes import resolve_node_to_string
from ..errors import AsciiDocSyntaxError, _format_expected_terminals
from ..grammar import DEFAULT_GRAMMAR
from ..nodes import (
    Admonition,
    AttributeEntry,
    Audio,
    Author,
    BlockNode,
    Collapsible,
    DiscreteHeading,
    Document,
    Example,
    Header,
    Image,
    Include,
    List,
    Node,
    Open,
    PageBreak,
    Paragraph,
    Passthrough,
    Quote,
    Revision,
    Section,
    Sidebar,
    Stem,
    Table,
    TableCell,
    TableRow,
    Text,
    ThematicBreak,
    Title,
    Toc,
    Verse,
    Video,
)
from .base_transformer import LocationDict
from .block_transformer import BlockTransformer
from .inline_transformer import InlineTransformer

Children = list[Any]
Transformed = Node | Any | dict[str, Any] | list[Any] | str

_INLINE_TRIGGER_RE = re.compile(
    r"[*_`#\[\]{}<>~^\\\n\r]"
    r'|"`|`"' + r"|\'`|`\'"
    r"|\(\(|\)\)| \+$|\+\+\+"
    r"|[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,5}"
    r"|(?:footnote|footnoteref|indexterm|image|icon|link|anchor|xref|menu|kbd|btn|stem|asciimath|latexmath|pass|mailto|data|tel|sms):"
    r"|(?:https?|ftps?|file|ircs?|wss?|git|ssh)://"
)


def _shift_node_locations(node: Node, line_off: int, col_off: int) -> None:
    """Shifts inline AST node locations from 1-based line-local coords to document coords."""
    loc = getattr(node, "location", None)
    if loc and len(loc) == 2:
        if "line" in loc[0]:
            loc[0]["line"] += line_off
            if loc[0]["line"] == line_off + 1 and "col" in loc[0]:
                loc[0]["col"] += col_off
        if "line" in loc[1]:
            loc[1]["line"] += line_off
            if loc[1]["line"] == line_off + 1 and "col" in loc[1]:
                loc[1]["col"] += col_off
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
        inline_parser_factory: Callable[..., Lark] | None = None,
        *args: Any,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.strict = strict
        self._grammar_file = grammar_file or DEFAULT_GRAMMAR
        self._extra_authority_schemes = extra_authority_schemes
        self._extra_opaque_schemes = extra_opaque_schemes
        self._inline_parser_factory = inline_parser_factory
        self.attributes: dict[str, list[Node]] = {}

    def _parse_raw_inline_token(self, tok: Token) -> list[Node]:
        raw = str(tok.value)
        if not raw:
            return []
        has_custom = bool(self._extra_authority_schemes or self._extra_opaque_schemes)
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
                node.location = [
                    {"line": cast(int, tok.line), "col": cast(int, tok.column)},
                    {
                        "line": cast(int, tok.end_line),
                        "col": cast(int, tok.end_column) - 1,
                    },
                ]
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
            if cut_s != -1 and (len(raw) - cut_s) >= 16:
                s_start = cut_s
                suffix = raw[s_start:]

        middle = raw[p_end:s_start]
        factory = self._inline_parser_factory
        if factory is None:
            from asciidoctrine.lark_parser import get_inline_parser

            factory = get_inline_parser
        parser = factory(
            grammar_file=self._grammar_file,
            extra_authority_schemes=self._extra_authority_schemes,
            extra_opaque_schemes=self._extra_opaque_schemes,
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
                    nodes[0].location[0] = {
                        "line": cast(int, tok.line),
                        "col": cast(int, tok.column),
                    }
            else:
                p_node = Text(prefix)
                if has_loc:
                    p_node.location = [
                        {"line": cast(int, tok.line), "col": cast(int, tok.column)},
                        {
                            "line": cast(int, tok.line),
                            "col": cast(int, tok.column) + p_end - 1,
                        },
                    ]
                nodes.insert(0, p_node)

        if suffix:
            if nodes and isinstance(nodes[-1], Text):
                t_attr = "value" if hasattr(nodes[-1], "value") else "text"
                setattr(nodes[-1], t_attr, getattr(nodes[-1], t_attr) + suffix)
                if has_loc and nodes[-1].location:
                    nodes[-1].location[1] = {
                        "line": cast(int, tok.end_line),
                        "col": cast(int, tok.end_column) - 1,
                    }
            else:
                s_node = Text(suffix)
                if has_loc:
                    s_node.location = [
                        {
                            "line": cast(int, tok.end_line),
                            "col": cast(int, tok.column) + s_start,
                        },
                        {
                            "line": cast(int, tok.end_line),
                            "col": cast(int, tok.end_column) - 1,
                        },
                    ]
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
        merged = self._merge_consecutive_lists(block_nodes)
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
        title = children[0]
        authors = []
        revision = None

        text_lines = [c for c in children[1:] if isinstance(c, list)]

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
        for child in children:
            if isinstance(child, AttributeEntry):
                attributes[child.attribute_name] = self.attributes.get(
                    child.attribute_name, []
                )

        header = Header(
            title=title, authors=authors, revision=revision, attributes=attributes
        )
        return cast(Header, self._set_location_from_children(header, children))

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
                        variant = v.lower()
                        if variant in [
                            "note",
                            "tip",
                            "important",
                            "warning",
                            "caution",
                        ]:
                            if isinstance(block, Example):
                                block = Admonition(variant=variant, blocks=block.blocks)
                            else:
                                block.attributes["style"] = v
                        elif variant == "source":
                            block.attributes["style"] = v
                        elif variant == "verse":
                            if isinstance(block, (Paragraph, Quote, Example, Open)):
                                blocks = (
                                    block.blocks
                                    if hasattr(block, "blocks")
                                    else [block]
                                )
                                delimiter = getattr(block, "delimiter", None)
                                block = Verse(blocks=blocks, delimiter=delimiter)
                            else:
                                block.attributes["style"] = v
                        elif variant == "quote":
                            if isinstance(block, (Paragraph, Example, Open)):
                                old_title = block.title
                                old_attrs = dict(block.attributes)
                                old_loc = block.location
                                if isinstance(block, Paragraph):
                                    block.title = None
                                    block.attributes = {}
                                    blocks = [block]
                                else:
                                    blocks = block.blocks
                                delimiter = getattr(block, "delimiter", None)
                                block = Quote(blocks=blocks, delimiter=delimiter)
                                block.title = old_title
                                block.attributes.update(old_attrs)
                                block.attributes["style"] = v
                                block.location = old_loc
                            else:
                                block.attributes["style"] = v
                        elif variant == "sidebar":
                            if isinstance(block, (Paragraph, Example, Open)):
                                old_title = block.title
                                old_attrs = dict(block.attributes)
                                old_loc = block.location
                                if isinstance(block, Paragraph):
                                    block.title = None
                                    block.attributes = {}
                                    blocks = [block]
                                else:
                                    blocks = block.blocks
                                delimiter = getattr(block, "delimiter", None)
                                block = Sidebar(blocks=blocks, delimiter=delimiter)
                                block.title = old_title
                                block.attributes.update(old_attrs)
                                block.attributes["style"] = v
                                block.location = old_loc
                            else:
                                block.attributes["style"] = v
                        elif variant in ["discrete", "float"]:
                            if isinstance(block, Section) and block.title:
                                old_attrs = dict(block.attributes)
                                old_loc = block.location
                                old_abs = getattr(block, "absolute_level", None)
                                block = DiscreteHeading(
                                    level=block.level,
                                    title=block.title,
                                    absolute_level=old_abs,
                                    strict=self.strict,
                                )
                                block.attributes.update(old_attrs)
                                block.location = old_loc
                            else:
                                block.attributes["style"] = v

                        elif variant == "stem":
                            # Determine variant (asciimath or latexmath)
                            stem_variant = self.attributes.get(
                                "stem", [Text("asciimath")]
                            )
                            if isinstance(stem_variant, list) and stem_variant:
                                variant_str = getattr(
                                    stem_variant[0], "value", "asciimath"
                                )
                            else:
                                variant_str = "asciimath"

                            if isinstance(block, (Passthrough, Paragraph)):
                                block = Stem(
                                    variant=variant_str,
                                    inlines=block.inlines,
                                    delimiter=getattr(block, "delimiter", None),
                                )
                            else:
                                block.attributes["style"] = v
                        elif isinstance(block, List) and (
                            variant
                            in (
                                "loweralpha",
                                "upperalpha",
                                "lowerroman",
                                "upperroman",
                                "arabic",
                            )
                            or variant == "reversed"
                        ):
                            continue
                        else:
                            block.attributes["style"] = v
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
                cols_val = block.attributes["cols"]
                if isinstance(cols_val, list):
                    cols_str = "".join(n.value for n in cols_val if hasattr(n, "value"))
                elif hasattr(cols_val, "value"):
                    cols_str = cols_val.value
                else:
                    cols_str = str(cols_val)

                cols_str = cols_str.strip()
                num_cols = 0
                if cols_str.endswith("*"):
                    try:
                        num_cols = int(cols_str[:-1])
                    except ValueError:
                        pass
                elif "," in cols_str:
                    num_cols = len(cols_str.split(","))
                else:
                    try:
                        num_cols = int(cols_str)
                    except ValueError:
                        pass

                if num_cols > 0:
                    flat_cells = []
                    for row in block.rows:
                        for cell in row.cells:
                            if isinstance(cell, TableCell):
                                flat_cells.append(cell)

                    grid: list[list[Any]] = []
                    cell_idx = 0
                    while cell_idx < len(flat_cells):
                        r = 0
                        c = 0
                        found = False
                        while not found:
                            if r >= len(grid):
                                grid.append([None] * num_cols)
                            for col in range(num_cols):
                                if grid[r][col] is None:
                                    c = col
                                    found = True
                                    break
                            if not found:
                                r += 1

                        cell = flat_cells[cell_idx]
                        cell_idx += 1

                        colspan = getattr(cell, "colspan", 1) or 1
                        rowspan = getattr(cell, "rowspan", 1) or 1

                        for dr in range(rowspan):
                            for dc in range(colspan):
                                nr = r + dr
                                nc = c + dc
                                if nc < num_cols:
                                    while nr >= len(grid):
                                        grid.append([None] * num_cols)
                                    if dr == 0 and dc == 0:
                                        grid[nr][nc] = cell
                                    else:
                                        grid[nr][nc] = "spanned"

                    new_rows = []
                    for r in range(len(grid)):
                        row_cells: list[TableCell] = [
                            cell for cell in grid[r] if isinstance(cell, TableCell)
                        ]
                        if row_cells:
                            new_rows.append(TableRow(cells=row_cells))
                    block.rows = new_rows
            except Exception:
                pass

        # Check if the block is collapsible
        options = block.attributes.get("options", "")
        is_collapsible = False
        if isinstance(options, str):
            is_collapsible = "collapsible" in [
                opt.strip() for opt in options.split(",")
            ]
        elif isinstance(options, list):
            opt_strings = []
            for opt in options:
                if hasattr(opt, "value"):
                    opt_strings.append(opt.value)
                else:
                    opt_strings.append(str(opt))
            is_collapsible = "collapsible" in opt_strings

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
            # Extract attribution and citetitle
            attrs = block.attributes
            attribution = attrs.get("attribution") or attrs.get("author")
            citetitle = attrs.get("citetitle") or attrs.get("title")
            # Check positional attributes if not explicitly named
            pos = attrs.get("positional", [])
            # If style is quote or verse (first positional), then 2nd positional is attribution and 3rd is citetitle
            if not attribution and len(pos) > 1:
                attribution = pos[1]
            if not citetitle and len(pos) > 2:
                citetitle = pos[2]

            if attribution:
                block.attribution = attribution
            if citetitle:
                block.citetitle = citetitle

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
                inlines[0].location[0]["col"] = prefix_token.column + 1
        else:
            first_node = Text(first_char)
            if (
                isinstance(prefix_token, Token)
                and prefix_token.line is not None
                and prefix_token.column is not None
            ):
                first_node.location = [
                    {"line": prefix_token.line, "col": prefix_token.column + 1},
                    {
                        "line": prefix_token.end_line or prefix_token.line,
                        "col": (
                            prefix_token.end_column - 1
                            if prefix_token.end_column is not None
                            else prefix_token.column + 1
                        ),
                    },
                ]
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
        attrs = LocationDict()
        if meta:
            attrs.location = [
                {"line": meta.line, "col": meta.column},
                {"line": meta.end_line, "col": meta.end_column - 1},
            ]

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

        for part in parts:
            if not part:
                continue
            if "=" in part:
                k, v = part.split("=", 1)
                attrs[k.strip()] = v.strip().strip('"').strip("'")
            elif part.startswith("#") or part.startswith("."):
                # Parse shorthands (supporting multiple, e.g. #id.role)
                curr = part
                while curr:
                    if curr.startswith("#"):
                        match = re.search(r"^#([^.# \[\]]+)", curr)
                        if match:
                            attrs["id"] = match.group(1)
                            curr = curr[match.end() :]
                        else:
                            break
                    elif curr.startswith("."):
                        match = re.search(r"^\.([^.# \[\]]+)", curr)
                        if match:
                            role = match.group(1)
                            if "role" in attrs:
                                attrs["role"] += f" {role}"
                            else:
                                attrs["role"] = role
                            curr = curr[match.end() :]
                        else:
                            break
                    else:
                        break
            elif part.startswith("%"):
                option = part[1:]
                if "options" in attrs:
                    attrs["options"] += f",{option}"
                else:
                    attrs["options"] = option

        # Map positional attributes (non-named, non-shorthand, non-option for style/language)
        positional_parts = [
            p for p in parts if p and "=" not in p and not p.startswith(("#", ".", "%"))
        ]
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
        negated = False

        for c in children:
            if isinstance(c, Token):
                if c.type == "ATTR_NAME":
                    name = c.value
                elif c.type == "BANG":
                    negated = True
            elif isinstance(c, list):
                value_nodes = c

        node: AttributeEntry
        if negated:
            if name in self.attributes:
                del self.attributes[name]
            node = AttributeEntry(name, "!")  # Using "!" as a marker for negation
        else:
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
            attrs = self.attribute_list(meta, [attr_token])

        block: BlockNode
        if name == "image":
            alt = attrs.get("style", "")
            block = Image(target=target, alt=alt, type="block")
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
        return self.attribute_list(meta, children)  # type: ignore

    # --- Terminals ---

    def WHITESPACE(self, token: Token) -> Any:
        return token

    def _WS(self, token: Token) -> Any:
        return Discard

    def SECTION_TITLE_LEAD(self, token: Token) -> Any:
        return token

    def _NEWLINE(self, token: Token) -> Any:
        return Discard
