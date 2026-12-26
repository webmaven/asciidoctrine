import csv
import re
from collections import deque
from collections.abc import Sequence
from typing import Any, cast

from lark import Token, v_args

from ..grammar import BUILTIN_INLINE_MACROS
from ..nodes import (
    Break,
    Button,
    Callout,
    ExtensionInline,
    Icon,
    IndexTerm,
    InlineImage,
    InlinePassthrough,
    InlineStem,
    Kbd,
    Menu,
    Node,
    Ref,
    SourceSpan,
    Span,
    Text,
)
from .base_transformer import BaseTransformer

__all__ = ["InlineTransformer", "SPAN_DELIMITERS"]

SPAN_DELIMITERS: dict[tuple[str, str], tuple[str, str]] = {
    ("strong", "constrained"): ("*", "*"),
    ("strong", "unconstrained"): ("**", "**"),
    ("emphasis", "constrained"): ("_", "_"),
    ("emphasis", "unconstrained"): ("__", "__"),
    ("code", "constrained"): ("`", "`"),
    ("code", "unconstrained"): ("``", "``"),
    ("mark", "constrained"): ("#", "#"),
    ("mark", "unconstrained"): ("##", "##"),
    ("superscript", "constrained"): ("^", "^"),
    ("subscript", "constrained"): ("~", "~"),
}


class InlineTransformer(BaseTransformer):
    """
    Mixin class for inline-level AsciiDoc transformations.
    """

    # Regex to match backslash-escaped autolink patterns in Text node values.
    # Matches \https://, \http://, \ftp://, etc. and \user@domain patterns.
    _ESCAPED_AUTOLINK_RE = re.compile(
        r"\\((?:https?|ftp|file|irc)://|[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,5})"
    )
    _MONOSPACE_ESCAPED_MACRO_RE = re.compile(
        r"(\\+)(?=(?:footnote:|footnoteref:|indexterm:|"
        r"image:(?!:)|icon:(?!:)|link:(?!:)|anchor:(?!:)|xref:(?!:)|menu:(?!:)|"
        r"kbd:\[|btn:\[|stem:\[|asciimath:\[|latexmath:\[|pass:\[|"
        r"\[\[\[|\[\[|<<|\(\())"
    )

    # attributes: Dict[str, PyList[Node]]  # Will be provided by main transformer

    @v_args(meta=True)
    def attribute_reference(self, meta: Any, children: list[Any]) -> list[Node]:
        import copy

        name = ""
        for c in children:
            if isinstance(c, Token) and c.type == "ATTR_NAME":
                name = c.value
                break

        # Access attributes from the instance (AsciiDocTransformer)
        attrs = cast(dict[str, list[Node]], getattr(self, "attributes", {}))
        nodes = attrs.get(name, [Text(f"{{{name}}}")])
        # Return a deep copy to avoid modifying the original attribute nodes during
        # merging
        return [copy.deepcopy(n) for n in nodes]

    _RAW_INLINE_TOKEN_TYPES = frozenset(
        {
            "RAW_LINE",
            "PARA_FIRST_RAW_LINE",
            "DLIST_TERM_TEXT_2",
            "DLIST_TERM_TEXT_3",
            "DLIST_TERM_TEXT_4",
            "DLIST_TERM_TEXT_5",
        }
    )

    @staticmethod
    def _token_to_text_node(tok: Token) -> Text:
        node = Text(str(tok.value))
        if (
            tok.line is not None
            and tok.column is not None
            and tok.end_line is not None
            and tok.end_column is not None
        ):
            node.location = SourceSpan(
                start_line=tok.line,
                start_col=tok.column,
                end_line=tok.end_line,
                end_col=tok.end_column - 1,
            )
        return node

    @staticmethod
    def _consume_next_leading_char(queue: deque[Any], char: str) -> None:
        if not queue:
            return
        next_child = queue[0]
        if isinstance(next_child, Token) and str(next_child.value) == char:
            queue.popleft()
        elif isinstance(next_child, Text) and next_child.value.startswith(char):
            next_child.value = next_child.value[1:]
            if not next_child.value:
                queue.popleft()

    @staticmethod
    def _has_next_leading_char(queue: deque[Any], char: str) -> bool:
        if not queue:
            return False
        next_child = queue[0]
        return (isinstance(next_child, Token) and str(next_child.value) == char) or (
            isinstance(next_child, Text) and next_child.value.startswith(char)
        )

    def _handle_bare_ref_escape_or_angles(
        self, node: Ref, nodes: list[Node], queue: deque[Any]
    ) -> Node:
        if not (nodes and isinstance(nodes[-1], Text)):
            return node
        prev = nodes[-1]
        if prev.value.endswith("\\"):
            prev.value = prev.value[:-1]
            if not prev.value:
                nodes.pop()
            target = getattr(node, "target", "")
            display = target[7:] if target.startswith("mailto:") else target
            return Text(display)
        if prev.value.endswith("<") and self._has_next_leading_char(queue, ">"):
            prev.value = prev.value[:-1]
            if not prev.value:
                nodes.pop()
            self._consume_next_leading_char(queue, ">")
        return node

    def _handle_macro_escape(
        self, node: Node, nodes: list[Node], queue: deque[Any]
    ) -> Node:
        if not (
            nodes and isinstance(nodes[-1], Text) and nodes[-1].value.endswith("\\")
        ):
            return node
        prev = nodes[-1]
        trailing_slashes = len(prev.value) - len(prev.value.rstrip("\\"))
        if trailing_slashes % 2 == 0:
            prev.value = prev.value[:-1]
            return node

        raw_text = getattr(node, "_source_text", None)
        if raw_text is None:
            if isinstance(node, Ref):
                label = "".join(
                    getattr(n, "value", "")
                    for n in getattr(node, "inlines", [])
                    if hasattr(n, "value")
                )
                raw_text = f"{node.variant}:{node.target}[{label}]"
            else:
                raw_text = getattr(node, "value", "")

        is_monospace_wrapped = prev.value.endswith(
            "`\\"
        ) and self._has_next_leading_char(queue, "`")
        raw_text_str = str(raw_text or "")

        if is_monospace_wrapped:
            prev.value = prev.value[:-2]
            if not prev.value:
                nodes.pop()
            self._consume_next_leading_char(queue, "`")
            text_node = Text(raw_text_str)
            if node.location:
                text_node.location = node.location
            span_node = Span(
                variant="code",
                form="constrained",
                inlines=[text_node],
            )
            if text_node.location:
                span_node.location = text_node.location
            return span_node

        prev.value = prev.value[:-1]
        if not prev.value:
            nodes.pop()
        text_node = Text(raw_text_str)
        if node.location:
            text_node.location = node.location
        return text_node

    @staticmethod
    def _handle_span_escape(node: Span, nodes: list[Node], queue: deque[Any]) -> Node:
        form = getattr(node, "form", "constrained") or "constrained"
        open_delim, close_delim = SPAN_DELIMITERS[(node.variant, form)]
        if not (
            nodes and isinstance(nodes[-1], Text) and nodes[-1].value.endswith("\\")
        ):
            return node

        prev = nodes[-1]
        trailing_slashes = len(prev.value) - len(prev.value.rstrip("\\"))
        if trailing_slashes % 2 == 1:
            is_escaped = True
            slashes_to_remove = (trailing_slashes + 1) // 2
        elif len(open_delim) > 1 and trailing_slashes == 2:
            is_escaped = True
            slashes_to_remove = 2
        else:
            is_escaped = False
            slashes_to_remove = trailing_slashes // 2

        if slashes_to_remove > 0:
            prev.value = prev.value[:-slashes_to_remove]
            if prev.location is not None:
                ploc = prev.location
                prev.location = SourceSpan(
                    ploc.start_line,
                    ploc.start_col,
                    ploc.end_line,
                    ploc.end_col - slashes_to_remove,
                    ploc.file,
                )
            if not prev.value:
                nodes.pop()

        if not is_escaped:
            return node

        open_node = Text(open_delim)
        close_node = Text(close_delim)
        if node.location is not None:
            span = node.location
            open_node.location = SourceSpan(
                start_line=span.start_line,
                start_col=span.start_col,
                end_line=span.start_line,
                end_col=span.start_col + len(open_delim) - 1,
                file=span.file,
            )
            close_node.location = SourceSpan(
                start_line=span.end_line,
                start_col=span.end_col - len(close_delim) + 1,
                end_line=span.end_line,
                end_col=span.end_col,
                file=span.file,
            )
        queue.extendleft(reversed([*node.inlines, close_node]))
        return open_node

    @staticmethod
    def _apply_pending_attrs(node: Node, pending_attrs: dict[str, str]) -> None:
        for k, v in pending_attrs.items():
            if k == "role":
                existing = node.attributes.get("role")
                node.attributes["role"] = f"{existing} {v}" if existing else v
            else:
                node.attributes[k] = v

    @staticmethod
    def _append_inline_node(nodes: list[Node], node: Node) -> None:
        if (
            nodes
            and isinstance(nodes[-1], Text)
            and isinstance(node, Text)
            and nodes[-1].attributes == node.attributes
        ):
            nodes[-1].value += node.value
            if nodes[-1].location and node.location:
                prev_loc = nodes[-1].location
                nodes[-1].location = SourceSpan(
                    prev_loc.start_line,
                    prev_loc.start_col,
                    node.location.end_line,
                    node.location.end_col,
                    prev_loc.file or node.location.file,
                )
        else:
            nodes.append(node)

    @v_args(meta=True)
    def text_content(self, meta: Any, children: list[Any]) -> list[Node]:
        if (
            len(children) == 1
            and isinstance(children[0], Token)
            and children[0].type in self._RAW_INLINE_TOKEN_TYPES
            and hasattr(self, "_parse_raw_inline_token")
        ):
            return cast(list[Node], self._parse_raw_inline_token(children[0]))

        nodes: list[Node] = []
        pending_attrs: dict[str, str] | None = None
        queue: deque[Any] = deque()
        for child in children:
            if isinstance(child, list) and not isinstance(child, Node):
                queue.extend(child)
            else:
                queue.append(child)

        while queue:
            child = queue.popleft()
            if isinstance(child, dict):
                pending_attrs = child
                continue

            node: Node
            if isinstance(child, Token):
                node = self._token_to_text_node(child)
            elif isinstance(child, Node):
                node = child
            else:
                continue

            if (
                isinstance(node, Ref)
                and getattr(node, "attributes", {}).get("role") == "bare"
            ):
                node = self._handle_bare_ref_escape_or_angles(node, nodes, queue)
            elif (
                isinstance(
                    node,
                    (
                        Ref,
                        ExtensionInline,
                        InlineImage,
                        Icon,
                        Kbd,
                        Button,
                        Menu,
                        Callout,
                        InlineStem,
                        InlinePassthrough,
                        IndexTerm,
                    ),
                )
                or getattr(node, "_source_text", None) is not None
            ):
                node = self._handle_macro_escape(node, nodes, queue)
            elif (
                isinstance(node, Span)
                and (
                    node.variant,
                    getattr(node, "form", "constrained") or "constrained",
                )
                in SPAN_DELIMITERS
            ):
                node = self._handle_span_escape(node, nodes, queue)

            if pending_attrs:
                self._apply_pending_attrs(node, pending_attrs)
                pending_attrs = None

            self._append_inline_node(nodes, node)

        if pending_attrs:
            attr_str = ",".join([f"{k}={v}" for k, v in pending_attrs.items()])
            nodes.append(Text(f"[{attr_str}]"))

        for node in nodes:
            if isinstance(node, Text):
                node.value = self._ESCAPED_AUTOLINK_RE.sub(r"\1", node.value)

        return nodes

    @v_args(meta=True)
    def bold_content(self, meta: Any, children: list[Any]) -> list[Node]:
        return cast(list[Node], self.text_content(meta, children))

    @v_args(meta=True)
    def italic_content(self, meta: Any, children: list[Any]) -> list[Node]:
        return cast(list[Node], self.text_content(meta, children))

    @v_args(meta=True)
    def marked_content(self, meta: Any, children: list[Any]) -> list[Node]:
        return cast(list[Node], self.text_content(meta, children))

    @v_args(meta=True)
    def unconstrained_marked_content(
        self, meta: Any, children: list[Any]
    ) -> list[Node]:
        return cast(list[Node], self.text_content(meta, children))

    @v_args(meta=True)
    def superscript_content(self, meta: Any, children: list[Any]) -> list[Node]:
        return cast(list[Node], self.text_content(meta, children))

    @v_args(meta=True)
    def subscript_content(self, meta: Any, children: list[Any]) -> list[Node]:
        return cast(list[Node], self.text_content(meta, children))

    @v_args(meta=True)
    def footnote_text_content(self, meta: Any, children: list[Any]) -> list[Node]:
        return cast(list[Node], self.text_content(meta, children))

    @v_args(meta=True)
    def bold(self, meta: Any, children: list[Any]) -> Span:
        content = [c for c in children if isinstance(c, list)]
        span = Span(
            variant="strong", form="constrained", inlines=content[0] if content else []
        )
        return cast(Span, self._set_location_from_children(span, children))

    @v_args(meta=True)
    def unconstrained_bold(self, meta: Any, children: list[Any]) -> Span:
        content = [c for c in children if isinstance(c, list)]
        span = Span(
            variant="strong",
            form="unconstrained",
            inlines=content[0] if content else [],
        )
        return cast(Span, self._set_location_from_children(span, children))

    @v_args(meta=True)
    def italic(self, meta: Any, children: list[Any]) -> Span:
        content = [c for c in children if isinstance(c, list)]
        span = Span(
            variant="emphasis",
            form="constrained",
            inlines=content[0] if content else [],
        )
        return cast(Span, self._set_location_from_children(span, children))

    @v_args(meta=True)
    def unconstrained_italic(self, meta: Any, children: list[Any]) -> Span:
        content = [c for c in children if isinstance(c, list)]
        span = Span(
            variant="emphasis",
            form="unconstrained",
            inlines=content[0] if content else [],
        )
        return cast(Span, self._set_location_from_children(span, children))

    def _unescape_monospace_nodes(self, nodes: list[Node]) -> list[Node]:
        extra_macros: tuple[str, ...] = getattr(self, "_extra_inline_macros", ())
        custom_re: re.Pattern[str] | None = None
        if extra_macros:
            custom_re = getattr(self, "_custom_monospace_escaped_macro_re", None)
            if custom_re is None:
                custom_names = [
                    cleaned
                    for m in extra_macros
                    if (cleaned := m.strip().lower())
                    and cleaned not in BUILTIN_INLINE_MACROS
                ]
                if custom_names:
                    alts = "|".join(re.escape(name) for name in custom_names)
                    custom_re = re.compile(rf"(\\+)(?=(?:{alts}):(?!:))")
                    self._custom_monospace_escaped_macro_re = custom_re
        for node in nodes:
            if isinstance(node, Text) and "\\" in node.value:
                node.value = self._MONOSPACE_ESCAPED_MACRO_RE.sub(
                    lambda m: m.group(1)[:-1], node.value
                )
                if custom_re is not None:
                    node.value = custom_re.sub(lambda m: m.group(1)[:-1], node.value)
        return nodes

    @v_args(meta=True)
    def monospace_content(self, meta: Any, children: list[Any]) -> list[Node]:
        return self._unescape_monospace_nodes(self.text_content(meta, children))

    @v_args(meta=True)
    def unconstrained_monospace_content(
        self, meta: Any, children: list[Any]
    ) -> list[Node]:
        return self._unescape_monospace_nodes(self.text_content(meta, children))

    @v_args(meta=True)
    def monospace(self, meta: Any, children: list[Any]) -> Span:
        content = [c for c in children if isinstance(c, list)]
        span = Span(
            variant="code",
            form="constrained",
            inlines=content[0] if content else [],
        )
        return cast(Span, self._set_location_from_children(span, children))

    @v_args(meta=True)
    def unconstrained_monospace(self, meta: Any, children: list[Any]) -> Span:
        span = Span(variant="code", form="unconstrained", inlines=children[0])
        return cast(Span, self._set_location_from_children(span, children))

    def raw_backtick(self, children: list[Any]) -> Text:
        return self._token_to_text_node(cast(Token, children[0]))

    @v_args(meta=True)
    def marked(self, meta: Any, children: list[Any]) -> Span:
        content = [c for c in children if isinstance(c, list)]
        span = Span(
            variant="mark",
            form="constrained",
            inlines=content[0] if content else [],
        )
        return cast(Span, self._set_location_from_children(span, children))

    @v_args(meta=True)
    def unconstrained_marked(self, meta: Any, children: list[Any]) -> Span:
        content = [c for c in children if isinstance(c, list)]
        span = Span(
            variant="mark",
            form="unconstrained",
            inlines=content[0] if content else [],
        )
        return cast(Span, self._set_location_from_children(span, children))

    @v_args(meta=True)
    def superscript(self, meta: Any, children: list[Any]) -> Span:
        content = [c for c in children if isinstance(c, list)]
        span = Span(variant="superscript", inlines=content[0] if content else [])
        return cast(Span, self._set_location_from_children(span, children))

    @v_args(meta=True)
    def subscript(self, meta: Any, children: list[Any]) -> Span:
        content = [c for c in children if isinstance(c, list)]
        span = Span(variant="subscript", inlines=content[0] if content else [])
        return cast(Span, self._set_location_from_children(span, children))

    @v_args(meta=True)
    def footnote(self, meta: Any, children: list[Any]) -> Ref:
        ref = Ref(variant="footnote", target="", inlines=children[0])
        fn_text = "".join(
            getattr(n, "value", "") for n in children[0] if hasattr(n, "value")
        )
        ref._source_text = f"footnote:[{fn_text}]"
        return cast(Ref, self._set_location_from_children(ref, children))

    @v_args(meta=True)
    def footnoteref(self, meta: Any, children: list[Any]) -> Ref:
        target = ""
        inlines = []
        for c in children:
            if isinstance(c, Token) and c.type in ("WORD", "FN_ID"):
                target = str(c.value)
            elif isinstance(c, list):
                inlines = c
        ref = Ref(variant="footnote", target=target, inlines=inlines)
        fn_text = "".join(
            getattr(n, "value", "") for n in inlines if hasattr(n, "value")
        )
        if fn_text:
            ref._source_text = f"footnoteref:[{target}, {fn_text}]"
        else:
            ref._source_text = f"footnoteref:[{target}]"
        return cast(Ref, self._set_location_from_children(ref, children))

    @v_args(meta=True)
    def double_quoted(self, meta: Any, children: list[Any]) -> Span:
        span = Span(variant="double", inlines=children[0] if children else [])
        return cast(Span, self._set_location_from_children(span, children))

    @v_args(meta=True)
    def single_quoted(self, meta: Any, children: list[Any]) -> Span:
        span = Span(variant="single", inlines=children[0] if children else [])
        return cast(Span, self._set_location_from_children(span, children))

    @v_args(meta=True)
    def inline_image(self, meta: Any, children: list[Any]) -> InlineImage:
        from lark import Token

        if isinstance(children[0], Token) and children[0].type == "IMAGE_PREFIX":
            children = children[1:]
        target = str(children[0].value)
        attrs = (
            children[1] if len(children) > 1 and isinstance(children[1], dict) else {}
        )
        alt = attrs.get("style", "")
        img = InlineImage(target=target, alt=alt)
        img.attributes.update(attrs)
        if "style" in img.attributes:
            img.attributes["alt"] = img.attributes.pop("style")
        raw_attr = getattr(attrs, "raw", alt)
        img._source_text = f"image:{target}[{raw_attr}]"
        return cast(InlineImage, self._set_location_from_children(img, children))

    @v_args(meta=True)
    def icon_inline(self, meta: Any, children: list[Any]) -> Icon:
        from lark import Token

        if isinstance(children[0], Token) and children[0].type == "ICON_PREFIX":
            children = children[1:]
        target = str(children[0].value)
        attrs = (
            children[1] if len(children) > 1 and isinstance(children[1], dict) else {}
        )
        icon = Icon(target=target)
        icon.attributes.update(attrs)
        raw_attr = getattr(attrs, "raw", "")
        icon._source_text = f"icon:{target}[{raw_attr}]"
        return cast(Icon, self._set_location_from_children(icon, children))

    @v_args(meta=True)
    def inline_extension(self, meta: Any, children: list[Any]) -> ExtensionInline:
        prefix_tok = children[0]
        kind = str(prefix_tok.value).rstrip(":").lower()
        rest = children[1:]
        target = ""
        attrs: dict[str, Any] = {}
        if rest and isinstance(rest[0], Token) and rest[0].type in ("TARGET", "URI"):
            target = str(rest[0].value)
            if len(rest) > 1 and isinstance(rest[1], dict):
                attrs = rest[1]
        elif rest and isinstance(rest[0], dict):
            attrs = rest[0]
        raw_attr = getattr(attrs, "raw", "")
        ext = ExtensionInline(kind=kind, target=target, attributes=dict(attrs))
        ext._source_text = f"{kind}:{target}[{raw_attr}]"
        return cast(ExtensionInline, self._set_location_from_children(ext, children))

    def _split_target_and_label(self, nodes: list[Node]) -> tuple[str, list[Node]]:
        """Split inline nodes on the first comma into `(target, label_nodes)`."""
        target_parts: list[str] = []
        label_nodes: list[Node] = []
        found_comma = False

        for n in nodes:
            if found_comma:
                if not label_nodes and isinstance(n, Text):
                    trimmed = n.value.lstrip()
                    if trimmed:
                        label_nodes.append(Text(trimmed))
                else:
                    label_nodes.append(n)
                continue

            val = getattr(n, "value", None)
            if isinstance(val, str) and "," in val:
                before, after = val.split(",", 1)
                target_parts.append(before)
                found_comma = True
                trimmed = after.lstrip()
                if trimmed:
                    label_nodes.append(Text(trimmed))
            elif val is not None:
                target_parts.append(str(val))

        target = "".join(target_parts).strip()
        if not found_comma:
            return target, nodes
        return target, label_nodes

    @v_args(meta=True)
    def inline_anchor(self, meta: Any, children: list[Any]) -> Ref:
        from lark import Token

        if isinstance(children[0], Token) and children[0].type == "ANCHOR_PREFIX":
            children = children[1:]
        if isinstance(children[0], Token) and children[0].type in ("TARGET", "URI"):
            target = children[0].value
            attrs = (
                children[1]
                if len(children) > 1 and isinstance(children[1], dict)
                else {}
            )
            raw_attr = getattr(attrs, "raw", None)
            label = raw_attr.strip() if raw_attr is not None else attrs.get("style", "")
            inlines: list[Node] = [Text(label)] if label else []
            ref = Ref(variant="anchor", target=target.strip(), inlines=inlines)
            ref._source_text = f"anchor:{target}[{raw_attr or ''}]"
        else:
            nodes = children[0]
            raw_target = "".join(
                [getattr(n, "value", "") for n in nodes if hasattr(n, "value")]
            )
            target, label_nodes = self._split_target_and_label(nodes)
            ref = Ref(variant="anchor", target=target, inlines=label_nodes)
            ref._source_text = f"[[{raw_target}]]"
        return cast(Ref, self._set_location_from_children(ref, children))

    @v_args(meta=True)
    def inline_xref(self, meta: Any, children: list[Any]) -> Ref:
        from lark import Token

        if isinstance(children[0], Token) and children[0].type == "XREF_PREFIX":
            children = children[1:]
        if isinstance(children[0], Token) and children[0].type in ("TARGET", "URI"):
            target = children[0].value
            attrs = (
                children[1]
                if len(children) > 1 and isinstance(children[1], dict)
                else {}
            )
            label = attrs.get("style", target)
            ref = Ref(variant="xref", target=target.strip(), inlines=[Text(label)])
            raw_attr = getattr(attrs, "raw", label if label != target else "")
            ref._source_text = f"xref:{target}[{raw_attr}]"
        else:
            nodes = children[0]
            raw_content = "".join(
                [getattr(n, "value", "") for n in nodes if hasattr(n, "value")]
            )
            target_str, label_nodes = self._split_target_and_label(nodes)
            ref = Ref(variant="xref", target=target_str, inlines=label_nodes)
            ref._source_text = f"<<{raw_content}>>"
        return cast(Ref, self._set_location_from_children(ref, children))

    @v_args(meta=True)
    def inline_link(self, meta: Any, children: list[Any]) -> Ref:
        # When the LINK_PREFIX branch matches, children[0] is the
        # LINK_PREFIX token ("link:") and children[1] is the URI/TARGET.
        # When the bare URI branch matches, children[0] is the URI directly.
        from lark import Token

        is_macro_prefix = False
        if (
            len(children) > 0
            and isinstance(children[0], Token)
            and children[0].type == "LINK_PREFIX"
        ):
            is_macro_prefix = True
            target = str(children[1].value)
            attrs = (
                children[2]
                if len(children) > 2 and isinstance(children[2], dict)
                else {}
            )
        else:
            target = str(children[0].value)
            attrs = (
                children[1]
                if len(children) > 1 and isinstance(children[1], dict)
                else {}
            )

        label = attrs.get("style", "")

        # Handle the caret '^' new-window hint
        window = None
        if label.endswith("^"):
            label = label[:-1]
            window = "_blank"

        inlines = []
        if label:
            from asciidoctrine.lark_parser import parse_inlines

            try:
                raw_inlines = parse_inlines(label)

                def _unwrap(nodes: list[Node]) -> list[Node]:
                    res: list[Node] = []
                    for n in nodes:
                        if isinstance(n, Ref):
                            res.extend(_unwrap(n.inlines))
                        else:
                            res.append(n)
                    return res

                inlines = _unwrap(raw_inlines)
            except Exception:
                inlines = [Text(label)]

        ref = Ref(variant="link", target=target.strip(), inlines=inlines)
        if window:
            ref.attributes["window"] = window

        raw_attr = getattr(attrs, "raw", label)
        if is_macro_prefix:
            ref._source_text = f"link:{target}[{raw_attr}]"
        else:
            ref._source_text = f"{target}[{raw_attr}]"

        return cast(Ref, self._set_location_from_children(ref, children))

    @v_args(meta=True)
    def bare_url_link(self, meta: Any, children: list[Any]) -> list[Node]:
        target = str(children[0].value)
        # Strip trailing punctuation (including '>' for angle-bracketed URLs)
        punc_chars = ".,;:!?)>]}"
        stripped_punc = ""
        while target and target[-1] in punc_chars:
            stripped_punc = target[-1] + stripped_punc
            target = target[:-1]

        ref = Ref(
            variant="link",
            target=target.strip(),
            inlines=[Text(target.strip())],
        )
        ref.attributes["role"] = "bare"

        nodes: list[Node] = [cast(Ref, self._set_location_from_children(ref, children))]
        if stripped_punc:
            punc_node = Text(stripped_punc)
            nodes.append(punc_node)
        return nodes

    @v_args(meta=True)
    def bare_email_link(self, meta: Any, children: list[Any]) -> Ref:
        email = str(children[0].value)
        ref = Ref(
            variant="link",
            target=f"mailto:{email}",
            inlines=[Text(email)],
        )
        ref.attributes["role"] = "bare"
        return cast(Ref, self._set_location_from_children(ref, children))

    @v_args(meta=True)
    def inline_bibref(self, meta: Any, children: list[Any]) -> Ref:
        nodes = children[0]
        target, label_nodes = self._split_target_and_label(nodes)
        ref = Ref(variant="bibref", target=target, inlines=label_nodes)
        return cast(Ref, self._set_location_from_children(ref, children))

    @v_args(meta=True)
    def inline_break(self, meta: Any, children: list[Any]) -> Break:
        return cast(Break, self._set_location_from_children(Break(), children))

    @v_args(meta=True)
    def inline_kbd(self, meta: Any, children: list[Any]) -> Kbd:
        content = str(children[0].value)
        keys = [k.strip() for k in content.split("+")]
        kbd = Kbd(keys)
        kbd._source_text = f"kbd:[{content}]"
        return cast(Kbd, self._set_location_from_children(kbd, children))

    @v_args(meta=True)
    def inline_button(self, meta: Any, children: list[Any]) -> Button:
        btn = Button(str(children[0].value))
        btn._source_text = f"btn:[{str(children[0].value)}]"
        return cast(Button, self._set_location_from_children(btn, children))

    @v_args(meta=True)
    def inline_menu(self, meta: Any, children: list[Any]) -> Menu:
        menu_name = str(children[0].value)
        items_str = str(children[1].value) if len(children) > 1 and children[1] else ""
        items = [i.strip() for i in items_str.split(">")] if items_str else []
        menu = Menu(menu_name, items)
        menu._source_text = f"menu:{menu_name}[{items_str}]"
        return cast(Menu, self._set_location_from_children(menu, children))

    @v_args(meta=True)
    def inline_callout(self, meta: Any, children: list[Any]) -> Callout:
        co = Callout(int(children[0].value))
        co._source_text = f"<{children[0].value}>"
        return cast(Callout, self._set_location_from_children(co, children))

    @v_args(meta=True)
    def inline_stem(self, meta: Any, children: list[Any]) -> InlineStem:
        variant = "asciimath"
        attrs = cast(dict[str, list[Node]], getattr(self, "attributes", {}))
        stem_attr = attrs.get("stem", [])
        if stem_attr and hasattr(stem_attr[0], "value"):
            variant = stem_attr[0].value

        content = str(children[0].value) if children and children[0] else ""
        stem = InlineStem(variant=variant, value=content)
        stem._source_text = f"stem:[{content}]"
        return cast(InlineStem, self._set_location_from_children(stem, children))

    @v_args(meta=True)
    def inline_asciimath(self, meta: Any, children: list[Any]) -> InlineStem:
        content = str(children[0].value) if children and children[0] else ""
        stem = InlineStem(variant="asciimath", value=content)
        stem._source_text = f"asciimath:[{content}]"
        return cast(InlineStem, self._set_location_from_children(stem, children))

    @v_args(meta=True)
    def inline_latexmath(self, meta: Any, children: list[Any]) -> InlineStem:
        content = str(children[0].value) if children and children[0] else ""
        stem = InlineStem(variant="latexmath", value=content)
        stem._source_text = f"latexmath:[{content}]"
        return cast(InlineStem, self._set_location_from_children(stem, children))

    @v_args(meta=True)
    def inline_pass_macro(self, meta: Any, children: list[Any]) -> InlinePassthrough:
        content = str(children[0].value) if children and children[0] else ""
        pass_node = InlinePassthrough(value=content)
        pass_node.form = "macro"
        pass_node._source_text = f"pass:[{content}]"
        return cast(
            InlinePassthrough, self._set_location_from_children(pass_node, children)
        )

    @v_args(meta=True)
    def inline_triple_plus(self, meta: Any, children: list[Any]) -> InlinePassthrough:
        content = str(children[0].value) if children and children[0] else ""
        pass_node = InlinePassthrough(value=content)
        pass_node.form = "triple_plus"
        return cast(
            InlinePassthrough, self._set_location_from_children(pass_node, children)
        )

    def _extract_plain_text(self, nodes: Sequence[Node]) -> str:
        """
        Recursively extracts concatenated text value from a sequence of inline AST nodes.

        *Parameters:*

        `nodes`:: Sequence of inline `Node` instances to extract text from.

        *Returns:*

        A string containing all concatenated text values across the nodes and their children.
        """
        parts: list[str] = []
        for n in nodes:
            if hasattr(n, "value") and n.value is not None:
                parts.append(str(n.value))
            for coll in n.get_child_collections().values():
                parts.append(self._extract_plain_text(coll))
        return "".join(parts)

    @staticmethod
    def _parse_csv_terms(raw_text: str) -> list[str]:
        if not raw_text.strip():
            return []
        try:
            row = next(csv.reader([raw_text], skipinitialspace=True))
            return [t.strip().strip('"').strip("'") for t in row if t.strip()]
        except Exception:
            return [
                t.strip().strip('"').strip("'")
                for t in raw_text.split(",")
                if t.strip()
            ]

    @v_args(meta=True)
    def inline_indexterm_macro(self, meta: Any, children: list[Any]) -> IndexTerm:
        content = ""
        if children and children[0] is not None:
            content = str(children[0].value)
        terms = self._parse_csv_terms(content)
        indexterm = IndexTerm(terms=terms, variant="macro")
        indexterm._source_text = f"indexterm:[{content}]"
        return cast(IndexTerm, self._set_location_from_children(indexterm, children))

    @v_args(meta=True)
    def inline_indexterm_flow_double(self, meta: Any, children: list[Any]) -> IndexTerm:
        nodes = children[0] if children else []
        text_val = self._extract_plain_text(nodes)
        terms = [text_val.strip()] if text_val.strip() else []
        indexterm = IndexTerm(terms=terms, variant="flow_double", inlines=nodes)
        return cast(IndexTerm, self._set_location_from_children(indexterm, children))

    @v_args(meta=True)
    def inline_indexterm_flow_triple(self, meta: Any, children: list[Any]) -> IndexTerm:
        nodes = children[0] if children else []
        text_val = self._extract_plain_text(nodes)
        terms = self._parse_csv_terms(text_val)
        indexterm = IndexTerm(terms=terms, variant="flow_triple", inlines=nodes)
        return cast(IndexTerm, self._set_location_from_children(indexterm, children))
