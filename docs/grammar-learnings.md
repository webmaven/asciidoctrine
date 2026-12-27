# AsciiDoctrine Grammar & Parser Learnings

Read this document on demand when editing `src/asciidoctrine/grammars/*.lark`, `grammar.py`, transformers, or parser/preprocessor rules.

## 📝 Architectural & Parser Learnings

The following key learnings and design decisions have been consolidated to prevent redundant research and preserve architectural context:

### 1. AST vs. ASG Attribute Separation
- **AST (Abstract Syntax Tree)**: Created by `parse_ast()`. Retains all syntactic block nodes, including `:name: value` (`attribute_entry` nodes), for syntax-level testing and coordinate/formatting tools.
- **ASG (Abstract Semantic Graph)**: Resolved by `SemanticResolver.resolve()` and serialized by `serialize_to_asg()`. Standalone `attribute_entry` and `comment` block nodes are **consumed and filtered out** from structural parent lists (`blocks`, `items`, etc.), while their values are resolved and mapped directly to the root `"attributes"` dictionary on the resolved document.

### 2. Mixed Shorthand, Named, and Positional Attribute Parsing
- In `lark_parser.py`, `attribute_list` handles attributes split by comma (respecting quotes).
- **Caution**: Do NOT check `attr_str.startswith("#") or attr_str.startswith(".")` as an early-return check. Doing so causes mixed attributes (such as `[#my-id,source,python]`) to fail, as the entire line gets mistakenly swallowed as a single shorthand ID.
- **Correct Pattern**: Split the entire string by comma first. Then, process each part sequentially, allowing individual parts to match shorthands (`#id` or `.role`), named attributes (`key=value`), options (`%option`), or positional attributes. Finally, map the first positional attribute to `style`, and the second positional to `language` if `style == "source"`.

### 3. Body-Level Attribute Propagation
- During parsing, `attribute_entry` nodes in the document body are transformed and populate the parser's local dictionary `self.attributes`.
- These attributes must be propagated to the root `Document.attributes` dictionary so the resolver can find and substitute them. This propagation is handled in the top-level `document` transformer method by updating `doc.attributes` with any unassigned keys from `self.attributes`.

### 4. Node Metadata & Text Extraction Properties
- All `Node` subclasses accept optional `attributes: dict[str, Any] | None = None`, and container nodes (`Open`, `Listing`, `Sidebar`, `Section`, `Admonition`, `Example`) accept optional `name: str | None = None`.
- `Node` exposes shared helpers across the entire AST:
  - `plain_text`: Concatenated plain-text content of the node and its children (handling `Callout`, `Ref`, `Span`, `Menu`, `Kbd`, etc.).
  - `title_text`: Plain text of `self.title` (if present), falling back to `self.attributes.get("title")` (replaces removed `Listing.listing_title` and `Literal.literal_title`).
  - `roles` / `has_role(role)` and `options` / `has_option(option)`: Normalized `tuple[str, ...]` accessors for `attributes["role"]` and `attributes["options"]`.
- `Listing` and `Literal` retain `id`, `language` (`Listing`), and `style` read/write accessors mapped to `self.attributes`.

### 5. AST to ASG Node Structure Mapping
To facilitate producing a TCK-compliant Resolved Abstract Semantic Graph (ASG), the internal AST structure in `nodes.py` aligns directly with the official ASG schema. Calling `serialize_to_asg(node)` in `asg_serializer.py` produces compliant output:
- `Document`: `{"name": "document", "type": "block", "blocks": [], "attributes": {}, "header": {}}`
- `Paragraph`: `{"name": "paragraph", "type": "block", "inlines": []}`
- `Text`: `{"name": "text", "type": "string", "value": "text content"}`
- `Span`: `{"name": "span", "type": "inline", "variant": "strong|emphasis|code|mark", "form": "constrained|unconstrained", "inlines": [], "attributes": {"role": "class1 class2"}}` (roles are stored in `attributes["role"]` as a space-delimited string when applied via `[.role]#text#` syntax)
- `Section`: `{"name": "section", "type": "block", "level": 1, "title": [], "blocks": []}`
- `List`: `{"name": "list", "type": "block", "variant": "unordered|ordered", "marker": "*|.", "items": []}`
- `ListItem`: `{"name": "listItem", "type": "block", "principal": [], "blocks": []}`
- `Listing`: `{"name": "listing", "type": "block", "form": "delimited", "delimiter": "----", "inlines": []}`
- `Ref`: `{"name": "ref", "type": "inline", "variant": "link", "target": "url", "inlines": []}`

### 6. Preprocessor Expression Tokenization & ConditionalStack Architecture
- **Quote-Aware Expression Tokenization**: `_split_ifeval_expression(expr)` replaces naive regex matching with a character-by-character scanner that tracks quote state (`"` and `'`). Comparison operators (`==`, `!=`, `<=`, `>=`, `<`, `>`) embedded inside string literals (e.g. `ifeval::["a == b" == "a == b"]`) are ignored during top-level operator resolution.
- **ConditionalStack & Frame Management**: `ConditionalFrame` dataclass tracks `active`, `name`, and `directive` across nested `ifdef`, `ifndef`, and `ifeval` blocks.
- **Named `endif` Target Validation**: `ConditionalStack.pop(name)` validates that named endifs (e.g. `endif::backend[]`) match the target name of the opening directive. In `strict=True` mode, mismatched names raise `PreprocessorError`; in `strict=False` mode, a `PreprocessorWarning` is issued while remaining lenient.
- **Loop Decomposition**: `_try_handle_conditional_directive()` isolates conditional directive matching from `_process_source()` to preserve clean SRP design.

## 📝 Recording Grammar Learnings

* **Standing Instruction**: When you solve a grammar problem, don't leave the grammar file itself as the only record of whatever solution you devised, record an explanation as prose as well. Include what you tried that *didn't* work, and why.

### 1. Block Macro vs. Description List (DList) Earley Ambiguity
- **Problem**: Input lines like `toc::[]` (block macros with empty targets and attributes) were being parsed as description list (`dlist`) items instead of block macros.
- **Cause**: In the Earley parsing algorithm, Lark evaluates all matching branches. `toc::[]` matches `block_macro` (where name is `toc`, target is empty, attributes are empty). However, it *also* matched `dlist -> dlist_item -> dlist_term ("toc" + "::") + dlist_description ("[]" parsed as a paragraph)`. Because Lark chooses the parse tree with the highest sum of node-level priorities, the deeper nested `dlist` tree (~27 sum of priorities) scored higher than the shallow `block_macro` tree (20 priority).
- **What Didn't Work**: Adding internal priorities on sub-tokens (like `DLIST_MARKER_2` or `WORD`) did not work because the ambiguity exists at the structural rule-matching level, not the token-lexing level.
- **Solution**: Raised the `block_macro` rule priority in `grammar.lark` to `block_macro.50` so that its single-node tree score always outweighs any nested description list tree structure score.

### 2. Consecutive Block Attributes vs. Paragraph Earley Ambiguity (Issue #72)
- **Problem**: When block attribute lines were consecutive (such as `[.role-one]` followed by `[source,python]`), if they were preceded by a blank line (anywhere other than the very beginning of the document with no leading blank lines), the first attribute line was parsed as a standalone `paragraph` block containing the stringified representation of the attributes. Only the second attribute line merged with the actual target block.
- **Cause**: Because `paragraph` is defined as `(text_content _NEWLINE)+`, any attribute line like `[.role-one]\n` can syntactically match `paragraph` as well as `attribute_list` (which is part of the optional `(block_metadata)*` preceding blocks in `attributed_block`). Under some conditions (specifically after a blank line), Lark's Earley parser preferred splitting the blocks into a `paragraph` and an `attributed_block` rather than parsing them as a single `attributed_block` with two `block_metadata` children.
- **What Didn't Work**:
  - Assigning a high priority (e.g. `.10`) to the `attribute_list` rule or a priority `.5` to `block_metadata` solved the consecutive attribute issue but broke nested blocks inside sidebars, examples, and admonitions. This is because high-priority `attribute_list` rules shadowed specific block-starter terminals like `ADMONITION_START` (matching `[NOTE]`, `[IMPORTANT]`, etc.), causing the nested blocks to fail parsing entirely.
- **Solution**:
  1. Assigned a very low priority of `.1` on `attribute_list` and `anchor` rules in `grammar.lark`. This priority is sufficient to break the tie with `paragraph` (giving the merged `attributed_block` parse tree the necessary edge to always win when there are consecutive attribute lines) without forcing a fallback when parsed within constrained nesting contexts.
  2. Raised the priority of the `ADMONITION_START` terminal rule to `.5` to ensure specific admonition headers like `[NOTE]` always win over general `attribute_list.1` and are correctly parsed as block admonitions inside sidebars/examples.

### 3. Unified LF Normalization & Simplified Newline Lexing
- **Problem**: Lark's Earley parser suffered from extra backtrack overhead evaluating mixed line endings within complex regex block-delimited lookaheads (such as `LISTING_CONTENT: /(.+?)(?=\n-{4,})/s`). Additionally, when running inside browser/Pyodide sandboxed environments without native filesystem streams, copy-pasting across different OS clipboards introduced mixed CRLF/LF line endings, leading to silent format drift and noisy Git diffs on round-trips.
- **Solution**:
  1. Standardized all source line endings to standard Unix LF (`\n`) pre-parsing.
  2. Detected the original document's line ending preference using a fast, positional lookahead check on the very first encountered newline, storing it as `line_ending` on the root `Document` AST node along with `had_trailing_newline`.
  3. Simplified the `_NEWLINE` terminal in `grammar.lark` from the complex regex `_NEWLINE: /(\r\n|\n|\r)/` to a simple, faster literal match `_NEWLINE: "\n"`.
  4. Custom-translated all serialized newlines back to the document's original `line_ending` sequence inside the serializer's `write` method, ensuring $100\%$ exact, character-for-character round-trip accuracy on modern files.

### 4. Balancing Structural, List, and Inline Formatting Priorities in Earley Parser
- **Problem**: 
  1. Assigning a high priority (e.g. `.10`) to general inline formatting rules (`bold`, `italic`, `marked`, `superscript`, `subscript`) caused the parser to choose incorrect parse trees by greedy matching of formatting characters. This "stole" asterisks from list markers (turning lists into bold formatting nodes), stole underscores/asterisks from within attribute names and links, and broke literal monospace block formatting rules.
  2. Conversely, assigning too low a priority to structural block rules like `table` caused lines starting with table delimiters `|===` to be incorrectly swallowed as normal `paragraph` content when attributes (`[cols="1,2"]`) preceded them.
  3. Attempting to fix lists by assigning a high priority (e.g., `.10`) to the top-level list containers (`ulist`, `olist`, etc.) caused the Earley parser to split continuous lists of multiple items into separate, single-item lists. Because Earley maximizes the *sum* of priorities in the tree, splitting a list of 3 items into 3 separate container blocks yielded a higher total priority (`3 * 10 = 30`) than keeping them in a single container block (`1 * 10 = 10`).
- **What Didn't Work**:
  - Setting high priorities on all inline style rules broke other syntactic structures entirely.
  - Setting priorities on list container rules caused incorrect list block splits.
- **Solution**:
  1. **Moderate Inline Priorities**: Shifted standard inline formatting rules (`bold`, `italic`, `marked`, `superscript`, `subscript`) to moderate priorities (e.g., `bold.2`, `unconstrained_bold.3`) so they can successfully compete with default text matching, but are out-prioritized by structural elements.
  2. **High Table Priority**: Assigned high priority (`table.10`) to the table delimiter rule so that tables are prioritized over generic paragraph interpretation.
  3. **Item-Level List Priorities**: Assigned moderate-high priority (`.5`) to individual list item rules (`ulist_item.5`, `olist_item.5`, etc.) rather than the container rules (`ulist`, `olist`). Since the count of list items is identical regardless of how the list blocks are split, assigning priority to items avoids the Earley split multiplication problem while still ensuring that list markers are fully protected from being stolen by inline styles.
  4. **High Literal/Structure Priorities**: Kept high priority on attribute entry blocks (`attribute_entry.10`), inline links (`inline_link.10`), and literal monospace spans (`monospace.10`, `unconstrained_monospace.10`) to protect their contents from nested style interpretation.

### 5. Lexer Terminal Token Priority Conflicts inside Table Cells
- **Problem**: When a table contained multiple rows with complex inline elements (like URLs/URIs, formatting, etc.), the table block failed to parse, falling back to a series of plain `paragraph` blocks.
- **Cause**: High-priority inline terminals (like `URI` with priority `.3` or `inline_link` with priority `.10`) competed with the `TABLE_CELL` terminal (default priority 1). Lark's lexer matched these individual high-priority inline tokens *inside* the cell instead of tokenizing the entire cell content as a single `TABLE_CELL` terminal. Because the cell string was split into other tokens, the structural `table` rule failed to match.
- **What Didn't Work**: Setting a high priority on the structural `table` rule itself (e.g. `table.50`) only helps if the input is successfully tokenized. It did not prevent the lexer from mis-tokenizing cell text.
- **Solution**:
  1. Assigned an explicit priority of `.20` to the `TABLE_CELL` terminal rule in `grammar.lark`. This is higher than `.10` (for `inline_link`) and `.3` (for `URI`), ensuring the entire cell content is cleanly swallowed as a single `TABLE_CELL` token.
### 6. Code Listing Block vs. Nested Inline Formatting Priorities in Earley Parser
- **Problem**: When a delimited `listing_block` (such as `----` containing source code) contained many lines with formatting characters like backticks (`` ` ``), underscores (`_`), or asterisks (`*`), the block was parsed as dozens of individual `paragraph` and `literal` blocks instead of a single cohesive `listing_block`.
- **Cause**: Because the Earley algorithm maximizes the sum of priorities of all nodes in a parsed tree, a tree where the content is split into many separate `paragraph` and `literal` blocks containing numerous high-priority inline style nodes (like `monospace.10` for backticks, `bold.2`, or `italic.2`) achieves a significantly higher total priority score than a single simple `listing_block` rule (originally with priority `50`) that parses the entire interior as a single flat `LISTING_CONTENT` terminal.
- **What Didn't Work**: Writing the content with fewer formatting characters worked, but realistic code snippets with a standard density of backticks, underscores, or inline spans inevitably triggered the priority flip, breaking parser robustness on complex files.
### 7. Verbatim Block Nesting Support via Stateful Preprocessor & Reconstructor
- **Problem**: When a listing block, literal block, or passthrough block contained nested blocks of the same or different delimiter lengths, Lark's parser failed to isolate them correctly, often matching the nested delimiter as the end of the outer block and breaking the document structure.
- **Cause**: Standard EBNF regexes cannot easily resolve arbitrary same-line or stateful nested block boundaries without full semantic states, which standard lexers do not track.
- **What Didn't Work**: Attempting to write complex context-sensitive grammar rules inside `grammar.lark` introduced massive Earley ambiguity and parsing overhead, and broke normal block boundaries.
- **Solution**:
  1. **Stateful Preprocessor Translation**: Added a fast line-by-line state machine inside `preprocessor.py` that tracks the outermost `in_verbatim` state and rewrites only the outer opening and closing delimiters to unique synthetic tags (e.g. `--ASCIIDOCTRINE_OUTER_LISTING_START_N--`, where `N` is the original length of the delimiter). This shields and preserves all nested delimiters inside as raw content.
  2. **High-Priority Synthetic Rules**: Integrated these synthetic markers into `grammar.lark` as dedicated high-priority rules and terminals.
  3. **AST Reconstructor**: Added matching visitor methods in `block_transformer.py` to extract the length `N` from the start token, reconstruct standard delimiters, and cleanly construct standard `Listing`, `Literal`, and `Passthrough` AST nodes, ensuring seamless compatibility with downsteam components.
### 8. Block Macro vs. Description List (DList) Bracket Discrimination
- **Problem**: When a valid description list term (such as `About::` or `Asciidoctor::` on its own line) was parsed, it was mistakenly matched as a `block_macro` block in permissive mode instead of a description list term.
- **Cause**: The `block_macro` rule in `grammar.lark` had optional brackets (`[LSQB]...[RSQB]`), meaning any `WORD::` line matched `block_macro` first. If brackets were made fully required, however, then permissive-mode bracket-less block macros like `image::logo.png` would fail to parse as macro blocks, parsing instead as standard paragraphs.
- **Solution**: Split the grammar's `block_macro` rule into two distinct alternatives:
  1. `WORD "::" MACRO_TARGET [LSQB] [ATTR_LIST_CONTENT] [RSQB] _NEWLINE`: This requires a target following the colons (e.g. `image::logo.png`), but keeps brackets optional to maintain robust permissive-mode fallback.
  2. `WORD "::" LSQB [ATTR_LIST_CONTENT] RSQB _NEWLINE`: This has an empty target (no characters following colons) but strictly requires brackets (e.g. `toc::[]`).
  This clean discrimination prevents raw term lines (such as `About::\n`) from ever matching `block_macro`, while retaining perfect support for both valid macros and bracket-less malformed macros.

### 9. Inline Macro Prefix vs. URI Terminal Lexer Priority Conflict
- **Problem**: When an inline macro with a URL target was used (e.g., `link:https://example.com[text]`, `image:https://cdn.example.com/logo.png[Logo]`), the `link:`, `image:`, `icon:`, `xref:`, or `anchor:` prefix was consumed as literal text instead of being recognized as part of the macro rule. The URL portion was then matched by the `URI.3` terminal via the bare URL branch, producing an incorrect AST where the prefix appeared as a text node and the link lost its explicit macro semantics.
- **Cause**: Lark's Earley parser decomposes string literals like `"link:"` into `WORD("link") + COLON(":")` at the lexer level. The `URI.3` terminal (priority `.3`) then grabs the `https://...` portion before the composite rule `"link:" URI inline_attribute_list` can match. The second branch (`URI inline_attribute_list`) wins instead.
- **What Didn't Work**: Increasing the priority of the `inline_link` rule itself (e.g., `inline_link.20`) does not help because the problem is at the lexer tokenization level, not at the Earley rule-selection level. The `"link:"` string literal is never tokenized as a single unit.
- **Solution**:
  1. **Dedicated Prefix Terminals**: Introduced explicit high-priority terminals for all inline macro prefixes: `LINK_PREFIX.5: "link:"`, `IMAGE_PREFIX.5: "image:"`, `ICON_PREFIX.5: "icon:"`, `ANCHOR_PREFIX.5: "anchor:"`, `XREF_PREFIX.5: "xref:"`. Priority `.5` is higher than `URI.3`, ensuring the lexer tokenizes the prefix as a single unit before `URI` can grab the URL.
  2. **Grammar Rule Updates**: Changed all affected rules to use the new prefix terminals and accept `(TARGET | URI)` for the target, e.g., `inline_link.10: LINK_PREFIX (TARGET | URI) inline_attribute_list | URI inline_attribute_list`.
  3. **Transformer Updates**: Updated `inline_link`, `inline_image`, `icon_inline`, `inline_anchor`, and `inline_xref` transformer methods in `inline_transformer.py` to detect and skip the prefix token in the children list before extracting the target.
  4. **URI Trailing Formatting Fix**: Updated the `URI.3` regex with a negative lookbehind `(?<![*_\`.,;:!?\)\}>])` so that trailing formatting delimiters (`*`, `_`, `` ` ``) and punctuation are not swallowed into the URL token. This allows `*https://example.com*` to parse as bold-wrapped bare link instead of a bare link with `*` appended to the target.
  5. **Nested Ref Unwrapping**: Added an `_unwrap` pass in the `inline_link` transformer that flattens any nested `Ref` nodes inside link labels (which occur when the label text is itself a URL parsed by `parse_inlines`) into plain text, preventing invalid nested anchor elements.
  6. **Expanded URI Scheme Support**: Broadened the `URI.3` terminal from only `http|https|ftp|file|irc|mailto` to cover all browser-native and common schemes: `https?|ftps?|file|ircs?|wss?|git|ssh|gopher|chrome|edge|chrome-extension|moz-extension|resource` (authority-based) and `mailto|data|tel|sms|urn|blob|about` (opaque/no-authority).

### 10. Perpetual Deprecation Policy for the `--` Open Block Delimiter
- **Decision**: The legacy `--` open block delimiter is **deprecated in perpetuity** and will **never** be escalated to a hard error, even under `strict=True`. It is too widespread in existing AsciiDoc content to make that transition viable.
- **Behaviour Contract**:
  - In all modes (strict or permissive): the transformer emits a `DeprecationWarning` via Python's `warnings` module.
  - In `strict=True`: the parse still succeeds and returns a valid `Open` AST node — `ASTSyntaxAuditor` does **not** have a `visit_open` method and must **not** be given one for this purpose.
  - In `strict=False`: identical behaviour — successful parse + `DeprecationWarning`.
- **Testing**: A regression guard test `test_legacy_open_block_strict_mode_never_errors` in `tests/test_strict_parsing.py` asserts both halves of this contract. It must not be removed or weakened.
- **Contrast with other strict errors**: All other `ASTSyntaxAuditor`-enforced errors (malformed attribute lists, unclosed anchors, missing macro brackets, bad dlist markers, malformed table cell specifiers) represent genuinely broken syntax that has a plausible but incorrect fallback parse. The `--` delimiter is not broken — it is valid but superseded syntax, which is why it belongs in the deprecation-warning category rather than the strict-error category.

### 11. WORD Terminal Exclusion of `#`, `^`, and `~` for Marked/Superscript/Subscript Parsing
- **Problem**: When attempting to parse constrained marked text (`#text#`), unconstrained marked text (`##text##`), superscript (`^text^`), or subscript (`~text~`), the `WORD` terminal greedily consumed the delimiter characters as part of normal word content. This prevented the Earley parser from ever seeing the delimiters as rule boundaries.
- **Cause**: The `WORD` terminal regex `/[^ \t\n*_`=\[\]{}:<>+()]+/` did not exclude `#`, `^`, or `~`. Lark's lexer tokenized `#text#` as a single `WORD("#text#")` token, so the `marked` rule's `HASH inline_content HASH` pattern had no individual `HASH` tokens to match against.
- **What Didn't Work**: Raising the priority of the `marked` or `HASH` terminal did not help because the problem was at the lexer level — the characters were never tokenized separately.
- **Solution**: Updated the `WORD` terminal regex to `/[^ \t\n*_`=\[\]{}:<>+()#^~]+/`, explicitly excluding `#`, `^`, and `~`. This forces the lexer to emit these characters as individual tokens, allowing the `marked`, `unconstrained_marked`, `superscript`, and `subscript` grammar rules to match correctly. The `unconstrained_marked` rule uses literal `"##"` at priority `.3`, consistent with other unconstrained inline formatting rules (`unconstrained_bold.3`, `unconstrained_italic.3`, `unconstrained_monospace.3`).
- **Design Decision — Literal `"##"` vs. Dedicated Terminal**: The `unconstrained_marked` rule uses the literal string `"##"` rather than a dedicated `DOUBLEHASH` terminal. This is consistent with how `unconstrained_bold` uses `"**"`, `unconstrained_italic` uses `"__"`, and `unconstrained_monospace` uses ` "``" `. Lark decomposes multi-character literals into individual token sequences during lexing, which is the desired behavior for Earley parsing. A dedicated terminal would only be warranted if there were other grammar contexts that needed to match the exact sequence `##` as a single lexer token — and there are none.


### 12. Page Break Terminal Precedence (`PAGE_BREAK_MARKER.20`)
- **Problem**: When a page break marker (such as `<<<` or `<<<<`) was placed standalone or surrounded by blank lines, Lark's Earley parser preferred tokenizing and parsing it as a plain `paragraph` block node containing literal string text instead of a `PageBreak` block node.
- **Cause**: The `paragraph` rule's text terminals competed with untyped or low-priority character sequences. Because `paragraph` had a high cumulative tree score across line breaks, Lark's Earley engine selected the paragraph parse branch.
- **Solution**:
  1. Defined a dedicated terminal `PAGE_BREAK_MARKER.20: /<{3,}/` with explicit priority `20` in `src/asciidoctrine/grammar.lark`.
  2. Defined rule `page_break.20: PAGE_BREAK_MARKER _NEWLINE` with priority `20` to ensure page breaks always outweigh generic text paragraph alternatives.

### 13. Quote and Verse Attribution and CiteTitle Extraction
- **Problem**: Positional and named attributes on quote and verse blocks (e.g. `[quote, author, title]` or `[quote, attribution="...", citetitle="..."]`) were previously retained only as generic string attributes or dropped, rather than assigned to semantic node properties (`attribution`, `citetitle`) on `Quote` and `Verse` AST/ASG nodes.
- **Solution**:
  1. Updated `Quote` and `Verse` in `src/asciidoctrine/nodes.py` to accept `attribution` and `citetitle` arguments and serialize them in `to_dict()`.
  2. Updated `attributed_block` in `src/asciidoctrine/lark_parser.py` to inspect named keys (`attribution`, `quote_author`, `author`, `citetitle`, `quote_title`, `title`) and positional attributes (index 1 for author/attribution, index 2 for title/citetitle) when constructing `Quote` and `Verse` nodes.

### 14. Description List Continuation (`+`) Handling
- **Problem**: When a description list item contained multiple paragraphs connected by list continuation markers (`+`), the subsequent paragraphs were either dropped or left as literal `+` paragraph text instead of being appended to the `DescriptionListItem.blocks` sequence.
- **Solution**:
  1. Generalized `split_continuation_paragraphs()` in `src/asciidoctrine/lark_parser.py` to scan for `\n+\n` sequences within joint paragraphs and break them into distinct `Paragraph` blocks alternating with synthetic continuation tokens.
  2. Updated `resolve_list_continuations()` to recognize and traverse `DescriptionList` and `DescriptionListItem` nodes alongside standard `List` and `ListItem` nodes.
  3. Integrated `expand_joint_paragraphs()` into `dlist_item()` in `src/asciidoctrine/transformers/block_transformer.py` to ensure continuation tokens are consumed and attached to the active item's block list.

### 15. Verbatim Inline Callout Extraction & Auto-Increment
- **Problem**: Callout markers in code listings (such as `<1>`, `<2>`, `// <1>`, `/* <1> */`, `<!-- <.> -->`, `<!--1-->`) were retained as raw code strings rather than transformed into structured `Callout` inline nodes in `Listing.inlines`.
- **Solution**:
  1. Implemented `_build_verbatim_inlines()` in `src/asciidoctrine/transformers/block_transformer.py` to scan verbatim lines, identify callout delimiters across common programming and markup comment conventions, strip wrapping comments, and emit structured `Callout(number=...)` nodes.
  2. Supported sequential auto-numbering (`<.>`) with monotonic counter tracking across mixed explicit and auto-numbered callout lines.
  3. Updated `VerbatimBlockMixin` in `src/asciidoctrine/nodes.py` so helper properties (`code`, `stripped_code`, `callouts`) work transparently with structured inline node lists as well as raw string inputs.

### 16. Document-Level Footnote Collection & Sequential Indexing in `ASGResolver`
- **Problem**: Footnote macros (`footnote:[text]`, `footnoteref:[id, text]`, `footnoteref:[id]`) were parsed as inline `Ref` nodes, but `ASGResolver` did not collect them into a document-level catalog, leaving them without resolved sequential 1-based indices.
- **Solution**:
  1. Added stateful footnote tracking (`self.footnotes`, `self.footnote_counter`, `self.footnote_by_id`) in `ASGResolver` initialized and reset on each `resolve()` invocation.
  2. In `visit_ref()`, matched `node.variant == "footnote"` to assign sequential indices, register definitions, resolve duplicate and forward references, and populate `node.index`.
### 17. Table Cells Containing Delimited Blocks Priority Conflict (Issue #95)
- **Problem**: When a table contained AsciiDoc-style cells (`a|`) with delimited blocks (such as `[source,python]\n----\ndef foo():\n    pass\n----`), the entire table failed to parse as a `Table` AST node, falling back to a sequence of top-level `Paragraph` and `Listing` blocks (`<p>|===</p>`, `<p>a|</p>`, etc.).
- **Cause**: Delimited verbatim blocks (`listing_block.10000`, `literal_block.10000`, `outer_listing_block.10000`) carry a high rule priority (`10000`) to prevent code lines from being broken down into dozens of fine-grained inline formatting nodes. The `table` container rule had a priority of `50`, while `table_cell` had the default priority of `0`. Because Lark's Earley algorithm selects the parse tree maximizing the sum of all node priorities across the tree, an alternative parse tree that splits the table into standalone top-level paragraphs and listing blocks accumulated $10000 \times N$ points, vastly outweighing the single `table.50` parse tree ($50 + 0 \times N$ points).
- **What Didn't Work**:
  - Increasing the container-level `table` priority alone (e.g. `table.50000`) is fragile because tables with many listing blocks ($> 5$) would still exceed the fixed threshold and flip to the split tree.
- **Solution**:
  - Assigned an explicit high priority of `.20000` to the `table_cell` rule in `src/asciidoctrine/grammar.lark` (`table_cell.20000: [table_cell_spec] TABLE_CELL`).
### 18. Breaking List Affinity on Attributed Consecutive Lists (Issue #96)
- **Problem**: When consecutive description lists or standard lists with distinct block attributes (e.g. `[parameters]` followed by `[returns]`) or titles were parsed, `BlockTransformer._merge_consecutive_lists` and `resolve_list_continuations` merged them into a single `DescriptionList` / `List` node, silently discarding the attributes and title of the second list.
- **Cause**: The list-merging logic previously only checked whether adjacent list variants matched (`isinstance(current_block, ASTList) and isinstance(prev_block, ASTList)` or `isinstance(current_block, DescriptionList)`), without checking whether the subsequent list declared its own block attributes or title.
- **Solution**:
  1. Updated `BlockTransformer._merge_consecutive_lists` to guard against merging when `current_block` contains attributes (`bool(current_block.attributes)`) or a title (`current_block.title is not None`).
  2. Updated `resolve_list_continuations` in `src/asciidoctrine/lark_parser.py` with identical guards so subsequent lists with metadata are not merged during continuation resolution.
  3. Preserved normal loose list merging when adjacent list items are separated by blank lines without explicit attributes or titles.

### 19. Verbatim Bracket Preprocessor Warning (Issue #98)
- **Problem**: Lines enclosed in brackets (such as Python REPL output `[2, 4, 6]`) inside verbatim listing blocks erroneously emitted a false "Same-length nesting" `PreprocessorWarning` when reaching the block's closing delimiter (`----`).
- **Cause**: Inside `Preprocessor._process_source()`, lines were passed to `is_metadata()`. Because `is_metadata` considered any line starting with `[` and ending with `]` as pending metadata (`metadata_pending = True`), when the closing verbatim delimiter was encountered on the following line, the preprocessor falsely concluded that the bracketed line was block metadata attempting to open an invalid same-length nested block.
- **Solution**:
  - Removed metadata inspection for content lines within an active verbatim block (`in_verbatim is not None`) in `_process_source()`, directly recording verbatim lines as raw text without setting `metadata_pending`.

### 20. Constrained Inline Emphasis Mid-Identifier Underscore Matching (Issue #97)
- **Problem**: Identifiers containing underscores (such as `some_function_name` or `var_name_2`) were incorrectly matched as constrained inline emphasis (`italic.2`), splitting the identifier into fragmented text and emphasis AST nodes (e.g. `some` + `_function_name and var_` + `name_2`).
- **Cause**: Lark's Earley parser decomposes plain words and underscores into multiple candidate tokenizations. Because the `italic.2` rule carried a priority score of `2` while generic plain words had `0`, Earley preferred the parse tree that constructed an `italic` node over the flat word sequence.
- **What Didn't Work**:
  - Adding `WORD_WITH_UNDERSCORE` alone to `?base_inline` did not prevent the split because `italic.2` still awarded $+2$ priority to the parse tree, causing Earley to choose `WORD + UNDERSCORE + WORD_WITH_UNDERSCORE + UNDERSCORE` over `WORD_WITH_UNDERSCORE`.
  - Adding `WORD_WITH_UNDERSCORE` with double quotes included in its regex caused double-quoted emphasis (e.g. `"_quoted italic_"`) to fail parsing.
- **Solution**:
  1. Defined `OPEN_UNDERSCORE.2` (`/(?<![a-zA-Z0-9_\-])_(?![ \t\n])/`) and `CLOSE_UNDERSCORE.2` (`/(?<![ \t\n])_(?![a-zA-Z0-9_\-])/`) terminals with lookaround constraints enforcing AsciiDoc constrained inline formatting word-boundary rules.
  2. Updated the `italic.2` rule to `OPEN_UNDERSCORE italic_content CLOSE_UNDERSCORE`.
  3. Added `WORD_WITH_UNDERSCORE.3` terminal and elevated `ATTR_NAME.5` and `FN_ID.5` priorities to prevent attribute references (e.g. `{project_name}`) and footnote IDs from being tokenized as generic word tokens.

### 21. Block Title Precedence After Prior Blocks & List Checklists (`7294d5c`, `bcb7b72`, Issues #119, #109)
- **Problem**:
  1. A block title line (`.My Title`) immediately following another block was absorbed as a paragraph continuation rather than attaching as `block_metadata` to the next block (Issue #119).
  2. Ordered list styles (`[loweralpha]`, `start=`, `%reversed`) and unordered checklist items (`* [*] done`, `* [ ] todo`) lacked dedicated terminal/metadata wiring (Issue #109).
- **Solution**:
  1. Raised `block_title` rule priority (`block_title.5`) so standalone `.Title` lines reliably win over paragraph continuation (subsequently refined in §25 with `BLOCK_TITLE_PREFIX.10: /\.[^\s]/` to preserve dot-ordered lists).
  2. Added optional `[CHECKBOX]` (`/[ \t]*\[[ *xX]\]/`) directly on `ulist_item.5` and `olist_item.5` and mapped list `numeration`, `start`, `reversed`, and `checked` state in `BlockTransformer`.

### 22. Verbatim Block Delimiter Protection Against Table Cells (Issue #116)
- **Problem**: When a table delimiter (`|===`) or table rows appeared inside a verbatim block (such as `[source,asciidoc]\n----\n|===\n| A | B\n|===\n----`), the block was broken into multiple AST nodes (`Paragraph` + `Table` + `Paragraph`), and preprocessor outer markers (like `--ASCIIDOCTRINE_OUTER_LISTING_START_4--`) leaked as plain text into the output.
- **Cause**: In `grammar.lark`, `TABLE_CELL.20` had priority `.20` while `OUTER_LISTING_CONTENT.10` had priority `.10`. Lark tokenized table cell characters before `OUTER_LISTING_CONTENT` could consume the raw verbatim body. Additionally, verbatim delimiters inside table cells needed to be distinguished from outer document-level verbatim blocks.
- **What Didn't Work**:
  - Simply raising the rule priority of `listing_block` didn't work because tokenization happens at the terminal level; `TABLE_CELL` still matched first.
- **Solution**:
  1. Raised terminal priorities for `OUTER_LISTING_START.50`, `OUTER_LISTING_END.50`, `OUTER_LISTING_CONTENT.50` (and corresponding literal, passthrough, and comment outer terminals) so they strictly outrank `TABLE_CELL.20` and `TABLE_DELIM.30`.
  2. Reduced `table_cell` rule priority to `.100` and normalized basic block priorities to prevent Earley tree scoring interference.
  3. Added `in_table = any(d == "|===" for d in delimiter_stack)` guard in `Preprocessor._process_source()` so verbatim delimiters within table cells remain raw for cell-local parsing while outer document verbatim blocks are protected.

### 23. Constrained Inline Monospace Boundary Terminals (Issue #117)
- **Problem**: When 4 or more backtick-enclosed inline code spans appeared consecutively on a line separated by commas (e.g. `(`hook_0`, `hook_1`, `hook_2`, `hook_3`)`), the parser inverted the grouping, creating code spans that wrapped the interstitial commas and spaces (`", "`) instead of the words.
- **Cause**: `monospace.10` matched backticks with `MONOSPACE_TEXT: /[^`{\n]+/`. Because `monospace_content` allowed whitespace and punctuation, and closing backticks were followed by comma-spaces, Lark's Earley parser found alternative valid parse trees. When 4+ spans were present, the score of the inverted grouping outweighed the intended spans.
- **What Didn't Work**:
  - Disallowing commas in `MONOSPACE_TEXT` broke inline code spans containing commas (e.g. `` `fn(a, b)` ``).
  - Simply raising or lowering `monospace` rule priority didn't fix the grouping inversion because both trees had monospace nodes.
- **Solution**:
  1. Enforced AsciiDoc constrained formatting boundary rules at the lexer terminal level by defining `OPEN_BACKTICK.2` (`/(?<![a-zA-Z0-9_`])`(?![ \t\n`])/`) and `CLOSE_BACKTICK.2` (`/(?<![ \t\n`])`(?![a-zA-Z0-9_`])/`).
  2. Updated `monospace.10: OPEN_BACKTICK monospace_content CLOSE_BACKTICK` so that backticks adjacent to whitespace or invalid boundaries cannot act as span delimiters.

### 24. Inline Macro Tokenization When Attached to Preceding Text/Punctuation (Issue #120)
- **Problem**: Inline macros such as `footnote:[...]`, `footnoteref:[...]`, and `indexterm:[...]` failed to parse when attached directly to a preceding word or punctuation character without whitespace (e.g. `statement.footnote:[Note]`). Instead, the entire prefix `statement.footnote` was consumed as a single `WORD` token, leaving only `:[Note]` which did not match any grammar rule. The macro degraded to raw inline text.
- **Cause**: The `WORD` terminal was defined as `/[^ \t\n*_`=\[\]{}:<>+()#^~]+/` — a greedy character class that included `.`, `-`, letters, and digits. Since it contained no lookahead, the lexer eagerly consumed characters across macro-name boundaries without stopping.
- **What Didn't Work**:
  - Splitting characters like `.` into a dedicated `DOT` terminal and removing them from `WORD` works at the lexer level but pushes the disambiguation burden onto the Earley parser — this produces thousands of extra `DOT` tokens for ordinary text and causes a severe slowdown (~3× more parse time for typical documents).
  - Raising the priority of inline macro rules (`footnote.10`, etc.) does not help because the problem occurs at the *lexer tokenization* stage, before any Earley rule can be evaluated.
- **Solution**: Added a negative lookahead group inside the `WORD` regex that forces the lexer to stop before any recognised inline macro prefix or URI scheme. The new definition is:
  ```
  WORD: /(?:(?!(?:footnote:|footnoteref:|indexterm:|image:(?!:)|...))WORD_CHAR)+/
  ```
  Each character is still drawn from the original `WORD` character class, so matching behaviour for normal prose is unchanged. The lookahead fires only at positions where a macro prefix begins.
- **Critical Refinement — `prefix:(?!:)` for Block-Macro-Shared Prefixes**: Several macro prefixes (`image:`, `icon:`, `link:`, `anchor:`, `xref:`, `menu:`) also appear as block macro names in rules like `WORD "::" MACRO_TARGET [...]`. Using a plain `image:` lookahead broke these block macro rules because `image` itself could no longer be consumed as a WORD (since `image:` starts at position 0 of `image::logo.png`). The fix: use `image:(?!:)` for these shared prefixes so WORD stops only before a *single-colon* inline invocation and not before a double-colon block macro.
  - **Prefixes exclusive to inline use** (i.e., they never appear as block macro names): `footnote:`, `footnoteref:`, `indexterm:`, `kbd:[`, `btn:[`, `stem:[`, `asciimath:[`, `latexmath:[`, `pass:[` — use a plain `prefix:` lookahead.
  - **Prefixes shared with block macros**: `image:`, `icon:`, `link:`, `anchor:`, `xref:`, `menu:` — use `prefix:(?!:)`.
- **Behaviour Change — Unclosed Footnotes Now Always Hard Errors**: Previously, `footnote:[unclosed text` (missing `]`) was silently consumed as raw `WORD + COLON + LSQB + ...` tokens and produced a `Paragraph` AST node. The strict-mode `ASTSyntaxAuditor.visit_paragraph` then scanned paragraph text for the `footnote:[` pattern and raised "Unclosed inline footnote". In permissive mode, the malformed text just became a paragraph. After this fix, `footnote:` is a proper grammar terminal, so `footnote:[unclosed` is a hard grammar-level `UnexpectedInput`/`UnexpectedCharacters` in both strict and permissive modes. The friendly "Unclosed inline footnote" message is now detected in the `except UnexpectedInput` handler in `parse_to_ast()`, which scans the source lines for unclosed `footnote:[` and raises `AsciiDocSyntaxError` with the original diagnostic. The strict test case was updated accordingly to expect the error in both modes.


### 25. Block Title Dot-Space Disambiguation with Dot-Ordered Lists (Issue #122)
- **Problem**: When an ordered list item used dot syntax (such as `. First item\n. Second item`), the leading dot and space were parsed as a block title (`block_title: "." text_content _NEWLINE`) attached to the subsequent block rather than an ordered list item.
- **Cause**: In `grammar.lark`, `block_title.5: "." text_content _NEWLINE` allowed `text_content` to match leading whitespace (e.g. ` First item`), causing `. First item` to match both `block_title` and `olist_item`. Lark's Earley parser preferred the higher priority `block_title.5` branch.
- **What Didn't Work**:
  - Restricting `text_content` globally broke other inline rules that rely on leading whitespace or inline formatting.
  - Simply lowering `block_title` rule priority broke valid block titles (e.g. `.My Title`) preceding listings or admonitions.
- **Solution**:
  1. Defined a dedicated terminal `BLOCK_TITLE_PREFIX.10: /\.[^\s]/` that strictly requires a non-whitespace character immediately following the leading period.
  2. Updated `block_title.5: BLOCK_TITLE_PREFIX text_content? _NEWLINE`.
  3. In `AsciiDocTransformer.block_title()`, re-injected the matched non-whitespace character from `BLOCK_TITLE_PREFIX` back into the title's leading inline `Text` node while maintaining accurate starting column coordinates.

### 26. WORD Tokenizer URI Scheme Suffix Lookbehind Boundary (Issue #123)
- **Problem**: Words ending in characters that matched single-colon URI schemes (such as `Metadata:`, `Subdata:`, `Cartel:`) were prematurely split by the lexer into two tokens: `Meta` and `data:`, causing `UnexpectedCharacters` parse errors in standard paragraphs.
- **Cause**: In `grammar.lark`, the `WORD` terminal contained a negative lookahead `(?:mailto:|data:|tel:|sms:)` to avoid consuming URI schemes into plain words. Because there was no word boundary or lookbehind, whenever a word had `data:` or `tel:` as a suffix, the lookahead triggered inside the word.
- **What Didn't Work**:
  - Removing URI schemes from the lookahead caused valid standalone URIs (like `mailto:user@example.com` or `data:image/png;...`) to be eagerly eaten as plain `WORD` tokens rather than parsed into `Ref` link nodes.
- **Solution**: Added a negative lookbehind `(?<![a-zA-Z0-9])` before each single-colon URI scheme alternative (`(?<![a-zA-Z0-9])(?:mailto:|data:|tel:|sms:)`), ensuring the lookahead only matches when preceded by non-alphanumeric boundaries.

### 27. Backslash Inline Macro Escaping (Issue #124, Feature #113)
- **Problem**: Escaped inline macros (such as `\xref:target[label]` or `\link:url[label]`, and monospace spans like `\`\xref:target[]\``) were evaluated as active `Ref` AST nodes or crashed the catalog resolver during cross-reference lookup.
- **Cause**: Inline macros were parsed as grammar structures without checking whether an escaping backslash preceded them. In `InlineTransformer.text_content()`, backslashes were not tracked across macro boundaries.
- **Solution**:
  1. Captured the unmutated raw source representation of all inline macros in `_source_text` on the generated nodes.
  2. In `InlineTransformer.text_content()`, inspected the preceding child for trailing backslashes. If an odd count of backslashes precedes the macro, stripped one backslash and converted the macro into a literal `Text` node (or wrapped in a code `Span` if enclosed in monospace backticks `\`\macro:...\``). If an even count precedes it, stripped one backslash to represent the escaped backslash and preserved the active macro.
  3. Propagated source location coordinates to the enclosing `Span` and literal `Text` nodes.

### 28. Indented Continuation Lines in List Item Principal Text (Issue #125, reopened)
- **Problem**: Contiguous indented lines immediately following a list item marker (no blank line between) must be folded into the list item's **principal text**, not stored as a `Literal` block. The AsciiDoc spec ("Multiline principal text") is explicit: *"the principal text in a list item can span any number of lines as long as those lines are contiguous… This behavior holds even if the lines are indented."*
- **First (incorrect) fix**: Commit `5b59e74` kept the `indented_literal*` tail in all list item rules and appended the resulting `Literal(form="indented")` nodes to `ListItem.blocks`. This kept the list structurally intact (no fracture), but placed the continuation text in the wrong location per the spec.
- **What Didn't Work in the First Fix**: Appending to `blocks` rather than folding into `principal` is wrong because `blocks` is reserved for explicitly-attached blocks (via the `+` continuation operator). Contiguous indented lines with no blank line and no `+` are not attached blocks — they are continuation lines of the same principal text.
- **Correct Fix (grammar-level)**:
  1. Removed `indented_literal*` from `ulist_item.5`, `olist_item.5`, and `colist_item.5` in `grammar.lark`.
  2. Added a new rule `list_item_principal_content: text_content (_NEWLINE INDENTED_LITERAL_LEAD text_content)*` that captures the first-line text plus any number of contiguous indented continuation lines as a single CST node. The `INDENTED_LITERAL_LEAD` tokens (leading whitespace) are silently dropped.
  3. Updated all three item rules to use `list_item_principal_content _NEWLINE` as their content production.
  4. Added a `list_item_principal_content` transformer method in `block_transformer.py` that joins all `text_content` lists with `Text("\n")` separators and consolidates adjacent `Text` nodes — exactly the same approach used by the `paragraph` transformer for multi-line paragraphs.
  5. Simplified `ulist_item`, `olist_item`, and `colist_item` transformers to set `blocks=[]` (no `Literal` children to collect) and removed the `_merge_indented_literals()` calls from these paths.
- **Key Invariant Preserved**: A blank line between the list item line and an indented line still breaks list continuity (the blank terminates the list before the indented line is reached), so `* Item 1\n\n  indented\n* Item 2` correctly produces two separate lists with the indented line as a top-level literal block. That behavior is unchanged.

### 29. Human-Readable Syntax Error Diagnostics & Graceful ASG Resolution (Feature #78 Phase 1)
- **Problem**:
  1. Lark syntax error diagnostics exposed internal lexer/parser terminal names (`_NEWLINE`, `DLIST_MARKER_2`, `ATTR_LIST_CONTENT`, `SECTION_TITLE_LEAD`, `EQUALS`) and internal anonymous rules (`__ANON_*`) to end users.
  2. Missing cross-reference targets in `ASGResolver.visit_ref()` raised unhandled Python `KeyError` exceptions, crashing multi-file document compilation when targets were unresolved.
- **Solution**:
  1. Added `_TERMINAL_NAMES` translation dictionary in `lark_parser.py` mapping >70 internal Lark tokens to clear human-readable strings. Created `_format_expected_terminals()` which suppresses anonymous rules and formats expected token sets into user-friendly error messages in `AsciiDocSyntaxError`.
  2. Updated `ASGResolver.visit_ref()` to record structured warnings in `self.warnings` (`{"type": "unresolved_xref", "target": target_str, "message": f"Unresolved cross-reference: {target_str}"}`) and set `node.resolved_strategy = "unresolved"` instead of raising `KeyError`.
  3. Accumulated child warnings in `WorkspaceBuilder.warnings` to support permissive, graceful multi-document compilation.

### 30. Inline Formatting Delimiter Escaping (Task 7)
- **Problem**: Formatting delimiters preceded by backslashes (such as `\*bold*`, `\_italic_`, `\`code\``, `\#marked#`, `\^super^`, `\~sub~`, and unconstrained markers `\**bold**`, `\\__func__`) were parsed as active `Span` formatting nodes rather than literal text. Furthermore, Asciidoctor compatibility requires double-backslash unconstrained escaping (where `\\__func__` unescapes to plain text `__func__`) while double backslashes before constrained formatting (`\\*bold*`) resolves to a literal `\` followed by active bold formatting.
- **Solution**:
  1. Defined `SPAN_DELIMITERS` mapping `(variant, form)` tuples to opening/closing delimiter pairs for constrained and unconstrained `strong`, `emphasis`, `code`, `mark`, `superscript`, and `subscript`.
  2. In `InlineTransformer.text_content()`, when encountering a `Span` preceded by a `Text` node ending in `\`:
     - Calculated `trailing_slashes = len(nodes[-1].value) - len(nodes[-1].value.rstrip("\\"))`.
     - Evaluated escape condition:
       - Odd slash count (`trailing_slashes % 2 == 1`): `is_escaped = True`, `slashes_to_remove = (trailing_slashes + 1) // 2`.
       - Double backslash on unconstrained delimiters (`len(open_delim) > 1 and trailing_slashes == 2`): `is_escaped = True`, `slashes_to_remove = 2` (Asciidoctor compatibility for `\\__func__`).
       - Even slash count on constrained delimiters: `is_escaped = False`, `slashes_to_remove = trailing_slashes // 2`.
     - Removed `slashes_to_remove` from `nodes[-1].value` (popping empty nodes).
     - When `is_escaped`: decomposed `Span` into an opening `Text(open_delim)`, spliced `[*node.inlines, Text(close_delim)]` into `flat_children[i + 1 : i + 1]`, mapped precise bounding location coordinates to `open_node` and `close_node`, and replaced `node` with `open_node`.
  3. Subsequent loop iterations process nested inlines naturally and consolidate adjacent `Text` nodes into single continuous strings.

### 31. Multi-Line Verbatim `indented_literal`, Whitespace Blank Lines & Issue #141 Paragraph Priority
- **Problem**:
  1. Multi-line `indented_literal` blocks (`  line 1\n  line 2\n`) and relative-indented blocks (`    line 1\n      line 2\n`) were swallowed into a single `paragraph` block rather than parsed as `Literal(form="indented")`.
  2. Single-line `indented_literal` parsed its content through `text_content` (Pass 2 inline parser), turning `*bold*` into a `Span` instead of verbatim literal text.
  3. `"  indented\nNormal\n"` merged into a single `paragraph`, and whitespace-only lines (`"   \n"`) were swallowed inside `paragraph` via `RAW_LINE: /[^\n]+/` instead of acting as blank-line block separators.
  4. Multi-line paragraphs following a `Listing` block (Issue #141) split into separate single-line `Paragraph` nodes.
  5. Giving `paragraph` negative priority (`.-2`) exposed a pre-existing tie (`0 + 5n == 2*0 + 5n`) in `ulist` / `olist` / `colist` containers, causing mixed-depth list items (`*` followed by `**`) to split into separate `List` blocks in the CST, which `_merge_consecutive_lists` then flattened instead of nesting.
- **What Didn't Work**:
  - Relying on `_merge_indented_literals` post-parse failed because multi-line indented lines were already consumed as `paragraph` in Pass 1 (and post-parse merging cannot undo inline formatting or strip `min_indent` consistently).
  - Keeping `RAW_LINE: /[^\n]+/` allowed whitespace-only lines (`"   "`) to match `text_content` inside `paragraph`, defeating `blank_line: [INDENTED_LITERAL_LEAD] _NEWLINE` because `-2 > -4`.
  - Leaving `ulist: ulist_item+` at priority `0` tied single-container and multi-container parses when `paragraph.-2` shifted tree scores.
- **Solution**:
  1. Updated `grammar.lark` with `blank_line: [INDENTED_LITERAL_LEAD] _NEWLINE`, `paragraph.-2: paragraph_first_line _NEWLINE (text_content _NEWLINE)*` (`paragraph_first_line: text_content`), `indented_literal.-1: (INDENTED_LITERAL_LEAD INDENTED_LITERAL_LINE _NEWLINE)+`, and `INDENTED_LITERAL_LINE.-10: /[^ \t\n][^\n]*/` (raw verbatim terminal, bypassing Pass 2).
  2. Updated `_build_block_grammar()` to map `paragraph_first_line` to `PARA_FIRST_RAW_LINE.-10: /[^ \t\n][^\n]*/` (registered in `InlineTransformer._RAW_INLINE_TOKEN_TYPES` and `_TERMINAL_NAMES`) and tightened `RAW_LINE.-10` to `/[ \t]*[^ \t\n][^\n]*/` so whitespace-only lines cannot extend paragraphs.
  3. Assigned container priority `.-1` to `ulist`, `olist`, and `colist` (with `.5` on items) so `-1 + 5n > -k + 5n`, strictly preferring one cohesive list container over splitting mixed-depth items.
  4. Updated `BlockTransformer.indented_literal()` to expand tabs (`expandtabs(4)`), strip common `min_indent`, pass content through `_build_verbatim_inlines()`, and compute exact multi-line `Text.location` bounds; retired `_merge_indented_literals` and `literal_content`.

### Multiline Attribute Entry Continuations (`ATTR_CONT_LINE.15`, Issue #174)
- **Problem**: Single-line `attribute_entry.10` in `grammar.lark` terminated at the first `_NEWLINE`, leaving trailing ` \` or `+ \` in the attribute value and turning continuation lines (especially indented ones) into standalone `Paragraph` or `Literal` blocks.
- **Solution**:
  1. Added `ATTR_CONT_LINE.15: /[^\n]*[ \t]\\\n/` in `grammar.lark` before `// --- Inline Elements ---` (so `_build_block_grammar()` preserves it) and updated `attribute_entry.10` to `COLON ATTR_NAME [BANG] COLON [WHITESPACE] ATTR_CONT_LINE* [text_content] _NEWLINE`.
  2. In `AsciiDocTransformer.attribute_entry()`, merged `ATTR_CONT_LINE` tokens with `value_nodes`, folding soft-wrap (` \`) + leading `[ \t]+` into `" "` and hard-wrap (`+ \`) + leading `[ \t]+` into `"\n"`, while running `_parse_raw_inline_token()` on each continuation segment so `{attr}` references resolve across wrapped lines.
  3. Kept `<style>#<id>.<role>` shorthand parsing in `attribute_list` gated on `parse_style_shorthand=True` (`inline_attribute_list` passes `False`) and identifier-only style prefixes (`^[A-Za-z][A-Za-z0-9_-]*`) so inline link labels like `[https://example.com]` are never split on `.com` (Issue #176).

### 32. SPPF-to-CST Hot-Path Optimization (`earley_forest.visit`, Task 6.2)
- **Problem**: `cProfile` on `README.adoc` and `parse_inlines()` showed `lark.parsers.earley_forest.ForestVisitor.visit` consuming **53–57%** of standalone parse time (invoked twice per parse: once for `ForestSumVisitor` and once for `ForestToParseTree`). The overhead came from `deque`-backed iterator/generator dispatch (`next()`/`StopIteration`/`TypeError` on every node), `SymbolNode.children` re-sorting `OrderedSet` three times per node even when `len(_children) == 1`, `PackedData` object allocations, and `self.data[id(node)]` dictionary bookkeeping.
- **What Didn't Work**:
  - **Python call-stack recursion**: Rejected because deep right/left-recursive AsciiDoc lists and multi-line paragraphs can exceed Python's default recursion limit (`1000`).
  - **Monkeypatching `earley_forest.ForestToParseTree` globally**: Avoided because `lark.parsers.earley` binds `ForestToParseTree` at module import time and global patching affects unrelated Lark instances in-process.
  - **Bypassing `callbacks` (`PropagatePositions`)**: Rejected because `PropagatePositions` computes `Meta` (`line`, `column`, `end_line`, `end_column`, `start_pos`, `end_pos`) and handles `ExpandSingleChild`/`ChildFilter` shaping.
- **Solution**:
  1. Added `_fast_compute_priorities` and `_fast_forest_to_parse_tree` in `src/asciidoctrine/earley_optimizer.py` as explicit iterative stack machines (`list` stack with integer opcodes) that bypass `deque`/`iter`/`next`/`yield`/`PackedData`, skip `sorted()` when `len(sn._children) == 1`, and short-circuit remaining `PackedNode` derivations once the highest-priority derivation succeeds when `resolve_ambiguity=True`, while preserving cycle retreat (`on_cycle_retreat`) and `callbacks[pn.rule](...)` invocation.
  2. Hooked `parser_impl.parse` per-instance inside `optimize_earley_parser()` (guarded by `_check_sppf_capabilities()` and `ASCIIDOCTRINE_NO_EARLEY_OPT=1`, falling back to stock Lark with `RuntimeWarning` on missing internals).
  3. Result: `bin/bench.py --tier quick --compare tmp/bench_post_phase5_p2.json` improved geometric-mean parse speedup from `1.70x` to `2.36x` (end-to-end `1.67x` to `2.27x`) with `+0.0%` `ItemsDelta`.

### 33. `TABLE_CELL` Swallowing Closing `|===` Delimiters
- **Problem**: `TABLE_CELL.20` in `src/asciidoctrine/grammars/blocks.lark` began with `\|` without a `(?!===)` negative lookahead. Because `table_cell.100` outranks `section` and `paragraph`, the Earley parser preferred matching a closing `|===` delimiter as a `TABLE_CELL` starting with `===` whenever another `|===` appeared later in the document, merging two separate tables and any intervening sections into one table.
- **Solution**: Added `(?!===)` after the leading `\|` in `TABLE_CELL.20` (`\|(?!===)(.*?)...`), ensuring `|===` can only match `TABLE_DELIM`. Also unescaped `\|` to `|` in `BlockTransformer.table_cell()`.

### 34. End-of-Line `INLINE_BREAK`, Monospace vs. Flow IndexTerm Priority, and Code-Span Masking in `ASTSyntaxAuditor` (Issues #197, #198, #199)
- **Problem**:
  1. `INLINE_BREAK.15: " +"` in `src/asciidoctrine/grammars/inlines.lark` lacked an end-of-line anchor, so mid-line `" +"` inside monospace spans (`` `1/2 + 3/4` ``) or formatted prose (`*Sum:* a + b`) outranked `monospace.10` / `MONOSPACE_TEXT` and emitted unintended `Break` (`<br>`) nodes while leaving orphaned backticks.
  2. Flow index terms (`inline_indexterm_flow_double.20: "((" text_content "))"`, `inline_indexterm_flow_triple.30: "(((" text_content ")))"`) outscored `monospace.10` (`10`) when paired with zero-cost `BACKTICK` (`0`) fallback tokens in `?base_inline`, turning code spans like `` `((a+b))` `` and `` `sqrt((x))` `` into `IndexTerm` nodes and mispairing adjacent backtick spans on the same line.
  3. `ASTSyntaxAuditor.visit_paragraph()` concatenated all descendant `Text` nodes via `child.walk()`—including `Text` inside `Span(variant="code")`—causing valid code spans like `` `[0, 1)` ``, `` `image::logo.png` ``, `` `[[unclosed` ``, and `` `::` `` to fail `strict=True` parsing.
- **What Didn't Work**:
  - Raising `monospace` priority alone without penalizing bare `BACKTICK` in `?base_inline` still allowed a single code span containing multiple `.10` macro-like substrings (`N * 10 > monospace_priority`) to split into two bare `BACKTICK` tokens wrapping active macro AST nodes.
  - Anchoring `INLINE_BREAK` to `(?=\r?\n|\Z)` without guarding suffix-trimming in `AsciiDocTransformer._parse_raw_inline_token()` risked slicing a >32-character line right after a mid-line `" +"`, fabricating a false end-of-input `" +"` at the end of `middle`.
  - Dropping `Span(variant="code")` to an empty string `""` in `ASTSyntaxAuditor.visit_paragraph()` could expose trailing prose (`::` after a code span) as if it began at column 1.
- **Solution**:
  1. Anchored `INLINE_BREAK.15: / \+(?=\r?\n|\Z)/` in `inlines.lark` and advanced `cut_s` past any trailing `" +"` slice in `AsciiDocTransformer._parse_raw_inline_token()`.
  2. Aligned inline priorities with AsciiDoc substitution order (`inline_pass_macro.30` / `inline_triple_plus.30` > `monospace.25` / `unconstrained_monospace.25` > `inline_indexterm_macro.10` > `inline_indexterm_flow_triple.6` > `inline_indexterm_flow_double.4`), wrapped bare fallback `BACKTICK` in `raw_backtick.-50: BACKTICK` so matched backtick spans always win while unmatched lone backticks still parse cleanly, and unescaped backslash-prefixed macro patterns (`\xref:...`, `\link:...`) inside `monospace_content` / `unconstrained_monospace_content` to preserve Issue #124 compatibility now that `monospace.25` wins directly over `inline_xref.10`.
  3. Replaced `child.walk()` in `ASTSyntaxAuditor.visit_paragraph()` with `_extract_non_code_text()`, masking `Span(variant="code")` subtrees as `"\ufffc"` while continuing to audit non-code inline formatting (`[This is *bold with [unbalanced* bracket`).

### 35. Document Header Block Comments, Contiguous Pre-Title Attributes & Comment vs. Author Priority
- **Problem**:
  1. `document_header_with_body` in `src/asciidoctrine/grammars/blocks.lark` only allowed `(comment | blank_line)*` before `document_header`, and `document_header` only allowed `document_title (attribute_entry | author_rev_line)*`. Any document beginning with a delimited comment block (`////` or `//////`), contiguous pre-title attribute entries (`:pre-attr: yes\n= Title`), or comments between header attribute lines failed `document_header_with_body` and silently fell back to `body_only` (`doc.header is None`).
  2. Meanwhile, `parse_header()` in `src/asciidoctrine/header.py` hardcoded `stripped == "////"` before the title, closed post-title / post-header block comments on *any* `>= 4`-slash delimiter instead of the exact opening delimiter length, and failed to terminate an attribute-only header when a blank line separated `:pre-attr: yes` from a later `= ...` line.
- **What Didn't Work**:
  - Adding `attribute_entry` directly to the leading `(comment | outer_comment_block | blank_line)*` prefix of `document_header_with_body` would permit blank lines between `:pre-attr: yes` and `= Title` (violating the AsciiDoc spec rule that the first blank line after header start terminates the header) and create Earley ambiguity with pre-title attributes inside `document_header`.
  - Allowing `comment` alongside `author_rev_line` inside `document_header` at equal priority (`0`) creates SPPF ambiguity because `WORD` in `shared.lark` permits `/` characters (`"//"` tokenizes as both anonymous `"//"` in `comment` and `WORD` in `author_rev_line`).
- **Solution**:
  1. Kept `(comment | outer_comment_block | blank_line)*` strictly for pre-header trivia in `document_header_with_body`, and structured `document_header` as `(attribute_entry (comment | outer_comment_block)*)* document_title (attribute_entry | comment | outer_comment_block | author_rev_line)*` so pre-title attributes remain contiguous (no `blank_line`) with zero prefix ambiguity.
  2. Assigned `comment.10` and `author_rev_line.-1` in `blocks.lark` so `// ...` lines inside `document_header` unambiguously resolve as `comment`, and excluded `Comment` nodes when computing `Header.location` in `AsciiDocTransformer.document_header()` (also honoring negated `:!attr:` entries in `Header.attributes`).
  3. Unified `header.py` (`parse_header` and `_has_remaining_body`) to track exact opening block-comment delimiter strings (`>= 4` slashes) and end titleless attribute headers at the first blank line.

### 36. Two-Pass Block/Inline Split, Plain-Prose Fast Path & Static `FIRST₁` Earley Pruning (`d354ddc`)
- **Problem**: Single-pass parsing ran all inline rules (`bold`, `italic`, `monospace`, `URI`, inline macros) across every line during block-level Earley parsing, causing severe chart explosion (`Items`) on large documents and plain prose.
- **What Didn't Work**:
  - Trimming individual inline rule priorities alone still forced Earley to predict every inline non-terminal at every character column of every paragraph and table cell.
  - Running Pass-2 inline parsing with a fresh transformer lost document/block attributes and produced line-local `1`-based coordinates instead of document-absolute coordinates.
- **Solution**:
  1. Split parsing into **Pass 1 (block-only)** emitting raw `RAW_LINE` / `PARA_FIRST_RAW_LINE` / `DLIST_TERM_TEXT_2..5` tokens and **Pass 2 (inline-only)** invoked lazily per raw text span via `AsciiDocTransformer._parse_raw_inline_token()` reusing the active transformer instance and shifting coordinates with `_shift_node_locations()`.
  2. Added an O(N) trigger-character bypass (`_INLINE_TRIGGER_RE` + prefix/suffix trigger-free trimming) so plain prose skips Earley entirely and returns `Text` nodes directly.
  3. Added static 1-character `FIRST₁` pre-indexing (`_regex_first_chars` and character-indexed `pred_cache` tables) in `earley_optimizer.py` to prune impossible Earley predictions in O(1), yielding **~18×** end-to-end speedup (and **>1,400×** on plain-prose `parse_inlines()`).

### 37. Modular `grammars/*.lark` Split & Two-Pass Assembly (`992c9c0`, Issue #187)
- **Problem**: Keeping all block rules, inline rules, shared terminals, and Pass-1 overrides inside one monolithic `grammar.lark` separated by a fragile `# // --- Inline Elements ---` string-slice comment made rules hard to reason about and easy to misplace across Pass 1 vs. Pass 2.
- **Solution**:
  1. Split `grammar.lark` into four explicit EBNF modules under `src/asciidoctrine/grammars/`: `shared.lark` (common terminals), `blocks.lark` (Pass-1 block grammar), `pass1_bindings.lark` (Pass-1 raw-line & block-macro bindings), and `inlines.lark` (Pass-2 inline grammar).
  2. Assembled Pass-1 (`blocks + pass1_bindings + shared`) and Pass-2 (`inlines + shared`) dynamically in `src/asciidoctrine/grammar.py` (with custom URI scheme injection and cache key validation), eliminating fragile marker-comment slicing.

### 38. Pass-2 `ExtensionInline` Dynamic Injection & `WORD` Negative-Lookahead Sync (Task 8.17)
- **Problem**: Post-parse `_inline_macro_re` scanning inside `SemanticResolver.visit_text()` lost exact `SourceSpan`s, ignored AsciiDoc `\` macro escapes, and mutated `InlineNode.name`. Conversely, matching arbitrary `word:target[...]` unconditionally in `inlines.lark` would misparse prose like `dict:str[int]` and inflate Earley charts for every document.
- **What Didn't Work**:
  - Adding only `CUSTOM_INLINE_MACRO_PREFIX.5: /(?<![a-zA-Z0-9_-])(?:badge):(?!:)/` and `inline_extension.10` in `load_inline_grammar()` left backslash-escaped `\badge:v2.0[color=green]` broken: because `WORD` in `shared.lark` permits `\` and only stops before built-in macro prefixes in its negative lookahead, the lexer greedily consumed `\badge` as a single 6-character `WORD` token before `CUSTOM_INLINE_MACRO_PREFIX` was ever reached, leaving the literal `\` intact.
  - Using a naive `[^)]+` regex to patch `WORD:` failed because `WORD:`'s existing lookahead contains nested closing parentheses (`(?!:)`, `(?<![a-zA-Z0-9])`).
- **Solution**:
  1. In `grammar.load_inline_grammar(..., extra_inline_macros=...)`, when `extra_inline_macros` is `None`/empty, return the unmodified grammar string so default Earley chart size has **`ItemsDelta == +0.0%`**.
  2. When custom names are registered (validated, deduplicated, filtered against `BUILTIN_INLINE_MACROS`, sorted longest-first), inject `prefix_re = (?<![a-zA-Z0-9_-])(?:...):(?!:)` into **both** `CUSTOM_INLINE_MACRO_PREFIX.5` and `WORD`'s negative lookahead (matching up to `))[^ `), and prepend `inline_extension | ` to `?base_inline:`.
  3. `InlineTransformer.inline_extension` emits typed `ExtensionInline(kind, target, attributes)` with `_source_text` and exact `_set_location_from_children()` spans, so `\` escapes flow automatically through `_handle_macro_escape()` and `mybadge:foo[]` / `badge::foo[]` remain untouched.




### 39. Slotted `OrderedSet`, Lazy `SymbolNode.paths` & `node.priority` Slot-Memoized Ambiguity Gating (`10aac4a`, `98132d5`, Issues #200 & #201)
- **Problem**: Post-Gate-IX `cProfile` showed ~20% of `fast_parse` spent in `lark.utils.OrderedSet` + `SymbolNode.__init__` (allocating two `OrderedSet` instances with `__dict__` per `SymbolNode`, even though `SymbolNode.paths` is unused without Joop Leo transitives) and ~17% in `_fast_compute_priorities()` walking the entire SPPF even on unambiguous subtrees.
- **What Didn't Work**:
  - Calling `_fast_compute_priorities(sn, shared_visited)` lazily per ambiguous `SymbolNode` with `call_visited: set[int]` + `shared_visited: set[int]` (to avoid poisoning cycle-tainted `-inf` nodes across calls) was ~flat (`0.993x` geomean standalone): on AsciiDoc block structures (`long_ulist`, `long_dlist`, `large_table`, `repo_readme`), an ambiguous node near the SPPF root reaches ~100% of SPPF nodes while paying double hash-set lookups per node.
- **Solution**:
  1. **PR 1 (`_FastOrderedSet` + `_FastStableSymbolNode`):** Replaced `parser_impl.Set` with a `__slots__ = ("d",)` `_FastOrderedSet` (`{}` empty-init fast-path instead of `dict.fromkeys(())`) and `parser_impl.SymbolNode` with `_FastStableSymbolNode` (`self.paths = None`, `self.paths_loaded = True` until `add_path()`), yielding **1.09x** standalone parse speedup and **-13.9%** peak `tracemalloc` heap.
  2. **PR 2 (`node.priority != -inf` C-slot memoization):** Because every `SymbolNode`/`PackedNode` initializes `self.priority = float("-inf")` in `__slots__` while `TokenNode.priority` is finite, checking `node.priority != _NEG_INF` directly replaces *both* the 50K-element `visited: set[int]` and `type(child) is not TokenNode` checks (`cycle_seen: set[int]` is allocated lazily only if `id(node) in visiting` detects a cycle). Combined with PR 1, this delivered **1.21x** geomean parse speedup and **-22.7%** peak heap (`25.79 -> 19.94 MiB`), guarded by upstream-incorporation tripwires (`_lark_has_pr1_ordered_set_and_lazy_paths()`, `_lark_has_pr2_ambiguity_gated_sum_visitor()`).

### 40. Four-PR Zero-Conflict Upstream Lark Split, `Item` Hash Identity & Lazy Originator Indexing (`lark-parser/lark#1787`–`#1790`, Issues #200–#204)
- **Problem**: Preparing our Earley/SPPF optimizations for upstream `lark-parser/lark` required decomposing overlapping visitor and chart optimizations into 4 branches that merge conflict-free in any order, win standalone across both ambiguous AsciiDoc/EBNF and unambiguous JSON/Python grammars, and stack monotonically across all $2^4 = 16$ combinations with minimal diff LOC.
- **What Didn't Work**:
  - Bundling `ForestSumVisitor` and `ForestToParseTree` in one PR conflicted with PR 2 in `earley_forest.py`; splitting PR 2 (`ForestSumVisitor` only, `#1784`/`#1788`) from PR 3 (`ForestToParseTree` only, `#1785`/`#1789`) eliminated all merge conflicts across the 4 branches.
  - Eagerly building per-column `waiting[expect]` dicts in `earley.py` / `xearley.py` (`#1786` v1) regressed small-column grammars (`json_earley` dropped to `0.83x`) due to dict allocation overhead on columns with `< 10` items.
  - Using a custom `_hash = base_hash ^ (start * 1000003)` in `Item.from_state()` while `Item.__init__` kept `hash((self.s, self.start, self.rule))` broke `a == b => hash(a) == hash(b)` whenever `xearley.py` `%ignore` carry-over constructed `Item(item.rule, item.ptr, item.start)`, duplicating chart items and inflating heap (`1,493 -> 1,637 KiB`).
  - Ablating `_ItemState` or symbol interning (`intern_sym`) out of PR 4 collapsed `right_rec_chain` (`1.33x -> 1.00x`) because `load_grammar` allocates distinct `NonTerminal` instances per rule occurrence; similarly, writing `orig.expect is item_s or (orig.expect is not None and orig.expect == item_s)` still invoked `Symbol.__eq__` on every non-matching item unless guarded by `orig._state is None`.
- **Solution**:
  1. Split into 4 zero-conflict upstream PRs (`+315` combined net LOC): **#1787** slotted `OrderedSet` + lazy `SymbolNode.paths` (`+6` net LOC), **#1788** iterative ambiguity-gated `ForestSumVisitor` (`+79` LOC), **#1789** iterative `ForestToParseTree` (`+90` LOC), and **#1790** `_ItemState` with `intern_sym` + `orig._state is None` pointer-identity originator checks + lazy frozen-column `waiting_by_col` (`len(col) >= 64`) + `Symbol.is_term` + `id(exp)`-keyed `xearley` `match_cache` (`+140` net LOC).
  2. Unified `Item.__init__` and `Item.from_state` hash formulas and preserved `_state` via `item.copy()` on `xearley` `%ignore` carry-over, achieving **2.008x** combined geomean speedup and **-24.6%** peak `tracemalloc` heap with strict monotonicity across all 32 edges of the 16-configuration subset lattice (#204), guarded locally by `_lark_has_pr1_..`–`_lark_has_pr4_..` runtime tripwires and CI canaries.
