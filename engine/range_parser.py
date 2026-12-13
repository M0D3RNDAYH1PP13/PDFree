"""Page range parsing and contiguous span helpers."""

from __future__ import annotations

from typing import Iterable


def parse_page_ranges(spec: str, max_pages: int) -> list[list[int]]:
    """
    Parse semicolon-separated groups of 1-based page ranges into 0-based index lists.

    Example:
        '1-3; 4, 6-8' -> [[0, 1, 2], [3, 5, 6, 7]]
    """
    if max_pages < 1:
        raise ValueError("Document has no pages.")

    groups: list[list[int]] = []
    for raw_group in spec.split(";"):
        raw_group = raw_group.strip()
        if not raw_group:
            continue
        indices: list[int] = []
        for token in raw_group.split(","):
            token = token.strip()
            if not token:
                continue
            if "-" in token:
                parts = token.split("-", 1)
                if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
                    raise ValueError(f"Invalid page range syntax '{token}'.")
                try:
                    start = int(parts[0].strip())
                    end = int(parts[1].strip())
                except ValueError as exc:
                    raise ValueError(f"Non-numeric page range '{token}'.") from exc
                if start < 1 or end > max_pages or start > end:
                    raise ValueError(f"Invalid page range '{token}' (valid: 1–{max_pages}).")
                indices.extend(range(start - 1, end))
            else:
                try:
                    page_num = int(token)
                except ValueError as exc:
                    raise ValueError(f"Non-numeric page number '{token}'.") from exc
                if page_num < 1 or page_num > max_pages:
                    raise ValueError(f"Page {page_num} out of bounds (valid: 1–{max_pages}).")
                indices.append(page_num - 1)
        if indices:
            groups.append(indices)

    if not groups:
        raise ValueError("No valid page ranges provided.")
    return groups


def group_contiguous(indices: Iterable[int]) -> list[tuple[int, int]]:
    """Collapse consecutive ascending indices into inclusive (start, end) spans."""
    spans: list[tuple[int, int]] = []
    for idx in indices:
        if spans and idx == spans[-1][1] + 1:
            spans[-1] = (spans[-1][0], idx)
        else:
            spans.append((idx, idx))
    return spans
