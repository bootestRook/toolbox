"""Literal, token and in-order fuzzy search for native Chinese catalog names."""
import re


def matches(row, query):
    hay = ''.join(str(row.get(k, '')) for k in ('name', 'itemName', 'id', 'key', 'category')).casefold()
    tokens = re.split(r'\s+', query.strip().casefold())
    for token in tokens:
        if token in hay:
            continue
        chars = iter(hay)
        if not all(any(c == wanted for c in chars) for wanted in token):
            return False
    return True
