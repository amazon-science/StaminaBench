"""Small text helpers shared by the core sections (describe.py) and the features' texts."""

from typing import List


def and_list(items: List[str], word: str = "and") -> str:
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + f" {word} " + items[-1]


def quoted(items) -> List[str]:
    return [f"`{i}`" for i in items]


def ticks_text(n: int) -> str:
    return "1 tick" if n == 1 else f"{n} ticks"
