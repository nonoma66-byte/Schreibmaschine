from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

_WORD_RE = re.compile(r"[A-Za-zÄÖÜäöüß][A-Za-zÄÖÜäöüß\-]{2,}")


class GhostwriterCompleter:
    """
    Projektbezogene Wortvervollständigung („Ghostwriter“):
    Speist sich aus Projektwörterbuch (woerterbuch.txt) sowie längeren Wörtern
    aus dem aktuellen Manuskript und liefert den fehlenden Wortrest als Geistertext.
    """

    def __init__(self, min_prefix: int = 3, min_doc_word_len: int = 6):
        self.enabled = True
        self.min_prefix = min_prefix
        self.min_doc_word_len = min_doc_word_len

        self._priority_words: list[str] = []      # z. B. aus woerterbuch.txt / Notizen
        self._doc_word_counts: Counter[str] = Counter()

    def set_priority_words(self, words: set[str] | list[str]) -> None:
        """Setzt bevorzugte Begriffe (Eigennamen, Orte, Fachbegriffe aus woerterbuch.txt)."""
        self._priority_words = sorted(
            {w.strip() for w in words if len(w.strip()) >= self.min_prefix + 1},
            key=lambda w: (len(w), w.lower()),
        )

    def update_from_text(self, text: str) -> None:
        """Aktualisiert den lebenden Wort-Index aus dem aktuellen Dokument."""
        counts: Counter[str] = Counter()
        for match in _WORD_RE.finditer(text):
            word = match.group(0).strip("-")
            if len(word) >= self.min_doc_word_len:
                counts[word] += 1
        self._doc_word_counts = counts

    def add_project_files(self, paths: list[Path]) -> None:
        """Erweitert die bevorzugten Wörter um längere Begriffe aus anderen Projektdateien."""
        extra: set[str] = set(self._priority_words)
        for path in paths:
            if not path.exists():
                continue
            try:
                content = path.read_text(encoding="utf-8")
            except OSError:
                continue
            for match in _WORD_RE.finditer(content):
                word = match.group(0).strip("-")
                if len(word) >= self.min_doc_word_len + 1:
                    extra.add(word)
        self.set_priority_words(extra)

    def suggest_suffix(self, prefix: str) -> str | None:
        """
        Gibt den noch fehlenden Rest des besten passenden Wortes zurück
        (oder None, wenn kein sinnvoller Vorschlag existiert).
        """
        if not self.enabled or len(prefix) < self.min_prefix:
            return None

        # 1. Zuerst exakte Groß-/Kleinschreibung im Projektwörterbuch prüfen
        for word in self._priority_words:
            if word.startswith(prefix) and len(word) > len(prefix):
                return word[len(prefix) :]

        # 2. Dann häufige längere Wörter aus dem aktuellen Text (exakte Schreibweise)
        best_word = None
        best_score = -1
        for word, count in self._doc_word_counts.items():
            if word.startswith(prefix) and len(word) > len(prefix):
                if count > best_score:
                    best_score = count
                    best_word = word
        if best_word:
            return best_word[len(prefix) :]

        # 3. Fallback: Groß-/Kleinschreibung ignorieren (z. B. am Satzanfang)
        prefix_lower = prefix.lower()
        for word in self._priority_words:
            if word.lower().startswith(prefix_lower) and len(word) > len(prefix):
                return word[len(prefix) :]

        return None