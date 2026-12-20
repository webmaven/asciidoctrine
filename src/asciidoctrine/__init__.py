"""
AsciiDoctrine: High-performance, pure-Python AsciiDoc parser and semantic processor based on Lark.

AsciiDoctrine provides a structured, type-safe representation of AsciiDoc documents.
Core features include:

* `parse()` / `parse_file()`: Parse and semantically resolve AsciiDoc into a `Document`.
* `parse_ast()` / `parse_ast_file()`: Parse raw AsciiDoc into an unresolved syntax-level `Document`.
* `parse_inlines()`: Parse raw inline AsciiDoc source code into a list of inline `Node`s.
* `FileProvider`, `FsLoader`, `MemoryLoader`: Abstract and virtual filesystem loaders for hermetic parsing.
* `SemanticResolver` / `resolve()`: Resolve AST trees into semantic `Document` trees.
* `WorkspaceCatalog`: Index symbols and target anchors across multi-document workspaces.
* `WorkspaceBuilder`: Orchestrate multi-pass directory or in-memory parsing and cross-reference resolution.
* `clear_caches()`: Clear compiled parser caches.
* `serialize_to_asciidoc()` / `serialize_to_asg()`: Serialize `Node` trees to AsciiDoc text or ASG JSON dicts.
* `from asciidoctrine import nodes`: Canonical namespace for all typed AST node classes.
"""

from .asg_serializer import serialize_to_asg
from .columns import ColumnSpec, parse_cols
from .errors import (
    AsciiDocConfinementError,
    AsciiDocDiagnostic,
    AsciiDocError,
    AsciiDocSyntaxError,
    CircularIncludeError,
    PreprocessorError,
    PreprocessorWarning,
)
from .footnotes import FootnoteEntry
from .header import DocumentHeaderInfo, parse_header
from .lark_parser import (
    clear_caches,
    might_contain_listings,
    parse_ast,
    parse_ast_file,
    parse_inlines,
)
from .loader import FileProvider, FsLoader, MemoryLoader
from .nodes import (
    BlockNode,
    Document,
    ExtensionBlock,
    Icon,
    InlineImage,
    InlineNode,
    Node,
    NodeTransformer,
    NodeVisitor,
    SourceSpan,
    TableSections,
)
from .pipeline import parse, parse_file
from .preprocessor import IncludeScanResult, scan_includes
from .resolver import (
    MacroHandler,
    SemanticResolver,
    resolve,
)
from .serializer import serialize_to_asciidoc
from .workspace import WorkspaceBuilder, WorkspaceCatalog

__version__ = "0.3.0a1"


__all__ = [
    "__version__",
    "parse",
    "parse_ast",
    "parse_file",
    "parse_ast_file",
    "parse_inlines",
    "might_contain_listings",
    "scan_includes",
    "IncludeScanResult",
    "clear_caches",
    "AsciiDocError",
    "AsciiDocSyntaxError",
    "AsciiDocConfinementError",
    "AsciiDocDiagnostic",
    "PreprocessorError",
    "CircularIncludeError",
    "PreprocessorWarning",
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
    "Icon",
    "SourceSpan",
    "ColumnSpec",
    "parse_cols",
    "FootnoteEntry",
    "TableSections",
    "NodeVisitor",
    "NodeTransformer",
    "SemanticResolver",
    "MacroHandler",
    "resolve",
    "parse_header",
    "WorkspaceCatalog",
    "WorkspaceBuilder",
]
