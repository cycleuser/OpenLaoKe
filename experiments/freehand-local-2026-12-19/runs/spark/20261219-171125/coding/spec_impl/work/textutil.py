"""textutil module: slugify implementation."""

from __future__ import annotations

import re


def slugify(text: str) -> str:
    """Lowercase the text, replace non-ASCII letters/digits with dashes,
    collapse runs of dashes into a single dash, and strip leading/trailing
    dashes.
    """
    text = text.lower()
    text = re.sub(r"[^a-z0-9]", "-", text)
    text = re.sub(r"-+", "-", text)
    text = text.strip("-")
    return text


if __name__ == "__main__":
    # Print the five example outputs from SPEC.md.
    examples = [
        ("Hello, World!", "hello-world"),
        ("  Multiple   Spaces  ", "multiple-spaces"),
        ("A--B__C", "a-b-c"),
        ("!!!", ""),
        ("Model 1.7B Q4", "model-1-7b-q4"),
    ]
    for input_text, expected in examples:
        print(slugify(input_text), "=>", expected)
