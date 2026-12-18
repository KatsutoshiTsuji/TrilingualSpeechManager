# synthDrivers/_tsmCore/languages.py
# Language catalog and metadata for Trilingual Speech Manager (TSM).
# Supports up to 10 active languages (1 primary + up to 9 additional languages).

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


MAX_ENABLED_LANGUAGES = 10

SCRIPT_JAPANESE = "japanese"
SCRIPT_CHINESE = "chinese"
SCRIPT_KOREAN = "korean"
SCRIPT_LATIN = "latin"
SCRIPT_CYRILLIC = "cyrillic"
SCRIPT_ARABIC = "arabic"
SCRIPT_GREEK = "greek"
SCRIPT_THAI = "thai"
SCRIPT_DEVANAGARI = "devanagari"


@dataclass(frozen=True)
class LanguageSpec:
    code: str
    name_en: str
    name_ja: str
    default_locale: str
    locale_choices: tuple[tuple[str, str, str], ...]  # (locale_tag, label_en, label_ja)
    script: str
    sample_text: str
    preferred_synths: tuple[str, ...] = ("oneCore", "espeak", "sapi5")


LANGUAGE_CATALOG: tuple[LanguageSpec, ...] = (
    LanguageSpec(
        code="ja",
        name_en="Japanese",
        name_ja="日本語",
        default_locale="ja_JP",
        locale_choices=(("ja_JP", "Japanese (ja_JP)", "日本語 (ja_JP)"),),
        script=SCRIPT_JAPANESE,
        sample_text="こんにちは。日本語のテスト読み上げです。",
        preferred_synths=("oneCore", "sapi5", "espeak"),
    ),
    LanguageSpec(
        code="en",
        name_en="English",
        name_ja="英語",
        default_locale="en_US",
        locale_choices=(
            ("en_US", "English - United States (en_US)", "英語 - 米国 (en_US)"),
            ("en_CA", "English - Canada (en_CA)", "英語 - カナダ (en_CA)"),
            ("en_GB", "English - United Kingdom (en_GB)", "英語 - 英国 (en_GB)"),
            ("en_AU", "English - Australia (en_AU)", "英語 - オーストラリア (en_AU)"),
        ),
        script=SCRIPT_LATIN,
        sample_text="Hello. This is a sample voice test in English.",
    ),
    LanguageSpec(
        code="fr",
        name_en="French",
        name_ja="フランス語",
        default_locale="fr_CA",
        locale_choices=(
            ("fr_CA", "Canadian French (fr_CA)", "カナダフランス語 (fr_CA)"),
            ("fr_FR", "French - France (fr_FR)", "標準フランス語 (fr_FR)"),
            ("fr", "Generic French (fr)", "汎用フランス語 (fr)"),
        ),
        script=SCRIPT_LATIN,
        sample_text="Bonjour. Ceci est un exemple de lecture en français.",
    ),
    LanguageSpec(
        code="es",
        name_en="Spanish",
        name_ja="スペイン語",
        default_locale="es_ES",
        locale_choices=(
            ("es_ES", "Spanish - Spain (es_ES)", "スペイン語 - スペイン (es_ES)"),
            ("es_MX", "Spanish - Mexico (es_MX)", "スペイン語 - メキシコ (es_MX)"),
            ("es", "Generic Spanish (es)", "汎用スペイン語 (es)"),
        ),
        script=SCRIPT_LATIN,
        sample_text="Hola. Esta es una prueba de lectura en español.",
    ),
    LanguageSpec(
        code="de",
        name_en="German",
        name_ja="ドイツ語",
        default_locale="de_DE",
        locale_choices=(
            ("de_DE", "German - Germany (de_DE)", "ドイツ語 - ドイツ (de_DE)"),
            ("de_AT", "German - Austria (de_AT)", "ドイツ語 - オーストリア (de_AT)"),
            ("de", "Generic German (de)", "汎用ドイツ語 (de)"),
        ),
        script=SCRIPT_LATIN,
        sample_text="Hallo. Dies ist ein Sprachtest auf Deutsch.",
    ),
    LanguageSpec(
        code="it",
        name_en="Italian",
        name_ja="イタリア語",
        default_locale="it_IT",
        locale_choices=(
            ("it_IT", "Italian (it_IT)", "イタリア語 (it_IT)"),
            ("it", "Generic Italian (it)", "汎用イタリア語 (it)"),
        ),
        script=SCRIPT_LATIN,
        sample_text="Ciao. Questo è un test di lettura in italiano.",
    ),
    LanguageSpec(
        code="pt",
        name_en="Portuguese",
        name_ja="ポルトガル語",
        default_locale="pt_BR",
        locale_choices=(
            ("pt_BR", "Portuguese - Brazil (pt_BR)", "ポルトガル語 - ブラジル (pt_BR)"),
            ("pt_PT", "Portuguese - Portugal (pt_PT)", "ポルトガル語 - ポルトガル (pt_PT)"),
            ("pt", "Generic Portuguese (pt)", "汎用ポルトガル語 (pt)"),
        ),
        script=SCRIPT_LATIN,
        sample_text="Olá. Este é um teste de leitura em português.",
    ),
    LanguageSpec(
        code="zh",
        name_en="Chinese",
        name_ja="中国語",
        default_locale="zh_CN",
        locale_choices=(
            ("zh_CN", "Chinese - Simplified (zh_CN)", "中国語 - 簡体字 (zh_CN)"),
            ("zh_TW", "Chinese - Traditional (zh_TW)", "中国語 - 繁体字 (zh_TW)"),
            ("zh_HK", "Chinese - Hong Kong (zh_HK)", "中国語 - 香港 (zh_HK)"),
        ),
        script=SCRIPT_CHINESE,
        sample_text="你好，这是中文语音测试。",
    ),
    LanguageSpec(
        code="ko",
        name_en="Korean",
        name_ja="韓国語",
        default_locale="ko_KR",
        locale_choices=(("ko_KR", "Korean (ko_KR)", "韓国語 (ko_KR)"),),
        script=SCRIPT_KOREAN,
        sample_text="안녕하세요. 한국어 음성 테스트입니다.",
    ),
    LanguageSpec(
        code="ru",
        name_en="Russian",
        name_ja="ロシア語",
        default_locale="ru_RU",
        locale_choices=(("ru_RU", "Russian (ru_RU)", "ロシア語 (ru_RU)"),),
        script=SCRIPT_CYRILLIC,
        sample_text="Привет. Это тест чтения на русском языке.",
    ),
    LanguageSpec(
        code="ar",
        name_en="Arabic",
        name_ja="アラビア語",
        default_locale="ar_SA",
        locale_choices=(
            ("ar_SA", "Arabic - Saudi Arabia (ar_SA)", "アラビア語 - サウジアラビア (ar_SA)"),
            ("ar_EG", "Arabic - Egypt (ar_EG)", "アラビア語 - エジプト (ar_EG)"),
            ("ar", "Generic Arabic (ar)", "汎用アラビア語 (ar)"),
        ),
        script=SCRIPT_ARABIC,
        sample_text="مرحبا. هذا اختبار قراءة باللغة العربية.",
    ),
    LanguageSpec(
        code="el",
        name_en="Greek",
        name_ja="ギリシャ語",
        default_locale="el_GR",
        locale_choices=(("el_GR", "Greek (el_GR)", "ギリシャ語 (el_GR)"),),
        script=SCRIPT_GREEK,
        sample_text="Γεια σας. Αυτή είναι μια δοκιμή ανάγνωσης στα ελληνικά.",
    ),
    LanguageSpec(
        code="th",
        name_en="Thai",
        name_ja="タイ語",
        default_locale="th_TH",
        locale_choices=(("th_TH", "Thai (th_TH)", "タイ語 (th_TH)"),),
        script=SCRIPT_THAI,
        sample_text="สวัสดี นี่คือการทดสอบการอ่านภาษาไทย",
    ),
    LanguageSpec(
        code="hi",
        name_en="Hindi",
        name_ja="ヒンディー語",
        default_locale="hi_IN",
        locale_choices=(("hi_IN", "Hindi (hi_IN)", "ヒンディー語 (hi_IN)"),),
        script=SCRIPT_DEVANAGARI,
        sample_text="नमस्ते। यह हिंदी वाचन का परीक्षण है।",
    ),
)

LANGUAGE_MAP: dict[str, LanguageSpec] = {spec.code: spec for spec in LANGUAGE_CATALOG}
ALL_LANGUAGE_CODES: tuple[str, ...] = tuple(spec.code for spec in LANGUAGE_CATALOG)
LATIN_LANGUAGE_CODES: tuple[str, ...] = tuple(
    spec.code for spec in LANGUAGE_CATALOG if spec.script == SCRIPT_LATIN
)


def get_language_spec(code: str) -> Optional[LanguageSpec]:
    return LANGUAGE_MAP.get(code)


def get_language_display_name(code: str, japanese_ui: bool = False) -> str:
    spec = LANGUAGE_MAP.get(code)
    if spec is None:
        return code
    return spec.name_ja if japanese_ui else spec.name_en


def get_locale_choices(code: str, japanese_ui: bool = False) -> list[tuple[str, str]]:
    spec = LANGUAGE_MAP.get(code)
    if spec is None:
        return [(code, code)]
    return [
        (tag, label_ja if japanese_ui else label_en)
        for tag, label_en, label_ja in spec.locale_choices
    ]
