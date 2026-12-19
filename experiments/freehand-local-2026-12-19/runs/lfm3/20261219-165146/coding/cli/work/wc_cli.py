#!/usr/bin/env python3
"""Word concatenation CLI tool.

Reads words from stdin, joins them with a separator (default space),
and optionally uppercases each word when --upper is passed.
"""

import argparse
import sys


def main():
    parser = argparse.ArgumentParser(description="Concatenate words from stdin.")
    parser.add_argument(
        "--sep",
        default=" ",
        help="Separator between input words (default: space).",
    )
    parser.add_argument(
        "--upper",
        action="store_true",
        help="Uppercase each word in the output.",
    )
    args = parser.parse_args()

    # Read all tokens from stdin, stripping whitespace.
    words = [line.strip() for line in sys.stdin if line.strip()]

    # Join with the specified separator.
    result = sep_join(words, args.sep)

    # Optionally uppercase.
    if args.upper:
        result = result.upper()

    print(result)


def sep_join(words, sep):
    """Join a list of words into a single string using `sep`."""
    return sep.join(words)


if __name__ == "__main__":
    main()
