import json
import os

from asciidoctrine import parse_ast, serialize_to_asg


def run_examples():
    examples_dir = "examples"
    if not os.path.exists(examples_dir):
        print(f"Directory '{examples_dir}' not found.")
        return

    for filename in os.listdir(examples_dir):
        if filename.endswith(".adoc"):
            filepath = os.path.join(examples_dir, filename)
            print(f"--- Parsing {filename} ---")
            with open(filepath, encoding="utf-8") as f:
                source = f.read()

            try:
                ast = parse_ast(source)
                print(json.dumps(serialize_to_asg(ast), indent=2))
            except Exception as e:
                print(f"Error parsing {filename}: {e}")
            print("\n")


if __name__ == "__main__":
    run_examples()
