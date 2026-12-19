# textutil.slugify

Implement `slugify(text: str) -> str` in `textutil.py` following these rules, in
this order:

1. Lowercase the text.
2. Replace every character that is not an ASCII letter or digit with a dash.
3. Collapse runs of dashes into a single dash.
4. Strip leading and trailing dashes.

Examples:

| input | output |
|---|---|
| `Hello, World!` | `hello-world` |
| `  Multiple   Spaces  ` | `multiple-spaces` |
| `A--B__C` | `a-b-c` |
| `!!!` | `` (empty string) |
| `Model 1.7B Q4` | `model-1-7b-q4` |

Keep it dependency free: standard library only. Do not change the file name.
