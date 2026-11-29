from dataclasses import dataclass


@dataclass
class TypographyProfile:
    key: str
    name: str
    double_open: str
    double_close: str
    single_open: str
    single_close: str
    en_dash: bool = True      # "--"  -> "–"
    ellipsis: bool = True     # "..." -> "…"
    enabled: bool = True


PROFILES: dict[str, TypographyProfile] = {
    "deutsch": TypographyProfile(
        key="deutsch",
        name="Deutsch („…“ / ‚…‘)",
        double_open="„",
        double_close="“",
        single_open="‚",
        single_close="‘",
    ),
    "guillemets_de": TypographyProfile(
        key="guillemets_de",
        name="Buchdruck DE (»…« / ›…‹)",
        double_open="»",
        double_close="«",
        single_open="›",
        single_close="‹",
    ),
    "schweiz": TypographyProfile(
        key="schweiz",
        name="Schweiz / FR («…» / ‹…›)",
        double_open="«",
        double_close="»",
        single_open="‹",
        single_close="›",
    ),
    "englisch": TypographyProfile(
        key="englisch",
        name="Englisch (“…” / ‘…’)",
        double_open="“",
        double_close="”",
        single_open="‘",
        single_close="’",
    ),
    "aus": TypographyProfile(
        key="aus",
        name="Typografie aus",
        double_open='"',
        double_close='"',
        single_open="'",
        single_close="'",
        en_dash=False,
        ellipsis=False,
        enabled=False,
    ),
}

# Zeichen, nach denen ein Anführungszeichen immer öffnend ist
OPENING_TRIGGERS = set(" \t([{_*–—")


class TypographyEngine:
    """Prüft beim Tippen, ob ein Zeichen typografisch ersetzt werden soll."""

    def __init__(self, profile: TypographyProfile | None = None):
        self.profile = profile or PROFILES["deutsch"]

    def process(self, typed_char: str, text_before: str) -> tuple[int, str] | None:
        """
        Gibt (anzahl_zu_loeschender_zeichen, ersatztext) zurück
        oder None, wenn das Zeichen normal getippt werden soll.
        """
        if not self.profile.enabled or not typed_char:
            return None

        prev_char = text_before[-1] if text_before else ""
        is_opening = (not prev_char) or (prev_char in OPENING_TRIGGERS)

        if typed_char == '"':
            return (0, self.profile.double_open if is_opening else self.profile.double_close)

        if typed_char == "'":
            return (0, self.profile.single_open if is_opening else self.profile.single_close)

        if typed_char == "-" and self.profile.en_dash and text_before.endswith("-"):
            return (1, "–")

        if typed_char == "." and self.profile.ellipsis and text_before.endswith(".."):
            return (2, "…")

        return None
