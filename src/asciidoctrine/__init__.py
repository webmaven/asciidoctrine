"""
AsciiDoctrine: High-performance, pure-Python AsciiDoc parser and semantic processor based on Lark.

AsciiDoctrine provides a structured, type-safe representation of AsciiDoc documents.
Core features include:

* `parse_to_ast()`: Parse raw AsciiDoc source code into a syntax-level AST.
* `parse_to_asg()`: Parse raw AsciiDoc source code directly into a resolved ASG dictionary.
* `parse_inlines()`: Parse raw inline AsciiDoc source code into a syntax-level AST.
* `FileProvider`, `FsLoader`, `MemoryLoader`: Abstract and virtual filesystem loaders for hermetic parsing.
* `ASGResolver`: Resolve AST trees into spec-compliant Abstract Semantic Graphs (ASG).
* `resolve_to_ast()`: Resolve semantic elements and attributes in-place on an AST Document.
* `WorkspaceCatalog`: Index symbols and target anchors across multi-document workspaces.
* `WorkspaceBuilder`: Orchestrate multi-pass directory or in-memory parsing and cross-reference resolution.
* `clear_parser_cache()`: Clear compiled Lark parser instances.
* `serialize_to_asciidoc()`: Losslessly serialize AST nodes back to AsciiDoc text.
"""

from .asg_serializer import serialize_to_asg
from .columns import ColumnSpec, parse_cols
from .docinfo import resolve_docinfo
from .errors import AsciiDocSyntaxError
from .footnotes import FootnoteEntry, FootnoteRegistry
from .header import DocumentHeaderInfo, parse_header
from .lark_parser import (
    clear_parser_cache,
    get_document_parser,
    get_inline_parser,
    parse_inlines,
    parse_to_asg,
    parse_to_ast,
)
from .loader import FileProvider, FsLoader, MemoryLoader
from .nodes import (
    BlockNode,
    Document,
    ExtensionBlock,
    InlineImage,
    InlineNode,
    Node,
    NodeTransformer,
    NodeVisitor,
    SourceSpan,
)
from .resolver import (
    ASGResolver,
    MacroHandler,
    resolve_to_ast,
)
from .serializer import serialize_to_asciidoc
from .workspace import WorkspaceBuilder, WorkspaceCatalog

__version__ = "0.3.0a1"


__all__ = [
    "__version__",
    "parse_to_ast",
    "parse_to_asg",
    "parse_inlines",
    "get_document_parser",
    "get_inline_parser",
    "clear_parser_cache",
    "AsciiDocSyntaxError",
    "serialize_to_asciidoc",
    "serialize_to_asg",
    "FileProvider",
    "FsLoader",
    "MemoryLoader",
    "Node",
    "BlockNode",
    "InlineNode",
    "Document",
    "DocumentHeaderInfo",
    "ExtensionBlock",
    "InlineImage",
    "SourceSpan",
    "ColumnSpec",
    "FootnoteEntry",
    "NodeVisitor",
    "NodeTransformer",
    "ASGResolver",
    "MacroHandler",
    "resolve_to_ast",
    "resolve_docinfo",
    "FootnoteRegistry",
    "parse_cols",
    "parse_header",
    "WorkspaceCatalog",
    "WorkspaceBuilder",
]
