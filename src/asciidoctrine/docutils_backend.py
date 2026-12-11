"""
Converts the AsciiDoc AST to a Docutils document tree.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from docutils import nodes
from docutils.utils import new_document

from .footnotes import FootnoteRegistry
from .nodes import (
    Admonition,
    Audio,
    Break,
    Button,
    Callout,
    CalloutList,
    CalloutListItem,
    Collapsible,
    DescriptionList,
    DescriptionListItem,
    DescriptionListTerm,
    DiscreteHeading,
    Docinfo,
    Document,
    Image,
    IndexTerm,
    InlineStem,
    Kbd,
    Listing,
    ListItem,
    Menu,
    NodeVisitor,
    Open,
    Paragraph,
    Passthrough,
    Quote,
    Ref,
    Section,
    Sidebar,
    Span,
    Stem,
    Table,
    TableCell,
    TableRow,
    Text,
    ThematicBreak,
    Toc,
    Verse,
    Video,
)
from .nodes import (
    List as ASTList,
)


class DocutilsRenderer(NodeVisitor):
    """
    A visitor that converts an AsciiDoc AST into a Docutils document tree.

    `DocutilsRenderer` traverses an AsciiDoc AST using the `NodeVisitor` pattern,
    mapping AsciiDoc block and inline constructs (such as sections, paragraphs, lists,
    tables, admonitions, and cross-references) directly to their Docutils element counterparts.

    *Attributes:*

    `document`::
      The target `docutils.nodes.document` root node receiving the converted document tree.
    `current_node`::
      The current parent `docutils.nodes.Element` node where newly converted child elements are attached.
    `footnotes`::
      Accumulated `docutils.nodes.footnote` nodes collected during AST traversal for placement at the document bottom.
    `footnote_registry`::
      `FootnoteRegistry` instance tracking footnote numbering and named-footnote lookup.

    *Example:*

    [source,python]
    ----
    from docutils.utils import new_document
    from asciidoctrine.docutils_backend import DocutilsRenderer
    from asciidoctrine.lark_parser import parse_to_ast

    ast = parse_to_ast("= Title\\n\\nParagraph text.")
    docutils_doc = new_document("<string>")
    renderer = DocutilsRenderer(docutils_doc)
    renderer.visit(ast)
    ----
    """

    def __init__(self, document: nodes.document):
        self.document = document
        self.current_node: nodes.Element = document
        self.footnotes: list[nodes.footnote] = []
        self.footnote_registry = FootnoteRegistry()

    @contextmanager
    def _push_parent(
        self, node: nodes.Element, *, append: bool = False
    ) -> Iterator[nodes.Element]:
        """Temporarily bind `self.current_node` to `node` and restore on exit."""
        old_parent = self.current_node
        self.current_node = node
        try:
            yield node
            if append:
                old_parent += node
        finally:
            self.current_node = old_parent

    def visit_document(self, node: Document) -> None:
        self.footnotes = []
        self.footnote_registry.reset()

        if hasattr(node, "docinfo") and node.docinfo and node.docinfo.head_content:
            self.document += nodes.raw("", node.docinfo.head_content, format="html")

        if node.header and (header_title := node.header.title):
            root_section = nodes.section()
            self.document.set_id(root_section)

            title = nodes.title()
            with self._push_parent(title):
                for inline in header_title.inlines:
                    self.visit(inline)
            root_section += title

            with self._push_parent(root_section, append=True):
                for block in node.blocks:
                    self.visit(block)
        else:
            for block in node.blocks:
                self.visit(block)

        if hasattr(node, "docinfo") and node.docinfo and node.docinfo.footer_content:
            self.document += nodes.raw("", node.docinfo.footer_content, format="html")

        for fn in self.footnotes:
            self.document += fn

    def visit_section(self, node: Section) -> None:
        """
        Render a structural section AST node into a Docutils section element.

        Constructs a `docutils.nodes.section` element, attaches its title inlines
        to a child `docutils.nodes.title`, and recursively visits child blocks.
        If `node.absolute_level` is set, it overrides document-relative depth.

        *Parameters:*

        `node`:: The `Section` AST node to render.
        """
        section = nodes.section()
        # Always ensure an ID exists for Sphinx/Docutils
        if "id" in node.attributes:
            section["ids"].append(node.attributes["id"])
        self.document.set_id(section)

        depth = (
            node.absolute_level
            if getattr(node, "absolute_level", None) is not None
            else getattr(node, "level", None)
        )
        if depth is not None:
            section["classes"].append(f"level-{depth}")
            section["level"] = depth

        title = nodes.title()
        with self._push_parent(title):
            if node.title:
                for inline in node.title.inlines:
                    self.visit(inline)
        section += title

        with self._push_parent(section, append=True):
            for block in node.blocks:
                self.visit(block)

    def visit_heading(self, node: DiscreteHeading) -> None:
        """
        Render a discrete heading AST node into a Docutils rubric element.

        Discrete headings are mapped to `docutils.nodes.rubric` elements decorated with
        a CSS class denoting their original heading level (e.g. `level-1`, `level-2`),
        preserving visual hierarchy without affecting document outline structure.
        If `node.absolute_level` is set, it overrides document-relative heading depth.

        *Parameters:*

        `node`:: The `DiscreteHeading` AST node to render.
        """
        rubric = nodes.rubric()
        depth = (
            node.absolute_level
            if getattr(node, "absolute_level", None) is not None
            else getattr(node, "level", None)
        )
        if depth is not None:
            rubric["classes"].append(f"level-{depth}")
            rubric["level"] = depth
        with self._push_parent(rubric, append=True):
            if node.title:
                for inline in node.title.inlines:
                    self.visit(inline)

    def visit_paragraph(self, node: Paragraph) -> None:
        para = nodes.paragraph()
        style = getattr(self, "_cell_style", None)
        wrapper: nodes.Element | None = None
        if style in ("s", "h"):
            wrapper = nodes.strong()
        elif style == "e":
            wrapper = nodes.emphasis()
        elif style in ("m", "l"):
            wrapper = nodes.literal()

        with self._push_parent(para, append=True):
            target = wrapper if wrapper is not None else para
            with self._push_parent(target):
                for inline in node.inlines:
                    self.visit(inline)
            if wrapper is not None:
                para += wrapper

    def visit_text(self, node: Text) -> None:
        self.current_node += nodes.Text(node.value)

    def visit_break(self, node: Break) -> None:
        # Simple line break. In Docutils, this is tricky within a paragraph.
        # We'll use a raw node for HTML as a common use case.
        self.current_node += nodes.raw("", "<br/>", format="html")

    def visit_kbd(self, node: Kbd) -> None:
        kbd_node = nodes.inline(classes=["kbd"])
        kbd_node += nodes.Text("+".join(node.value))
        self.current_node += kbd_node

    def visit_button(self, node: Button) -> None:
        btn_node = nodes.inline(classes=["button"])
        btn_node += nodes.Text(node.value)
        self.current_node += btn_node

    def visit_menu(self, node: Menu) -> None:
        menu_node = nodes.inline(classes=["menu"])
        text = node.menu
        if node.items:
            text += " > " + " > ".join(node.items)
        menu_node += nodes.Text(text)
        self.current_node += menu_node

    def visit_calloutlist(self, node: CalloutList) -> None:
        list_node = nodes.enumerated_list(classes=["arabic", "callout"])
        with self._push_parent(list_node, append=True):
            for item in node.items:
                self.visit(item)

    def visit_calloutlistitem(self, node: CalloutListItem) -> None:
        item = nodes.list_item()
        with self._push_parent(item, append=True):
            para = nodes.paragraph()
            with self._push_parent(para):
                for inline in node.principal:
                    self.visit(inline)
            item += para

            for block in node.blocks:
                self.visit(block)

    def visit_callout(self, node: Callout) -> None:
        co = nodes.inline(classes=["callout"])
        co += nodes.Text(f"({node.value})")
        self.current_node += co

    def visit_span(self, node: Span) -> None:
        mapping = {
            "strong": nodes.strong,
            "emphasis": nodes.emphasis,
            "code": nodes.literal,
            "superscript": nodes.superscript,
            "subscript": nodes.subscript,
        }
        creator = mapping.get(node.variant, nodes.inline)
        span_node = creator()

        # Extract roles from attributes dict
        roles_str = node.attributes.get("role", "")
        roles = roles_str.split() if roles_str else []

        # Apply roles as CSS classes
        if roles:
            span_node["classes"].extend(roles)

        # For mark variant, add 'mark' class for default styling if no custom roles exist
        if node.variant == "mark" and not roles:
            span_node["classes"].append("mark")

        with self._push_parent(span_node, append=True):
            for inline in node.inlines:
                self.visit(inline)

    def visit_list(self, node: ASTList) -> None:
        """
        Convert an AsciiDoc list block to Docutils nodes.

        Maps ordered list variant to `nodes.enumerated_list`, applying `enumtype`
        from `numeration`, `start` offset, and `reversed` CSS class.
        Maps unordered and callout lists to `nodes.bullet_list`.
        Appends checklist CSS classes when items carry checkbox state.

        *Parameters:*

        `node`:: The `ASTList` node to convert.
        """
        list_node: nodes.bullet_list | nodes.enumerated_list
        if node.variant == "ordered":
            list_node = nodes.enumerated_list()
            numeration = (
                getattr(node, "numeration", None)
                or getattr(node, "attributes", {}).get("numeration")
                or getattr(node, "attributes", {}).get("style")
            )
            if numeration:
                list_node["enumtype"] = numeration

            start = getattr(node, "start", None)
            if start is None and "start" in getattr(node, "attributes", {}):
                try:
                    start = int(node.attributes["start"])
                except (ValueError, TypeError):
                    pass
            if start is not None:
                list_node["start"] = start

            is_reversed = (
                getattr(node, "reversed", False)
                or "reversed"
                in str(getattr(node, "attributes", {}).get("options", "")).split(",")
                or getattr(node, "attributes", {}).get("reversed") is not None
            )
            if is_reversed:
                list_node["classes"].append("reversed")
        else:
            list_node = nodes.bullet_list()

        # Add classes if this list is a checklist
        if any(getattr(item, "checked", None) is not None for item in node.items):
            list_node["classes"].append("checklist")
            list_node["classes"].append("task-list")

        with self._push_parent(list_node, append=True):
            for item in node.items:
                self.visit(item)

    def visit_table(self, node: Table) -> None:
        table = nodes.table()
        # Find max cols correctly based on sum of colspans
        max_cols = 0
        for row in node.rows:
            max_cols = max(
                max_cols, sum(getattr(cell, "colspan", 1) or 1 for cell in row.cells)
            )
        if max_cols == 0:
            max_cols = 1

        tgroup = nodes.tgroup(cols=max_cols)
        table += tgroup
        for _ in range(max_cols):
            tgroup += nodes.colspec(colwidth=1)

        tbody = nodes.tbody()
        tgroup += tbody

        with self._push_parent(tbody):
            for row in node.rows:
                self.visit(row)
        self.current_node += table

    def visit_row(self, node: TableRow) -> None:
        row = nodes.row()
        with self._push_parent(row, append=True):
            for cell in node.cells:
                self.visit(cell)

    def visit_cell(self, node: TableCell) -> None:
        entry = nodes.entry()
        if getattr(node, "colspan", 1) > 1:
            entry["morecols"] = node.colspan - 1
        if getattr(node, "rowspan", 1) > 1:
            entry["morerows"] = node.rowspan - 1

        if getattr(node, "halign", None):
            entry["align"] = node.halign
        if getattr(node, "valign", None):
            entry["valign"] = node.valign

        old_style = getattr(self, "_cell_style", None)
        self._cell_style = getattr(node, "style", None)
        try:
            with self._push_parent(entry, append=True):
                for block in node.blocks:
                    self.visit(block)
        finally:
            self._cell_style = old_style

    def visit_listitem(self, node: ListItem) -> None:
        """
        Convert an AsciiDoc list item node to a Docutils `nodes.list_item`.

        Attaches task-list-item CSS classes and checkbox glyphs (`\u2610` / `\u2611`)
        when `node.checked` is boolean. Converts principal inline nodes and attached blocks.

        *Parameters:*

        `node`:: The `ListItem` node to convert.
        """
        item = nodes.list_item()
        with self._push_parent(item, append=True):
            checkbox_text = None
            if node.checked is not None:
                item["classes"].append("task-list-item")
                checkbox_text = "\u2611 " if node.checked else "\u2610 "

            if node.principal:
                para = nodes.paragraph()
                with self._push_parent(para):
                    if checkbox_text is not None:
                        para += nodes.Text(checkbox_text)
                    for inline in node.principal:
                        self.visit(inline)
                item += para
            elif checkbox_text is not None:
                item += nodes.paragraph("", checkbox_text)

            for block in node.blocks:
                self.visit(block)

    def visit_descriptionlist(self, node: DescriptionList) -> None:
        list_node = nodes.definition_list()
        with self._push_parent(list_node, append=True):
            for item in node.items:
                self.visit(item)

    def visit_descriptionlistitem(self, node: DescriptionListItem) -> None:
        item = nodes.definition_list_item()
        for term in node.terms:
            self.visit(term, parent=item)

        definition = nodes.definition()
        with self._push_parent(definition):
            for block in node.blocks:
                self.visit(block)

        item += definition
        self.current_node += item

    def visit_descriptionlistterm(
        self, node: DescriptionListTerm, **kwargs: Any
    ) -> None:
        term = nodes.term()
        with self._push_parent(term):
            for inline in node.inlines:
                self.visit(inline)

        if "parent" in kwargs:
            kwargs["parent"] += term
        else:
            self.current_node += term

    def _render_footnote_ref(self, node: Ref) -> None:
        custom_id = node.target
        already_exists = bool(custom_id and custom_id in self.footnote_registry.by_id)
        entry_index = self.footnote_registry.register(node)
        label = str(entry_index)
        docutils_id = f"fn-{custom_id}" if custom_id else f"fn-{label}"

        if not already_exists:
            fn_node = nodes.footnote(ids=[docutils_id])
            fn_node += nodes.label("", label)
            if node.inlines:
                fn_para = nodes.paragraph()
                with self._push_parent(fn_para):
                    for inline in node.inlines:
                        self.visit(inline)
                fn_node += fn_para
            else:
                fn_node += nodes.paragraph("", "")
            self.footnotes.append(fn_node)
        elif node.inlines:
            for fn_node in self.footnotes:
                if docutils_id in fn_node.get("ids", []):
                    for child in fn_node.children:
                        if isinstance(child, nodes.paragraph) and not child.children:
                            with self._push_parent(child):
                                for inline in node.inlines:
                                    self.visit(inline)
                            break
                    break

        ref_node = nodes.footnote_reference(refid=docutils_id)
        ref_node += nodes.Text(label)
        self.current_node += ref_node

    def visit_ref(self, node: Ref) -> None:
        if node.variant == "footnote":
            self._render_footnote_ref(node)
            return

        if node.variant == "anchor":
            target_node = nodes.target("", "", ids=[node.target])
            self.current_node += target_node
            return

        # Handle cross-references and links
        link_node = nodes.reference()

        # Determine URI or Reference ID
        target = node.target
        if node.variant == "link":
            link_node["refuri"] = target
        elif node.variant == "xref":
            # If target looks like a filename without extension, assume .html for
            # Sphinx/HTML
            if "." not in target and "/" not in target:
                target = target + ".html"
            else:
                target = target.replace(".adoc", ".html")
            link_node["refuri"] = target
        else:
            link_node["refuri"] = target

        with self._push_parent(link_node, append=True):
            if node.inlines:
                for inline in node.inlines:
                    self.visit(inline)
            else:
                self.current_node += nodes.Text(node.target)

    def visit_listing(self, node: Listing) -> None:
        content = node.code
        literal = nodes.literal_block(content, content)
        if "language" in node.attributes:
            literal["classes"].append(node.attributes["language"])
        self.current_node += literal

    def visit_passthrough(self, node: Passthrough) -> None:
        if hasattr(node, "value") and node.value is not None:
            content = node.value
        else:
            content = "".join(
                [getattr(n, "value", "") for n in node.inlines if hasattr(n, "value")]
            )
        # Using raw node for passthrough
        self.current_node += nodes.raw("", content, format="html")

    def visit_stem(self, node: Stem) -> None:
        if isinstance(node, InlineStem):
            self.visit_inlinestem(node)
            return
        content = "".join(
            [getattr(n, "value", "") for n in node.inlines if hasattr(n, "value")]
        )
        math_block = nodes.math_block(content, content)
        math_block["classes"].append(node.variant)
        self.current_node += math_block

    def visit_inlinestem(self, node: InlineStem) -> None:
        math = nodes.math(node.value, node.value)
        math["classes"].append(node.variant)
        self.current_node += math

    def visit_admonition(self, node: Admonition) -> None:
        mapping: Any = {
            "note": nodes.note,
            "tip": nodes.tip,
            "important": nodes.important,
            "warning": nodes.warning,
            "caution": nodes.caution,
        }
        creator = mapping.get(node.variant, nodes.admonition)
        adm = creator()

        with self._push_parent(adm, append=True):
            for block in node.blocks:
                self.visit(block)

    def visit_image(self, node: Image) -> None:
        img = nodes.image(uri=node.target, alt=node.attributes.get("alt", ""))
        self.current_node += img

    def _append_attribution(
        self, bq: nodes.Element, attribution: str | None, citetitle: str | None
    ) -> None:
        """Append a trailing attribution paragraph to a block_quote node.

        Renders as:  \u2014\u2009Author[, *citetitle*]
        with a docutils ``attribution`` CSS class, matching the standard
        Sphinx/HTML blockquote attribution convention.
        """
        if not attribution:
            return
        attr_para = nodes.paragraph(classes=["attribution"])
        attr_para += nodes.Text("\u2014\u2009" + attribution)
        if citetitle:
            attr_para += nodes.Text(", ")
            attr_para += nodes.emphasis("", citetitle)
        bq += attr_para

    def visit_quote(self, node: Quote) -> None:
        bq = nodes.block_quote()
        with self._push_parent(bq, append=True):
            for block in node.blocks:
                self.visit(block)
            self._append_attribution(bq, node.attribution, node.citetitle)

    def visit_verse(self, node: Verse) -> None:
        # Verse is often rendered as a block quote with preserved line breaks
        bq = nodes.block_quote()
        bq["classes"].append("verse")
        with self._push_parent(bq, append=True):
            for block in node.blocks:
                self.visit(block)
            self._append_attribution(bq, node.attribution, node.citetitle)

    def visit_open(self, node: Open) -> None:
        if node.attributes.get("style") == "toctree":
            from .sphinx_ext import build_toctree_node

            toctree = build_toctree_node(node)
            if toctree is not None:
                self.current_node += toctree
                return

        container = nodes.container()
        with self._push_parent(container, append=True):
            for block in node.blocks:
                self.visit(block)

    def visit_thematic_break(self, node: ThematicBreak) -> None:
        self.current_node += nodes.transition()

    def visit_toc(self, node: Toc) -> None:
        topic = nodes.topic(classes=["contents"])
        if "title" in node.attributes:
            topic += nodes.title("", node.attributes["title"])
        self.current_node += topic

    def visit_audio(self, node: Audio) -> None:
        # Placeholder for audio
        self.current_node += nodes.raw(
            "", f"<!-- audio: {node.target} -->", format="html"
        )

    def visit_video(self, node: Video) -> None:
        # Placeholder for video
        self.current_node += nodes.raw(
            "", f"<!-- video: {node.target} -->", format="html"
        )

    def visit_sidebar(self, node: Sidebar) -> None:
        sb = nodes.sidebar()
        if node.title:
            title = nodes.title()
            with self._push_parent(title):
                for inline in node.title.inlines:
                    self.visit(inline)
            sb += title

        with self._push_parent(sb, append=True):
            for block in node.blocks:
                self.visit(block)

    def visit_header(self, node: Any) -> None:
        pass

    def visit_author(self, node: Any) -> None:
        self.generic_visit(node)

    def visit_revision(self, node: Any) -> None:
        self.generic_visit(node)

    def visit_page_break(self, node: Any) -> None:
        self.current_node += nodes.raw("", "<!-- page break -->", format="html")

    def visit_attribute_entry(self, node: Any) -> None:
        pass

    def visit_attributes(self, node: Any) -> None:
        pass

    def visit_include(self, node: Any) -> None:
        pass

    def visit_collapsible(self, node: Collapsible) -> None:
        # Represent as a container with class 'collapsible'
        container = nodes.container(classes=["collapsible"])
        if node.title:
            title_node = nodes.title()
            with self._push_parent(title_node):
                self.visit(node.title)
            container += title_node

        with self._push_parent(container, append=True):
            for block in node.blocks:
                self.visit(block)

    def visit_indexterm(self, node: IndexTerm) -> None:
        from .sphinx_ext import build_index_node

        idx = build_index_node(node)
        if idx is not None:
            self.current_node += idx

        if node.variant == "flow_double":
            # For double parens, we also render the inline term text in-place
            for inline in node.inlines:
                self.visit(inline)

    def visit_docinfo(self, node: Docinfo) -> None:
        if node.head_content:
            self.document += nodes.raw("", node.head_content, format="html")
        if node.footer_content:
            self.document += nodes.raw("", node.footer_content, format="html")


def asciidoc_to_docutils(
    source: str,
    base_dir: str | None = None,
    safe_mode: int = 0,
) -> nodes.document:
    """
    Convert an AsciiDoc source string to a Docutils document tree.

    *Parameters:*

    `source`::
      The complete raw AsciiDoc input string to parse and convert.
    `base_dir`::
      Base directory for resolving relative paths and include directives. Defaults to current working directory.
    `safe_mode`::
      Security confinement mode integer (0 = unsafe, 1 = safe, 2 = server). When enabled, restricts file access to `base_dir`. Defaults to 0.

    *Returns:*

    A `docutils.nodes.document` root node instance containing the translated Docutils document tree.

    *Notes:*

    This function coordinates parsing the AsciiDoc source into an AST via `parse_to_ast()`, resolving docinfo metadata, and walking the resulting AST with `DocutilsRenderer` to produce standard Docutils nodes.

    *Example:*

    [source,python]
    ----
    from asciidoctrine.docutils_backend import asciidoc_to_docutils

    document = asciidoc_to_docutils("= Document Title\\n\\nThis is a paragraph.")
    assert len(document.children) > 0
    ----
    """
    from .docinfo import resolve_docinfo
    from .lark_parser import parse_to_ast

    ast = parse_to_ast(source, base_dir=base_dir, safe_mode=safe_mode)
    head_content, footer_content = resolve_docinfo(ast)
    if head_content or footer_content:
        ast.docinfo = Docinfo(head_content=head_content, footer_content=footer_content)

    try:
        from docutils.frontend import get_default_settings

        settings = get_default_settings()
    except ImportError:
        import warnings

        from docutils.frontend import OptionParser

        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=DeprecationWarning)
            settings = OptionParser(components=()).get_default_values()
    document = new_document("<string>", settings=settings)

    renderer = DocutilsRenderer(document)
    renderer.visit(ast)

    return document
