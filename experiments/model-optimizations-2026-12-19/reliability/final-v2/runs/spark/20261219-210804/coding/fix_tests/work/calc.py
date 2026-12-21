"""Small arithmetic helpers."""


def add(a, b):
    return a + b


def mean(values):
    total = sum(values)
    return total / len(values)


def clamp(value, low, high):
    if value < low:
        return high
    if value > high:
        return low
    return value
