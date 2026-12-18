# synthDrivers/_tsmCore/config_spec.py
# Configuration specification and access helpers for Trilingual Speech Manager (TSM).

from __future__ import annotations

from typing import Any

from .i18n import is_japanese_ui
from .languages import (
    ALL_LANGUAGE_CODES,
    LANGUAGE_MAP,
    MAX_ENABLED_LANGUAGES,
    get_language_spec,
)

SECTION_NAME = "TSM"

# Legacy 3-language tuple preserved for backwards compatibility with older tests/scripts.
SUPPORTED_LANGS = ("ja", "en", "fr")


def _build_defaults_and_spec() -> tuple[dict[str, Any], dict[str, str]]:
    defaults: dict[str, Any] = {
        "primaryLanguage": "",
        "enabledLanguages": "",
        "strategy": "sentence",
        "detectionMode": "auto",
        "defaultLatinLanguage": "en",
        "frenchLocale": "fr_CA",
        "respectMarkupLang": True,
        "contextCarryOver": True,
    }
    spec: dict[str, str] = {
        "primaryLanguage": 'string(default="")',
        "enabledLanguages": 'string(default="")',
        "strategy": 'string(default="sentence")',
        "detectionMode": 'string(default="auto")',
        "defaultLatinLanguage": 'string(default="en")',
        "frenchLocale": 'string(default="fr_CA")',
        "respectMarkupLang": "boolean(default=True)",
        "contextCarryOver": "boolean(default=True)",
    }
    for code in ALL_LANGUAGE_CODES:
        lang_spec = LANGUAGE_MAP[code]
        defaults[f"synth_{code}"] = ""
        defaults[f"voice_{code}"] = ""
        defaults[f"locale_{code}"] = lang_spec.default_locale
        defaults[f"rate_{code}"] = 50
        defaults[f"rateBoost_{code}"] = False
        defaults[f"volume_{code}"] = 100

        spec[f"synth_{code}"] = 'string(default="")'
        spec[f"voice_{code}"] = 'string(default="")'
        spec[f"locale_{code}"] = f'string(default="{lang_spec.default_locale}")'
        spec[f"rate_{code}"] = "integer(default=50, min=0, max=100)"
        spec[f"rateBoost_{code}"] = "boolean(default=False)"
        spec[f"volume_{code}"] = "integer(default=100, min=0, max=100)"
    return defaults, spec


DEFAULTS, CONFSPEC = _build_defaults_and_spec()


def ensure_config_spec() -> None:
    """Register the TSM configuration schema with NVDA's config system."""
    import config

    config.conf.spec[SECTION_NAME] = dict(CONFSPEC)


def get_config():
    """Return the TSM configuration section, ensuring the spec is registered."""
    import config

    ensure_config_spec()
    return config.conf[SECTION_NAME]


def get_value(key: str, default: Any = None) -> Any:
    """Safely read a TSM configuration value, never raising KeyError."""
    fallback = DEFAULTS.get(key, default) if default is None else default
    try:
        conf = get_config()
        val = conf[key]
    except Exception:
        return fallback
    return fallback if val is None else val


def set_value(key: str, value: Any) -> None:
    """Safely write a TSM configuration value."""
    try:
        conf = get_config()
        conf[key] = value
    except Exception:
        pass


def get_str(key: str, default: str = "") -> str:
    val = get_value(key, default)
    return str(val).strip().strip("'\"")


def get_int(key: str, default: int = 0) -> int:
    try:
        return int(get_value(key, default))
    except Exception:
        return default


def get_bool(key: str, default: bool = False) -> bool:
    val = get_value(key, default)
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        return val.strip().lower() in ("1", "true", "yes", "on")
    return bool(val)


def _has_legacy_trilingual_config() -> bool:
    """Detect whether an upgraded user already configured en/fr in TSM 0.1.x."""
    for key in ("synth_en", "voice_en", "synth_fr", "voice_fr"):
        if get_str(key):
            return True
    return False


def get_primary_language() -> str:
    """Return the primary language code (defaults to 'ja' on Japanese UI, else 'en')."""
    configured = get_str("primaryLanguage")
    if configured in LANGUAGE_MAP:
        return configured
    if _has_legacy_trilingual_config() or get_str("synth_ja") or get_str("voice_ja"):
        return "ja"
    return "ja" if is_japanese_ui() else "en"


def get_enabled_languages() -> list[str]:
    """
    Return the ordered list of active language codes (1 primary + up to 9 additional).
    Preserves upgraded 0.1.x trilingual configs automatically; fresh installs start
    with the primary language only so users can add languages as needed.
    """
    primary = get_primary_language()
    raw = get_str("enabledLanguages")
    parsed: list[str] = []

    if raw:
        for token in raw.split(","):
            code = token.strip().lower()
            if code in LANGUAGE_MAP and code not in parsed:
                parsed.append(code)
    elif _has_legacy_trilingual_config():
        parsed = ["ja", "en", "fr"]
    else:
        parsed = [primary]

    if primary not in parsed:
        parsed.insert(0, primary)
    else:
        parsed.remove(primary)
        parsed.insert(0, primary)

    return parsed[:MAX_ENABLED_LANGUAGES]


def save_enabled_languages(langs: list[str], primary_lang: str | None = None) -> list[str]:
    """Persist normalized primaryLanguage and enabledLanguages."""
    cleaned: list[str] = []
    for code in langs:
        c = str(code).strip().lower()
        if c in LANGUAGE_MAP and c not in cleaned:
            cleaned.append(c)

    primary = (
        primary_lang
        if (primary_lang and primary_lang in LANGUAGE_MAP)
        else (cleaned[0] if cleaned else get_primary_language())
    )
    if primary in cleaned:
        cleaned.remove(primary)
    cleaned.insert(0, primary)
    cleaned = cleaned[:MAX_ENABLED_LANGUAGES]

    set_value("primaryLanguage", primary)
    set_value("enabledLanguages", ",".join(cleaned))
    return cleaned


def resolve_default_synth(lang: str, available_synth_names: list[str]) -> str:
    """Pick a sensible fallback synthesizer name if the user has not chosen one yet."""
    candidates = [s for s in available_synth_names if s not in ("tsm", "TSM", "silence")]
    if not candidates:
        return "silence"
    spec = get_language_spec(lang)
    preferred_order = spec.preferred_synths if spec else ("oneCore", "espeak", "sapi5")
    for preferred in preferred_order:
        if preferred in candidates:
            return preferred
    return candidates[0]


def locale_for_lang(lang: str, explicit_locale: str = "") -> str:
    """Map an internal TSM language code to a synth locale tag."""
    if explicit_locale:
        return explicit_locale
    configured = get_str(f"locale_{lang}")
    if configured:
        return configured
    if lang == "fr":
        legacy_fr = get_str("frenchLocale")
        if legacy_fr:
            return legacy_fr
    spec = get_language_spec(lang)
    return spec.default_locale if spec else "en_US"
