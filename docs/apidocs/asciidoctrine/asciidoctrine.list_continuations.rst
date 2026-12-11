:py:mod:`asciidoctrine.list_continuations`
==========================================

.. py:module:: asciidoctrine.list_continuations

.. autodoc2-docstring:: asciidoctrine.list_continuations
   :parser: sphinx_asciidoctrine.parser
   :allowtitles:

Module Contents
---------------

Functions
~~~~~~~~~

.. list-table::
   :class: autosummary longtable
   :align: left

   * - :py:obj:`is_continuation_paragraph <asciidoctrine.list_continuations.is_continuation_paragraph>`
     - .. autodoc2-docstring:: asciidoctrine.list_continuations.is_continuation_paragraph
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`find_deepest_active_list_item <asciidoctrine.list_continuations.find_deepest_active_list_item>`
     - .. autodoc2-docstring:: asciidoctrine.list_continuations.find_deepest_active_list_item
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`resolve_block_internals <asciidoctrine.list_continuations.resolve_block_internals>`
     - .. autodoc2-docstring:: asciidoctrine.list_continuations.resolve_block_internals
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`split_continuation_paragraphs <asciidoctrine.list_continuations.split_continuation_paragraphs>`
     - .. autodoc2-docstring:: asciidoctrine.list_continuations.split_continuation_paragraphs
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`resolve_list_continuations <asciidoctrine.list_continuations.resolve_list_continuations>`
     - .. autodoc2-docstring:: asciidoctrine.list_continuations.resolve_list_continuations
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`merge_consecutive_lists <asciidoctrine.list_continuations.merge_consecutive_lists>`
     - .. autodoc2-docstring:: asciidoctrine.list_continuations.merge_consecutive_lists
          :parser: sphinx_asciidoctrine.parser
          :summary:

API
~~~

.. py:function:: is_continuation_paragraph(node: asciidoctrine.nodes.Node) -> bool
   :canonical: asciidoctrine.list_continuations.is_continuation_paragraph

   .. autodoc2-docstring:: asciidoctrine.list_continuations.is_continuation_paragraph
      :parser: sphinx_asciidoctrine.parser

.. py:function:: find_deepest_active_list_item(node: asciidoctrine.nodes.Node) -> asciidoctrine.nodes.ListItem | asciidoctrine.nodes.DescriptionListItem | None
   :canonical: asciidoctrine.list_continuations.find_deepest_active_list_item

   .. autodoc2-docstring:: asciidoctrine.list_continuations.find_deepest_active_list_item
      :parser: sphinx_asciidoctrine.parser

.. py:function:: resolve_block_internals(block: asciidoctrine.nodes.Node) -> asciidoctrine.nodes.Node
   :canonical: asciidoctrine.list_continuations.resolve_block_internals

   .. autodoc2-docstring:: asciidoctrine.list_continuations.resolve_block_internals
      :parser: sphinx_asciidoctrine.parser

.. py:function:: split_continuation_paragraphs(blocks: list[asciidoctrine.nodes.Node]) -> list[asciidoctrine.nodes.Node]
   :canonical: asciidoctrine.list_continuations.split_continuation_paragraphs

   .. autodoc2-docstring:: asciidoctrine.list_continuations.split_continuation_paragraphs
      :parser: sphinx_asciidoctrine.parser

.. py:function:: resolve_list_continuations(blocks: list[asciidoctrine.nodes.Node]) -> list[asciidoctrine.nodes.Node]
   :canonical: asciidoctrine.list_continuations.resolve_list_continuations

   .. autodoc2-docstring:: asciidoctrine.list_continuations.resolve_list_continuations
      :parser: sphinx_asciidoctrine.parser

.. py:function:: merge_consecutive_lists(blocks: collections.abc.Sequence[asciidoctrine.nodes.BlockNode]) -> list[asciidoctrine.nodes.Node]
   :canonical: asciidoctrine.list_continuations.merge_consecutive_lists

   .. autodoc2-docstring:: asciidoctrine.list_continuations.merge_consecutive_lists
      :parser: sphinx_asciidoctrine.parser
