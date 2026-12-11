:py:mod:`asciidoctrine.lark_parser`
===================================

.. py:module:: asciidoctrine.lark_parser

.. autodoc2-docstring:: asciidoctrine.lark_parser
   :parser: sphinx_asciidoctrine.parser
   :allowtitles:

Module Contents
---------------

Functions
~~~~~~~~~

.. list-table::
   :class: autosummary longtable
   :align: left

   * - :py:obj:`_get_cache_dir <asciidoctrine.lark_parser._get_cache_dir>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser._get_cache_dir
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`clear_parser_cache <asciidoctrine.lark_parser.clear_parser_cache>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.clear_parser_cache
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`get_document_parser <asciidoctrine.lark_parser.get_document_parser>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.get_document_parser
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`get_inline_parser <asciidoctrine.lark_parser.get_inline_parser>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.get_inline_parser
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`_parse_to_ast_impl <asciidoctrine.lark_parser._parse_to_ast_impl>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser._parse_to_ast_impl
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`_cached_parse_to_ast <asciidoctrine.lark_parser._cached_parse_to_ast>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser._cached_parse_to_ast
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`clear_ast_cache <asciidoctrine.lark_parser.clear_ast_cache>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.clear_ast_cache
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`parse_to_ast <asciidoctrine.lark_parser.parse_to_ast>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.parse_to_ast
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`parse_inlines <asciidoctrine.lark_parser.parse_inlines>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.parse_inlines
          :parser: sphinx_asciidoctrine.parser
          :summary:

Data
~~~~

.. list-table::
   :class: autosummary longtable
   :align: left

   * - :py:obj:`__all__ <asciidoctrine.lark_parser.__all__>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.__all__
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`_PARSER_LOCK <asciidoctrine.lark_parser._PARSER_LOCK>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser._PARSER_LOCK
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`_DOCUMENT_PARSERS <asciidoctrine.lark_parser._DOCUMENT_PARSERS>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser._DOCUMENT_PARSERS
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`_INLINE_PARSERS <asciidoctrine.lark_parser._INLINE_PARSERS>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser._INLINE_PARSERS
          :parser: sphinx_asciidoctrine.parser
          :summary:

API
~~~

.. py:data:: __all__
   :canonical: asciidoctrine.lark_parser.__all__
   :value: ['clear_ast_cache', 'clear_parser_cache', 'get_document_parser', 'get_inline_parser', 'parse_inlines...

   .. autodoc2-docstring:: asciidoctrine.lark_parser.__all__
      :parser: sphinx_asciidoctrine.parser

.. py:data:: _PARSER_LOCK
   :canonical: asciidoctrine.lark_parser._PARSER_LOCK
   :value: 'RLock(...)'

   .. autodoc2-docstring:: asciidoctrine.lark_parser._PARSER_LOCK
      :parser: sphinx_asciidoctrine.parser

.. py:data:: _DOCUMENT_PARSERS
   :canonical: asciidoctrine.lark_parser._DOCUMENT_PARSERS
   :type: dict[tuple[str, float, tuple[str, ...], tuple[str, ...]], lark.Lark]
   :value: None

   .. autodoc2-docstring:: asciidoctrine.lark_parser._DOCUMENT_PARSERS
      :parser: sphinx_asciidoctrine.parser

.. py:data:: _INLINE_PARSERS
   :canonical: asciidoctrine.lark_parser._INLINE_PARSERS
   :type: dict[tuple[str, float, tuple[str, ...], tuple[str, ...]], lark.Lark]
   :value: None

   .. autodoc2-docstring:: asciidoctrine.lark_parser._INLINE_PARSERS
      :parser: sphinx_asciidoctrine.parser

.. py:function:: _get_cache_dir() -> pathlib.Path
   :canonical: asciidoctrine.lark_parser._get_cache_dir

   .. autodoc2-docstring:: asciidoctrine.lark_parser._get_cache_dir
      :parser: sphinx_asciidoctrine.parser

.. py:function:: clear_parser_cache() -> None
   :canonical: asciidoctrine.lark_parser.clear_parser_cache

   .. autodoc2-docstring:: asciidoctrine.lark_parser.clear_parser_cache
      :parser: sphinx_asciidoctrine.parser

.. py:function:: get_document_parser(grammar_file: str = grammar.DEFAULT_GRAMMAR, extra_authority_schemes: tuple[str, ...] | None = None, extra_opaque_schemes: tuple[str, ...] | None = None) -> lark.Lark
   :canonical: asciidoctrine.lark_parser.get_document_parser

   .. autodoc2-docstring:: asciidoctrine.lark_parser.get_document_parser
      :parser: sphinx_asciidoctrine.parser

.. py:function:: get_inline_parser(grammar_file: str = grammar.DEFAULT_GRAMMAR, extra_authority_schemes: tuple[str, ...] | None = None, extra_opaque_schemes: tuple[str, ...] | None = None) -> lark.Lark
   :canonical: asciidoctrine.lark_parser.get_inline_parser

   .. autodoc2-docstring:: asciidoctrine.lark_parser.get_inline_parser
      :parser: sphinx_asciidoctrine.parser

.. py:function:: _parse_to_ast_impl(source: str, grammar_file: str = grammar.DEFAULT_GRAMMAR, base_dir: str | None = None, safe_mode: int | bool = 0, preprocess_directives: bool = True, strict: bool = True, extra_authority_schemes: list[str] | None = None, extra_opaque_schemes: list[str] | None = None, loader: asciidoctrine.loader.FileProvider | None = None) -> asciidoctrine.nodes.Document
   :canonical: asciidoctrine.lark_parser._parse_to_ast_impl

   .. autodoc2-docstring:: asciidoctrine.lark_parser._parse_to_ast_impl
      :parser: sphinx_asciidoctrine.parser

.. py:function:: _cached_parse_to_ast(source: str, authority_schemes: tuple[str, ...], opaque_schemes: tuple[str, ...]) -> asciidoctrine.nodes.Document
   :canonical: asciidoctrine.lark_parser._cached_parse_to_ast

   .. autodoc2-docstring:: asciidoctrine.lark_parser._cached_parse_to_ast
      :parser: sphinx_asciidoctrine.parser

.. py:function:: clear_ast_cache() -> None
   :canonical: asciidoctrine.lark_parser.clear_ast_cache

   .. autodoc2-docstring:: asciidoctrine.lark_parser.clear_ast_cache
      :parser: sphinx_asciidoctrine.parser

.. py:function:: parse_to_ast(source: str, grammar_file: str = grammar.DEFAULT_GRAMMAR, base_dir: str | None = None, safe_mode: int | bool = 0, preprocess_directives: bool = True, strict: bool = True, extra_authority_schemes: list[str] | None = None, extra_opaque_schemes: list[str] | None = None, loader: asciidoctrine.loader.FileProvider | None = None, use_cache: bool = False) -> asciidoctrine.nodes.Document
   :canonical: asciidoctrine.lark_parser.parse_to_ast

   .. autodoc2-docstring:: asciidoctrine.lark_parser.parse_to_ast
      :parser: sphinx_asciidoctrine.parser

.. py:function:: parse_inlines(source: str, grammar_file: str = grammar.DEFAULT_GRAMMAR) -> list[asciidoctrine.nodes.Node]
   :canonical: asciidoctrine.lark_parser.parse_inlines

   .. autodoc2-docstring:: asciidoctrine.lark_parser.parse_inlines
      :parser: sphinx_asciidoctrine.parser
