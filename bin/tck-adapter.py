#!/usr/bin/env python3
"""
TCK Adapter for AsciiDoctrine.
Converts AsciiDoc source to TCK-compliant ASG JSON.
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any

from asciidoctrine import parse_to_ast
from asciidoctrine.resolver import ASGResolver, clean_asg_for_tck


def main() -> None:
    try:
        # Read from stdin
        input_data = sys.stdin.read()
        if not input_data:
            return

        payload = json.loads(input_data)
        contents: str = payload.get("contents", "")
        parse_type: str = payload.get("type", "block")

        # Check if we should include locations (default: False for TCK comparison)
        include_locations = (
            os.environ.get("TCK_INCLUDE_LOCATIONS", "false").lower() == "true"
        )

        # Ensure trailing newline to satisfy parser requirements
        if contents and not contents.endswith("\n"):
            contents += "\n"

        # Invoke the parser
        ast = parse_to_ast(contents)

        # Transform AST to ASG
        resolver = ASGResolver()
        asg = resolver.resolve(ast, include_locations=include_locations)

        output: Any
        if parse_type == "inline":
            # For inline type, TCK expects a list of inlines.
            if asg.get("blocks") and asg["blocks"][0].get("name") == "paragraph":
                output = clean_asg_for_tck(
                    asg["blocks"][0]["inlines"], include_locations=include_locations
                )
            else:
                output = []
        else:
            # Block type
            output = clean_asg_for_tck(asg, include_locations=include_locations)

        result_json = json.dumps(output)

        print(result_json)
        sys.exit(0)

    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
