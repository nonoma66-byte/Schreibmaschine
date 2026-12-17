from __future__ import annotations

import json
import os
import re
import shutil
import sys
from dataclasses import asdict, dataclass
from pathlib import Path


def get_app_root() -> Path:
    """Nuitka- (--standalone) und dev-sicherer Projekt-/Programmordner."""
    if "__compiled__" in globals() or getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_builtin_themes_dir() -> Path:
    return get_app_root() / "assets" / "themes"


def get_user_themes_dir() -> Path:
    """Schreibbares Benutzerverzeichnis für eigene Themes (%APPDATA%\\<APP_NAME>\\themes bzw. portable)."""
    try:
        from core.settings import get_user_data_dir

        base = get_user_data_dir() / "themes"
    except Exception:
        appdata = os.environ.get("APPDATA")
        if appdata:
            base = Path(appdata) / "SchreibmaschinePY" / "themes"
        else:
            base = Path.home() / ".config" / "SchreibmaschinePY" / "themes"
    base.mkdir(parents=True, exist_ok=True)
    return base


def resolve_theme_asset(ref: str, subdirs: tuple[str, ...] = ("",)) -> Path | None:
    """
    Löst einen Dateinamen oder relativen Pfad aus einem Theme Nuitka-sicher auf.
    Suchreihenfolge: absoluter Pfad -> Benutzer-Themes -> Projekt/assets/<subdir> -> Projektordner.
    """
    if not ref or not ref.strip():
        return None
    p = Path(ref.strip())
    if p.is_absolute():
        return p if p.exists() else None

    user_themes = get_user_themes_dir()
    candidates: list[Path] = [
        user_themes / p,
        user_themes / "assets" / p,
        user_themes / "textures" / p,
        user_themes / "textures" / "paper" / p,
        user_themes / "textures" / "desk" / p,
        user_themes / "deco" / p,
        user_themes / "chassis" / p,
        user_themes / "sounds" / p,
    ]
    for sub in subdirs:
        if sub:
            candidates.append(user_themes / sub / p)
    app_root = get_app_root()
    for sub in subdirs:
        if sub:
            candidates.append(app_root / "assets" / sub / p)
        else:
            candidates.append(app_root / "assets" / p)
    candidates.append(app_root / p)

    for cand in candidates:
        if cand.exists() and cand.is_file():
            return cand
    return None


VALID_RULER_STYLES: tuple[str, ...] = ("acryl", "wood_brass", "brass", "hud", "steel", "christmas")
VALID_PAGE_BREAK_STYLES: tuple[str, ...] = ("simple", "classic", "tech", "dossier")
VALID_STRIKE_EFFECTS: tuple[str, ...] = ("none", "ribbon_shadow", "brass_sparks", "laser_glow")


@dataclass
class Theme:
    key: str
    name: str
    # --- Basis & Papier ---
    desk_bg: str          # Schreibtisch-Hintergrund neben dem Blatt
    paper_bg: str         # Papierfarbe
    paper_border: str     # Feine Blattkante
    text_fg: str          # Haupttext
    dim_fg: str           # Abgeblendete Absätze im Fokus-Modus
    marker_fg: str        # Abgeblendete Djot-Syntaxzeichen (*, _, #)
    # --- Djot-Syntax ---
    heading_fg: str       # Überschriften
    footnote_fg: str      # Fußnoten
    comment_fg: str       # {% Lektoratsnotizen %}
    highlight_bg: str     # {=Textmarker=}
    sup_sub_fg: str       # ^hoch^ / ~tief~
    container_fg: str     # ::: Container
    code_fg: str          # Codeblöcke & Inline-Code
    code_bg: str          # Dezenter Code-Hintergrund
    selection_bg: str     # Textauswahl
    # --- Oberfläche ---
    toolbar_bg: str       # Werkzeugleiste & Seitenleiste
    toolbar_border: str
    toolbar_fg: str
    button_hover: str
    button_checked: str
    # --- Lektorat, Rechtschreibung & Mikrotypografie ---
    insert_fg: str = "#2E7D32"       # {+eingefügt+}
    delete_fg: str = "#B23B3B"       # {-gestrichen-}
    spellcheck_fg: str = "#C83E37"   # Rechtschreib-Wellenlinie
    nbsp_bg: str = "#D7E6F5"         # Festes Leerzeichen (U+00A0)
    thinspace_bg: str = "#E6DCF5"    # Schmales Leerzeichen (U+202F / U+2009)
    # --- Mechanik-Akzente ---
    ruler_style: str = "acryl"       # acryl | wood_brass | brass | hud | steel | christmas
    ruler_tint: str = "#EFECE2"      # Tönung des Acryl-Zeilenlineals
    ribbon_accent: str = "#B23B3B"   # Farbband-/Typengabel-Akzent
    typebar_style: str = "classic"   # classic | brass | laser | image | <plugin-style>
    typebar_color: str = ""          # Optionale Effektfarbe (z. B. Laserstrahl #FF2A4B)
    page_break_style: str = "simple" # simple | classic | tech | dossier (Spec 008)
    strike_effect: str = "none"      # none | ribbon_shadow | brass_sparks | laser_glow
    chassis_shake: bool = False      # Optionaler 1-px-Chassis-Rückstoß bei Enter (Papier bleibt ruhig)
    # --- Optionale Grafik-, Textur-, Sound- & Schrift-Profile ---
    font_family: str = ""            # Leer = Standard-Schriftart
    chassis_image: str = ""          # Leer = Standard typenwerk.jpg / "none" = aus
    typebar_image: str = ""          # Leer = Vektor-Typenhebel (sonst PNG oder SVG)
    paper_texture: str = ""          # Optionales nahtloses Papierkorn-Bild
    desk_texture: str = ""           # Optionale Schreibtisch-Textur (Holz/Filz/Schiefer)
    desk_image: str = ""             # Optionales Vollbild-Schreibtischbild (Cover-Modus, Spec 008)
    desk_deco_tl: str = ""           # Optionale 4-Ecken-Schreibtisch-Deko (oben links)
    desk_deco_tr: str = ""           # oben rechts
    desk_deco_bl: str = ""           # unten links
    desk_deco_br: str = ""           # unten rechts
    splash_image: str = ""           # Optionale Startgrafik pro Theme
    sound_key: str = ""              # Leer = Standard assets/sounds/key.wav
    sound_bell: str = ""             # Leer = Standard assets/sounds/bell.wav
    sound_ambience: str = ""         # Optionales audio_core-Preset (rain, fireplace, scifi_hum, clock_room, clockwork_steam, soft_room)

    @property
    def button_bg(self) -> str:
        """Kontrastsichere Button-Fläche passend zu toolbar_bg/toolbar_fg (auch bei hellem Papier auf dunklem UI)."""
        if wcag_contrast_ratio(self.paper_bg, self.toolbar_fg) >= 4.5:
            return self.paper_bg
        rgb = _parse_hex_rgb(self.toolbar_bg)
        if rgb is None:
            return self.toolbar_bg
        r, g, b = rgb
        if _relative_luminance(rgb) < 0.25:
            return f"#{min(255, r + 9):02X}{min(255, g + 9):02X}{min(255, b + 8):02X}"
        return f"#{max(0, r - 10):02X}{max(0, g - 10):02X}{max(0, b - 10):02X}"

    @property
    def input_bg(self) -> str:
        """Kontrastsichere Feld-/Listenfläche in Seitenleisten & Dialogen (passend zu toolbar_bg)."""
        if wcag_contrast_ratio(self.paper_bg, self.toolbar_fg) >= 4.5:
            return self.paper_bg
        rgb = _parse_hex_rgb(self.toolbar_bg)
        if rgb is None:
            return self.toolbar_bg
        r, g, b = rgb
        if _relative_luminance(rgb) < 0.25:
            return f"#{max(0, r - 6):02X}{max(0, g - 6):02X}{max(0, b - 5):02X}"
        return f"#{min(255, r + 12):02X}{min(255, g + 12):02X}{min(255, b + 12):02X}"

    @property
    def input_fg(self) -> str:
        """Textfarbe für Feld-/Listenflächen in Seitenleisten & Dialogen (passend zu input_bg)."""
        if wcag_contrast_ratio(self.paper_bg, self.toolbar_fg) >= 4.5:
            return self.text_fg
        return self.toolbar_fg


BUILTIN_THEMES: dict[str, Theme] = {
    "buero": Theme(
        key="buero",
        name="Büro (Standard)",
        desk_bg="#E4E7EB",
        paper_bg="#FFFFFF",
        paper_border="#CBD2D9",
        text_fg="#1F2933",
        dim_fg="#9AA5B1",
        marker_fg="#B0BAC5",
        heading_fg="#1A5FB4",
        footnote_fg="#0B6E99",
        comment_fg="#7B8794",
        highlight_bg="#FFF3B0",
        sup_sub_fg="#6B4C9A",
        container_fg="#2F7D4C",
        code_fg="#334E68",
        code_bg="#F0F4F8",
        selection_bg="#CCE0F5",
        toolbar_bg="#F5F7FA",
        toolbar_border="#D9E2EC",
        toolbar_fg="#243B53",
        button_hover="#E4ECF4",
        button_checked="#CFDCEB",
        insert_fg="#2E7D32",
        delete_fg="#C62828",
        spellcheck_fg="#D32F2F",
        nbsp_bg="#DCEEFF",
        thinspace_bg="#EAE2FA",
        ruler_style="acryl",
        ruler_tint="#F0F4F8",
        ribbon_accent="#1A5FB4",
        typebar_style="classic",
        typebar_image="typenhebel_stahl.svg",
        page_break_style="simple",
        strike_effect="none",
        chassis_shake=False,
        chassis_image="none",
        splash_image="splash_buero.jpg",
    ),
    "historiker": Theme(
        key="historiker",
        name="Der Historiker (Hell)",
        desk_bg="#2F4236",
        paper_bg="#F6F1E5",
        paper_border="#C7BBA4",
        text_fg="#2B2620",
        dim_fg="#ABA18F",
        marker_fg="#BEB4A2",
        heading_fg="#7B2428",
        footnote_fg="#204A6E",
        comment_fg="#7D7466",
        highlight_bg="#EFE0A8",
        sup_sub_fg="#6B4878",
        container_fg="#3E6349",
        code_fg="#3A506B",
        code_bg="#EBE3D2",
        selection_bg="#D8CCB4",
        toolbar_bg="#EDE6D6",
        toolbar_border="#D5CBB6",
        toolbar_fg="#362F27",
        button_hover="#E1D8C3",
        button_checked="#CFC3AA",
        insert_fg="#2E6B38",
        delete_fg="#A62E2E",
        spellcheck_fg="#B8332A",
        nbsp_bg="#D4E2EA",
        thinspace_bg="#E2D8E6",
        ruler_style="wood_brass",
        ruler_tint="#EDE6D6",
        ribbon_accent="#7B2428",
        typebar_style="classic",
        typebar_image="typenhebel_stahl.svg",
        page_break_style="classic",
        strike_effect="ribbon_shadow",
        chassis_shake=True,
        paper_texture="paper_buetten.png",
        desk_texture="desk_filz.png",
        desk_deco_tl="deco_historiker_tl.png",
        desk_deco_tr="deco_historiker_tr.png",
        desk_deco_bl="deco_historiker_bl.png",
        desk_deco_br="deco_historiker_br.png",
        splash_image="splash_historiker.jpg",
        sound_ambience="clock_room",
    ),
    "steampunk": Theme(
        key="steampunk",
        name="Fantasy / Steampunk",
        desk_bg="#181C19",
        paper_bg="#F1E6CC",
        paper_border="#A88B57",
        text_fg="#2A2118",
        dim_fg="#9E8E72",
        marker_fg="#B3A182",
        heading_fg="#7A4818",
        footnote_fg="#275852",
        comment_fg="#776750",
        highlight_bg="#E8CE82",
        sup_sub_fg="#6F3F5E",
        container_fg="#386641",
        code_fg="#3A4B3C",
        code_bg="#E5D7B7",
        selection_bg="#DEC99B",
        toolbar_bg="#1E201D",
        toolbar_border="#3A352C",
        toolbar_fg="#DDD4C3",
        button_hover="#363128",
        button_checked="#443B2B",
        insert_fg="#2A6B37",
        delete_fg="#A62E2E",
        spellcheck_fg="#B8332A",
        nbsp_bg="#D6DFD8",
        thinspace_bg="#E2D4DF",
        ruler_style="brass",
        ruler_tint="#C89B54",
        ribbon_accent="#B67E2E",
        typebar_style="brass",
        typebar_image="typenhebel_steampunk.png",
        chassis_image="steampunk_chassis.png",
        page_break_style="classic",
        strike_effect="brass_sparks",
        chassis_shake=True,
        paper_texture="paper_pergament.png",
        desk_texture="desk_holz.png",
        desk_image="desk_steampunk_full.jpg",
        desk_deco_tl="deco_steampunk_tl.png",
        desk_deco_tr="deco_steampunk_tr.png",
        desk_deco_bl="deco_steampunk_bl.png",
        desk_deco_br="deco_steampunk_br.png",
        sound_ambience="clockwork_steam",
    ),
    "christmas": Theme(
        key="christmas",
        name="Weihnachten / Kaminzimmer",
        desk_bg="#16241D",
        paper_bg="#F5ECDA",
        paper_border="#B39258",
        text_fg="#261D18",
        dim_fg="#9A8C78",
        marker_fg="#B3A38A",
        heading_fg="#8B1E24",
        footnote_fg="#1E563B",
        comment_fg="#766552",
        highlight_bg="#EED58B",
        sup_sub_fg="#7A2F4F",
        container_fg="#225A3C",
        code_fg="#2B4437",
        code_bg="#EAE0C9",
        selection_bg="#DFCAA0",
        toolbar_bg="#18271F",
        toolbar_border="#3B4F3E",
        toolbar_fg="#EDE3CE",
        button_hover="#253A2E",
        button_checked="#5C1E24",
        insert_fg="#1F6A3B",
        delete_fg="#9E242B",
        spellcheck_fg="#B22228",
        nbsp_bg="#D4E3DA",
        thinspace_bg="#E8D8DC",
        ruler_style="christmas",
        ruler_tint="#1D3B2B",
        ribbon_accent="#B5262E",
        typebar_style="brass",
        typebar_image="typenhebel_steampunk.png",
        chassis_image="christmas_chassis.png",
        page_break_style="classic",
        strike_effect="brass_sparks",
        chassis_shake=True,
        paper_texture="paper_pergament.png",
        desk_texture="desk_holz.png",
        desk_image="desk_christmas_full.jpg",
        desk_deco_tl="deco_christmas_tl.png",
        desk_deco_tr="deco_christmas_tr.png",
        desk_deco_bl="deco_christmas_bl.png",
        desk_deco_br="deco_christmas_br.png",
        splash_image="splash_christmas.jpg",
        sound_key="christmas_key.wav",
        sound_bell="christmas_bell.wav",
        sound_ambience="fireplace",
    ),
    "scifi": Theme(
        key="scifi",
        name="Sci-Fi / Orbital",
        desk_bg="#0F131A",
        paper_bg="#161C26",
        paper_border="#283548",
        text_fg="#DCE7F3",
        dim_fg="#586980",
        marker_fg="#4E6078",
        heading_fg="#4FC3F7",
        footnote_fg="#80DEEA",
        comment_fg="#70849E",
        highlight_bg="#24425C",
        sup_sub_fg="#B388FF",
        container_fg="#69F0AE",
        code_fg="#82B1FF",
        code_bg="#1D2533",
        selection_bg="#26405E",
        toolbar_bg="#131822",
        toolbar_border="#243042",
        toolbar_fg="#C9D8E8",
        button_hover="#1E2736",
        button_checked="#29384F",
        insert_fg="#69F0AE",
        delete_fg="#FF5252",
        spellcheck_fg="#FF4D6D",
        nbsp_bg="#1E3A5F",
        thinspace_bg="#352954",
        ruler_style="hud",
        ruler_tint="#1A2230",
        ribbon_accent="#FF2A4B",
        typebar_style="laser",
        typebar_color="#FF2A4B",
        chassis_image="scifi_chassis.png",
        page_break_style="tech",
        strike_effect="laser_glow",
        chassis_shake=False,
        paper_texture="paper_techgrid.png",
        desk_texture="desk_carbon.png",
        desk_deco_tl="deco_scifi_tl.png",
        desk_deco_tr="deco_scifi_tr.png",
        desk_deco_bl="deco_scifi_bl.png",
        desk_deco_br="deco_scifi_br.png",
        splash_image="splash_scifi.jpg",
        sound_ambience="scifi_hum",
    ),
    "krimi": Theme(
        key="krimi",
        name="Krimi / Noir",
        desk_bg="#17181B",
        paper_bg="#232529",
        paper_border="#3B3E45",
        text_fg="#E0E1E4",
        dim_fg="#646870",
        marker_fg="#5C6068",
        heading_fg="#DF4B4B",
        footnote_fg="#8FA8C8",
        comment_fg="#828791",
        highlight_bg="#543232",
        sup_sub_fg="#B58BAE",
        container_fg="#84A88B",
        code_fg="#A6B4C4",
        code_bg="#2B2E34",
        selection_bg="#4D2B2E",
        toolbar_bg="#1C1D20",
        toolbar_border="#32353B",
        toolbar_fg="#D2D4D8",
        button_hover="#2A2C31",
        button_checked="#4A282B",
        insert_fg="#76BA7B",
        delete_fg="#E55353",
        spellcheck_fg="#E55353",
        nbsp_bg="#2B3D4F",
        thinspace_bg="#453047",
        ruler_style="steel",
        ruler_tint="#26282D",
        ribbon_accent="#C62828",
        typebar_style="classic",
        typebar_image="typenhebel_stahl.svg",
        chassis_image="krimi_chassis.png",
        page_break_style="dossier",
        strike_effect="ribbon_shadow",
        chassis_shake=True,
        paper_texture="paper_akte.png",
        desk_texture="desk_schiefer.png",
        desk_deco_tl="deco_krimi_tl.png",
        desk_deco_tr="deco_krimi_tr.png",
        desk_deco_bl="deco_krimi_bl.png",
        desk_deco_br="deco_krimi_br.png",
        splash_image="splash_krimi.jpg",
        sound_ambience="rain",
    ),
    "papier": Theme(
        key="papier",
        name="Papier (Klassik)",
        desk_bg="#DCD6CA",
        paper_bg="#F7F4EC",
        paper_border="#C8C1B4",
        text_fg="#2B2A27",
        dim_fg="#B8B2A6",
        marker_fg="#C4BEB2",
        heading_fg="#6B3E26",
        footnote_fg="#2A6F97",
        comment_fg="#8A857C",
        highlight_bg="#F3E5AB",
        sup_sub_fg="#7A5195",
        container_fg="#4A7C59",
        code_fg="#3D5A80",
        code_bg="#EAE5D9",
        selection_bg="#D8CEB8",
        toolbar_bg="#EFECE2",
        toolbar_border="#DFD9CA",
        toolbar_fg="#3B3934",
        button_hover="#E2DCCB",
        button_checked="#D2C8B2",
        insert_fg="#2E7D32",
        delete_fg="#B23B3B",
        spellcheck_fg="#C83E37",
        nbsp_bg="#D7E6F5",
        thinspace_bg="#E6DCF5",
        ruler_style="acryl",
        ruler_tint="#EFECE2",
        ribbon_accent="#B23B3B",
        typebar_style="classic",
        typebar_image="typenhebel_stahl.svg",
        page_break_style="simple",
        strike_effect="none",
        chassis_shake=False,
        paper_texture="paper_buetten.png",
    ),
    "sepia": Theme(
        key="sepia",
        name="Sepia (Vintage)",
        desk_bg="#CFC3AE",
        paper_bg="#F2E8D5",
        paper_border="#BDAF96",
        text_fg="#33291E",
        dim_fg="#A89A84",
        marker_fg="#B8AA93",
        heading_fg="#7A3E1D",
        footnote_fg="#345E7D",
        comment_fg="#7F7363",
        highlight_bg="#E8D28B",
        sup_sub_fg="#6F4A84",
        container_fg="#496B4B",
        code_fg="#47596B",
        code_bg="#E6D9C2",
        selection_bg="#D4C2A3",
        toolbar_bg="#E8DCC6",
        toolbar_border="#CFC1A8",
        toolbar_fg="#3D3124",
        button_hover="#DBCCB2",
        button_checked="#C9B798",
        insert_fg="#2E6B30",
        delete_fg="#A63636",
        spellcheck_fg="#B83B33",
        nbsp_bg="#D5DFDF",
        thinspace_bg="#DFD5E3",
        ruler_style="wood_brass",
        ruler_tint="#E8DCC6",
        ribbon_accent="#9E332B",
        typebar_style="classic",
        typebar_image="typenhebel_stahl.svg",
        page_break_style="classic",
        strike_effect="ribbon_shadow",
        chassis_shake=False,
        paper_texture="paper_pergament.png",
        desk_texture="desk_holz.png",
    ),
    "nacht": Theme(
        key="nacht",
        name="Nacht (Dunkel)",
        desk_bg="#18191B",
        paper_bg="#232528",
        paper_border="#36393F",
        text_fg="#E2DED6",
        dim_fg="#61656C",
        marker_fg="#595D64",
        heading_fg="#D99B66",
        footnote_fg="#6FA8DC",
        comment_fg="#7E848C",
        highlight_bg="#544B27",
        sup_sub_fg="#B48EAD",
        container_fg="#8FBC8F",
        code_fg="#88A9C3",
        code_bg="#2C2F34",
        selection_bg="#3D4450",
        toolbar_bg="#1E2023",
        toolbar_border="#31343A",
        toolbar_fg="#D0CCC4",
        button_hover="#2D3036",
        button_checked="#3D424B",
        insert_fg="#6FBF73",
        delete_fg="#E06C75",
        spellcheck_fg="#E06C75",
        nbsp_bg="#2E4257",
        thinspace_bg="#423354",
        ruler_style="steel",
        ruler_tint="#2A2D33",
        ribbon_accent="#D99B66",
        typebar_style="classic",
        typebar_image="typenhebel_stahl.svg",
        page_break_style="simple",
        strike_effect="none",
        chassis_shake=False,
        desk_texture="desk_schiefer.png",
    ),
}


def _theme_from_dict(key: str, data: dict) -> Theme:
    """Erstellt ein Theme mit sicheren Fallbacks für fehlende oder leere Standardfelder."""
    builtin_ref = BUILTIN_THEMES.get(key)
    base = asdict(builtin_ref if builtin_ref is not None else BUILTIN_THEMES["papier"])
    valid_keys = set(base.keys())
    bool_keys = {k for k, v in base.items() if isinstance(v, bool)}
    inherit_when_empty = {"typebar_image", "splash_image"}
    for k, v in data.items():
        if k not in valid_keys:
            continue
        if k in bool_keys:
            if isinstance(v, bool):
                base[k] = v
            elif isinstance(v, (int, float)):
                base[k] = bool(v)
            elif isinstance(v, str):
                sval = v.strip().lower()
                if sval in ("true", "1", "yes", "ja", "on", "an"):
                    base[k] = True
                elif sval in ("false", "0", "no", "nein", "off", "aus"):
                    base[k] = False
        elif isinstance(v, str):
            if k in inherit_when_empty and not v.strip():
                continue
            base[k] = v

    raw_tb = str(data.get("typebar_image", "")).strip()
    if not raw_tb:
        style = str(base.get("typebar_style", "classic")).strip().lower()
        if style == "brass":
            base["typebar_image"] = "typenhebel_messing.svg"
        elif style == "laser":
            base["typebar_image"] = ""
        elif not base.get("typebar_image"):
            base["typebar_image"] = "typenhebel_stahl.svg"

    base["key"] = key
    if not base.get("name"):
        base["name"] = key
    rstyle = str(base.get("ruler_style", "acryl") or "acryl").strip().lower()
    base["ruler_style"] = rstyle if rstyle in VALID_RULER_STYLES else "acryl"
    pbstyle = str(base.get("page_break_style", "simple") or "simple").strip().lower()
    base["page_break_style"] = pbstyle if pbstyle in VALID_PAGE_BREAK_STYLES else "simple"
    seff = str(base.get("strike_effect", "none") or "none").strip().lower()
    base["strike_effect"] = seff if seff in VALID_STRIKE_EFFECTS else "none"
    return Theme(**base)


def load_all_themes(themes_dir: Path | None = None) -> dict[str, Theme]:
    """
    Lädt Themes in der Reihenfolge:
    1. Eingebaute Themes
    2. Mitgelieferte .json-Themes aus assets/themes/
    3. Benutzer-Themes aus %APPDATA%\\SchreibmaschinePY\\themes\\ (dürfen überschreiben)
    """
    themes = dict(BUILTIN_THEMES)
    dirs = [themes_dir if themes_dir is not None else get_builtin_themes_dir(), get_user_themes_dir()]

    for folder in dirs:
        if not folder or not folder.exists():
            continue
        for json_file in sorted(folder.glob("*.json")):
            try:
                data = json.loads(json_file.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    themes[json_file.stem] = _theme_from_dict(json_file.stem, data)
            except (OSError, TypeError, json.JSONDecodeError):
                continue

    return themes


def sanitize_theme_key(name: str) -> str:
    """Erzeugt aus einem Theme-Namen einen sicheren Dateinamen (ohne .json)."""
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip().lower()).strip("_")
    return slug or "mein_theme"


def save_user_theme(theme: Theme) -> Path:
    """Speichert ein Theme als .json im schreibbaren Benutzer-Theme-Ordner."""
    key = sanitize_theme_key(theme.key or theme.name)
    theme.key = key
    target = get_user_themes_dir() / f"{key}.json"
    target.write_text(
        json.dumps(asdict(theme), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return target


def is_user_theme(key: str) -> bool:
    return (get_user_themes_dir() / f"{key}.json").exists()


def delete_user_theme(key: str) -> bool:
    """Löscht eine Benutzer-Theme-Datei (eingebaute Themes bleiben erhalten)."""
    target = get_user_themes_dir() / f"{key}.json"
    if target.exists():
        target.unlink()
        return True
    return False


def is_builtin_theme(key: str) -> bool:
    return key in BUILTIN_THEMES


def unique_user_theme_key(
    base_name: str,
    existing_keys: set[str] | list[str] | None = None,
) -> str:
    """Erzeugt einen kollisionsfreien, dateisicheren Theme-Schlüssel (ohne Builtins/Dateien zu überschreiben)."""
    base = sanitize_theme_key(base_name)
    taken: set[str] = set(BUILTIN_THEMES.keys())
    if existing_keys:
        taken.update(str(k).strip().lower() for k in existing_keys if str(k).strip())
    user_dir = get_user_themes_dir()
    if user_dir.exists():
        for f in user_dir.glob("*.json"):
            taken.add(f.stem.lower())

    if base.lower() not in taken:
        return base
    suffix = 2
    while f"{base}_{suffix}".lower() in taken:
        suffix += 1
    return f"{base}_{suffix}"


def _parse_hex_rgb(hex_color: str) -> tuple[int, int, int] | None:
    s = str(hex_color or "").strip().lstrip("#")
    if len(s) == 3 and all(c in "0123456789abcdefABCDEF" for c in s):
        s = "".join(ch * 2 for ch in s)
    if len(s) == 6 and all(c in "0123456789abcdefABCDEF" for c in s):
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    return None


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    def _lin(ch: int) -> float:
        c = ch / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def wcag_contrast_ratio(hex_a: str, hex_b: str) -> float:
    """Berechnet das Kontrastverhältnis nach WCAG 2.1 (1.0 bis 21.0, rein mathematisch)."""
    rgb_a = _parse_hex_rgb(hex_a)
    rgb_b = _parse_hex_rgb(hex_b)
    if rgb_a is None or rgb_b is None:
        return 1.0
    la = _relative_luminance(rgb_a)
    lb = _relative_luminance(rgb_b)
    hi = max(la, lb)
    lo = min(la, lb)
    return round((hi + 0.05) / (lo + 0.05), 2)


def copy_asset_to_user_themes(
    src_path: Path | str,
    subdir: str = "assets",
    *,
    user_themes_dir: Path | None = None,
) -> str:
    """
    Kopiert ein Benutzer-Asset (Textur, Schreibtischbild, Chassis, Splash, Sound) portabel
    in den Benutzer-Theme-Ordner (%APPDATA%\\SchreibmaschinePY\\themes\\<subdir>)
    und gibt den relativen Dateinamen zurück.
    """
    src = Path(src_path)
    if not src.is_file():
        raise FileNotFoundError(f"Asset-Datei nicht gefunden: {src}")

    base_dir = user_themes_dir if user_themes_dir is not None else get_user_themes_dir()
    dest_dir = base_dir / subdir if subdir else base_dir
    dest_dir.mkdir(parents=True, exist_ok=True)

    stem = sanitize_theme_key(src.stem)
    ext = src.suffix.lower() or ".png"
    target = dest_dir / f"{stem}{ext}"

    # Liegt die Datei bereits am Zielort, nichts kopieren
    try:
        if target.exists() and target.resolve() == src.resolve():
            return target.name
    except OSError:
        pass

    if target.exists():
        # Bei identischem Inhalt bestehende Datei wiederverwenden, sonst hochzählen
        try:
            if target.read_bytes() == src.read_bytes():
                return target.name
        except OSError:
            pass
        idx = 2
        while (dest_dir / f"{stem}_{idx}{ext}").exists():
            idx += 1
        target = dest_dir / f"{stem}_{idx}{ext}"

    shutil.copy2(src, target)
    return target.name


def parse_theme_json_text(key: str, raw_text: str) -> Theme:
    """Parst und validiert eine Theme-JSON-Zeichenkette defensiv (fehlende Felder -> sichere Defaults)."""
    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Ungültiges JSON-Format: {exc.msg} (Zeile {exc.lineno})") from exc
    if not isinstance(data, dict):
        raise ValueError("Die Theme-Datei enthält kein gültiges JSON-Objekt.")
    if not any(isinstance(data.get(k), str) for k in ("name", "paper_bg", "text_fg", "desk_bg")):
        raise ValueError("Die JSON-Datei enthält keine erkennbaren Theme-Felder (z. B. name, paper_bg, text_fg).")
    clean_key = sanitize_theme_key(key or str(data.get("key") or data.get("name") or "import_theme"))
    return _theme_from_dict(clean_key, data)