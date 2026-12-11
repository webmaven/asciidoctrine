:py:mod:`asciidoctrine`
=======================

.. py:module:: asciidoctrine

.. autodoc2-docstring:: asciidoctrine
   :parser: sphinx_asciidoctrine.parser
   :allowtitles:

Submodules
----------

.. toctree::
   :titlesonly:
   :maxdepth: 1

   asciidoctrine.attributes
   asciidoctrine.columns
   asciidoctrine.docutils_backend
   asciidoctrine.earley_optimizer
   asciidoctrine.lark_parser
   asciidoctrine.loader
   asciidoctrine.nodes
   asciidoctrine.preprocessor
   asciidoctrine.resolver
   asciidoctrine.serializer

Package Contents
----------------

Functions
~~~~~~~~~

.. list-table::
   :class: autosummary longtable
   :align: left

   * - :py:obj:`dumps <asciidoctrine.dumps>`
     - .. autodoc2-docstring:: asciidoctrine.dumps
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`loads <asciidoctrine.loads>`
     - .. autodoc2-docstring:: asciidoctrine.loads
          :parser: sphinx_asciidoctrine.parser
          :summary:

Data
~~~~

.. list-table::
   :class: autosummary longtable
   :align: left

   * - :py:obj:`__version__ <asciidoctrine.__version__>`
     - .. autodoc2-docstring:: asciidoctrine.__version__
          :parser: sphinx_asciidoctrine.parser
          :summary:
   * - :py:obj:`__all__ <asciidoctrine.__all__>`
     - .. autodoc2-docstring:: asciidoctrine.__all__
          :parser: sphinx_asciidoctrine.parser
          :summary:

API
~~~

.. py:data:: __version__
   :canonical: asciidoctrine.__version__
   :value: '0.2.0a8'

   .. autodoc2-docstring:: asciidoctrine.__version__
      :parser: sphinx_asciidoctrine.parser

.. py:function:: dumps(doc: asciidoctrine.nodes.Document) -> str
   :canonical: asciidoctrine.dumps

   .. autodoc2-docstring:: asciidoctrine.dumps
      :parser: sphinx_asciidoctrine.parser

.. py:function:: loads(source: str, **kwargs: typing.Any) -> asciidoctrine.nodes.Document
   :canonical: asciidoctrine.loads

   .. autodoc2-docstring:: asciidoctrine.loads
      :parser: sphinx_asciidoctrine.parser

.. py:data:: __all__
   :canonical: asciidoctrine.__all__
   :value: ['__version__', 'dumps', 'loads', 'parse_to_ast', 'parse_inlines', 'get_document_parser', 'get_inlin...

   .. autodoc2-docstring:: asciidoctrine.__all__
      :parser: sphinx_asciidoctrine.parser
