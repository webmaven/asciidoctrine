:py:mod:`asciidoctrine.auditor`
===============================

.. py:module:: asciidoctrine.auditor

.. autodoc2-docstring:: asciidoctrine.auditor
   :parser: sphinx_asciidoctrine.parser
   :allowtitles:

Module Contents
---------------

Classes
~~~~~~~

.. list-table::
   :class: autosummary longtable
   :align: left

   * - :py:obj:`ASTSyntaxAuditor <asciidoctrine.auditor.ASTSyntaxAuditor>`
     - .. autodoc2-docstring:: asciidoctrine.auditor.ASTSyntaxAuditor
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`PermissiveSyntaxWarningAuditor <asciidoctrine.auditor.PermissiveSyntaxWarningAuditor>`
     - .. autodoc2-docstring:: asciidoctrine.auditor.PermissiveSyntaxWarningAuditor
          :parser: sphinx_asciidoctrine.parser
          :summary:

API
~~~

.. py:class:: ASTSyntaxAuditor(source_lines: list[str], line_map: dict[int, tuple[str, int]] | None = None)
   :canonical: asciidoctrine.auditor.ASTSyntaxAuditor

   Bases: :py:obj:`asciidoctrine.nodes.NodeVisitor`

   .. autodoc2-docstring:: asciidoctrine.auditor.ASTSyntaxAuditor
      :parser: sphinx_asciidoctrine.parser

   .. rubric:: Initialization

   .. autodoc2-docstring:: asciidoctrine.auditor.ASTSyntaxAuditor.__init__
      :parser: sphinx_asciidoctrine.parser

   .. py:method:: _get_origin(line_idx: int) -> tuple[str | None, int]
      :canonical: asciidoctrine.auditor.ASTSyntaxAuditor._get_origin

      .. autodoc2-docstring:: asciidoctrine.auditor.ASTSyntaxAuditor._get_origin
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: visit_descriptionlist(node: asciidoctrine.nodes.Node) -> None
      :canonical: asciidoctrine.auditor.ASTSyntaxAuditor.visit_descriptionlist

      .. autodoc2-docstring:: asciidoctrine.auditor.ASTSyntaxAuditor.visit_descriptionlist
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: visit_paragraph(node: asciidoctrine.nodes.Node) -> None
      :canonical: asciidoctrine.auditor.ASTSyntaxAuditor.visit_paragraph

      .. autodoc2-docstring:: asciidoctrine.auditor.ASTSyntaxAuditor.visit_paragraph
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: visit_cell(node: asciidoctrine.nodes.Node) -> None
      :canonical: asciidoctrine.auditor.ASTSyntaxAuditor.visit_cell

      .. autodoc2-docstring:: asciidoctrine.auditor.ASTSyntaxAuditor.visit_cell
         :parser: sphinx_asciidoctrine.parser

   .. py:method:: generic_visit(node: asciidoctrine.nodes.Node, **kwargs: typing.Any) -> typing.Any
      :canonical: asciidoctrine.auditor.ASTSyntaxAuditor.generic_visit

      .. autodoc2-docstring:: asciidoctrine.auditor.ASTSyntaxAuditor.generic_visit
         :parser: sphinx_asciidoctrine.parser

.. py:class:: PermissiveSyntaxWarningAuditor(source_lines: list[str], line_map: dict[int, tuple[str, int]] | None = None)
   :canonical: asciidoctrine.auditor.PermissiveSyntaxWarningAuditor

   Bases: :py:obj:`asciidoctrine.nodes.NodeVisitor`

   .. autodoc2-docstring:: asciidoctrine.auditor.PermissiveSyntaxWarningAuditor
      :parser: sphinx_asciidoctrine.parser

   .. rubric:: Initialization

   .. autodoc2-docstring:: asciidoctrine.auditor.PermissiveSyntaxWarningAuditor.__init__
      :parser: sphinx_asciidoctrine.parser

   .. py:method:: visit_descriptionlist(node: asciidoctrine.nodes.Node) -> None
      :canonical: asciidoctrine.auditor.PermissiveSyntaxWarningAuditor.visit_descriptionlist

      .. autodoc2-docstring:: asciidoctrine.auditor.PermissiveSyntaxWarningAuditor.visit_descriptionlist
         :parser: sphinx_asciidoctrine.parser
