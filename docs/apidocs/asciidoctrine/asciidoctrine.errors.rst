:py:mod:`asciidoctrine.errors`
==============================

.. py:module:: asciidoctrine.errors

.. autodoc2-docstring:: asciidoctrine.errors
   :parser: sphinx_asciidoctrine.parser
   :allowtitles:

Module Contents
---------------

Functions
~~~~~~~~~

.. list-table::
   :class: autosummary longtable
   :align: left

   * - :py:obj:`_format_expected_terminals <asciidoctrine.errors._format_expected_terminals>`
     - .. autodoc2-docstring:: asciidoctrine.errors._format_expected_terminals
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`_check_unclosed_inline_footnote <asciidoctrine.errors._check_unclosed_inline_footnote>`
     - .. autodoc2-docstring:: asciidoctrine.errors._check_unclosed_inline_footnote
          :parser: sphinx_asciidoctrine.parser
          :summary:

Data
~~~~

.. list-table::
   :class: autosummary longtable
   :align: left

   * - :py:obj:`_TERMINAL_NAMES <asciidoctrine.errors._TERMINAL_NAMES>`
     - .. autodoc2-docstring:: asciidoctrine.errors._TERMINAL_NAMES
          :parser: sphinx_asciidoctrine.parser
          :summary:

API
~~~

.. py:exception:: AsciiDocSyntaxError(message: str, line: int | None = None, column: int | None = None, context: str | None = None, filepath: str | None = None)
   :canonical: asciidoctrine.errors.AsciiDocSyntaxError

   Bases: :py:obj:`ValueError`

   .. autodoc2-docstring:: asciidoctrine.errors.AsciiDocSyntaxError
      :parser: sphinx_asciidoctrine.parser

   .. rubric:: Initialization

   .. autodoc2-docstring:: asciidoctrine.errors.AsciiDocSyntaxError.__init__
      :parser: sphinx_asciidoctrine.parser

   .. py:method:: __str__() -> str
      :canonical: asciidoctrine.errors.AsciiDocSyntaxError.__str__

.. py:data:: _TERMINAL_NAMES
   :canonical: asciidoctrine.errors._TERMINAL_NAMES
   :type: dict[str, str]
   :value: None

   .. autodoc2-docstring:: asciidoctrine.errors._TERMINAL_NAMES
      :parser: sphinx_asciidoctrine.parser

.. py:function:: _format_expected_terminals(e: lark.exceptions.UnexpectedInput) -> str
   :canonical: asciidoctrine.errors._format_expected_terminals

   .. autodoc2-docstring:: asciidoctrine.errors._format_expected_terminals
      :parser: sphinx_asciidoctrine.parser

.. py:function:: _check_unclosed_inline_footnote(processed_source: str, line_map: dict[int, tuple[str, int]], orig_exc: Exception) -> None
   :canonical: asciidoctrine.errors._check_unclosed_inline_footnote

   .. autodoc2-docstring:: asciidoctrine.errors._check_unclosed_inline_footnote
      :parser: sphinx_asciidoctrine.parser
