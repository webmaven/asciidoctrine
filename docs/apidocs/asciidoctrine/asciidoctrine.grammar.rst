:py:mod:`asciidoctrine.grammar`
===============================

.. py:module:: asciidoctrine.grammar

.. autodoc2-docstring:: asciidoctrine.grammar
   :parser: sphinx_asciidoctrine.parser
   :allowtitles:

Module Contents
---------------

Functions
~~~~~~~~~

.. list-table::
   :class: autosummary longtable
   :align: left

   * - :py:obj:`_build_block_grammar <asciidoctrine.grammar._build_block_grammar>`
     - .. autodoc2-docstring:: asciidoctrine.grammar._build_block_grammar
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`_build_inline_grammar <asciidoctrine.grammar._build_inline_grammar>`
     - .. autodoc2-docstring:: asciidoctrine.grammar._build_inline_grammar
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`validate_custom_scheme <asciidoctrine.grammar.validate_custom_scheme>`
     - .. autodoc2-docstring:: asciidoctrine.grammar.validate_custom_scheme
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`build_uri_terminal <asciidoctrine.grammar.build_uri_terminal>`
     - .. autodoc2-docstring:: asciidoctrine.grammar.build_uri_terminal
          :parser: sphinx_asciidoctrine.parser
          :summary:

Data
~~~~

.. list-table::
   :class: autosummary longtable
   :align: left

   * - :py:obj:`DEFAULT_GRAMMAR <asciidoctrine.grammar.DEFAULT_GRAMMAR>`
     - .. autodoc2-docstring:: asciidoctrine.grammar.DEFAULT_GRAMMAR
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`_BLOCK_DROP_INLINE_TERMINALS <asciidoctrine.grammar._BLOCK_DROP_INLINE_TERMINALS>`
     - .. autodoc2-docstring:: asciidoctrine.grammar._BLOCK_DROP_INLINE_TERMINALS
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`DEFAULT_AUTHORITY_SCHEMES <asciidoctrine.grammar.DEFAULT_AUTHORITY_SCHEMES>`
     - .. autodoc2-docstring:: asciidoctrine.grammar.DEFAULT_AUTHORITY_SCHEMES
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`DEFAULT_OPAQUE_SCHEMES <asciidoctrine.grammar.DEFAULT_OPAQUE_SCHEMES>`
     - .. autodoc2-docstring:: asciidoctrine.grammar.DEFAULT_OPAQUE_SCHEMES
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`RESERVED_SCHEMES_BLACKLIST <asciidoctrine.grammar.RESERVED_SCHEMES_BLACKLIST>`
     - .. autodoc2-docstring:: asciidoctrine.grammar.RESERVED_SCHEMES_BLACKLIST
          :parser: sphinx_asciidoctrine.parser
          :summary:

API
~~~

.. py:data:: DEFAULT_GRAMMAR
   :canonical: asciidoctrine.grammar.DEFAULT_GRAMMAR
   :value: 'join(...)'

   .. autodoc2-docstring:: asciidoctrine.grammar.DEFAULT_GRAMMAR
      :parser: sphinx_asciidoctrine.parser

.. py:data:: _BLOCK_DROP_INLINE_TERMINALS
   :canonical: asciidoctrine.grammar._BLOCK_DROP_INLINE_TERMINALS
   :value: 'frozenset(...)'

   .. autodoc2-docstring:: asciidoctrine.grammar._BLOCK_DROP_INLINE_TERMINALS
      :parser: sphinx_asciidoctrine.parser

.. py:function:: _build_block_grammar(full_grammar: str) -> str
   :canonical: asciidoctrine.grammar._build_block_grammar

   .. autodoc2-docstring:: asciidoctrine.grammar._build_block_grammar
      :parser: sphinx_asciidoctrine.parser

.. py:function:: _build_inline_grammar(full_grammar: str) -> str
   :canonical: asciidoctrine.grammar._build_inline_grammar

   .. autodoc2-docstring:: asciidoctrine.grammar._build_inline_grammar
      :parser: sphinx_asciidoctrine.parser

.. py:data:: DEFAULT_AUTHORITY_SCHEMES
   :canonical: asciidoctrine.grammar.DEFAULT_AUTHORITY_SCHEMES
   :value: ('https?', 'ftps?', 'file', 'ircs?', 'wss?', 'git', 'ssh')

   .. autodoc2-docstring:: asciidoctrine.grammar.DEFAULT_AUTHORITY_SCHEMES
      :parser: sphinx_asciidoctrine.parser

.. py:data:: DEFAULT_OPAQUE_SCHEMES
   :canonical: asciidoctrine.grammar.DEFAULT_OPAQUE_SCHEMES
   :value: ('mailto', 'data', 'tel', 'sms')

   .. autodoc2-docstring:: asciidoctrine.grammar.DEFAULT_OPAQUE_SCHEMES
      :parser: sphinx_asciidoctrine.parser

.. py:data:: RESERVED_SCHEMES_BLACKLIST
   :canonical: asciidoctrine.grammar.RESERVED_SCHEMES_BLACKLIST
   :value: None

   .. autodoc2-docstring:: asciidoctrine.grammar.RESERVED_SCHEMES_BLACKLIST
      :parser: sphinx_asciidoctrine.parser

.. py:function:: validate_custom_scheme(scheme: str) -> str
   :canonical: asciidoctrine.grammar.validate_custom_scheme

   .. autodoc2-docstring:: asciidoctrine.grammar.validate_custom_scheme
      :parser: sphinx_asciidoctrine.parser

.. py:function:: build_uri_terminal(extra_authority_schemes: list[str] | None = None, extra_opaque_schemes: list[str] | None = None) -> str
   :canonical: asciidoctrine.grammar.build_uri_terminal

   .. autodoc2-docstring:: asciidoctrine.grammar.build_uri_terminal
      :parser: sphinx_asciidoctrine.parser
