:py:mod:`asciidoctrine.lark_parser`
===================================

.. py:module:: asciidoctrine.lark_parser

.. autodoc2-docstring:: asciidoctrine.lark_parser
   :parser: sphinx_asciidoctrine.parser
   :allowtitles:

Module Contents
---------------

Classes
~~~~~~~

.. list-table::
   :class: autosummary longtable
   :align: left

   * - :py:obj:`AsciiDocTransformer <asciidoctrine.lark_parser.AsciiDocTransformer>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`ASTSyntaxAuditor <asciidoctrine.lark_parser.ASTSyntaxAuditor>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.ASTSyntaxAuditor
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`PermissiveSyntaxWarningAuditor <asciidoctrine.lark_parser.PermissiveSyntaxWarningAuditor>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.PermissiveSyntaxWarningAuditor
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`_EarleyState <asciidoctrine.lark_parser._EarleyState>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser._EarleyState
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`_FastItem <asciidoctrine.lark_parser._FastItem>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser._FastItem
          :parser: sphinx_asciidoctrine.parser
          :summary:

Functions
~~~~~~~~~

.. list-table::
   :class: autosummary longtable
   :align: left

   * - :py:obj:`_build_block_grammar <asciidoctrine.lark_parser._build_block_grammar>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser._build_block_grammar
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`_build_inline_grammar <asciidoctrine.lark_parser._build_inline_grammar>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser._build_inline_grammar
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`_shift_node_locations <asciidoctrine.lark_parser._shift_node_locations>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser._shift_node_locations
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`_check_unclosed_inline_footnote <asciidoctrine.lark_parser._check_unclosed_inline_footnote>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser._check_unclosed_inline_footnote
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`_format_expected_terminals <asciidoctrine.lark_parser._format_expected_terminals>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser._format_expected_terminals
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`is_continuation_paragraph <asciidoctrine.lark_parser.is_continuation_paragraph>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.is_continuation_paragraph
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`find_deepest_active_list_item <asciidoctrine.lark_parser.find_deepest_active_list_item>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.find_deepest_active_list_item
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`resolve_block_internals <asciidoctrine.lark_parser.resolve_block_internals>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.resolve_block_internals
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`split_continuation_paragraphs <asciidoctrine.lark_parser.split_continuation_paragraphs>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.split_continuation_paragraphs
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`resolve_list_continuations <asciidoctrine.lark_parser.resolve_list_continuations>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.resolve_list_continuations
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`validate_custom_scheme <asciidoctrine.lark_parser.validate_custom_scheme>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.validate_custom_scheme
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`build_uri_terminal <asciidoctrine.lark_parser.build_uri_terminal>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.build_uri_terminal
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
   * - :py:obj:`_get_cache_dir <asciidoctrine.lark_parser._get_cache_dir>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser._get_cache_dir
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`clear_parser_cache <asciidoctrine.lark_parser.clear_parser_cache>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.clear_parser_cache
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`_regex_first_chars <asciidoctrine.lark_parser._regex_first_chars>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser._regex_first_chars
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`_check_earley_capabilities <asciidoctrine.lark_parser._check_earley_capabilities>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser._check_earley_capabilities
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`_optimize_earley_parser <asciidoctrine.lark_parser._optimize_earley_parser>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser._optimize_earley_parser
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
   * - :py:obj:`parse_inlines <asciidoctrine.lark_parser.parse_inlines>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.parse_inlines
          :parser: sphinx_asciidoctrine.parser
          :summary:

Data
~~~~

.. list-table::
   :class: autosummary longtable
   :align: left

   * - :py:obj:`_INLINE_TRIGGER_RE <asciidoctrine.lark_parser._INLINE_TRIGGER_RE>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser._INLINE_TRIGGER_RE
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`_BLOCK_DROP_INLINE_TERMINALS <asciidoctrine.lark_parser._BLOCK_DROP_INLINE_TERMINALS>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser._BLOCK_DROP_INLINE_TERMINALS
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`_TERMINAL_NAMES <asciidoctrine.lark_parser._TERMINAL_NAMES>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser._TERMINAL_NAMES
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`Children <asciidoctrine.lark_parser.Children>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.Children
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`Transformed <asciidoctrine.lark_parser.Transformed>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.Transformed
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`DEFAULT_GRAMMAR <asciidoctrine.lark_parser.DEFAULT_GRAMMAR>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.DEFAULT_GRAMMAR
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`DEFAULT_AUTHORITY_SCHEMES <asciidoctrine.lark_parser.DEFAULT_AUTHORITY_SCHEMES>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.DEFAULT_AUTHORITY_SCHEMES
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`DEFAULT_OPAQUE_SCHEMES <asciidoctrine.lark_parser.DEFAULT_OPAQUE_SCHEMES>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.DEFAULT_OPAQUE_SCHEMES
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`RESERVED_SCHEMES_BLACKLIST <asciidoctrine.lark_parser.RESERVED_SCHEMES_BLACKLIST>`
     - .. autodoc2-docstring:: asciidoctrine.lark_parser.RESERVED_SCHEMES_BLACKLIST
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

.. py:data:: _INLINE_TRIGGER_RE
   :canonical: asciidoctrine.lark_parser._INLINE_TRIGGER_RE
   :value: 'compile(...)'

   .. autodoc2-docstring:: asciidoctrine.lark_parser._INLINE_TRIGGER_RE
      :parser: sphinx_asciidoctrine.parser

.. py:data:: _BLOCK_DROP_INLINE_TERMINALS
   :canonical: asciidoctrine.lark_parser._BLOCK_DROP_INLINE_TERMINALS
   :value: 'frozenset(...)'

   .. autodoc2-docstring:: asciidoctrine.lark_parser._BLOCK_DROP_INLINE_TERMINALS
      :parser: sphinx_asciidoctrine.parser

.. py:function:: _build_block_grammar(full_grammar: str) -> str
   :canonical: asciidoctrine.lark_parser._build_block_grammar

   .. autodoc2-docstring:: asciidoctrine.lark_parser._build_block_grammar
      :parser: sphinx_asciidoctrine.parser

.. py:function:: _build_inline_grammar(full_grammar: str) -> str
   :canonical: asciidoctrine.lark_parser._build_inline_grammar

   .. autodoc2-docstring:: asciidoctrine.lark_parser._build_inline_grammar
      :parser: sphinx_asciidoctrine.parser

.. py:function:: _shift_node_locations(node: asciidoctrine.nodes.Node, line_off: int, col_off: int) -> None
   :canonical: asciidoctrine.lark_parser._shift_node_locations

   .. autodoc2-docstring:: asciidoctrine.lark_parser._shift_node_locations
      :parser: sphinx_asciidoctrine.parser

.. py:function:: _check_unclosed_inline_footnote(processed_source: str, line_map: dict[int, tuple[str, int]], orig_exc: Exception) -> None
   :canonical: asciidoctrine.lark_parser._check_unclosed_inline_footnote

   .. autodoc2-docstring:: asciidoctrine.lark_parser._check_unclosed_inline_footnote
      :parser: sphinx_asciidoctrine.parser

.. py:exception:: AsciiDocSyntaxError(message: str, line: int | None = None, column: int | None = None, context: str | None = None, filepath: str | None = None)
   :canonical: asciidoctrine.lark_parser.AsciiDocSyntaxError

   Bases: :py:obj:`ValueError`

   .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocSyntaxError
      :parser: sphinx_asciidoctrine.parser

   .. rubric:: Initialization

   .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocSyntaxError.__init__
      :parser: sphinx_asciidoctrine.parser

   .. py:method:: __str__() -> str
      :canonical: asciidoctrine.lark_parser.AsciiDocSyntaxError.__str__

.. py:data:: _TERMINAL_NAMES
   :canonical: asciidoctrine.lark_parser._TERMINAL_NAMES
   :type: dict[str, str]
   :value: None

   .. autodoc2-docstring:: asciidoctrine.lark_parser._TERMINAL_NAMES
      :parser: sphinx_asciidoctrine.parser

.. py:function:: _format_expected_terminals(e: lark.exceptions.UnexpectedInput) -> str
   :canonical: asciidoctrine.lark_parser._format_expected_terminals

   .. autodoc2-docstring:: asciidoctrine.lark_parser._format_expected_terminals
      :parser: sphinx_asciidoctrine.parser

.. py:data:: Children
   :canonical: asciidoctrine.lark_parser.Children
   :value: None

   .. autodoc2-docstring:: asciidoctrine.lark_parser.Children
      :parser: sphinx_asciidoctrine.parser

.. py:data:: Transformed
   :canonical: asciidoctrine.lark_parser.Transformed
   :value: None

   .. autodoc2-docstring:: asciidoctrine.lark_parser.Transformed
      :parser: sphinx_asciidoctrine.parser

.. py:class:: AsciiDocTransformer(strict: bool = True, grammar_file: str | None = None, extra_authority_schemes: tuple[str, ...] = (), extra_opaque_schemes: tuple[str, ...] = (), *args: typing.Any, **kwargs: typing.Any)
   :canonical: asciidoctrine.lark_parser.AsciiDocTransformer

   Bases: :py:obj:`asciidoctrine.transformers.block_transformer.BlockTransformer`, :py:obj:`asciidoctrine.transformers.inline_transformer.InlineTransformer`, :py:obj:`lark.Transformer`\ [\ :py:obj:`lark.Token`\ , :py:obj:`asciidoctrine.lark_parser.Transformed`\ ]

   .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer
      :parser: sphinx_asciidoctrine.parser

   .. rubric:: Initialization

   .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.__init__
      :parser: sphinx_asciidoctrine.parser

   .. py:attribute:: AUTHOR_REGEX
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.AUTHOR_REGEX
      :value: 'compile(...)'

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.AUTHOR_REGEX
         :parser: sphinx_asciidoctrine.parser

   .. py:attribute:: REVISION_REGEX
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.REVISION_REGEX
      :value: 'compile(...)'

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.REVISION_REGEX
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: _parse_raw_inline_token(tok: lark.Token) -> list[asciidoctrine.nodes.Node]
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer._parse_raw_inline_token

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer._parse_raw_inline_token
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: document(meta: typing.Any, children: asciidoctrine.lark_parser.Children) -> asciidoctrine.nodes.Document
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.document

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.document
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: document_header_with_body(meta: typing.Any, children: asciidoctrine.lark_parser.Children) -> asciidoctrine.nodes.Document
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.document_header_with_body

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.document_header_with_body
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: body_only(meta: typing.Any, children: asciidoctrine.lark_parser.Children) -> asciidoctrine.nodes.Document
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.body_only

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.body_only
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: _finalize_document_blocks(blocks: list[typing.Any]) -> list[asciidoctrine.nodes.Node]
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer._finalize_document_blocks

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer._finalize_document_blocks
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: _nest_sections(blocks: list[asciidoctrine.nodes.Node]) -> list[asciidoctrine.nodes.Node]
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer._nest_sections

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer._nest_sections
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: document_header(meta: typing.Any, children: asciidoctrine.lark_parser.Children) -> asciidoctrine.nodes.Header
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.document_header

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.document_header
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: author_rev_line(meta: typing.Any, children: asciidoctrine.lark_parser.Children) -> list[asciidoctrine.nodes.Node]
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.author_rev_line

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.author_rev_line
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: AUTHOR_SPECIAL_CHARS(token: lark.Token) -> lark.Token
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.AUTHOR_SPECIAL_CHARS

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.AUTHOR_SPECIAL_CHARS
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: document_title(meta: typing.Any, children: asciidoctrine.lark_parser.Children) -> asciidoctrine.nodes.Title
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.document_title

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.document_title
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: blank_line(meta: typing.Any, children: asciidoctrine.lark_parser.Children) -> typing.Any
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.blank_line

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.blank_line
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: comment(meta: typing.Any, children: asciidoctrine.lark_parser.Children) -> typing.Any
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.comment

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.comment
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: attributed_block(meta: typing.Any, children: asciidoctrine.lark_parser.Children) -> asciidoctrine.nodes.BlockNode
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.attributed_block

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.attributed_block
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: block_title(meta: typing.Any, children: asciidoctrine.lark_parser.Children) -> asciidoctrine.nodes.Title
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.block_title

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.block_title
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: attributed_simple_block(meta: typing.Any, children: asciidoctrine.lark_parser.Children) -> asciidoctrine.nodes.BlockNode
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.attributed_simple_block

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.attributed_simple_block
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: section_title(meta: typing.Any, children: asciidoctrine.lark_parser.Children) -> tuple[int, asciidoctrine.nodes.Title]
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.section_title

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.section_title
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: attribute_list(meta: typing.Any, children: asciidoctrine.lark_parser.Children) -> dict[str, str]
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.attribute_list

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.attribute_list
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: ATTR_LIST_CONTENT(token: lark.Token) -> lark.Token
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.ATTR_LIST_CONTENT

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.ATTR_LIST_CONTENT
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: attribute_entry(meta: typing.Any, children: asciidoctrine.lark_parser.Children) -> asciidoctrine.nodes.AttributeEntry
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.attribute_entry

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.attribute_entry
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: block_macro(meta: typing.Any, children: asciidoctrine.lark_parser.Children) -> asciidoctrine.nodes.BlockNode
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.block_macro

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.block_macro
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: thematic_break(meta: typing.Any, children: asciidoctrine.lark_parser.Children) -> asciidoctrine.nodes.ThematicBreak
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.thematic_break

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.thematic_break
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: page_break(meta: typing.Any, children: asciidoctrine.lark_parser.Children) -> asciidoctrine.nodes.PageBreak
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.page_break

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.page_break
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: anchor(meta: typing.Any, children: asciidoctrine.lark_parser.Children) -> dict[str, str]
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.anchor

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.anchor
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: inline_attribute_list(meta: typing.Any, children: asciidoctrine.lark_parser.Children) -> dict[str, str]
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.inline_attribute_list

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.inline_attribute_list
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: WHITESPACE(token: lark.Token) -> typing.Any
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.WHITESPACE

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.WHITESPACE
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: _WS(token: lark.Token) -> typing.Any
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer._WS

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer._WS
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: SECTION_TITLE_LEAD(token: lark.Token) -> typing.Any
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer.SECTION_TITLE_LEAD

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer.SECTION_TITLE_LEAD
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: _NEWLINE(token: lark.Token) -> typing.Any
      :canonical: asciidoctrine.lark_parser.AsciiDocTransformer._NEWLINE

      .. autodoc2-docstring:: asciidoctrine.lark_parser.AsciiDocTransformer._NEWLINE
         :parser: sphinx_asciidoctrine.parser

.. py:data:: DEFAULT_GRAMMAR
   :canonical: asciidoctrine.lark_parser.DEFAULT_GRAMMAR
   :value: 'join(...)'

   .. autodoc2-docstring:: asciidoctrine.lark_parser.DEFAULT_GRAMMAR
      :parser: sphinx_asciidoctrine.parser

.. py:class:: ASTSyntaxAuditor(source_lines: list[str], line_map: dict[int, tuple[str, int]] | None = None)
   :canonical: asciidoctrine.lark_parser.ASTSyntaxAuditor

   Bases: :py:obj:`asciidoctrine.nodes.NodeVisitor`

   .. autodoc2-docstring:: asciidoctrine.lark_parser.ASTSyntaxAuditor
      :parser: sphinx_asciidoctrine.parser

   .. rubric:: Initialization

   .. autodoc2-docstring:: asciidoctrine.lark_parser.ASTSyntaxAuditor.__init__
      :parser: sphinx_asciidoctrine.parser

   .. py:method:: _get_origin(line_idx: int) -> tuple[str | None, int]
      :canonical: asciidoctrine.lark_parser.ASTSyntaxAuditor._get_origin

      .. autodoc2-docstring:: asciidoctrine.lark_parser.ASTSyntaxAuditor._get_origin
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: visit_descriptionlist(node: asciidoctrine.nodes.Node) -> None
      :canonical: asciidoctrine.lark_parser.ASTSyntaxAuditor.visit_descriptionlist

      .. autodoc2-docstring:: asciidoctrine.lark_parser.ASTSyntaxAuditor.visit_descriptionlist
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: visit_paragraph(node: asciidoctrine.nodes.Node) -> None
      :canonical: asciidoctrine.lark_parser.ASTSyntaxAuditor.visit_paragraph

      .. autodoc2-docstring:: asciidoctrine.lark_parser.ASTSyntaxAuditor.visit_paragraph
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: visit_cell(node: asciidoctrine.nodes.Node) -> None
      :canonical: asciidoctrine.lark_parser.ASTSyntaxAuditor.visit_cell

      .. autodoc2-docstring:: asciidoctrine.lark_parser.ASTSyntaxAuditor.visit_cell
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: generic_visit(node: asciidoctrine.nodes.Node, **kwargs: typing.Any) -> typing.Any
      :canonical: asciidoctrine.lark_parser.ASTSyntaxAuditor.generic_visit

      .. autodoc2-docstring:: asciidoctrine.lark_parser.ASTSyntaxAuditor.generic_visit
         :parser: sphinx_asciidoctrine.parser

.. py:class:: PermissiveSyntaxWarningAuditor(source_lines: list[str], line_map: dict[int, tuple[str, int]] | None = None)
   :canonical: asciidoctrine.lark_parser.PermissiveSyntaxWarningAuditor

   Bases: :py:obj:`asciidoctrine.nodes.NodeVisitor`

   .. autodoc2-docstring:: asciidoctrine.lark_parser.PermissiveSyntaxWarningAuditor
      :parser: sphinx_asciidoctrine.parser

   .. rubric:: Initialization

   .. autodoc2-docstring:: asciidoctrine.lark_parser.PermissiveSyntaxWarningAuditor.__init__
      :parser: sphinx_asciidoctrine.parser

   .. py:method:: visit_descriptionlist(node: asciidoctrine.nodes.Node) -> None
      :canonical: asciidoctrine.lark_parser.PermissiveSyntaxWarningAuditor.visit_descriptionlist

      .. autodoc2-docstring:: asciidoctrine.lark_parser.PermissiveSyntaxWarningAuditor.visit_descriptionlist
         :parser: sphinx_asciidoctrine.parser

.. py:function:: is_continuation_paragraph(node: asciidoctrine.nodes.Node) -> bool
   :canonical: asciidoctrine.lark_parser.is_continuation_paragraph

   .. autodoc2-docstring:: asciidoctrine.lark_parser.is_continuation_paragraph
      :parser: sphinx_asciidoctrine.parser

.. py:function:: find_deepest_active_list_item(node: asciidoctrine.nodes.Node) -> asciidoctrine.nodes.ListItem | asciidoctrine.nodes.DescriptionListItem | None
   :canonical: asciidoctrine.lark_parser.find_deepest_active_list_item

   .. autodoc2-docstring:: asciidoctrine.lark_parser.find_deepest_active_list_item
      :parser: sphinx_asciidoctrine.parser

.. py:function:: resolve_block_internals(block: asciidoctrine.nodes.Node) -> asciidoctrine.nodes.Node
   :canonical: asciidoctrine.lark_parser.resolve_block_internals

   .. autodoc2-docstring:: asciidoctrine.lark_parser.resolve_block_internals
      :parser: sphinx_asciidoctrine.parser

.. py:function:: split_continuation_paragraphs(blocks: list[asciidoctrine.nodes.Node]) -> list[asciidoctrine.nodes.Node]
   :canonical: asciidoctrine.lark_parser.split_continuation_paragraphs

   .. autodoc2-docstring:: asciidoctrine.lark_parser.split_continuation_paragraphs
      :parser: sphinx_asciidoctrine.parser

.. py:function:: resolve_list_continuations(blocks: list[asciidoctrine.nodes.Node]) -> list[asciidoctrine.nodes.Node]
   :canonical: asciidoctrine.lark_parser.resolve_list_continuations

   .. autodoc2-docstring:: asciidoctrine.lark_parser.resolve_list_continuations
      :parser: sphinx_asciidoctrine.parser

.. py:data:: DEFAULT_AUTHORITY_SCHEMES
   :canonical: asciidoctrine.lark_parser.DEFAULT_AUTHORITY_SCHEMES
   :value: ('https?', 'ftps?', 'file', 'ircs?', 'wss?', 'git', 'ssh')

   .. autodoc2-docstring:: asciidoctrine.lark_parser.DEFAULT_AUTHORITY_SCHEMES
      :parser: sphinx_asciidoctrine.parser

.. py:data:: DEFAULT_OPAQUE_SCHEMES
   :canonical: asciidoctrine.lark_parser.DEFAULT_OPAQUE_SCHEMES
   :value: ('mailto', 'data', 'tel', 'sms')

   .. autodoc2-docstring:: asciidoctrine.lark_parser.DEFAULT_OPAQUE_SCHEMES
      :parser: sphinx_asciidoctrine.parser

.. py:data:: RESERVED_SCHEMES_BLACKLIST
   :canonical: asciidoctrine.lark_parser.RESERVED_SCHEMES_BLACKLIST
   :value: None

   .. autodoc2-docstring:: asciidoctrine.lark_parser.RESERVED_SCHEMES_BLACKLIST
      :parser: sphinx_asciidoctrine.parser

.. py:function:: validate_custom_scheme(scheme: str) -> str
   :canonical: asciidoctrine.lark_parser.validate_custom_scheme

   .. autodoc2-docstring:: asciidoctrine.lark_parser.validate_custom_scheme
      :parser: sphinx_asciidoctrine.parser

.. py:function:: build_uri_terminal(extra_authority_schemes: list[str] | None = None, extra_opaque_schemes: list[str] | None = None) -> str
   :canonical: asciidoctrine.lark_parser.build_uri_terminal

   .. autodoc2-docstring:: asciidoctrine.lark_parser.build_uri_terminal
      :parser: sphinx_asciidoctrine.parser

.. py:function:: _parse_to_ast_impl(source: str, grammar_file: str = DEFAULT_GRAMMAR, base_dir: str | None = None, safe_mode: int = 0, preprocess_directives: bool = True, strict: bool = True, extra_authority_schemes: list[str] | None = None, extra_opaque_schemes: list[str] | None = None, loader: asciidoctrine.loader.FileProvider | None = None) -> asciidoctrine.nodes.Document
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

.. py:function:: parse_to_ast(source: str, grammar_file: str = DEFAULT_GRAMMAR, base_dir: str | None = None, safe_mode: int = 0, preprocess_directives: bool = True, strict: bool = True, extra_authority_schemes: list[str] | None = None, extra_opaque_schemes: list[str] | None = None, loader: asciidoctrine.loader.FileProvider | None = None, use_cache: bool = False) -> asciidoctrine.nodes.Document
   :canonical: asciidoctrine.lark_parser.parse_to_ast

   .. autodoc2-docstring:: asciidoctrine.lark_parser.parse_to_ast
      :parser: sphinx_asciidoctrine.parser

.. py:function:: _get_cache_dir() -> pathlib.Path
   :canonical: asciidoctrine.lark_parser._get_cache_dir

   .. autodoc2-docstring:: asciidoctrine.lark_parser._get_cache_dir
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

.. py:function:: clear_parser_cache() -> None
   :canonical: asciidoctrine.lark_parser.clear_parser_cache

   .. autodoc2-docstring:: asciidoctrine.lark_parser.clear_parser_cache
      :parser: sphinx_asciidoctrine.parser

.. py:class:: _EarleyState(sid: int, rule: typing.Any, ptr: int, terminals: typing.Any, non_terminals: typing.Any, sym_to_id: dict[typing.Any, int], next_sym_id: list[int])
   :canonical: asciidoctrine.lark_parser._EarleyState

   .. autodoc2-docstring:: asciidoctrine.lark_parser._EarleyState
      :parser: sphinx_asciidoctrine.parser

   .. rubric:: Initialization

   .. autodoc2-docstring:: asciidoctrine.lark_parser._EarleyState.__init__
      :parser: sphinx_asciidoctrine.parser

   .. py:attribute:: __slots__
      :canonical: asciidoctrine.lark_parser._EarleyState.__slots__
      :value: ('sid_shifted', 'rule', 'ptr', 'is_complete', 's', 's_sid', 'expect', 'expect_sid', 'origin', 'origi...

      .. autodoc2-docstring:: asciidoctrine.lark_parser._EarleyState.__slots__
         :parser: sphinx_asciidoctrine.parser

.. py:class:: _FastItem(rule, ptr, start)
   :canonical: asciidoctrine.lark_parser._FastItem

   Bases: :py:obj:`lark.parsers.earley_common.Item`

   .. autodoc2-docstring:: asciidoctrine.lark_parser._FastItem
      :parser: sphinx_asciidoctrine.parser

   .. rubric:: Initialization

   .. autodoc2-docstring:: asciidoctrine.lark_parser._FastItem.__init__
      :parser: sphinx_asciidoctrine.parser

   .. py:attribute:: __slots__
      :canonical: asciidoctrine.lark_parser._FastItem.__slots__
      :value: ('_state', '_key')

      .. autodoc2-docstring:: asciidoctrine.lark_parser._FastItem.__slots__
         :parser: sphinx_asciidoctrine.parser

   .. py:attribute:: _state
      :canonical: asciidoctrine.lark_parser._FastItem._state
      :type: asciidoctrine.lark_parser._EarleyState
      :value: None

      .. autodoc2-docstring:: asciidoctrine.lark_parser._FastItem._state
         :parser: sphinx_asciidoctrine.parser

   .. py:attribute:: _key
      :canonical: asciidoctrine.lark_parser._FastItem._key
      :type: int
      :value: None

      .. autodoc2-docstring:: asciidoctrine.lark_parser._FastItem._key
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: advance() -> asciidoctrine.lark_parser._FastItem
      :canonical: asciidoctrine.lark_parser._FastItem.advance

      .. autodoc2-docstring:: asciidoctrine.lark_parser._FastItem.advance
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: __eq__(other: object) -> bool
      :canonical: asciidoctrine.lark_parser._FastItem.__eq__

   .. py:method:: __hash__() -> int
      :canonical: asciidoctrine.lark_parser._FastItem.__hash__

.. py:function:: _regex_first_chars(pattern: str, flags: int = 0) -> frozenset[str] | None
   :canonical: asciidoctrine.lark_parser._regex_first_chars

   .. autodoc2-docstring:: asciidoctrine.lark_parser._regex_first_chars
      :parser: sphinx_asciidoctrine.parser

.. py:function:: _check_earley_capabilities(parser_impl: typing.Any) -> str | None
   :canonical: asciidoctrine.lark_parser._check_earley_capabilities

   .. autodoc2-docstring:: asciidoctrine.lark_parser._check_earley_capabilities
      :parser: sphinx_asciidoctrine.parser

.. py:function:: _optimize_earley_parser(lark_parser: lark.Lark) -> None
   :canonical: asciidoctrine.lark_parser._optimize_earley_parser

   .. autodoc2-docstring:: asciidoctrine.lark_parser._optimize_earley_parser
      :parser: sphinx_asciidoctrine.parser

.. py:function:: get_document_parser(grammar_file: str = DEFAULT_GRAMMAR, extra_authority_schemes: tuple[str, ...] | None = None, extra_opaque_schemes: tuple[str, ...] | None = None) -> lark.Lark
   :canonical: asciidoctrine.lark_parser.get_document_parser

   .. autodoc2-docstring:: asciidoctrine.lark_parser.get_document_parser
      :parser: sphinx_asciidoctrine.parser

.. py:function:: get_inline_parser(grammar_file: str = DEFAULT_GRAMMAR, extra_authority_schemes: tuple[str, ...] | None = None, extra_opaque_schemes: tuple[str, ...] | None = None) -> lark.Lark
   :canonical: asciidoctrine.lark_parser.get_inline_parser

   .. autodoc2-docstring:: asciidoctrine.lark_parser.get_inline_parser
      :parser: sphinx_asciidoctrine.parser

.. py:function:: parse_inlines(source: str, grammar_file: str = DEFAULT_GRAMMAR) -> list[asciidoctrine.nodes.Node]
   :canonical: asciidoctrine.lark_parser.parse_inlines

   .. autodoc2-docstring:: asciidoctrine.lark_parser.parse_inlines
      :parser: sphinx_asciidoctrine.parser
