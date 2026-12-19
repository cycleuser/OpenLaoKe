"""Tiny report tool kept in one file."""


def load_rows():
    return [("north", 10), ("south", 6), ("north", 4)]


def total(rows):
    return sum(amount for _region, amount in rows)


def by_region(rows):
    result = {}
    for region, amount in rows:
        result[region] = result.get(region, 0) + amount
    return result


def render():
    rows = load_rows()
    parts = [f"total: {total(rows)}"]
    for region in sorted(by_region(rows)):
        parts.append(f"{region}: {by_region(rows)[region]}")
    return "\n".join(parts)


if __name__ == "__main__":
    print(render())
