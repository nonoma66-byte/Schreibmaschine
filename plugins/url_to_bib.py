from __future__ import annotations

import gzip
import html
import json
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from html.parser import HTMLParser
from typing import Any

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from ui.bib_dialog import SOURCE_TYPES, parse_bib_entries

PLUGIN_META = {
    "name": "URL to Bib",
    "version": "1.3",
    "description": (
        "Lädt Buch- & Web-Metadaten (DNB, OpenLibrary, Google Books mit HTML-Fallback, "
        "Amazon/ISBN, Zeno.org & Webseiten) und legt BibTeX-Einträge in literatur.bib an."
    ),
}

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
_GB_ID_PATH_RE = re.compile(r"/books/edition/[^/?#]+/([A-Za-z0-9_-]{6,})")
_GB_ID_QUERY_RE = re.compile(r"[?&]id=([A-Za-z0-9_-]{6,})")
_AMAZON_ASIN_RE = re.compile(r"/(?:dp|gp/product|exec/obidos/ASIN)/([A-Z0-9]{10})(?:[/?#]|$)", re.IGNORECASE)
_AMAZON_SHORT_HOSTS = ("amzn.eu", "amzn.to", "a.co")
_GOOGLE_HOST_RE = re.compile(r"^(?:[a-z0-9-]+\.)*google\.(?:[a-z]{2,}|(?:co|com)\.[a-z]{2})$")
_AMAZON_HOST_RE = re.compile(r"^(?:[a-z0-9-]+\.)*amazon\.(?:[a-z]{2,}|(?:co|com)\.[a-z]{2})$")
_ISBN_CLEAN_RE = re.compile(r"[^0-9Xx]")
_ISBN_IN_TEXT_RE = re.compile(r"\b(97[89][-\s]?(?:\d[-\s]?){9}\d)\b")
_HEAD_RE = re.compile(r"<head\b[^>]*>(.*?)</head>", re.IGNORECASE | re.DOTALL)
_TITLE_TAG_RE = re.compile(r"<title\b[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)


def _extract_hostname(url_or_parsed: str | urllib.parse.ParseResult) -> str:
    parsed = (
        url_or_parsed
        if isinstance(url_or_parsed, urllib.parse.ParseResult)
        else urllib.parse.urlparse(url_or_parsed)
    )
    return (parsed.hostname or "").rstrip(".").lower()


def _host_matches_domain(host: str, domain: str) -> bool:
    """Prüft exakt auf die angegebene Domain oder eine ihrer Subdomains."""
    host = host.rstrip(".").lower()
    domain = domain.rstrip(".").lower()
    return host == domain or host.endswith(f".{domain}")


def _normalize_key_part(raw: str) -> str:
    text = unicodedata.normalize("NFKD", raw or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.replace("ß", "ss").replace("ẞ", "ss")
    return re.sub(r"[^a-zA-Z0-9]", "", text).lower()


def _author_surname(author_field: str) -> str:
    first_author = re.split(r"\s+and\s+|;|/", (author_field or "").strip(), maxsplit=1)[0].strip()
    if not first_author:
        return "quelle"
    if "," in first_author:
        return _normalize_key_part(first_author.split(",", 1)[0]) or "quelle"
    parts = first_author.split()
    return _normalize_key_part(parts[-1]) or "quelle"


def _year_part(year_field: str) -> str:
    m = re.search(r"\b(1[4-9]\d{2}|20\d{2})\b", year_field or "")
    return m.group(1) if m else str(date.today().year)


def make_citation_key(author: str, year: str, title: str, existing_keys: set[str]) -> str:
    base = f"{_author_surname(author)}{_year_part(year)}"
    if not base or base == "quelle":
        words = [w for w in re.findall(r"[A-Za-z0-9]+", _normalize_key_part(title)) if len(w) > 2]
        base = (words[0] if words else "quelle") + _year_part(year)

    lower_existing = {k.lower() for k in existing_keys}
    if base.lower() not in lower_existing:
        return base

    for suffix in "abcdefghijklmnopqrstuvwxyz":
        cand = f"{base}{suffix}"
        if cand.lower() not in lower_existing:
            return cand

    idx = 2
    while f"{base}_{idx}".lower() in lower_existing:
        idx += 1
    return f"{base}_{idx}"


def _clean_isbn(raw: str) -> str:
    cleaned = _ISBN_CLEAN_RE.sub("", raw or "").upper()
    if len(cleaned) == 10 and cleaned[:-1].isdigit() and (cleaned[-1].isdigit() or cleaned[-1] == "X"):
        return cleaned
    if len(cleaned) == 13 and cleaned.isdigit():
        return cleaned
    return ""


def _extract_google_books_id(url: str) -> str:
    m = _GB_ID_PATH_RE.search(url)
    if m:
        return m.group(1)
    parsed = urllib.parse.urlparse(url)
    qs = urllib.parse.parse_qs(parsed.query)
    if "id" in qs and qs["id"]:
        return qs["id"][0].strip()
    m2 = _GB_ID_QUERY_RE.search(url)
    return m2.group(1) if m2 else ""


def _extract_amazon_asin(url: str) -> str:
    m = _AMAZON_ASIN_RE.search(url)
    return m.group(1).upper() if m else ""


class _MetaHTMLParser(HTMLParser):
    """Extrahiert Meta-Tags, JSON-LD, <title>, erstes <h1> und Textstücke aus HTML-Dokumenten."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, list[str]] = {}
        self.json_ld_raw: list[str] = []
        self._svg_depth = 0
        self._in_title = False
        self._in_h1 = False
        self._in_script_ld = False
        self._title_parts: list[str] = []
        self._h1_parts: list[str] = []
        self._ld_parts: list[str] = []
        self._page_title = ""
        self._first_h1 = ""
        self.text_lines: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "").strip() for k, v in attrs if k}
        if t == "svg":
            self._svg_depth += 1
        elif t == "meta":
            name = (attr_map.get("name") or attr_map.get("property") or attr_map.get("http-equiv") or "").lower()
            content = attr_map.get("content", "")
            if name and content:
                self.meta.setdefault(name, []).append(content)
        elif t == "title" and self._svg_depth == 0 and not self._page_title:
            self._in_title = True
            self._title_parts.clear()
        elif t == "h1" and not self._first_h1:
            self._in_h1 = True
            self._h1_parts.clear()
        elif t == "script" and "ld+json" in attr_map.get("type", "").lower():
            self._in_script_ld = True
            self._ld_parts.clear()

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "svg" and self._svg_depth > 0:
            self._svg_depth -= 1
        elif t == "title" and self._in_title:
            self._in_title = False
            cand = re.sub(r"\s+", " ", "".join(self._title_parts)).strip()
            if cand:
                self._page_title = html.unescape(cand)
        elif t == "h1" and self._in_h1:
            self._in_h1 = False
            cand = re.sub(r"\s+", " ", "".join(self._h1_parts)).strip()
            if cand:
                self._first_h1 = html.unescape(cand)
        elif t == "script" and self._in_script_ld:
            self._in_script_ld = False
            raw = "".join(self._ld_parts).strip()
            if raw:
                self.json_ld_raw.append(raw)

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title_parts.append(data)
        if self._in_h1:
            self._h1_parts.append(data)
        if self._in_script_ld:
            self._ld_parts.append(data)
        cleaned = re.sub(r"\s+", " ", data).strip()
        if cleaned:
            self.text_lines.append(cleaned)

    @property
    def page_title(self) -> str:
        return self._page_title

    @property
    def first_h1(self) -> str:
        return self._first_h1


def _extract_title_tag_regex(html_text: str) -> str:
    """Fallback-Extraktion für <title>…</title> (bevorzugt aus <head>)."""
    head_match = _HEAD_RE.search(html_text)
    scope = head_match.group(1) if head_match else html_text
    m = _TITLE_TAG_RE.search(scope)
    if not m and head_match:
        m = _TITLE_TAG_RE.search(html_text)
    if not m:
        return ""
    return html.unescape(re.sub(r"\s+", " ", m.group(1)).strip())


def _http_get_text(url: str, timeout: float = 10.0) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": _USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml,application/json;q=0.9,*/*;q=0.8",
            "Accept-Language": "de-DE,de;q=0.9,en;q=0.7",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw_bytes = resp.read()
        if (resp.headers.get("Content-Encoding") or "").lower().strip() == "gzip":
            raw_bytes = gzip.decompress(raw_bytes)
        charset = resp.headers.get_content_charset()
        if not charset:
            head_probe = raw_bytes[:4096].decode("ascii", errors="ignore")
            m_cs = re.search(r'charset=["\']?\s*([A-Za-z0-9._-]+)', head_probe, re.IGNORECASE)
            charset = m_cs.group(1) if m_cs else "utf-8"
        return raw_bytes.decode(charset, errors="replace")


def _resolve_redirect_url(url: str, timeout: float = 8.0) -> str:
    """Löst Kurz-URLs (z. B. amzn.eu/d/...) auf ihre Ziel-URL auf."""
    req = urllib.request.Request(
        url,
        headers={"User-Agent": _USER_AGENT, "Accept-Language": "de-DE,de;q=0.9"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.geturl() or url
    except Exception:
        return url


def _merge_book_data(primary: dict[str, str], secondary: dict[str, str]) -> dict[str, str]:
    merged = dict(primary)
    for k, v in secondary.items():
        if v and not merged.get(k):
            merged[k] = v
    return merged


# ------------------------------------------------------------------
# Buch-Quellen: DNB (SRU), OpenLibrary, Google Books (+ HTML-Fallback)
# ------------------------------------------------------------------
def _fetch_dnb_by_isbn(isbn: str, source_url: str) -> dict[str, str] | None:
    """Fragt die offene SRU-Schnittstelle der Deutschen Nationalbibliothek (oai_dc) ab."""
    sru_url = (
        "https://services.dnb.de/sru/dnb"
        f"?version=1.1&operation=searchRetrieve&query=NUM%3D{urllib.parse.quote(isbn)}"
        "&recordSchema=oai_dc&maximumRecords=1"
    )
    xml_text = _http_get_text(sru_url, timeout=10.0)
    root = ET.fromstring(xml_text)

    titles: list[str] = []
    creators: list[str] = []
    publishers: list[str] = []
    dates: list[str] = []

    for elem in root.iter():
        tag = elem.tag.rsplit("}", 1)[-1].lower()
        val = (elem.text or "").strip()
        if not val:
            continue
        if tag == "title":
            titles.append(val)
        elif tag == "creator":
            # Rollenangaben wie "(Verfasser)" oder "(Herausgeber)" entfernen
            cleaned = re.sub(r"\s*\([^)]*\)\s*$", "", val).strip()
            if cleaned and cleaned not in creators:
                creators.append(cleaned)
        elif tag == "publisher":
            publishers.append(val)
        elif tag == "date":
            dates.append(val)

    if not titles:
        return None

    # DNB schreibt oft "Titel : Untertitel / Verfasser"
    raw_title = titles[0]
    if " / " in raw_title:
        raw_title = raw_title.split(" / ", 1)[0].strip()
    raw_title = raw_title.replace(" : ", ": ")

    address = ""
    publisher = ""
    if publishers:
        pub_raw = publishers[0]
        if " : " in pub_raw:
            addr_part, pub_part = pub_raw.split(" : ", 1)
            address = addr_part.strip(" []")
            publisher = pub_part.strip()
        else:
            publisher = pub_raw.strip()

    year = _year_part(dates[0]) if dates else ""

    return {
        "entry_type": "book",
        "author": " and ".join(creators),
        "title": raw_title,
        "shorttitle": "",
        "year": year,
        "publisher": publisher,
        "address": address,
        "url": source_url,
        "urldate": date.today().isoformat(),
    }


def _fetch_openlibrary_by_isbn(isbn: str, source_url: str) -> dict[str, str] | None:
    ol_url = (
        "https://openlibrary.org/api/books"
        f"?bibkeys=ISBN:{urllib.parse.quote(isbn)}&format=json&jscmd=data"
    )
    ol_data = json.loads(_http_get_text(ol_url, timeout=10.0))
    entry = ol_data.get(f"ISBN:{isbn}") or next(iter(ol_data.values()), None)
    if not isinstance(entry, dict) or not entry.get("title"):
        return None

    authors = [str(a.get("name") or "").strip() for a in (entry.get("authors") or []) if isinstance(a, dict)]
    publishers = [str(p.get("name") or "").strip() for p in (entry.get("publishers") or []) if isinstance(p, dict)]
    places = [str(p.get("name") or "").strip() for p in (entry.get("publish_places") or []) if isinstance(p, dict)]

    return {
        "entry_type": "book",
        "author": " and ".join(a for a in authors if a),
        "title": str(entry.get("title") or "").strip(),
        "shorttitle": "",
        "year": _year_part(str(entry.get("publish_date") or "")),
        "publisher": publishers[0] if publishers else "",
        "address": places[0] if places else "",
        "url": source_url,
        "urldate": date.today().isoformat(),
    }


def _parse_google_books_volume(vol: dict[str, Any], fallback_url: str = "") -> dict[str, str]:
    info = vol.get("volumeInfo") or {}
    title = str(info.get("title") or "").strip()
    subtitle = str(info.get("subtitle") or "").strip()
    if subtitle and subtitle.lower() not in title.lower():
        title = f"{title}: {subtitle}" if title else subtitle

    authors_list = [str(a).strip() for a in (info.get("authors") or []) if str(a).strip()]
    author = " and ".join(authors_list)
    year = _year_part(str(info.get("publishedDate") or ""))
    publisher = str(info.get("publisher") or "").strip()
    info_link = str(info.get("infoLink") or info.get("canonicalVolumeLink") or fallback_url).strip()

    return {
        "entry_type": "book",
        "author": author,
        "title": title,
        "shorttitle": "",
        "year": year,
        "publisher": publisher,
        "address": "",
        "url": info_link,
        "urldate": date.today().isoformat(),
    }


def _fetch_google_books_api_by_isbn(isbn: str, source_url: str) -> dict[str, str] | None:
    gb_query = urllib.parse.quote(f"isbn:{isbn}")
    gb_url = f"https://www.googleapis.com/books/v1/volumes?q={gb_query}&maxResults=1"
    gb_data = json.loads(_http_get_text(gb_url, timeout=8.0))
    items = gb_data.get("items") or []
    if items and isinstance(items[0], dict):
        parsed = _parse_google_books_volume(items[0], fallback_url=source_url)
        if parsed.get("title"):
            return parsed
    return None


def _fetch_book_by_isbn(isbn: str, source_url: str) -> dict[str, str]:
    """Kombiniert DNB (deutsch, ohne Rate-Limit), OpenLibrary und Google Books."""
    result: dict[str, str] | None = None

    for fetcher in (_fetch_dnb_by_isbn, _fetch_openlibrary_by_isbn, _fetch_google_books_api_by_isbn):
        try:
            data = fetcher(isbn, source_url)
        except Exception:
            data = None
        if data and data.get("title"):
            if result is None:
                result = data
            else:
                result = _merge_book_data(result, data)
            # Wenn Titel, Autor, Verlag und Ort/Jahr da sind, fertig!
            if result.get("title") and result.get("author") and result.get("publisher"):
                return result

    if result is not None:
        return result

    raise ValueError(
        f"Keine Buchdaten zur ISBN '{isbn}' bei DNB, OpenLibrary oder Google Books gefunden."
    )


def _fetch_google_books_by_id(volume_id: str, original_url: str) -> dict[str, str]:
    # 1. Versuch: Google Books API
    api_url = f"https://www.googleapis.com/books/v1/volumes/{urllib.parse.quote(volume_id)}"
    try:
        data = json.loads(_http_get_text(api_url, timeout=8.0))
        if isinstance(data, dict) and "volumeInfo" in data:
            return _parse_google_books_volume(data, fallback_url=original_url)
    except Exception:
        pass

    # 2. Fallback bei HTTP 429 / API-Sperre: Google-Books-HTML-Seite direkt parsen
    html_text = _http_get_text(original_url, timeout=10.0)
    parsed_generic = _fetch_generic_or_zeno(original_url, prefetched_html=html_text)
    parsed_generic["entry_type"] = "book"

    # Titel-Suffix " - Google Books" entfernen
    t = parsed_generic.get("title", "")
    for suffix in (" - Google Books", " - Google Bücher"):
        if t.endswith(suffix):
            parsed_generic["title"] = t[: -len(suffix)].strip()
            break

    # Wenn im HTML eine ISBN-13 steckt, über DNB/OpenLibrary sauber anreichern
    isbn_match = _ISBN_IN_TEXT_RE.search(html_text)
    if isbn_match:
        isbn = _clean_isbn(isbn_match.group(1))
        if isbn:
            try:
                isbn_data = _fetch_book_by_isbn(isbn, source_url=original_url)
                return _merge_book_data(isbn_data, parsed_generic)
            except Exception:
                pass

    return parsed_generic


def _extract_json_ld_fields(raw_blocks: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in raw_blocks:
        try:
            obj = json.loads(raw)
        except Exception:
            continue
        candidates = obj if isinstance(obj, list) else [obj]
        for item in candidates:
            if not isinstance(item, dict):
                continue
            if "@graph" in item and isinstance(item["@graph"], list):
                candidates.extend(g for g in item["@graph"] if isinstance(g, dict))
            item_type = str(item.get("@type") or "").lower()
            if item_type in {"book", "article", "newsarticle", "blogposting", "webpage"}:
                ld_title = item.get("headline") or item.get("name")
                if not out.get("title") and ld_title:
                    out["title"] = str(ld_title).strip()
                if not out.get("year") and item.get("datePublished"):
                    out["year"] = _year_part(str(item["datePublished"]))
                if not out.get("publisher"):
                    pub = item.get("publisher")
                    if isinstance(pub, dict) and pub.get("name"):
                        out["publisher"] = str(pub["name"]).strip()
                    elif isinstance(pub, str):
                        out["publisher"] = pub.strip()
                if not out.get("author"):
                    auth = item.get("author")
                    if isinstance(auth, dict) and auth.get("name"):
                        out["author"] = str(auth["name"]).strip()
                    elif isinstance(auth, list):
                        names = [str(a.get("name") or a).strip() for a in auth if a]
                        out["author"] = " and ".join(n for n in names if n)
                    elif isinstance(auth, str):
                        out["author"] = auth.strip()
                if item_type == "book":
                    out["entry_type"] = "book"
    return out


def _fetch_generic_or_zeno(url: str, prefetched_html: str | None = None) -> dict[str, str]:
    html_text = prefetched_html if prefetched_html is not None else _http_get_text(url)
    parser = _MetaHTMLParser()
    parser.feed(html_text)
    meta = parser.meta

    def first_meta(*keys: str) -> str:
        for k in keys:
            vals = meta.get(k.lower())
            if vals:
                return html.unescape(vals[0]).strip()
        return ""

    ld = _extract_json_ld_fields(parser.json_ld_raw)
    html_title = parser.page_title or _extract_title_tag_regex(html_text)

    title = (
        first_meta("citation_title", "dc.title", "dcterms.title", "og:title", "twitter:title", "title")
        or ld.get("title", "")
        or html_title
        or parser.first_h1
    )
    authors_raw = meta.get("citation_author") or meta.get("dc.creator") or meta.get("dcterms.creator") or []
    if authors_raw:
        author = " and ".join(html.unescape(a).strip() for a in authors_raw if a.strip())
    else:
        author = first_meta("author", "og:article:author") or ld.get("author", "")

    year = _year_part(
        first_meta("citation_publication_date", "citation_date", "dc.date", "article:published_time")
        or ld.get("year", "")
    )
    journal = first_meta("citation_journal_title", "prism.publicationname")
    publisher = first_meta("citation_publisher", "dc.publisher") or ld.get("publisher", "")

    entry_type = ld.get("entry_type") or ("article" if journal else "online")

    # Zeno.org-Spezialheilung: "<Titel> - <Autor> ... - Zeno.org"
    host = _extract_hostname(url)
    if _host_matches_domain(host, "zeno.org"):
        parts = [p.strip() for p in html_title.split(" - ") if p.strip() and p.strip().lower() != "zeno.org"]
        if len(parts) >= 2 and not author:
            author = parts[1]
        if parts and not title:
            title = parts[0]
        if not publisher:
            publisher = "Zeno.org"
        for line in parser.text_lines:
            ym = re.search(r"\b(1[5-9]\d{2}|20\d{2})\b", line)
            if ym and year == str(date.today().year):
                year = ym.group(1)
                break

    # Aufräumen von Seitentitel-Suffixen bei allgemeinen Webseiten
    for sep in (" | ", " — ", " – "):
        if sep in title and len(title.split(sep)[0].strip()) >= 4:
            title = title.split(sep)[0].strip()
            break

    return {
        "entry_type": entry_type,
        "author": author,
        "title": title or url,
        "shorttitle": "",
        "year": year,
        "journal": journal,
        "publisher": publisher,
        "address": "",
        "url": url,
        "urldate": date.today().isoformat(),
    }


def resolve_reference(raw_input: str) -> dict[str, str]:
    """Ermittelt Metadaten aus einer URL oder ISBN und gibt ein normalisiertes Dict zurück."""
    text = (raw_input or "").strip()
    if not text:
        raise ValueError("Bitte eine URL oder ISBN eingeben.")

    # Direkte ISBN-Eingabe prüfen
    isbn_direct = _clean_isbn(text)
    if isbn_direct:
        return _fetch_book_by_isbn(isbn_direct, source_url="")

    # URL normalisieren
    url = text if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", text) else f"https://{text}"
    parsed = urllib.parse.urlparse(url)
    host = _extract_hostname(parsed)

    if parsed.scheme.lower() not in ("http", "https") or not host:
        raise ValueError(f"Ungültige URL oder ISBN: '{text}'")

    # Amazon-Kurzlinks (amzn.eu / amzn.to / a.co) erst auflösen
    if any(_host_matches_domain(host, short) for short in _AMAZON_SHORT_HOSTS):
        url = _resolve_redirect_url(url)
        parsed = urllib.parse.urlparse(url)
        host = _extract_hostname(parsed)
        if parsed.scheme.lower() not in ("http", "https") or not host:
            raise ValueError(f"Ungültige Ziel-URL nach Weiterleitung: '{url}'")

    # 1. Google Books
    if _GOOGLE_HOST_RE.match(host) and "/books" in parsed.path:
        vol_id = _extract_google_books_id(url)
        if vol_id:
            return _fetch_google_books_by_id(vol_id, original_url=url)

    # 2. Amazon -> ISBN/ASIN über DNB / OpenLibrary / Google Books auflösen
    if _AMAZON_HOST_RE.match(host):
        asin = _extract_amazon_asin(url)
        asin_isbn = _clean_isbn(asin)
        if asin_isbn:
            return _fetch_book_by_isbn(asin_isbn, source_url=url)

        # Kindle-ASIN (z. B. B0...) oder URL ohne ISBN-10: versuchen, ISBN-13 aus HTML zu lesen
        try:
            amz_html = _http_get_text(url, timeout=8.0)
            m_isbn = _ISBN_IN_TEXT_RE.search(amz_html)
            if m_isbn:
                found_isbn = _clean_isbn(m_isbn.group(1))
                if found_isbn:
                    return _fetch_book_by_isbn(found_isbn, source_url=url)
        except Exception:
            pass

        if asin:
            raise ValueError(
                f"Amazon-ASIN '{asin}' ist keine ISBN-10 (z. B. Kindle/Neuausgabe) und Amazon blockiert den Direktabruf.\n"
                "Tipp: Einfach die 13-stellige ISBN aus den Produktdetails kopieren und direkt hier einfügen!"
            )
        raise ValueError(
            "In dieser Amazon-URL wurde keine Buch-ISBN (/dp/...) gefunden.\n"
            "Tipp: ISBN aus den Produktdetails kopieren und direkt hier einfügen."
        )

    # 3. Zeno.org & allgemeine Webseiten
    return _fetch_generic_or_zeno(url)


class _FetchWorker(QThread):
    finished_ok = Signal(dict)
    failed = Signal(str)

    def __init__(self, raw_input: str) -> None:
        super().__init__()
        self.raw_input = raw_input

    def run(self) -> None:
        try:
            data = resolve_reference(self.raw_input)
            self.finished_ok.emit(data)
        except urllib.error.HTTPError as exc:
            self.failed.emit(f"HTTP-Fehler {exc.code} beim Abruf: {exc.reason}")
        except urllib.error.URLError as exc:
            self.failed.emit(f"Netzwerkfehler beim Abruf: {exc.reason}")
        except Exception as exc:
            self.failed.emit(str(exc))


class UrlToBibDialog(QDialog):
    """Dialog zum Abrufen von Buch-/Web-Metadaten per URL oder ISBN und Speichern in literatur.bib."""

    citationInserted = Signal(str)

    def __init__(self, bib_path, existing_entries: list[dict[str, str]], parent=None) -> None:
        super().__init__(parent)
        self.bib_path = bib_path
        self._existing_keys: set[str] = {e.get("key", "").strip() for e in existing_entries if e.get("key")}
        self._worker: _FetchWorker | None = None

        self.setWindowTitle("URL / ISBN → BibTeX (literatur.bib)")
        self.resize(690, 595)
        self._build_ui()
        self._prefill_clipboard()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        bib_label = str(self.bib_path) if self.bib_path else "Kein Projekt geöffnet (BibTeX-Vorschau / Kopieren)"
        lbl_target = QLabel(f"Zieldatei: {bib_label}")
        lbl_target.setStyleSheet("font-size: 11px;")
        root.addWidget(lbl_target)

        # Eingabezeile
        top_row = QHBoxLayout()
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("ISBN, Google-Books-URL, Amazon-Link, Zeno.org-URL oder Webseite…")
        self.url_edit.returnPressed.connect(self._start_fetch)
        top_row.addWidget(self.url_edit, stretch=1)

        self.btn_fetch = QPushButton("Metadaten laden")
        self.btn_fetch.setDefault(True)
        self.btn_fetch.clicked.connect(self._start_fetch)
        top_row.addWidget(self.btn_fetch)
        root.addLayout(top_row)

        self.lbl_status = QLabel("Bereit – URL oder ISBN eingeben und auf ‚Metadaten laden‘ klicken.")
        self.lbl_status.setStyleSheet("font-size: 12px;")
        root.addWidget(self.lbl_status)

        # Bearbeitbare Metadaten
        form = QFormLayout()
        form.setSpacing(6)

        self.type_combo = QComboBox()
        for bib_type, label in SOURCE_TYPES:
            self.type_combo.addItem(label, userData=bib_type)
        self.type_combo.currentIndexChanged.connect(self._refresh_preview)

        self.key_edit = QLineEdit()
        self.key_edit.setPlaceholderText("z. B. rahmede2008")
        self.key_edit.textChanged.connect(self._refresh_preview)

        self.year_edit = QLineEdit()
        self.year_edit.setFixedWidth(85)
        self.year_edit.textChanged.connect(self._on_year_or_author_changed)

        row_tk = QHBoxLayout()
        row_tk.addWidget(self.type_combo)
        row_tk.addWidget(QLabel("Key:"))
        row_tk.addWidget(self.key_edit, stretch=1)
        row_tk.addWidget(QLabel("Jahr:"))
        row_tk.addWidget(self.year_edit)
        form.addRow("Typ / Citation-Key:", row_tk)

        self.author_edit = QLineEdit()
        self.author_edit.setPlaceholderText("Nachname, Vorname (mehrere mit 'and')")
        self.author_edit.textChanged.connect(self._on_year_or_author_changed)
        form.addRow("Autor / Hrsg.:", self.author_edit)

        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("Titel")
        self.title_edit.textChanged.connect(self._on_year_or_author_changed)
        form.addRow("Titel:", self.title_edit)

        self.shorttitle_edit = QLineEdit()
        self.shorttitle_edit.setPlaceholderText("Optional (Kurztitel für Folgebelege, z. B. Buchhandlung der Gelehrten)")
        self.shorttitle_edit.textChanged.connect(self._refresh_preview)
        form.addRow("Kurztitel:", self.shorttitle_edit)

        self.journal_edit = QLineEdit()
        self.journal_edit.setPlaceholderText("Optional (Zeitschrift / Sammelband)")
        self.journal_edit.textChanged.connect(self._refresh_preview)
        form.addRow("Zeitschrift / Band:", self.journal_edit)

        self.publisher_edit = QLineEdit()
        self.publisher_edit.setPlaceholderText("Optional (Verlag)")
        self.publisher_edit.textChanged.connect(self._refresh_preview)
        form.addRow("Verlag:", self.publisher_edit)

        self.address_edit = QLineEdit()
        self.address_edit.setPlaceholderText("Optional (Verlagsort, z. B. Dessau)")
        self.address_edit.textChanged.connect(self._refresh_preview)
        form.addRow("Ort:", self.address_edit)

        self.url_field_edit = QLineEdit()
        self.url_field_edit.setPlaceholderText("https://…")
        self.url_field_edit.textChanged.connect(self._refresh_preview)
        form.addRow("URL:", self.url_field_edit)

        self.urldate_edit = QLineEdit()
        self.urldate_edit.setText(date.today().isoformat())
        self.urldate_edit.textChanged.connect(self._refresh_preview)
        form.addRow("Abrufdatum:", self.urldate_edit)

        root.addLayout(form)

        # BibTeX-Vorschau
        lbl_prev = QLabel("BibTeX-Vorschau:")
        lbl_prev.setStyleSheet("font-weight: bold;")
        root.addWidget(lbl_prev)

        self.preview_box = QPlainTextEdit()
        self.preview_box.setReadOnly(True)
        self.preview_box.setMaximumHeight(135)
        self.preview_box.setStyleSheet('font-family: "Consolas", "Cascadia Mono", monospace; font-size: 11px;')
        root.addWidget(self.preview_box)

        # Optionen & Buttons
        opt_row = QHBoxLayout()
        self.chk_insert_cite = QCheckBox("Nach dem Speichern [@key] im Editor einfügen")
        self.chk_insert_cite.setChecked(True)
        opt_row.addWidget(self.chk_insert_cite)
        opt_row.addStretch()
        root.addLayout(opt_row)

        btn_row = QHBoxLayout()
        self.btn_save = QPushButton("In literatur.bib speichern")
        self.btn_save.clicked.connect(self._save_entry)
        btn_row.addWidget(self.btn_save)

        self.btn_copy = QPushButton("BibTeX kopieren")
        self.btn_copy.clicked.connect(self._copy_bibtex)
        btn_row.addWidget(self.btn_copy)

        btn_row.addStretch()

        btn_close = QPushButton("Schließen")
        btn_close.clicked.connect(self.reject)
        btn_row.addWidget(btn_close)
        root.addLayout(btn_row)

        self._auto_key_mode = True
        self._refresh_preview()

    def _prefill_clipboard(self) -> None:
        cb = QApplication.clipboard()
        txt = (cb.text() or "").strip() if cb else ""
        if txt and ("\n" not in txt) and len(txt) < 400:
            if txt.startswith(("http://", "https://", "www.")) or _clean_isbn(txt):
                self.url_edit.setText(txt)

    def _start_fetch(self) -> None:
        raw = self.url_edit.text().strip()
        if not raw:
            QMessageBox.information(self, "URL to Bib", "Bitte zuerst eine URL oder ISBN eingeben.")
            return
        if self._worker and self._worker.isRunning():
            return

        self.btn_fetch.setEnabled(False)
        self.lbl_status.setText("Lade Metadaten (DNB / OpenLibrary / Webseite)…")
        self._worker = _FetchWorker(raw)
        self._worker.finished_ok.connect(self._on_fetch_ok)
        self._worker.failed.connect(self._on_fetch_failed)
        self._worker.start()

    def _on_fetch_ok(self, data: dict[str, str]) -> None:
        self.btn_fetch.setEnabled(True)
        entry_type = data.get("entry_type") or "book"
        idx = self.type_combo.findData(entry_type)
        if idx >= 0:
            self.type_combo.setCurrentIndex(idx)

        self._auto_key_mode = True
        self.author_edit.setText(data.get("author", ""))
        self.title_edit.setText(data.get("title", ""))
        self.shorttitle_edit.setText(data.get("shorttitle", ""))
        self.year_edit.setText(data.get("year", ""))
        self.journal_edit.setText(data.get("journal", ""))
        self.publisher_edit.setText(data.get("publisher", ""))
        self.address_edit.setText(data.get("address", ""))
        self.url_field_edit.setText(data.get("url", ""))
        self.urldate_edit.setText(data.get("urldate") or date.today().isoformat())

        suggested_key = make_citation_key(
            self.author_edit.text(),
            self.year_edit.text(),
            self.title_edit.text(),
            self._existing_keys,
        )
        self.key_edit.setText(suggested_key)
        self.lbl_status.setText(f"✓ Metadaten geladen ({entry_type}) – Vorschlag Key: @{suggested_key}")
        self._refresh_preview()

    def _on_fetch_failed(self, err_msg: str) -> None:
        self.btn_fetch.setEnabled(True)
        self.lbl_status.setText("⚠ Abruf fehlgeschlagen – Felder können manuell ausgefüllt werden.")
        QMessageBox.warning(self, "URL to Bib", err_msg)

    def _on_year_or_author_changed(self) -> None:
        if self._auto_key_mode and not self.key_edit.hasFocus():
            key = make_citation_key(
                self.author_edit.text(),
                self.year_edit.text(),
                self.title_edit.text(),
                self._existing_keys,
            )
            self.key_edit.blockSignals(True)
            self.key_edit.setText(key)
            self.key_edit.blockSignals(False)
        self._refresh_preview()

    def _build_bibtex(self) -> str:
        bib_type = str(self.type_combo.currentData() or "book")
        key = self.key_edit.text().strip() or "unbenannt"
        pairs: list[tuple[str, str]] = []

        if self.author_edit.text().strip():
            pairs.append(("author", self.author_edit.text().strip()))
        if self.title_edit.text().strip():
            pairs.append(("title", self.title_edit.text().strip()))
        if self.shorttitle_edit.text().strip():
            pairs.append(("shorttitle", self.shorttitle_edit.text().strip()))
        if self.journal_edit.text().strip():
            field_name = "booktitle" if bib_type == "incollection" else "journal"
            pairs.append((field_name, self.journal_edit.text().strip()))
        if self.publisher_edit.text().strip():
            pairs.append(("publisher", self.publisher_edit.text().strip()))
        if self.address_edit.text().strip():
            pairs.append(("address", self.address_edit.text().strip()))
        if self.year_edit.text().strip():
            pairs.append(("year", self.year_edit.text().strip()))
        if self.url_field_edit.text().strip():
            pairs.append(("url", self.url_field_edit.text().strip()))
        if self.urldate_edit.text().strip():
            pairs.append(("urldate", self.urldate_edit.text().strip()))

        body = ",\n".join(f"  {k} = {{{v}}}" for k, v in pairs)
        return f"@{bib_type}{{{key},\n{body}\n}}"

    def _refresh_preview(self) -> None:
        self.preview_box.setPlainText(self._build_bibtex())

    def _copy_bibtex(self) -> None:
        cb = QApplication.clipboard()
        if cb:
            cb.setText(self.preview_box.toPlainText())
            self.lbl_status.setText("✓ BibTeX-Eintrag in die Zwischenablage kopiert.")

    def _save_entry(self) -> None:
        key = self.key_edit.text().strip()
        title = self.title_edit.text().strip()

        if not key or not title:
            QMessageBox.warning(self, "URL to Bib", "Bitte mindestens Citation-Key und Titel angeben.")
            return
        if any(ch.isspace() or ch in ",{}" for ch in key):
            QMessageBox.warning(
                self,
                "Ungültiger Citation-Key",
                "Der Citation-Key darf keine Leerzeichen, Kommas oder geschweiften Klammern enthalten.",
            )
            return
        if key.lower() in {k.lower() for k in self._existing_keys}:
            QMessageBox.warning(
                self,
                "Citation-Key existiert bereits",
                f"Der Key '{key}' ist bereits in literatur.bib vorhanden.",
            )
            return

        if self.bib_path is None:
            self._copy_bibtex()
            QMessageBox.information(
                self,
                "Kein Projekt geöffnet",
                "Es ist kein Buchprojekt geöffnet. Der BibTeX-Eintrag wurde in die Zwischenablage kopiert.",
            )
            return

        self.bib_path.parent.mkdir(parents=True, exist_ok=True)
        with self.bib_path.open("a", encoding="utf-8") as fh:
            fh.write(f"\n{self._build_bibtex()}\n")

        self._existing_keys.add(key)
        if self.chk_insert_cite.isChecked():
            self.citationInserted.emit(f"[@{key}]")
        self.accept()


def _open_url_to_bib(ctx) -> None:
    bib_path = ctx.bib_path
    existing = parse_bib_entries(bib_path) if (bib_path and bib_path.exists()) else []
    dlg = UrlToBibDialog(bib_path, existing_entries=existing, parent=ctx.window)
    dlg.citationInserted.connect(ctx.insert_text)
    dlg.exec()


def register(ctx) -> None:
    ctx.add_command(
        title="URL / ISBN → BibTeX…",
        callback=lambda: _open_url_to_bib(ctx),
        shortcut="Ctrl+Alt+U",
        keywords="url bibtex bib google books amazon isbn dnb zeno literatur quelle",
        menu_label="URL / ISBN → BibTeX…",
    )
