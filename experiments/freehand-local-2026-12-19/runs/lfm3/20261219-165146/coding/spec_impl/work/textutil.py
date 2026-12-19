def slugify(text: str) -> str:
    # 1. Lowercase the text.
    text = text.lower()
    
    # 2. Replace every character that is not an ASCII letter or digit with a dash.
    import re
    # Keep only ASCII letters (a-z, A-Z but already lowercased), digits (0-9), and replace others with dash.
    result = []
    for char in text:
        if ('a' <= char <= 'z') or ('0' <= char <= '9'):
            result.append(char)
        else:
            result.append('-')
    
    slug = ''.join(result)
    
    # 3. Collapse runs of dashes into a single dash.
    # Replace sequences of one or more '-' with a single '-'.
    slug = re.sub(r'-+', '-', slug)
    
    # 4. Strip leading and trailing dashes.
    slug = slug.strip('-')
    
    return slug

if __name__ == "__main__":
    examples = [
        "Hello, World!",
        "  Multiple   Spaces  ",
        "A--B__C",
        "!!!",
        "Model 1.7B Q4"
    ]
    for ex in examples:
        print(f"slugify({ex!r}) -> {slugify(ex)!r}")
