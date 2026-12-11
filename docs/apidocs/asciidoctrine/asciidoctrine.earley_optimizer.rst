:py:mod:`asciidoctrine.earley_optimizer`
========================================

.. py:module:: asciidoctrine.earley_optimizer

.. autodoc2-docstring:: asciidoctrine.earley_optimizer
   :parser: sphinx_asciidoctrine.parser
   :allowtitles:

Module Contents
---------------

Classes
~~~~~~~

.. list-table::
   :class: autosummary longtable
   :align: left

   * - :py:obj:`_EarleyState <asciidoctrine.earley_optimizer._EarleyState>`
     - .. autodoc2-docstring:: asciidoctrine.earley_optimizer._EarleyState
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`_FastItem <asciidoctrine.earley_optimizer._FastItem>`
     - .. autodoc2-docstring:: asciidoctrine.earley_optimizer._FastItem
          :parser: sphinx_asciidoctrine.parser
          :summary:

Functions
~~~~~~~~~

.. list-table::
   :class: autosummary longtable
   :align: left

   * - :py:obj:`regex_first_chars <asciidoctrine.earley_optimizer.regex_first_chars>`
     - .. autodoc2-docstring:: asciidoctrine.earley_optimizer.regex_first_chars
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`_check_earley_capabilities <asciidoctrine.earley_optimizer._check_earley_capabilities>`
     - .. autodoc2-docstring:: asciidoctrine.earley_optimizer._check_earley_capabilities
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`optimize_earley_parser <asciidoctrine.earley_optimizer.optimize_earley_parser>`
     - .. autodoc2-docstring:: asciidoctrine.earley_optimizer.optimize_earley_parser
          :parser: sphinx_asciidoctrine.parser
          :summary:

API
~~~

.. py:class:: _EarleyState(sid: int, rule: typing.Any, ptr: int, terminals: typing.Any, non_terminals: typing.Any, sym_to_id: dict[typing.Any, int], next_sym_id: list[int])
   :canonical: asciidoctrine.earley_optimizer._EarleyState

   .. autodoc2-docstring:: asciidoctrine.earley_optimizer._EarleyState
      :parser: sphinx_asciidoctrine.parser

   .. rubric:: Initialization

   .. autodoc2-docstring:: asciidoctrine.earley_optimizer._EarleyState.__init__
      :parser: sphinx_asciidoctrine.parser

   .. py:attribute:: __slots__
      :canonical: asciidoctrine.earley_optimizer._EarleyState.__slots__
      :value: ('sid_shifted', 'rule', 'ptr', 'is_complete', 's', 's_sid', 'expect', 'expect_sid', 'origin', 'origi...

      .. autodoc2-docstring:: asciidoctrine.earley_optimizer._EarleyState.__slots__
         :parser: sphinx_asciidoctrine.parser

.. py:class:: _FastItem(rule, ptr, start)
   :canonical: asciidoctrine.earley_optimizer._FastItem

   Bases: :py:obj:`lark.parsers.earley_common.Item`

   .. autodoc2-docstring:: asciidoctrine.earley_optimizer._FastItem
      :parser: sphinx_asciidoctrine.parser

   .. rubric:: Initialization

   .. autodoc2-docstring:: asciidoctrine.earley_optimizer._FastItem.__init__
      :parser: sphinx_asciidoctrine.parser

   .. py:attribute:: __slots__
      :canonical: asciidoctrine.earley_optimizer._FastItem.__slots__
      :value: ('_state', '_key')

      .. autodoc2-docstring:: asciidoctrine.earley_optimizer._FastItem.__slots__
         :parser: sphinx_asciidoctrine.parser

   .. py:attribute:: _state
      :canonical: asciidoctrine.earley_optimizer._FastItem._state
      :type: asciidoctrine.earley_optimizer._EarleyState
      :value: None

      .. autodoc2-docstring:: asciidoctrine.earley_optimizer._FastItem._state
         :parser: sphinx_asciidoctrine.parser

   .. py:attribute:: _key
      :canonical: asciidoctrine.earley_optimizer._FastItem._key
      :type: int
      :value: None

      .. autodoc2-docstring:: asciidoctrine.earley_optimizer._FastItem._key
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: advance() -> asciidoctrine.earley_optimizer._FastItem
      :canonical: asciidoctrine.earley_optimizer._FastItem.advance

      .. autodoc2-docstring:: asciidoctrine.earley_optimizer._FastItem.advance
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: __eq__(other: object) -> bool
      :canonical: asciidoctrine.earley_optimizer._FastItem.__eq__

   .. py:method:: __hash__() -> int
      :canonical: asciidoctrine.earley_optimizer._FastItem.__hash__

.. py:function:: regex_first_chars(pattern: str, flags: int = 0) -> frozenset[str] | None
   :canonical: asciidoctrine.earley_optimizer.regex_first_chars

   .. autodoc2-docstring:: asciidoctrine.earley_optimizer.regex_first_chars
      :parser: sphinx_asciidoctrine.parser

.. py:function:: _check_earley_capabilities(parser_impl: typing.Any) -> str | None
   :canonical: asciidoctrine.earley_optimizer._check_earley_capabilities

   .. autodoc2-docstring:: asciidoctrine.earley_optimizer._check_earley_capabilities
      :parser: sphinx_asciidoctrine.parser

.. py:function:: optimize_earley_parser(lark_parser: lark.Lark) -> None
   :canonical: asciidoctrine.earley_optimizer.optimize_earley_parser

   .. autodoc2-docstring:: asciidoctrine.earley_optimizer.optimize_earley_parser
      :parser: sphinx_asciidoctrine.parser
