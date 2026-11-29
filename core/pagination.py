from __future__ import annotations

from dataclasses import dataclass


@dataclass
class PageProfile:
    """Konfiguration für Normseiten- oder DIN-5008-Brief-Berechnung."""

    mode: str = "normseite"  # "normseite" | "brief"
    chars_per_page: int = 1800
    letter_first_page_chars: int = 1200
    letter_follow_page_chars: int = 1800

    def first_limit(self) -> int:
        if self.mode == "brief":
            return max(200, self.letter_first_page_chars)
        return max(200, self.chars_per_page)

    def follow_limit(self) -> int:
        if self.mode == "brief":
            return max(200, self.letter_follow_page_chars)
        return max(200, self.chars_per_page)


@dataclass
class PaginationStats:
    """Ergebnis der Live-Seitenberechnung für Editor und Statusleiste."""

    total_chars: int
    total_pages: int
    current_page: int
    exact_pages: float
    break_offsets: list[tuple[int, int]]  # [(char_offset, neue_seitennummer), ...]
    mode: str = "normseite"


def compute_pagination(
    text: str,
    cursor_pos: int,
    profile: PageProfile,
) -> PaginationStats:
    """Berechnet Seitenumbrüche, aktuelle Seite und exakte Normseiten-Zahl."""
    total_chars = len(text)
    first_lim = profile.first_limit()
    follow_lim = profile.follow_limit()

    break_offsets: list[tuple[int, int]] = []
    if total_chars > first_lim:
        offset = first_lim
        page_num = 2
        while offset < total_chars:
            break_offsets.append((offset, page_num))
            offset += follow_lim
            page_num += 1

    total_pages = len(break_offsets) + 1

    # Aktuelle Seite anhand der Cursor-Position bestimmen
    pos = max(0, min(cursor_pos, total_chars))
    current_page = 1
    for brk_offset, page_num in break_offsets:
        if pos >= brk_offset:
            current_page = page_num
        else:
            break

    # Exakte Seitenanzahl (z. B. 1,4 Normseiten)
    if total_chars == 0:
        exact_pages = 0.0
    elif total_chars <= first_lim:
        exact_pages = total_chars / first_lim
    else:
        exact_pages = 1.0 + (total_chars - first_lim) / follow_lim

    return PaginationStats(
        total_chars=total_chars,
        total_pages=total_pages,
        current_page=current_page,
        exact_pages=exact_pages,
        break_offsets=break_offsets,
        mode=profile.mode,
    )