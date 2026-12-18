# synthDrivers/_tsmCore/lang_detector.py
# Pure-Python lightweight multilingual detector and speech sequence transformer
# for Trilingual Speech Manager (TSM), supporting up to 10 active languages.

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Optional, Sequence

from .languages import (
    ALL_LANGUAGE_CODES,
    LANGUAGE_MAP,
    LATIN_LANGUAGE_CODES,
)


LANG_JA = "ja"
LANG_EN = "en"
LANG_FR = "fr"

# Characters that some Japanese synths struggle to pronounce directly
# (small Roman numerals -> uppercase Roman numerals).
JPN_TRANSLATE = {
    0x2170: 0x2160,
    0x2171: 0x2161,
    0x2172: 0x2162,
    0x2173: 0x2163,
    0x2174: 0x2164,
    0x2175: 0x2165,
    0x2176: 0x2166,
    0x2177: 0x2167,
    0x2178: 0x2168,
    0x2179: 0x2169,
}

# French-characteristic diacritics and ligatures (plus French guillemets).
_FR_DIACRITIC_CHARS = frozenset("éèêëàâçùûüôîïÿœæÉÈÊËÀÂÇÙÛÜÔÎÏŸŒÆ«»")

# French elisions (e.g. l'université, d'inscription, c'est, qu'il, j'ai).
_FR_ELISION_RE = re.compile(
    r"(?i)(?:^|[\s(\[\"«])(?:l|d|j|c|n|m|t|s|qu|jusqu|lorsqu|puisqu)['’][a-zàâçéèêëîïôûùüÿœæ]"
)

# English contractions (e.g. don't, you're, we've, it'll, I'm).
_EN_CONTRACTION_RE = re.compile(
    r"(?i)\b(?:[a-z]+['’](?:re|ve|ll|m)|(?:don|doesn|didn|isn|aren|wasn|weren|haven|hasn|hadn|won|wouldn|couldn|shouldn|can|mustn)['’]t)\b"
)

# URL / email detection to avoid splitting or misclassifying technical tokens.
_URL_OR_EMAIL_RE = re.compile(r"(?i)(?:https?://\S+|www\.\S+|\S+@\S+\.\S+)")

# Word tokenizer preserving Latin letters with diacritics.
_LATIN_WORD_RE = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿŒœÆæß]+")

# Bilingual inline delimiter frequently used in Canadian/Quebec bilingual headings and subjects
# (e.g. "Course Registration / Inscription aux cours", "Notice | Avis").
_BILINGUAL_SPLIT_RE = re.compile(r"(\s+[|/]\s+|\r?\n)")

# Strong French cues (greetings, Quebec/academic terms, unambiguous French words).
_FR_STRONG_WORDS = frozenset({
    "bonjour", "bonsoir", "salut", "merci", "veuillez", "cordialement",
    "madame", "monsieur", "mesdames", "messieurs", "bienvenue",
    "québec", "quebec", "montréal", "montreal", "français", "française",
    "francais", "francaise", "étudiant", "étudiants", "étudiante", "étudiantes",
    "etudiant", "etudiants", "etudiante", "etudiantes",
    "université", "universite", "inscription", "horaire", "horaires",
    "automne", "hiver", "printemps", "aujourd", "voici", "voilà", "voila",
    "avis", "rappel", "objet", "semaine", "heures", "consulter",
    "cliquez", "cliquer", "souhaitons", "souhaite", "ci-dessous", "dessous",
    "francophone", "bilingue", "accueil", "courriel", "courriels",
    "département", "departement", "faculté", "faculte", "professeur", "professeure",
    "numéro", "numero", "téléphone", "telephone", "année", "annee",
})

# Standard French function words and common verbs/nouns.
_FR_WORDS = frozenset({
    "le", "la", "les", "un", "une", "des", "du", "au", "aux", "de",
    "et", "ou", "où", "est", "sont", "être", "etre", "avoir",
    "dans", "pour", "par", "sur", "avec", "sans", "sous", "chez", "vers",
    "mais", "donc", "car", "que", "qui", "quoi", "dont",
    "ce", "cet", "cette", "ces", "mon", "ma", "mes", "ton", "ta", "tes",
    "son", "sa", "ses", "notre", "nos", "votre", "vos", "leur", "leurs",
    "je", "tu", "il", "elle", "nous", "vous", "ils", "elles",
    "ne", "pas", "plus", "très", "tres", "bien", "tout", "tous", "toute", "toutes",
    "aussi", "comme", "quand", "cher", "chère", "chere", "chers", "chères", "cheres",
    "cours", "langue", "langues", "suite", "suit", "afin", "cela", "ceci",
    "entre", "après", "apres", "avant", "pendant", "depuis", "chaque", "plusieurs",
    "aucun", "aucune", "autre", "autres", "même", "meme",
    "fait", "faire", "peut", "peuvent", "doit", "doivent", "sera", "seront", "été", "ete",
    "suivre", "suivant", "suivante", "suivants", "suivantes",
    "nouveau", "nouvelle", "nouveaux", "nouvelles", "jour", "jours", "heure",
    "lien", "liens", "message", "pièce", "piece", "jointe",
    "aller", "allez", "vais", "comment", "pourquoi", "beaucoup", "peu",
    "ici", "toujours", "jamais", "encore", "déjà", "deja", "maintenant",
    "demain", "hier", "prochain", "prochaine", "dernier", "dernière", "derniere",
    "trouver", "savoir", "pouvoir", "vouloir", "devoir", "prendre", "donner",
    "voir", "dire", "venir", "mettre", "passer", "rester", "envoyer", "recevoir",
})

# Standard English function words, academic/email words, and common UI words.
_EN_WORDS = frozenset({
    "the", "an", "and", "or", "but", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "shall", "should",
    "can", "could", "may", "might", "must",
    "of", "to", "in", "for", "with", "at", "by", "from", "about", "into",
    "through", "during", "before", "after", "above", "below", "between", "under",
    "again", "further", "then", "once", "here", "there", "when", "where", "why", "how",
    "all", "any", "both", "each", "few", "more", "most", "other", "some", "such",
    "nor", "not", "only", "own", "same", "so", "than", "too", "very",
    "that", "this", "these", "those", "it", "its", "they", "them", "their",
    "we", "us", "our", "you", "your", "he", "him", "his", "she", "her", "my", "me",
    "which", "who", "whom", "what", "if", "because", "while", "until",
    "please", "thank", "thanks", "hello", "dear", "regards", "sincerely",
    "student", "students", "university", "course", "courses", "registration",
    "schedule", "fall", "winter", "summer", "spring", "english", "french",
    "following", "follows", "welcome", "email", "emails", "click", "link", "links",
    "notice", "reminder", "subject", "attached", "attachment", "week", "weeks",
    "day", "days", "hours", "hour", "today", "tomorrow", "yesterday", "next", "last",
    "new", "open", "close", "save", "cancel", "settings", "options", "help",
    "view", "tools", "search", "find", "button", "edit", "window", "desktop",
    "dialog", "check", "checked", "unchecked", "selected", "unselected",
    "expanded", "collapsed", "heading", "level", "visited", "clickable",
    "review", "update", "updated", "important", "available", "required",
    "submit", "deadline", "class", "classes", "department", "faculty", "campus",
})

# Additional Latin-script language profiles for multi-language expansion (es, de, it, pt).
_EXTRA_LATIN_CHARS: dict[str, frozenset[str]] = {
    "es": frozenset("ñÑ¿¡áéíóúüÁÉÍÓÚÜ"),
    "de": frozenset("ßäöüÄÖÜ"),
    "it": frozenset("àèéìòùÀÈÉÌÒÙ"),
    "pt": frozenset("ãõçáâéêíóôúÃÕÇÁÂÉÊÍÓÔÚ"),
}

_EXTRA_LATIN_STRONG_CHARS: dict[str, frozenset[str]] = {
    "es": frozenset("ñÑ¿¡"),
    "de": frozenset("ßäöÄÖ"),
    "it": frozenset("ìòÌÒ"),
    "pt": frozenset("ãõÃÕ"),
}

_EXTRA_LATIN_WORDS: dict[str, frozenset[str]] = {
    "es": frozenset({
        "hola", "gracias", "por", "favor", "buenos", "días", "dias", "buenas",
        "el", "los", "las", "una", "unos", "unas", "del", "al", "con", "sin",
        "para", "pero", "porque", "como", "cuando", "donde", "este", "esta",
        "estos", "estas", "muy", "más", "mas", "también", "tambien", "español",
        "espanol", "prueba", "lectura", "mensaje", "usuario", "tiempo", "todos",
        "hola", "usted", "ustedes", "nosotros", "ellos", "puede", "pueden", "está",
        "estan", "son", "ser", "tiene", "tienen", "hacer", "desde", "hasta",
    }),
    "de": frozenset({
        "hallo", "danke", "bitte", "guten", "tag", "morgen", "abend", "deutsch",
        "der", "die", "das", "den", "dem", "des", "ein", "eine", "einen", "einem",
        "einer", "und", "oder", "aber", "nicht", "auch", "noch", "schon", "sehr",
        "mit", "von", "für", "fur", "auf", "aus", "bei", "nach", "über", "uber",
        "unter", "zwischen", "durch", "gegen", "ohne", "ich", "wir", "sie", "ihr",
        "ist", "sind", "war", "waren", "haben", "wird", "werden", "kann", "können",
        "dies", "diese", "dieser", "dieses", "sprachtest", "lesen", "sprache",
    }),
    "it": frozenset({
        "ciao", "grazie", "prego", "buongiorno", "buonasera", "italiano", "italiana",
        "il", "lo", "gli", "del", "della", "delle", "degli", "nel", "nella", "nelle",
        "con", "per", "senza", "anche", "molto", "più", "piu", "come", "quando",
        "dove", "perché", "perche", "questo", "questa", "questi", "queste",
        "sono", "siamo", "essere", "avere", "può", "puo", "possono", "tutto",
        "tutti", "tutte", "lettura", "messaggio", "lingua", "voce", "esempio",
    }),
    "pt": frozenset({
        "olá", "ola", "obrigado", "obrigada", "bom", "dia", "boa", "tarde", "noite",
        "português", "portugues", "os", "as", "um", "uma", "uns", "umas", "dos",
        "das", "pelo", "pela", "com", "sem", "para", "mas", "porque", "como",
        "quando", "onde", "este", "esta", "estes", "estas", "muito", "mais",
        "também", "tambem", "não", "nao", "são", "sao", "está", "estao", "você",
        "voce", "vocês", "voces", "nós", "nos", "eles", "elas", "pode", "podem",
        "leitura", "teste", "mensagem", "idioma", "voz", "exemplo",
    }),
}

# Chinese-characteristic characters (simplified forms & high-frequency Chinese particles
# rarely or never appearing as standalone Japanese prose without Kana).
_ZH_STRONG_CHARS = frozenset(
    "这那们吗呢吧啊个为与发说进还会对没很着过把给让从到只就都要和在是的了"
    "语语音测试谢谢请欢迎国学时电脑系统设置语言"
)

# High-contrast character trigrams (English vs French).
_FR_TRIGRAMS = frozenset({
    " de", "de ", " le", "le ", " la", "la ", "les", "des", "que", "ue ",
    "qui", "qu'", "ais", "ait", "aux", "eux", "eau", "ous", "vou", "nou",
    "pas", "est", "dan", "ans", "pou", "ave", "vec", "che", "oir", "eur",
    "ez ", "ons", "ont", "ell", "lle", "tte", "tre", "ion", "men", "ent",
    " du", "du ", " au", "au ", " et", "et ", " en", "en ", " ce", " se",
    "ieu", "ien", "ain", "oin", "gne", "cha", "cho",
})

_EN_TRIGRAMS = frozenset({
    " th", "the", "he ", "ing", "ng ", "ed ", "and", "nd ", "tha", "hat",
    "his", "you", "wit", "ith", "ght", "igh", "oul", "uld", "whi", "whe",
    "wha", "sh ", "ck ", "ay ", "ow ", "ew ", "of ", " of", " to", "to ",
    " in", "in ", "for", " fo", " is", "is ", "are", "was", "wer", "hav",
    "ave", "her", "all", "not", "but", "out", "use", "ity", "ess",
    "tch", "dge", "kno", "wor", "how",
})


@dataclass(frozen=True)
class DetectionOptions:
    strategy: str = "sentence"  # "sentence" or "word"
    detection_mode: str = "auto"  # "auto" or an enabled Latin language code
    default_latin_lang: str = LANG_EN
    french_locale: str = "fr_CA"  # Kept for backwards compatibility
    respect_markup_lang: bool = True
    context_carry_over: bool = True
    enabled_languages: tuple[str, ...] = (LANG_JA, LANG_EN, LANG_FR)
    primary_lang: str = LANG_JA
    locales: tuple[tuple[str, str], ...] = ()

    def locale_for(self, lang: str) -> str:
        for code, loc in self.locales:
            if code == lang and loc:
                return loc
        if lang == LANG_FR and self.french_locale:
            return self.french_locale
        spec = LANGUAGE_MAP.get(lang)
        return spec.default_locale if spec else "en_US"


def is_kana_char(codepoint: int) -> bool:
    return (
        (0x3040 <= codepoint <= 0x30FF)  # Hiragana & Katakana
        or (0x31F0 <= codepoint <= 0x31FF)  # Katakana Phonetic Extensions
        or (0xFF65 <= codepoint <= 0xFF9F)  # Halfwidth Katakana
    )


def is_cjk_ideograph(codepoint: int) -> bool:
    return (
        (0x3400 <= codepoint <= 0x4DBF)
        or (0x4E00 <= codepoint <= 0x9FFF)
        or (0xF900 <= codepoint <= 0xFAFF)
    )


def is_japanese_char(codepoint: int) -> bool:
    """Return True if a Unicode codepoint belongs to Japanese script/symbols."""
    return (
        (0x3000 <= codepoint <= 0x30FF)  # CJK punctuation, Hiragana, Katakana
        or (0x31F0 <= codepoint <= 0x31FF)  # Katakana Phonetic Extensions
        or is_cjk_ideograph(codepoint)
        or (0xFF01 <= codepoint <= 0xFFEF)  # Fullwidth forms & Halfwidth Katakana
        or (0x2160 <= codepoint <= 0x217F)  # Roman numerals
    )


def is_hangul_char(codepoint: int) -> bool:
    return (
        (0xAC00 <= codepoint <= 0xD7AF)
        or (0x1100 <= codepoint <= 0x11FF)
        or (0x3130 <= codepoint <= 0x318F)
    )


def is_cyrillic_char(codepoint: int) -> bool:
    return 0x0400 <= codepoint <= 0x052F


def is_arabic_char(codepoint: int) -> bool:
    return (
        (0x0600 <= codepoint <= 0x06FF)
        or (0x0750 <= codepoint <= 0x077F)
        or (0x08A0 <= codepoint <= 0x08FF)
    )


def is_greek_char(codepoint: int) -> bool:
    return (0x0370 <= codepoint <= 0x03FF) or (0x1F00 <= codepoint <= 0x1FFF)


def is_thai_char(codepoint: int) -> bool:
    return 0x0E00 <= codepoint <= 0x0E7F


def is_devanagari_char(codepoint: int) -> bool:
    return 0x0900 <= codepoint <= 0x097F


def is_latin_letter(ch: str) -> bool:
    cp = ord(ch)
    return ch.isalpha() and (
        (0x0041 <= cp <= 0x024F) or (0x1E00 <= cp <= 0x1EFF)
    )


def has_japanese(text: str) -> bool:
    for ch in text:
        if is_japanese_char(ord(ch)):
            return True
    return False


def has_latin_letters(text: str) -> bool:
    for ch in text:
        if is_latin_letter(ch):
            return True
    return False


def normalize_lang_code(raw_lang: Optional[str]) -> Optional[str]:
    """Normalize NVDA language tags like 'fr_CA', 'fr-FR', 'ja_JP', 'zh-Hans', 'en'."""
    if not raw_lang:
        return None
    normalized = raw_lang.replace("-", "_").strip()
    if not normalized:
        return None
    base = normalized.split("_")[0].lower()
    if base in ALL_LANGUAGE_CODES:
        return base
    return base


def _classify_non_latin_script(
    text: str,
    enabled: Sequence[str],
    primary_lang: str,
    context_lang: Optional[str],
) -> Optional[str]:
    """Detect non-Latin script languages among the currently enabled languages."""
    enabled_set = set(enabled)
    has_kana = False
    cjk_count = 0
    zh_cue_count = 0

    for ch in text:
        cp = ord(ch)
        if "ko" in enabled_set and is_hangul_char(cp):
            return "ko"
        if "ru" in enabled_set and is_cyrillic_char(cp):
            return "ru"
        if "ar" in enabled_set and is_arabic_char(cp):
            return "ar"
        if "el" in enabled_set and is_greek_char(cp):
            return "el"
        if "th" in enabled_set and is_thai_char(cp):
            return "th"
        if "hi" in enabled_set and is_devanagari_char(cp):
            return "hi"
        if is_kana_char(cp):
            has_kana = True
        elif is_cjk_ideograph(cp):
            cjk_count += 1
            if ch in _ZH_STRONG_CHARS:
                zh_cue_count += 1

    if has_kana and "ja" in enabled_set:
        return "ja"

    if cjk_count > 0:
        ja_on = "ja" in enabled_set
        zh_on = "zh" in enabled_set
        if ja_on and not zh_on:
            return "ja"
        if zh_on and not ja_on:
            return "zh"
        if ja_on and zh_on:
            if zh_cue_count >= 1:
                return "zh"
            if context_lang in ("ja", "zh"):
                return context_lang
            return primary_lang if primary_lang in ("ja", "zh") else "ja"

    if "ja" in enabled_set and has_japanese(text):
        return "ja"

    return None


def score_french_vs_english(text: str) -> float:
    """
    Compute a lightweight French-vs-English score for a Latin-script string.
    Positive score favors French; negative score favors English.
    """
    cleaned = _URL_OR_EMAIL_RE.sub(" ", text)
    if not cleaned.strip():
        return 0.0

    score = 0.0

    diacritic_count = sum(1 for ch in cleaned if ch in _FR_DIACRITIC_CHARS)
    if diacritic_count:
        score += min(diacritic_count * 2.2, 7.5)

    fr_elisions = len(_FR_ELISION_RE.findall(cleaned))
    if fr_elisions:
        score += fr_elisions * 2.6

    en_contractions = len(_EN_CONTRACTION_RE.findall(cleaned))
    if en_contractions:
        score -= en_contractions * 2.6

    words = [w.lower() for w in _LATIN_WORD_RE.findall(cleaned)]
    if not words:
        return score

    for w in words:
        if w in _FR_STRONG_WORDS:
            score += 2.8
        elif w in _FR_WORDS:
            score += 1.4
        elif w in _EN_WORDS:
            score -= 1.4
        elif w == "a":
            score -= 0.4
        elif w == "on":
            score -= 0.2

    lowered = " " + " ".join(words) + " "
    if len(lowered) >= 5:
        fr_tri = 0
        en_tri = 0
        for i in range(len(lowered) - 2):
            tri = lowered[i : i + 3]
            in_fr = tri in _FR_TRIGRAMS
            in_en = tri in _EN_TRIGRAMS
            if in_fr and not in_en:
                fr_tri += 1
            elif in_en and not in_fr:
                en_tri += 1
        score += max(-4.0, min(4.0, (fr_tri - en_tri) * 0.35))

    return score


def _score_latin_candidate(lang: str, cleaned: str, words: list[str]) -> float:
    """Compute a positive confidence score for a Latin-script language candidate."""
    if lang == "en":
        score = 0.0
        score += len(_EN_CONTRACTION_RE.findall(cleaned)) * 2.6
        for w in words:
            if w in _EN_WORDS:
                score += 1.5
        lowered = " " + " ".join(words) + " "
        if len(lowered) >= 5:
            en_tri = sum(
                1
                for i in range(len(lowered) - 2)
                if lowered[i : i + 3] in _EN_TRIGRAMS
                and lowered[i : i + 3] not in _FR_TRIGRAMS
            )
            score += min(3.5, en_tri * 0.3)
        return score

    if lang == "fr":
        score = 0.0
        diac = sum(1 for ch in cleaned if ch in _FR_DIACRITIC_CHARS)
        if diac:
            score += min(diac * 2.0, 7.0)
        score += len(_FR_ELISION_RE.findall(cleaned)) * 2.6
        for w in words:
            if w in _FR_STRONG_WORDS:
                score += 2.8
            elif w in _FR_WORDS:
                score += 1.4
        lowered = " " + " ".join(words) + " "
        if len(lowered) >= 5:
            fr_tri = sum(
                1
                for i in range(len(lowered) - 2)
                if lowered[i : i + 3] in _FR_TRIGRAMS
                and lowered[i : i + 3] not in _EN_TRIGRAMS
            )
            score += min(3.5, fr_tri * 0.3)
        return score

    # Spanish / German / Italian / Portuguese
    score = 0.0
    strong_chars = _EXTRA_LATIN_STRONG_CHARS.get(lang, frozenset())
    diac_chars = _EXTRA_LATIN_CHARS.get(lang, frozenset())
    word_set = _EXTRA_LATIN_WORDS.get(lang, frozenset())

    strong_hits = sum(1 for ch in cleaned if ch in strong_chars)
    diac_hits = sum(1 for ch in cleaned if ch in diac_chars)
    if strong_hits:
        score += min(strong_hits * 3.0, 9.0)
    if diac_hits:
        score += min(diac_hits * 1.2, 4.5)
    for w in words:
        if w in word_set:
            score += 1.8
    return score


def detect_latin_language(
    text: str,
    *,
    mode: str = "auto",
    markup_hint: Optional[str] = None,
    candidates: Sequence[str] = (LANG_EN, LANG_FR),
) -> Optional[str]:
    """
    Decide among enabled Latin-script languages.
    Returns None if the text is too short or ambiguous to decide confidently.
    """
    latin_candidates = [c for c in candidates if c in LATIN_LANGUAGE_CODES]
    if not latin_candidates:
        return None
    if mode != "auto" and mode in latin_candidates:
        return mode
    if len(latin_candidates) == 1:
        return latin_candidates[0]

    if not has_latin_letters(text):
        return None

    # Use the tuned Quebec-friendly English/French scorer whenever the enabled
    # Latin pair is specifically English + French.
    if set(latin_candidates) == {LANG_EN, LANG_FR}:
        score = score_french_vs_english(text)
        fr_threshold = 2.4 if markup_hint == LANG_EN else 1.7
        en_threshold = -1.4
        if score >= fr_threshold:
            return LANG_FR
        if score <= en_threshold:
            return LANG_EN
        return None

    cleaned = _URL_OR_EMAIL_RE.sub(" ", text)
    words = [w.lower() for w in _LATIN_WORD_RE.findall(cleaned)]
    if not words:
        return None

    scored = [
        (_score_latin_candidate(lang, cleaned, words), lang)
        for lang in latin_candidates
    ]
    scored.sort(reverse=True)
    best_score, best_lang = scored[0]
    second_score = scored[1][0] if len(scored) > 1 else 0.0

    margin = 1.6 if (markup_hint and markup_hint != best_lang) else 1.2
    if best_score >= 1.8 and (best_score - second_score) >= margin:
        return best_lang
    return None


def _char_script_kind(ch: str, enabled_set: set[str], active: str) -> str:
    cp = ord(ch)
    if ch.isspace() or (0x30 <= cp <= 0x39) or ch in ".,!?;:-_()[]/'\"’":
        return active
    if "ko" in enabled_set and is_hangul_char(cp):
        return "ko"
    if "ru" in enabled_set and is_cyrillic_char(cp):
        return "ru"
    if "ar" in enabled_set and is_arabic_char(cp):
        return "ar"
    if "el" in enabled_set and is_greek_char(cp):
        return "el"
    if "th" in enabled_set and is_thai_char(cp):
        return "th"
    if "hi" in enabled_set and is_devanagari_char(cp):
        return "hi"
    if is_kana_char(cp) and "ja" in enabled_set:
        return "ja"
    if is_cjk_ideograph(cp):
        if "ja" in enabled_set and "zh" not in enabled_set:
            return "ja"
        if "zh" in enabled_set and "ja" not in enabled_set:
            return "zh"
        if "ja" in enabled_set and "zh" in enabled_set:
            return active if active in ("ja", "zh") else "ja"
    if is_japanese_char(cp) and "ja" in enabled_set:
        return "ja"
    return "latin"


def _split_script_words(
    text: str,
    initial_lang: str,
    enabled: Sequence[str],
) -> list[tuple[str, str]]:
    """
    Split text into (kind, substring) chunks where kind is a non-Latin language code
    or 'latin'. Digits, spaces, and neutral punctuation stay attached to the active kind.
    """
    if not text or not text.strip():
        return []

    enabled_set = set(enabled)
    chunks: list[tuple[str, str]] = []
    start = 0

    active_kind = initial_lang if (initial_lang in enabled_set and initial_lang not in LATIN_LANGUAGE_CODES) else "latin"
    for ch in text:
        cp = ord(ch)
        if not (ch.isspace() or (0x30 <= cp <= 0x39) or ch in ".,!?;:-_()[]/'\"’"):
            active_kind = _char_script_kind(ch, enabled_set, active_kind)
            break

    last_kind = active_kind
    for idx, ch in enumerate(text):
        cur_kind = _char_script_kind(ch, enabled_set, last_kind)
        if cur_kind != last_kind:
            chunks.append((last_kind, text[start:idx]))
            start = idx
            last_kind = cur_kind
    chunks.append((last_kind, text[start:]))
    return chunks


def _split_bilingual_segments(text: str) -> list[str]:
    """
    Split multi-line text or inline bilingual headings ('English / Français')
    while preserving exact text and avoiding URL/path splits.
    """
    if "\n" not in text and " / " not in text and " | " not in text:
        return [text]
    if _URL_OR_EMAIL_RE.search(text) and "\n" not in text:
        return [text]
    parts = _BILINGUAL_SPLIT_RE.split(text)
    merged: list[str] = []
    for part in parts:
        if not part:
            continue
        if _BILINGUAL_SPLIT_RE.fullmatch(part) and merged:
            merged[-1] += part
        else:
            merged.append(part)
    return merged or [text]


def _resolve_latin_target(
    text: str,
    *,
    options: DetectionOptions,
    markup_lang: Optional[str],
    markup_raw_lang: Optional[str],
    context_latin_lang: Optional[str],
) -> tuple[str, str]:
    """
    Return (internal_lang, emitted_locale_tag) for a Latin-script segment.
    """
    enabled = list(options.enabled_languages) or [options.primary_lang]
    enabled_latin = [c for c in enabled if c in LATIN_LANGUAGE_CODES]

    if not enabled_latin:
        primary = options.primary_lang if options.primary_lang in enabled else enabled[0]
        return primary, options.locale_for(primary)

    # Explicit non-English Latin markup (e.g. lang="fr", lang="es", lang="de") wins
    # immediately when respect_markup_lang is enabled and the language is active.
    if (
        options.respect_markup_lang
        and markup_lang in enabled_latin
        and markup_lang != LANG_EN
        and options.detection_mode == "auto"
    ):
        emitted = (
            markup_raw_lang.replace("-", "_")
            if markup_raw_lang
            else options.locale_for(markup_lang)
        )
        return markup_lang, emitted

    detected = detect_latin_language(
        text,
        mode=options.detection_mode,
        markup_hint=markup_lang if options.respect_markup_lang else None,
        candidates=enabled_latin,
    )
    if detected is not None:
        return detected, options.locale_for(detected)

    # Ambiguous or very short text: keep active Latin context within the utterance if allowed,
    # otherwise fall back to the configured default Latin language (if enabled).
    if options.context_carry_over and context_latin_lang in enabled_latin:
        chosen = context_latin_lang
    elif options.default_latin_lang in enabled_latin:
        chosen = options.default_latin_lang
    else:
        chosen = enabled_latin[0]
    return chosen, options.locale_for(chosen)


def transform_speech_sequence(
    seq: Sequence[Any],
    *,
    options: DetectionOptions,
    last_lang: str = LANG_JA,
    lang_command_cls: Any = None,
    index_command_cls: Any = None,
) -> list[Any]:
    """
    Analyze an NVDA speech sequence and insert LangChangeCommands for
    enabled TSM languages without discarding other commands.
    """
    if lang_command_cls is None or index_command_cls is None:
        from speech.commands import IndexCommand, LangChangeCommand

        lang_command_cls = lang_command_cls or LangChangeCommand
        index_command_cls = index_command_cls or IndexCommand

    enabled = list(options.enabled_languages) or [options.primary_lang]
    enabled_set = set(enabled)
    primary = options.primary_lang if options.primary_lang in enabled_set else enabled[0]

    new_seq: list[Any] = []
    markup_lang: Optional[str] = None
    markup_raw_lang: Optional[str] = None
    active_lang: str = last_lang if last_lang in enabled_set else primary
    context_latin_lang: Optional[str] = (
        active_lang if active_lang in LATIN_LANGUAGE_CODES else None
    )

    seq_list = list(seq)
    for i, item in enumerate(seq_list):
        if (
            isinstance(item, index_command_cls)
            and i + 1 < len(seq_list)
            and isinstance(seq_list[i + 1], index_command_cls)
        ):
            # Drop redundant consecutive index markers while keeping the last one.
            continue

        if isinstance(item, lang_command_cls):
            markup_raw_lang = item.lang
            markup_lang = normalize_lang_code(item.lang)
            if markup_lang in enabled_set and markup_lang in LATIN_LANGUAGE_CODES:
                context_latin_lang = markup_lang
            continue

        if not isinstance(item, str):
            new_seq.append(item)
            continue

        if not item.strip():
            new_seq.append(item)
            continue

        translated = item.translate(JPN_TRANSLATE) if "ja" in enabled_set else item
        segments = _split_bilingual_segments(translated)

        for seg in segments:
            if not seg.strip():
                new_seq.append(seg)
                continue

            if options.strategy == "word":
                word_chunks = _split_script_words(seg, active_lang, enabled)
                for kind, chunk in word_chunks:
                    if not chunk.strip():
                        new_seq.append(chunk)
                        continue
                    if kind != "latin" and kind in enabled_set:
                        active_lang = kind
                        new_seq.append(lang_command_cls(options.locale_for(kind)))
                        new_seq.append(chunk)
                    else:
                        chosen, emitted = _resolve_latin_target(
                            chunk,
                            options=options,
                            markup_lang=markup_lang,
                            markup_raw_lang=markup_raw_lang,
                            context_latin_lang=context_latin_lang,
                        )
                        active_lang = chosen
                        if chosen in LATIN_LANGUAGE_CODES:
                            context_latin_lang = chosen
                        new_seq.append(lang_command_cls(emitted))
                        new_seq.append(chunk)
            else:
                # Sentence strategy: check explicit non-Latin scripts first.
                non_latin = _classify_non_latin_script(seg, enabled, primary, active_lang)
                if non_latin is not None:
                    active_lang = non_latin
                    new_seq.append(lang_command_cls(options.locale_for(non_latin)))
                    new_seq.append(seg)
                elif has_latin_letters(seg):
                    chosen, emitted = _resolve_latin_target(
                        seg,
                        options=options,
                        markup_lang=markup_lang,
                        markup_raw_lang=markup_raw_lang,
                        context_latin_lang=context_latin_lang,
                    )
                    active_lang = chosen
                    if chosen in LATIN_LANGUAGE_CODES:
                        context_latin_lang = chosen
                    new_seq.append(lang_command_cls(emitted))
                    new_seq.append(seg)
                else:
                    # Pure digits/symbols: keep active language or explicit enabled markup.
                    chosen = (
                        markup_lang
                        if (options.respect_markup_lang and markup_lang in enabled_set)
                        else active_lang
                    )
                    new_seq.append(lang_command_cls(options.locale_for(chosen)))
                    new_seq.append(seg)

    return new_seq
