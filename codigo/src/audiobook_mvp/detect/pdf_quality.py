from __future__ import annotations


def looks_scanned(page_texts: list[str], min_chars_per_page: int = 40, min_total_chars: int = 400) -> bool:
    total = sum(len(t.strip()) for t in page_texts)
    good_pages = sum(len(t.strip()) >= min_chars_per_page for t in page_texts)
    if total < min_total_chars:
        return True
    if good_pages == 0:
        return True
    return False
