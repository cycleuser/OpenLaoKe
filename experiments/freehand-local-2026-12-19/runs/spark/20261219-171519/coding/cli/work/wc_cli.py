#!/usr/bin/env python3
import sys
import argparse


def main():
    parser = argparse.ArgumentParser(description="Word count CLI.")
    parser.add_argument("--sep", default=" ", help="Separator between words (default: space)")
    parser.add_argument("--upper", action="store_true", help="Uppercase each word")
    args = parser.parse_args()

    words = sys.stdin.read().split()
    joined = "".join(word.upper() if args.upper else word for word in words)
    print(joined.join(args.sep))


if __name__ == "__main__":
    main()
