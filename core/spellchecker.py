from __future__ import annotations

from itertools import islice
from pathlib import Path

from core.settings import DEFAULT_DICTS_DIR, get_dict_dirs

try:
    from spylls.hunspell import Dictionary
except ImportError:
    Dictionary = None  # type: ignore[assignment]

IGNORE_DICT_TOKEN = "__ignore__"


class SpellChecker:
    """Kapselt spylls (Hunspell), Sprach-Tags ({lang=...}) und das Projektwörterbuch."""

    def __init__(self, dicts_dir: Path | None = None, default_lang: str = "de_DE"):
        self._dict_dirs: list[Path] = [dicts_dir] if dicts_dir is not None else get_dict_dirs()
        self.dicts_dir: Path = dicts_dir or DEFAULT_DICTS_DIR

        self.default_lang = default_lang
        self.enabled = True

        self._dictionaries: dict[str, object] = {}
        self._dict_paths: dict[str, Path] = {}
        self._lang_aliases: dict[str, str] = {}
        self.language_map: dict[str, str] = {}
        self._cache: dict[tuple[str, str], bool] = {}

        # Projektwörterbuch (woerterbuch.txt)
        self.project_dict_path: Path | None = None
        self.project_words: set[str] = set()
        self.project_words_lower: set[str] = set()

        self._scan_available_dicts()

    def reload_dictionaries(self, dicts_dir: Path | None = None) -> None:
        """Scannt die Wörterbuch-Ordner neu und leert den Cache (z. B. nach Ressourcen-Download)."""
        if dicts_dir is not None:
            self._dict_dirs = [dicts_dir]
            self.dicts_dir = dicts_dir
        else:
            self._dict_dirs = get_dict_dirs()
        self._dictionaries.clear()
        self._cache.clear()
        self._scan_available_dicts()

    def _scan_available_dicts(self) -> None:
        """Merkt sich alle vorhandenen .dic/.aff-Paare (Lazy Loading beim ersten Zugriff)."""
        self._lang_aliases.clear()
        self._dict_paths.clear()

        for folder in self._dict_dirs:
            if not folder.exists():
                continue

            for dic_file in sorted(folder.glob("*.dic")):
                aff_file = dic_file.with_suffix(".aff")
                if not aff_file.exists():
                    continue
                full_code = dic_file.stem  # z. B. "de_DE", "en_US", "German_de_DE"
                # Benutzer-Ordner steht zuerst in _dict_dirs und hat damit Vorrang
                self._dict_paths.setdefault(full_code, dic_file.with_suffix(""))
                low = full_code.lower()
                self._lang_aliases.setdefault(low, full_code)

                short_code = low.split("_")[0].split("-")[0].split(" ")[0]
                self._lang_aliases.setdefault(short_code, full_code)

                # Hilfs-Aliase für sprechende Dateinamen (z. B. German_de_DE, English (British), French)
                if "de_de" in low or low.startswith("german"):
                    self._lang_aliases.setdefault("de", full_code)
                    self._lang_aliases.setdefault("de_de", full_code)
                elif "en_gb" in low or "en_us" in low or low.startswith("english"):
                    self._lang_aliases.setdefault("en", full_code)
                elif "fr_fr" in low or low.startswith("french"):
                    self._lang_aliases.setdefault("fr", full_code)

    @property
    def available_languages(self) -> list[str]:
        return sorted(set(self._lang_aliases.values()))

    @property
    def has_dictionaries(self) -> bool:
        return Dictionary is not None and bool(self._lang_aliases)

    def _resolve_lang(self, lang: str | None) -> str | None:
        key = (lang or self.default_lang).strip().lower()
        short = key.split("_")[0].split("-")[0]

        # 1. Explizite Zuweisung aus Programmeinstellungen (settings.json) prüfen
        mapped = self.language_map.get(key) or self.language_map.get(short)
        if mapped:
            if mapped == IGNORE_DICT_TOKEN:
                return None
            mapped_low = mapped.strip().lower()
            if mapped_low in self._lang_aliases:
                return self._lang_aliases[mapped_low]
            # Direkter Dateiname, falls neu hinzugekommen
            for folder in self._dict_dirs:
                cand = folder / f"{mapped}.dic"
                if cand.exists() and cand.with_suffix(".aff").exists():
                    self._dict_paths[mapped] = cand.with_suffix("")
                    return mapped

        # 2. Automatisch gescannte Wörterbücher in assets/dicts/
        if key in self._lang_aliases:
            return self._lang_aliases[key]
        if short in self._lang_aliases:
            return self._lang_aliases[short]
        return None

    def _get_dictionary(self, lang: str | None):
        if Dictionary is None:
            return None
        code = self._resolve_lang(lang)
        if code is None:
            return None
        if code not in self._dictionaries:
            base_path = self._dict_paths.get(code) or (self.dicts_dir / code)
            try:
                self._dictionaries[code] = Dictionary.from_files(str(base_path))
            except Exception:
                self._dictionaries[code] = None
        return self._dictionaries[code]

    # --- Projektwörterbuch (woerterbuch.txt) ---

    def set_project_dictionary(self, path: Path | None) -> None:
        """Lädt die projektbezogene woerterbuch.txt (ein Wort pro Zeile)."""
        self.project_dict_path = path
        self.project_words.clear()
        self.project_words_lower.clear()
        self._cache.clear()

        if path is not None and path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                word = line.strip()
                if word and not word.startswith("#"):
                    self.project_words.add(word)
                    self.project_words_lower.add(word.lower())

    def add_to_project_dictionary(self, word: str) -> bool:
        """Fügt ein Wort (z. B. Eigenname/Ort) dauerhaft zu woerterbuch.txt hinzu."""
        clean = word.strip()
        if not clean:
            return False

        self.project_words.add(clean)
        self.project_words_lower.add(clean.lower())
        self._cache.clear()

        if self.project_dict_path is not None:
            self.project_dict_path.parent.mkdir(parents=True, exist_ok=True)
            sorted_words = sorted(self.project_words, key=str.lower)
            self.project_dict_path.write_text(
                "\n".join(sorted_words) + "\n", encoding="utf-8"
            )
            return True
        return False

    # --- Prüfung & Korrekturvorschläge ---

    def is_correct(self, word: str, lang: str | None = None) -> bool:
        """Prüft ein einzelnes Wort gegen Projektwörterbuch und Hunspell (mit Cache)."""
        if not self.enabled or len(word) <= 1:
            return True

        # Zahlen und reine Kürzel ignorieren
        if any(ch.isdigit() for ch in word):
            return True

        if word in self.project_words or word.lower() in self.project_words_lower:
            return True

        code = self._resolve_lang(lang)
        if code is None:
            return True

        cache_key = (code, word)
        if cache_key in self._cache:
            return self._cache[cache_key]

        dic = self._get_dictionary(code)
        if dic is None:
            return True

        result = bool(dic.lookup(word))
        self._cache[cache_key] = result
        return result

    def suggest(self, word: str, lang: str | None = None, max_results: int = 6) -> list[str]:
        """Liefert bis zu max_results Korrekturvorschläge für ein unbekanntes Wort."""
        dic = self._get_dictionary(lang)
        if dic is None:
            return []
        try:
            return list(islice(dic.suggest(word), max_results))
        except Exception:
            return []

    def set_language_map(self, mapping: dict[str, str]) -> None:
        """Speichert die Zuweisung aus den Programmeinstellungen (z. B. la -> __ignore__)."""
        self.language_map = {str(k).strip().lower(): str(v).strip() for k, v in mapping.items()}
        self._scan_available_dicts()
        self._cache.clear()