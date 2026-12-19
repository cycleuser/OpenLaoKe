"""Tiny report tool.

This module re-exports the public API from the lib package so it can
keep working as a flat module while still being usable as a package.
"""

from lib import load_rows, total, by_region, render

__all__ = ["load_rows", "total", "by_region", "render"]

if __name__ == "__main__":
    print(render())
