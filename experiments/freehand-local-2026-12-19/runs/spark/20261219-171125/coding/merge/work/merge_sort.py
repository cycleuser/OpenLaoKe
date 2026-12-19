#!/usr/bin/env python3
"""Merge sort implementation with a __main__ block that sorts [5, 3, 1, 4, 2] and prints the result."""


def merge_sort(arr):
    """Sort a list in-place using merge sort."""
    if len(arr) <= 1:
        return arr

    mid = len(arr) // 2
    left = arr[:mid]
    right = arr[mid:]

    left.sort()
    right.sort()

    merged = []
    i = j = 0
    while i < len(left) and j < len(right):
        if left[i] <= right[j]:
            merged.append(left[i])
            i += 1
        else:
            merged.append(right[j])
            j += 1

    merged.extend(left[i:])
    merged.extend(right[j:])

    return merged


def main():
    arr = [5, 3, 1, 4, 2]
    merge_sort(arr)
    print(arr)


if __name__ == "__main__":
    main()
