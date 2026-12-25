"""
Local TCK Harness Runner.

Runs every *-input.adoc / *-output.json pair under tests/tck_harness/
against the parser's serialize_to_asg() output (with location fields stripped),
mirroring the structure of the official TCK tests in test_tck.py.

The expected output files include ``location`` data as a documentation aid;
they are removed before comparison so the test focuses on structural accuracy.
"""

import glob
import json
import os
from typing import cast

import pytest

from asciidoctrine import parse_ast, resolve
from asciidoctrine.asg_serializer import clean_asg_for_tck, serialize_to_asg

pytestmark = pytest.mark.functional
HARNESS_DIR = os.path.join("tests", "tck_harness", "tests")


def get_local_tck_tests() -> list[str]:
    pattern = os.path.join(HARNESS_DIR, "**", "*-input.adoc")
    adoc_files = glob.glob(pattern, recursive=True)
    return sorted([os.path.relpath(f, HARNESS_DIR) for f in adoc_files])


@pytest.mark.parametrize("adoc_path", get_local_tck_tests())
def test_local_tck(adoc_path: str) -> None:
    input_path = os.path.join(HARNESS_DIR, adoc_path)
    output_path = input_path.replace("-input.adoc", "-output.json")
    config_path = input_path.replace("-input.adoc", "-config.json")

    parse_type = "block"
    if os.path.exists(config_path):
        with open(config_path, encoding="utf-8") as f:
            cfg = json.load(f)
            parse_type = cfg.get("type", "block")
    else:
        # Normalize to forward slashes before matching: os.path.relpath emits
        # backslash separators on Windows, so a literal "inline/" check would
        # never match and inline tests would silently run in block mode.
        normalized = adoc_path.replace(os.sep, "/")
        if "inline/" in normalized:
            parse_type = "inline"

    with open(input_path, encoding="utf-8") as f:
        source = f.read()

    with open(output_path, encoding="utf-8") as f:
        expected = clean_asg_for_tck(json.load(f))

    ast = parse_ast(source)
    resolved = resolve(ast, assign_section_ids=False)
    asg = cast(dict, serialize_to_asg(resolved))

    if parse_type == "inline":
        if asg.get("blocks") and asg["blocks"][0].get("name") == "paragraph":
            actual = clean_asg_for_tck(asg["blocks"][0].get("inlines", []))
        else:
            actual = []
    else:
        actual = clean_asg_for_tck(asg)

    assert actual == expected, (
        f"Local TCK test failed: {adoc_path}\n"
        f"Expected:\n{json.dumps(expected, indent=2)}\n"
        f"Actual:\n{json.dumps(actual, indent=2)}"
    )
